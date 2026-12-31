import socket
import struct
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from main import CarServer


class PhotoTest(unittest.TestCase):
    def setUp(self):
        self.server = CarServer()
        self.host = "127.0.0.1"
        self.client = object()
        peer = SimpleNamespace(client_sockets={self.client: (self.host, 1234)})
        self.server.tcp_server = SimpleNamespace(
            command_server=peer, video_server=peer, ip_address=self.host
        )
        self.server.camera = Mock(streaming=True)
        self.server.car = Mock()

    def test_stationary_owner_only(self):
        self.assertFalse(self.server.take_photo("127.0.0.2"))
        self.server.handle_drive("@DRIVE#100#100", self.client)
        self.assertFalse(self.server.take_photo(self.host))
        self.server.handle_drive("@DRIVE#0#0", self.client)
        self.server.car_mode = 3
        self.assertFalse(self.server.take_photo(self.host))
        self.server.camera.capture_photo.assert_not_called()

    def test_failure_releases_motion_guard(self):
        def fail():
            self.server.handle_drive("@DRIVE#100#100", self.client)
            self.server.car.motor.set_motor_model.assert_not_called()
            self.server.handle_drive("@DRIVE#0#0", self.client)
            self.server.car.motor.set_motor_model.assert_called_once_with(0, 0, 0, 0)
            raise RuntimeError("capture failed")

        self.server.camera.capture_photo.side_effect = fail
        with self.assertLogs(level="ERROR"):
            self.assertFalse(self.server.take_photo(self.host))
        self.assertFalse(self.server.capturing)

    def test_photo_socket(self):
        jpeg = b"x" * 2300000
        self.server.camera.capture_photo.return_value = jpeg
        with socket.create_server((self.host, 0)) as listener:
            with patch("main.socket.create_server", return_value=listener):
                thread = threading.Thread(target=self.server.serve_photos)
                thread.start()
                try:
                    with socket.create_connection(listener.getsockname(), timeout=3) as client:
                        client.sendall(b"PH")
                        client.sendall(b"OTO\n")
                        with client.makefile("rb") as response:
                            self.assertEqual(response.read(4), struct.pack("<I", len(jpeg)))
                            self.assertEqual(response.read(), jpeg)
                finally:
                    self.server.stop_event.set()
                    thread.join(3)
                self.assertFalse(thread.is_alive())

    def test_full_resolution_and_restart(self):
        import sys
        from importlib.util import module_from_spec, spec_from_file_location
        from pathlib import Path

        modules = {name: Mock() for name in (
            "picamera2", "picamera2.encoders", "picamera2.outputs", "libcamera"
        )}
        spec = spec_from_file_location("camera", Path(__file__).with_name("camera.py"))
        camera = module_from_spec(spec)
        with patch.dict(sys.modules, modules):
            spec.loader.exec_module(camera)
        device = camera.Camera()
        picam = device.camera
        picam.sensor_resolution = (2592, 1944)
        picam.options = {}
        device.start_stream()
        picam.capture_file.side_effect = OSError("encoder failure")
        with self.assertRaises(OSError):
            device.capture_photo()
        self.assertTrue(device.streaming)
        picam.create_still_configuration.assert_called_once_with(
            main={"size": (2592, 1944)}, transform=device.transform
        )
        self.assertEqual(picam.start_recording.call_count, 2)
        picam.configure.assert_called_with(device.stream_config)
