from unittest.mock import patch

from django.test import TestCase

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
