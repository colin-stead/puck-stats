from datetime import date, timedelta
from io import StringIO
from unittest.mock import patch

import pandas as pd
import requests
from django.core.cache import cache
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from config.celery import app as celery_app

from .clips import CHANNEL_HANDLES, refresh_clips
from .management.commands.refresh_players import Command
from .descriptions import RETRY_AFTER
from .models import Player, PlayerVideo


class PlayerSaveTests(TestCase):
    def test_update_or_create_stores_computed_fields(self):
        Player.objects.create(
            nhl_id=1, name='Test Skater', position='C', team='BOS', ranking=1,
            games=10, points=10, time_on_ice_per_game=20,
        )
        Player.objects.update_or_create(nhl_id=1, defaults={'points': 20})
        player = Player.objects.get(nhl_id=1)
        self.assertEqual(player.points_per_60, 6.0)
        self.assertEqual(player.iq_score, 1.2)


class PlayerListTests(TestCase):
    def setUp(self):
        cache.clear()  # throttle counts
        for n in range(1, 4):
            Player.objects.create(nhl_id=n, name=f'P{n}', position='C', team='BOS', ranking=n)

    def test_limit_must_be_an_integer(self):
        for limit in ('abc', '', '1.5', '9' * 5000):
            self.assertEqual(self.client.get('/api/players', {'limit': limit}).status_code, 400)

    def test_limit_is_clamped(self):
        for limit, count in (('-1', 1), ('0', 1), ('2', 2), ('9' * 30, 3)):
            res = self.client.get('/api/players', {'limit': limit})
            self.assertEqual(len(res.json()), count)

    def test_no_admin(self):
        self.assertEqual(self.client.get('/admin/login/').status_code, 404)


class IqBreakdownTests(TestCase):
    STATS = dict(
        team='MIN', games=38, points=58, primary_assists=20, plus_minus=42, penalty_minutes=8,
        corsi_percentage=61.3, xgoals_percentage=68.04, xgoals_against_per_60=2.4,
    )

    def add_player(self, nhl_id, position, toi, **stats):
        return Player.objects.create(
            nhl_id=nhl_id, name=f'Player {nhl_id}', position=position, ranking=nhl_id,
            time_on_ice_per_game=toi, **{**self.STATS, **stats},
        )

    def breakdown(self, nhl_id):
        data = self.client.get(f'/api/players/{nhl_id}').json()
        return data, {part['stat']: part for part in data['iq_breakdown']}

    def test_effects_add_up_to_the_score(self):
        self.add_player(1, 'LW', 21.47)
        data, parts = self.breakdown(1)
        self.assertEqual(data['iq_score'], 25.57)
        self.assertAlmostEqual(sum(p['effect'] for p in parts.values()), 25.57, places=2)
        self.assertEqual(parts['corsi_percentage'],
                         {'stat': 'corsi_percentage', 'value': 61.3, 'weight': 0.2, 'effect': 12.26})
        self.assertEqual(parts['penalty_minutes_per_60']['effect'], -0.0885)

    def test_ice_time_bonus_threshold_depends_on_position(self):
        self.add_player(1, 'C', 22.0)
        self.add_player(2, 'D', 22.0)
        forward, forward_parts = self.breakdown(1)
        defenseman, defenseman_parts = self.breakdown(2)
        self.assertEqual(forward['toi_bonus_threshold'], 21.0)
        self.assertEqual(forward_parts['time_on_ice_per_game']['effect'], 2.1)
        self.assertEqual(defenseman['toi_bonus_threshold'], 23.0)
        self.assertEqual(defenseman_parts['time_on_ice_per_game']['effect'], 0.0)

    def test_highest_score_is_the_best_ranked_player(self):
        best = self.add_player(1, 'C', 22.0)
        self.add_player(2, 'C', 15.0)
        data, _ = self.breakdown(2)
        self.assertEqual(data['highest_iq'], {'name': 'Player 1', 'iq_score': best.iq_score})


