from datetime import date
from io import StringIO
from unittest.mock import patch

import pandas as pd
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from config.celery import app as celery_app

from .management.commands.refresh_players import Command
from .models import Player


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


class PlayerDescriptionTests(TestCase):
    def setUp(self):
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

    def test_unknown_player_is_404(self):
        self.assertEqual(self.client.get('/api/players/999/description').status_code, 404)


class BeatScheduleTests(SimpleTestCase):
    def test_scheduled_tasks_are_registered(self):
        celery_app.loader.import_default_modules()
        for entry in celery_app.conf.beat_schedule.values():
            self.assertIn(entry['task'], celery_app.tasks)


@patch.object(Command, '_fetch_nhl_player', return_value=('http://img', 9))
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
