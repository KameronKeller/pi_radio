import subprocess
import unittest
from unittest.mock import Mock, patch

import app as radio_app


class StopPlayerTests(unittest.TestCase):
    def tearDown(self):
        radio_app.current_process = None
        radio_app.current_url = None
        radio_app.current_station_name = None
        radio_app.is_paused = False

    def test_stop_player_waits_and_clears_state(self):
        process = Mock()
        radio_app.current_process = process
        radio_app.current_url = 'https://example.com/radio'
        radio_app.current_station_name = 'Example Radio'
        radio_app.is_paused = True

        radio_app.stop_player()

        process.stdin.write.assert_called_once_with(b'q')
        process.terminate.assert_called_once_with()
        process.wait.assert_called_once_with(timeout=2)
        self.assertIsNone(radio_app.current_process)
        self.assertIsNone(radio_app.current_url)
        self.assertIsNone(radio_app.current_station_name)
        self.assertFalse(radio_app.is_paused)

    def test_stop_player_kills_process_after_timeout(self):
        process = Mock()
        process.wait.side_effect = [subprocess.TimeoutExpired('omxplayer', 2), None]
        radio_app.current_process = process

        radio_app.stop_player()

        process.kill.assert_called_once_with()
        self.assertEqual(process.wait.call_count, 2)
        self.assertIsNone(radio_app.current_process)

    def test_stop_player_tolerates_process_exiting_before_kill(self):
        process = Mock()
        process.wait.side_effect = subprocess.TimeoutExpired('omxplayer', 2)
        process.kill.side_effect = ProcessLookupError
        radio_app.current_process = process

        radio_app.stop_player()

        self.assertIsNone(radio_app.current_process)


class StopPlayerApiTests(unittest.TestCase):
    def setUp(self):
        self.client = radio_app.app.test_client()

    def test_stop_endpoint_is_post_only_and_idempotent(self):
        with patch.object(radio_app, 'stop_player') as stop_player:
            response = self.client.post('/api/player/stop')

        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.data, b'')
        stop_player.assert_called_once_with()
        self.assertEqual(self.client.get('/api/player/stop').status_code, 405)


if __name__ == '__main__':
    unittest.main()