class PlayerDescriptionTests(TestCase):
    def setUp(self):
        cache.clear()  # throttle counts
        self.player = Player.objects.create(
            nhl_id=1, name='Test Skater', position='C', team='BOS', ranking=1,
        )

    @patch('api.descriptions.requests.post')
    def test_detail_does_not_generate(self, post):
        res = self.client.get('/api/players/1')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()['description'], '')
        post.assert_not_called()

    @patch.dict('os.environ', {'GEMINI_API_KEY': 'test'})
    @patch('api.descriptions.requests.post')
    def test_description_generates_once_then_is_cached(self, post):
        post.return_value.json.return_value = {
            'candidates': [{'content': {'parts': [{'text': 'A report.'}]}}],
        }
        for _ in range(2):
            res = self.client.get('/api/players/1/description')
            self.assertEqual(res.json(), {'description': 'A report.'})
        post.assert_called_once()
        self.assertEqual(self.client.get('/api/players/1').json()['description'], 'A report.')

    @patch.dict('os.environ', {'GEMINI_API_KEY': 'test'})
    @patch('api.descriptions.requests.post', side_effect=Exception('down'))
    def test_failed_generation_returns_empty(self, post):
        res = self.client.get('/api/players/1/description')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), {'description': ''})

    @patch.dict('os.environ', {'GEMINI_API_KEY': 'test'})
    @patch('api.descriptions.requests.post', side_effect=Exception('down'))
    def test_failed_generation_is_retried_only_after_a_wait(self, post):
        for _ in range(3):
            self.client.get('/api/players/1/description')
        self.assertEqual(post.call_count, 1)

        Player.objects.update(description_attempted_at=timezone.now() - RETRY_AFTER)
        self.client.get('/api/players/1/description')
        self.assertEqual(post.call_count, 2)

    @patch.dict('os.environ', {'GEMINI_API_KEY': 'test'})
    @patch('api.descriptions.requests.post')
    def test_request_during_generation_does_not_call_gemini(self, post):
        def second_visitor(*args, **kwargs):
            res = self.client.get('/api/players/1/description')
            self.assertEqual(res.json(), {'description': ''})
            raise Exception('down')

        post.side_effect = second_visitor
        self.client.get('/api/players/1/description')
        post.assert_called_once()

    @patch.dict('os.environ', {'GEMINI_API_KEY': ''})
    def test_throttled_per_address(self):
        codes = [self.client.get('/api/players/1/description').status_code for _ in range(21)]
        self.assertEqual(codes, [200] * 20 + [429])
        # X-Forwarded-For is ignored unless BEHIND_PROXY is set, so it can't dodge the limit.
        res = self.client.get('/api/players/1/description', headers={'x-forwarded-for': '9.9.9.9'})
        self.assertEqual(res.status_code, 429)

    def test_unknown_player_is_404(self):
        self.assertEqual(self.client.get('/api/players/999/description').status_code, 404)


class BeatScheduleTests(SimpleTestCase):
    def test_scheduled_tasks_are_registered(self):
        celery_app.loader.import_default_modules()
        for entry in celery_app.conf.beat_schedule.values():
            self.assertIn(entry['task'], celery_app.tasks)


