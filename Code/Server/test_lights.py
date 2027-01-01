import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from main import CarServer


class LightsTest(unittest.TestCase):
    def test_disconnect_ends_animation_and_rejects_late_commands(self):
        server = CarServer()
        server.car = Mock()
        server.led = Mock()
        client = object()
        sockets = {client: ("127.0.0.1", 1234)}
        server.tcp_server = SimpleNamespace(command_server=SimpleNamespace(client_sockets=sockets))
        server.handle_command("CMD_LED_MOD#5", client)
        sockets.clear()
        server.on_command_disconnect()
        server.handle_command("CMD_LED_MOD#2", client)
        server.led.colorBlink.side_effect = lambda state: server.stop_event.set()
        server.run_led()
        server.led.rainbowCycle.assert_called_once_with()
        server.led.colorBlink.assert_called_once_with(0)
        self.assertEqual(server.led_mode, 0)
        self.assertTrue(server.queue_led.empty())