@patch.object(Command, '_fetch_nhl_player', return_value=('http://img', 9, 'Skätér'))
class WeeklySnapshotTests(TestCase):
    def refresh(self, day, *players):
        """Run the upsert as if on `day`; players are (nhl_id, iq_score, points)."""
        df = pd.DataFrame([{
            'playerId': nhl_id, 'iq_score': iq, 'points': points,
            'name': f'Skater {nhl_id}', 'mapped_position': 'C', 'group': 'C', 'team': 'BOS',
            'avg_toi_sec': 1200, 'games_played': 10, 'goals': 0, 'assists': points,
            'primary_assists': 0, 'plus_minus': 0, 'corsi_pct': 50, 'xgoals_pct': 50,
            'xgoals_against_per_60': 2, 'penalty_minutes': 0,
        } for nhl_id, iq, points in players])
        with patch('api.management.commands.refresh_players.date') as mock_date, \
                patch.object(Command, 'stdout', create=True):
            mock_date.today.return_value = day
            Command()._upsert_players(df)

    def detail(self, nhl_id):
        return self.client.get(f'/api/players/{nhl_id}').json()

    def test_next_week_rolls_forward(self, _):
        self.refresh(date(2026, 12, 14), (1, 30, 10), (2, 20, 10))
        pk = Player.objects.get(nhl_id=1).pk
        self.refresh(date(2026, 12, 21), (1, 20, 13), (2, 30, 10))
        player = self.detail(1)
        self.assertEqual(player['id'], pk)
        self.assertEqual((player['ranking'], player['previous_ranking']), (2, 1))
        self.assertEqual(player['consecutive_weeks'], 2)
        self.assertEqual(player['weekly']['points'], 3)

    def test_refresh_clears_description_and_its_retry_wait(self, _):
        self.refresh(date(2026, 12, 14), (1, 30, 10))
        Player.objects.update(description='Old', description_attempted_at=timezone.now())
        self.refresh(date(2026, 12, 21), (1, 30, 12))
        player = Player.objects.get(nhl_id=1)
        self.assertEqual((player.description, player.description_attempted_at), ('', None))

    def test_missed_weeks_do_not_make_players_new(self, _):
        self.refresh(date(2026, 12, 14), (1, 30, 10), (2, 20, 10))
        self.refresh(date(2026, 12, 31), (1, 20, 18), (2, 30, 10))
        player = self.detail(1)
        self.assertEqual((player['ranking'], player['previous_ranking']), (2, 1))
        self.assertEqual(player['consecutive_weeks'], 2)
        self.assertIsNone(player['weekly'])

    def test_same_week_rerun_keeps_snapshot(self, _):
        self.refresh(date(2026, 12, 14), (1, 30, 10))
        self.refresh(date(2026, 12, 21), (1, 30, 12))
        self.refresh(date(2026, 12, 23), (1, 30, 15))
        player = self.detail(1)
        self.assertEqual(player['consecutive_weeks'], 2)
        self.assertEqual(player['weekly']['points'], 5)

    def test_new_entrant_and_dropped_player(self, _):
        self.refresh(date(2026, 12, 14), (1, 30, 10))
        self.refresh(date(2026, 12, 21), (2, 30, 10))
        player = self.detail(2)
        self.assertIsNone(player['previous_ranking'])
        self.assertEqual(player['consecutive_weeks'], 1)
        self.assertFalse(Player.objects.filter(nhl_id=1).exists())

    def test_nhl_name_is_kept_over_moneypucks(self, _):
        self.refresh(date(2026, 12, 14), (1, 30, 10))
        self.refresh(date(2026, 12, 21), (1, 30, 12))
        self.assertEqual(self.detail(1)['name'], 'Skätér')

    def test_rebuild_from_game_data(self, _):
        # Weeks start Mon Dec 7, 14 and 21; "today" is Wed Dec 23.
        def game(nhl_id, day, goals):
            return {
                'playerId': nhl_id, 'name': f'Skater {nhl_id}', 'position': 'C',
                'playerTeam': 'BOS', 'situation': 'all', 'gameId': day, 'gameDate': day,
                'icetime': 1200, 'I_F_points': goals, 'I_F_goals': goals,
                'I_F_primaryAssists': 0, 'I_F_secondaryAssists': 0,
                'OnIce_F_goals': goals, 'OnIce_A_goals': 0,
                'OnIce_F_shotAttempts': 5, 'OnIce_A_shotAttempts': 5,
                'OnIce_F_xGoals': 1, 'OnIce_A_xGoals': 1, 'I_F_penalityMinutes': 0,
            }
        games = pd.DataFrame([
            game(1, 20261208, 3), game(1, 20261215, 1), game(1, 20261222, 0),
            game(2, 20261220, 1), game(2, 20261221, 5),
            game(3, 20261222, 1),
        ])
        with patch('api.management.commands.refresh_players.date') as mock_date, \
                patch('api.management.commands.refresh_players.refresh_clips', return_value=0), \
                patch.object(Command, '_fetch_moneypuck', return_value=games):
            mock_date.today.return_value = date(2026, 12, 23)
            call_command('refresh_players', '--rebuild-snapshots', stdout=StringIO())

        first, second, third = (self.detail(i) for i in (1, 2, 3))
        self.assertEqual([p['consecutive_weeks'] for p in (first, second, third)], [3, 2, 1])
        self.assertEqual((first['previous_ranking'], first['ranking']), (1, 2))
        self.assertEqual((second['previous_ranking'], second['ranking']), (2, 1))
        self.assertEqual(second['weekly']['goals'], 5)  # Sunday's goal was last week
        self.assertIsNone(third['previous_ranking'])
        self.assertIsNone(third['weekly'])


class FakeYouTube:
    """Stands in for requests.get. Uploads are keyed by channel handle."""

    def __init__(self):
        self.uploads = {handle: [] for handle in CHANNEL_HANDLES}
        self.results = []
        self.videos = {}
        self.searches = []
        self.search_fails = False
        self.broken_channel = None
        self.page_size = 50

    def _video(self, video_id, title, duration, embeddable):
        self.videos[video_id] = {
            'id': video_id, 'snippet': {'title': title},
            'contentDetails': {'duration': duration}, 'status': {'embeddable': embeddable},
        }

    def upload(self, handle, video_id, title, published, description='', duration='PT8M',
               embeddable=True):
        self._video(video_id, title, duration, embeddable)
        self.uploads[handle].append({
            'snippet': {'title': title, 'description': description},
            'contentDetails': {'videoId': video_id, 'videoPublishedAt': f'{published}T12:00:00Z'},
        })

    def result(self, video_id, title, duration='PT8M'):
        self._video(video_id, title, duration, True)
        self.results.append({'id': {'videoId': video_id}})

    def get(self, url, params, headers, timeout):
        resource = url.rsplit('/', 1)[-1]
        response = requests.Response()
        response.status_code = 200
        body = {}
        if resource == 'channels':
            handle = params['forHandle'].lstrip('@')
            if handle == self.broken_channel:
                response.status_code = 500
            body = {'items': [{'contentDetails': {'relatedPlaylists': {'uploads': handle}}}]}
        elif resource == 'playlistItems':
            start = int(params.get('pageToken', 0))
            end = start + self.page_size
            items = self.uploads[params['playlistId']]
            body = {'items': items[start:end]}
            if end < len(items):
                body['nextPageToken'] = str(end)
        elif resource == 'videos':
            body = {'items': [self.videos[i] for i in params['id'].split(',')]}
        elif resource == 'search':
            self.searches.append(params['q'])
            if self.search_fails:
                response.status_code = 403
            body = {'items': self.results}
        response.json = lambda: body
        return response


@patch.dict('os.environ', {'YOUTUBE_API_KEY': 'test'})
class ClipTests(TestCase):
    def setUp(self):
        self.youtube = FakeYouTube()
        self.player = self.add_player(1, 'Leon Draisaitl')
        get = patch('api.clips.requests.get', side_effect=self.youtube.get)
        today = patch('api.clips.date', side_effect=date)
        get.start()
        today.start().today.return_value = date(2026, 12, 31)
        self.addCleanup(get.stop)
        self.addCleanup(today.stop)

    def add_player(self, nhl_id, name):
        return Player.objects.create(
            nhl_id=nhl_id, name=name, position='C', team='EDM', ranking=nhl_id,
        )

    def clips(self, player=None):
        """Refresh, then return the player's video ids as the API serves them."""
        refresh_clips(Player.objects.all())
        return self.served(player)

    def served(self, player=None):
        videos = self.client.get(f'/api/players/{(player or self.player).nhl_id}').json()['videos']
        return [v['youtube_url'].removeprefix('https://www.youtube.com/embed/') for v in videos]

    def test_this_season_then_older_then_search(self):
        self.youtube.upload('bigheadhockey', 'old', 'Why Leon Draisaitl Wins', '2025-05-01')
        self.youtube.upload('ConsciousHockeyFilmRoom', 'new', 'Leon Draisaitl Reacts', '2026-12-09')
        self.youtube.result('search', 'Leon Draisaitl Highlights')
        self.assertEqual(self.clips(), ['new', 'old', 'search'])

    def test_list_order_then_newest_within_a_season(self):
        self.youtube.upload('ConsciousHockeyFilmRoom', 'last', 'Leon Draisaitl', '2026-12-30')
        self.youtube.upload('HecticHockey', 'b', 'Leon Draisaitl', '2026-10-02')
        self.youtube.upload('HecticHockey', 'a', 'Leon Draisaitl', '2026-11-02')
        self.youtube.upload('bigheadhockey', 'september', 'Leon Draisaitl', '2026-09-30')
        self.assertEqual(self.clips(), ['a', 'b', 'last'])
        self.assertEqual(self.youtube.searches, [])

    def test_summer_still_counts_as_last_season(self):
        self.youtube.upload('bigheadhockey', 'old', 'Leon Draisaitl', '2026-05-01')
        self.youtube.upload('ConsciousHockeyFilmRoom', 'new', 'Leon Draisaitl', '2026-10-05')
        with patch('api.clips.date', side_effect=date) as mock_date:
            mock_date.today.return_value = date(2027, 8, 1)
            self.assertEqual(self.clips(), ['new', 'old'])

    def test_later_pages_are_read(self):
        self.youtube.page_size = 1
        self.youtube.upload('EckHockey', 'other', 'Someone Else', '2026-12-01')
        self.youtube.upload('EckHockey', 'match', 'Leon Draisaitl', '2026-11-01')
        self.assertEqual(self.clips(), ['match'])

    def test_shorts_and_unembeddable_videos_are_skipped(self):
        self.youtube.upload('EckHockey', 'short', 'Leon Draisaitl', '2026-12-01', duration='PT3M')
        self.youtube.upload('EckHockey', 'blocked', 'Leon Draisaitl', '2026-12-02',
                            embeddable=False)
        self.youtube.upload('EckHockey', 'hour', 'Leon Draisaitl', '2026-12-03', duration='PT1H')
        self.youtube.result('short-result', 'Leon Draisaitl', duration='PT45S')
        self.assertEqual(self.clips(), ['hour'])

    def test_players_sharing_a_last_name(self):
        jack, quinn = self.add_player(2, 'Jack Hughes'), self.add_player(3, 'Quinn Hughes')
        self.youtube.upload('EckHockey', 'quinn', 'Quinn Hughes TOOK OVER', '2026-12-01')
        self.youtube.upload('EckHockey', 'jack', 'Hughes is back', '2026-12-02',
                            description='Jack Hughes returns')
        self.youtube.upload('EckHockey', 'unclear', 'Hughes scores', '2026-12-03')
        self.assertEqual(self.clips(jack), ['jack'])
        self.assertEqual(self.served(quinn), ['quinn'])

    def test_first_player_named_in_the_description(self):
        other = self.add_player(2, 'Connor McDavid')
        self.youtube.upload(
            'EckHockey', 'contract', 'The Most Expensive Man', '2026-12-01',
            description='Use code ECK: https://sponsor.example/connor-mcdavid\n'
                        '#hockey #oilers\n\n'
                        'Leon Draisaitl got paid. What does it mean for Connor McDavid?',
        )
        self.assertEqual(self.clips(), ['contract'])
        self.assertEqual(self.served(other), [])

    def test_video_about_an_unranked_player(self):
        self.youtube.upload('EckHockey', 'described', 'He is back', '2026-12-01',
                            description='Brent Burns scored, like Leon Draisaitl')
        self.youtube.upload('EckHockey', 'titled', 'The Brent Burns Move', '2026-12-02',
                            description='Leon Draisaitl tries it too')
        refresh_clips(Player.objects.all(), skater_names=['Brent Burns', 'Leon Draisaitl'])
        self.assertEqual(self.served(), [])

    def test_passing_mentions_in_descriptions_are_ignored(self):
        self.add_player(2, 'Connor McDavid')
        self.youtube.upload('EckHockey', 'late', 'Recap', '2026-12-01',
                            description='word ' * 40 + 'Leon Draisaitl')
        self.youtube.upload('EckHockey', 'tag', 'Recap', '2026-12-02',
                            description='Great game. #LeonDraisaitl')
        self.youtube.upload('EckHockey', 'titled', 'Connor McDavid Explained', '2026-12-03',
                            description='Leon Draisaitl also appears')
        self.assertEqual(self.clips(), [])

    def test_title_matches_beat_description_matches_within_a_season(self):
        self.youtube.upload('bigheadhockey', 'described', 'He did it', '2026-12-01',
                            description='Leon Draisaitl scored')
        self.youtube.upload('EckHockey', 'titled', 'Leon Draisaitl\u2019s Night', '2026-11-01')
        self.youtube.upload('bigheadhockey', 'old', 'Leon Draisaitl', '2025-12-01')
        self.assertEqual(self.clips(), ['titled', 'described', 'old'])

    def test_accents_are_ignored(self):
        player = self.add_player(2, 'Juuso Välimäki')
        self.youtube.upload('EckHockey', 'match', 'JUUSO VALIMAKI, explained', '2026-12-01')
        self.assertEqual(self.clips(player), ['match'])

    def test_search_prefers_name_in_title_and_skips_duplicates(self):
        self.youtube.upload('EckHockey', 'mine', 'Leon Draisaitl', '2026-12-01')
        self.youtube.result('recap', 'Oilers vs. Flames')
        self.youtube.result('mine', 'Leon Draisaitl')
        self.youtube.result('named', 'Leon Draisaitl 2025-26 Highlights')
        self.assertEqual(self.clips(), ['mine', 'named', 'recap'])

    def test_failed_search_keeps_existing_clips_and_stops_searching(self):
        other = self.add_player(2, 'Roman Josi')
        for video_id in 'abc':
            self.youtube.result(video_id, video_id)
        self.clips()
        self.youtube.searches.clear()
        self.youtube.search_fails = True
        with self.assertLogs('api.clips', 'WARNING'):
            self.assertEqual(self.clips(), ['a', 'b', 'c'])
        self.assertEqual(self.served(other), ['a', 'b', 'c'])
        self.assertEqual(len(self.youtube.searches), 1)

    def test_broken_channel_does_not_stop_the_others(self):
        self.youtube.broken_channel = 'bigheadhockey'
        self.youtube.upload('EckHockey', 'match', 'Leon Draisaitl', '2026-12-01')
        with self.assertLogs('api.clips', 'WARNING'):
            self.assertEqual(self.clips(), ['match'])

    def test_no_key_keeps_clips_without_calling_youtube(self):
        PlayerVideo.objects.create(player=self.player, youtube_url='kept')
        with patch.dict('os.environ', {'YOUTUBE_API_KEY': ''}), \
                patch('api.clips.requests.get') as get, self.assertLogs('api.clips', 'WARNING'):
            self.assertEqual(self.clips(), ['kept'])
        get.assert_not_called()

    def test_clips_expire_after_30_days(self):
        PlayerVideo.objects.create(
            player=self.player, youtube_url='old', fetched_at=timezone.now() - timedelta(days=31),
        )
        self.assertEqual(self.served(), [])
        with patch.dict('os.environ', {'YOUTUBE_API_KEY': ''}), \
                self.assertLogs('api.clips', 'WARNING'):
            refresh_clips([])
        self.assertFalse(PlayerVideo.objects.exists())
