import argparse
from contextlib import ExitStack
import logging
import math
from queue import Empty, Queue
import signal
import socket
import struct
import threading
import time

from command import Command
from message import Message_Parse
from parameter import ParameterManager
from server import Server


class CarServer:
    def __init__(self):
        self.stop_event = threading.Event()
        self.motion_lock = threading.Lock()
        self.camera_lock = threading.Lock()
        self.moving = False
        self.capturing = False
        self.worker_failed = False
        self.workers = []
        self.rotation_stop = threading.Event()
        self.rotation_thread = None
        self.command = Command()
        self.cmd_parse = Message_Parse()
        self.led_parse = Message_Parse()
        self.queue_led = Queue()
        self.car_mode = 1
        self.drive_client = None
        self.drive_deadline = 0.0
        self.expired_drive_client = None
        self.led_mode = 0
        self.send_sonic_data_time = time.time()
        self.send_light_data_time = time.time()
        self.send_line_data_time = time.time()

    def start(self, bind_address, resources):
        from buzzer import Buzzer
        from camera import Camera
        from car import Car
        from led import Led

        self.led = Led(interactive=False)
        resources.callback(self.led.colorBlink, 0)
        self.led.colorBlink(0)
        self.car = Car(interactive=False)
        resources.callback(self.car.close)
        self.buzzer = Buzzer()
        resources.callback(self.buzzer.close)
        resources.callback(self.buzzer.set_state, False)
        self.camera = Camera(stream_size=(400, 300))
        resources.callback(self.camera.close)
        self.tcp_server = Server(bind_address, on_command_disconnect=self.on_command_disconnect)
        resources.callback(self.tcp_server.stop_tcp_servers)
        self.tcp_server.start_tcp_servers()
        resources.callback(self.stop_workers)
        for name, target in (
            ("command", self.receive_commands),
            ("photo", self.serve_photos),
            ("video", self.send_video),
            ("car", self.run_car),
            ("LED", self.run_led),
        ):
            self.workers.append(self.start_worker(name, target))
        logging.info("Car server ready on %s (command 5000, video 8000, photo 8001)", self.tcp_server.ip_address)

    def start_worker(self, name, target, *args):
        def run():
            try:
                target(*args)
            except Exception:
                logging.exception("%s worker failed", name)
                self.worker_failed = True
                self.stop_event.set()

        worker = threading.Thread(name=name, target=run)
        worker.start()
        return worker

    def stop_rotation(self):
        self.rotation_stop.set()
        if self.rotation_thread is not None:
            self.rotation_thread.join()
            self.rotation_thread = None

    def stop_workers(self):
        self.stop_event.set()
        self.rotation_stop.set()
        for worker in self.workers:
            worker.join()
        with self.motion_lock:
            self.stop_rotation()

    def on_command_disconnect(self):
        with self.motion_lock:
            self.queue_led.put(self.command.CMD_LED_MOD + "#0")
            self.drive_client = None
            self.expired_drive_client = None
            self.car_mode = 1
            self.stop_rotation()
            self.car.motor.set_motor_model(0, 0, 0, 0)
            self.moving = False
        logging.info("Command client disconnected; car stopped")

    def send_sonic_data(self):
        if time.time() - self.send_sonic_data_time > 0.5:
            self.send_sonic_data_time = time.time()
            if not self.tcp_server.get_command_server_busy():
                distance = self.car.sonic.get_distance()
                cmd = self.command.CMD_MODE + "#3#{:.2f}".format(distance) + "\n"
                self.tcp_server.send_data_to_command_client(cmd)

    def send_light_data(self):
        if time.time() - self.send_light_data_time > 0.3:
            self.send_light_data_time = time.time()
            if not self.tcp_server.get_command_server_busy():
                adc_light_1 = self.car.adc.read_adc(0)
                adc_light_2 = self.car.adc.read_adc(1)
                cmd = self.command.CMD_MODE + "#2#{:.2f}#{:.2f}".format(adc_light_1, adc_light_2) + "\n"
                self.tcp_server.send_data_to_command_client(cmd)

    def send_line_data(self):
        if time.time() - self.send_line_data_time > 0.3:
            self.send_line_data_time = time.time()
            if not self.tcp_server.get_command_server_busy():
                ir_value_1 = self.car.infrared.read_one_infrared(1)
                ir_value_2 = self.car.infrared.read_one_infrared(2)
                ir_value_3 = self.car.infrared.read_one_infrared(3)
                cmd = self.command.CMD_MODE + "#4#{:.2f}#{:.2f}#{:.2f}".format(ir_value_1, ir_value_2, ir_value_3) + "\n"
                self.tcp_server.send_data_to_command_client(cmd)

    def send_power_data(self):
        if not self.tcp_server.get_command_server_busy():
            power = self.car.adc.read_adc(2) * (3 if self.car.adc.pcb_version == 1 else 2)
            cmd = self.command.CMD_POWER + "#" + str(power) + "\n"
            self.tcp_server.send_data_to_command_client(cmd)


    def receive_commands(self):
        commands = self.tcp_server.read_data_from_command_server()
        framed_client = None
        pending = ""
        while not self.stop_event.is_set():
            try:
                client, address, message = commands.get(timeout=0.1)
            except Empty:
                continue
            if client not in self.tcp_server.command_server.client_sockets:
                continue
            if client is not framed_client and "@" in message:
                # Scouty's first @ command opts this connection into newline framing.
                # Older clients can still send individual commands without a final newline.
                legacy, _, rest = message.partition("@")
                for command in legacy.strip().split("\n"):
                    if command:
                        self.handle_command(command, client)
                framed_client = client
                pending = ""
                message = "@" + rest
            if client is framed_client:
                lines = (pending + message).split("\n")
                pending = lines.pop()
                if len(pending) > 1024 or any(len(line) > 1024 for line in lines):
                    pending = ""
                    self.tcp_server.command_server.shutdown_client(client)
                    continue
            else:
                lines = message.strip().split("\n")
            for command in lines:
                if self.stop_event.is_set():
                    return
                if client not in self.tcp_server.command_server.client_sockets:
                    break
                if command == "@DRIVE?":
                    self.tcp_server.send_data_to_command_client("@DRIVE#OK\n", address)
                elif command.startswith("@DRIVE#"):
                    self.handle_drive(command, client)
                else:
                    self.handle_command(command, client)

    def expire_drive(self, now):
        """Called with motion_lock held."""
        if self.drive_client is None or now < self.drive_deadline:
            return
        client = self.drive_client
        self.drive_client = None
        self.expired_drive_client = client
        self.car.motor.set_motor_model(0, 0, 0, 0)
        self.moving = False
        # Discard delayed refreshes and require a fresh connection and press.
        self.tcp_server.command_server.shutdown_client(client)
        logging.warning("Drive updates expired; car stopped")

    def handle_drive(self, command, client):
        fields = command.split("#")
        if len(fields) != 3:
            return
        try:
            left, right = map(int, fields[1:])
        except ValueError:
            return
        # Limit each Drive input before the motor command scaling.
        if max(abs(left), abs(right)) > 2000:
            return
        with self.motion_lock:
            now = time.monotonic()
            self.expire_drive(now)
            if (client is self.expired_drive_client or
                    client not in self.tcp_server.command_server.client_sockets):
                return
            if self.capturing and (left or right):
                return
            self.drive(self.command.CMD_MOTOR, (left, left, right, right))
            self.drive_client = client if left or right else None
            self.drive_deadline = now + 0.4

    def handle_command(self, msg, client):
        self.cmd_parse.parse(msg)
        cmd = self.cmd_parse.command_string
        values = self.cmd_parse.int_parameter
        logging.debug("Command %s", msg)
        if cmd in (self.command.CMD_LED, self.command.CMD_LED_MOD):
            # Order the last accepted LED command before disconnect's Off.
            with self.motion_lock:
                if client in self.tcp_server.command_server.client_sockets:
                    self.queue_led.put(msg)
        elif cmd == self.command.CMD_SONIC:
            self.send_sonic_data()
        elif cmd == self.command.CMD_LIGHT:
            self.send_light_data()
        elif cmd == self.command.CMD_LINE:
            self.send_line_data()
        elif cmd == self.command.CMD_POWER:
            self.send_power_data()
        elif cmd == self.command.CMD_BUZZER and values and values[0] is not None:
            self.buzzer.set_state(values[0])
        elif cmd == self.command.CMD_SERVO and len(values) >= 2 and None not in values[:2]:
            try:
                self.car.servo.set_servo_pwm(str(values[0]), values[1])
            except ValueError as exc:
                logging.warning("Invalid servo command: %s", exc)
        elif cmd in (self.command.CMD_MOTOR, self.command.CMD_M_MOTOR,
                     self.command.CMD_CAR_ROTATE, self.command.CMD_MODE):
            with self.motion_lock:
                # Recheck after acquiring the lock. A queued command can outlive its socket.
                if (client is self.expired_drive_client or
                        client not in self.tcp_server.command_server.client_sockets):
                    return
                if self.capturing:
                    if cmd == self.command.CMD_MODE:
                        if not values or values[0] != 0:
                            return
                    elif cmd != self.command.CMD_MOTOR or any(values[:4]):
                        return
                self.drive_client = None
                if cmd == self.command.CMD_MODE:
                    if values and values[0] in range(4):
                        self.stop_rotation()
                        self.car_mode = values[0] + 1
                        if self.car_mode == 1:
                            self.car.motor.set_motor_model(0, 0, 0, 0)
                            self.moving = False
                elif len(values) >= 4 and None not in values[:4]:
                    self.drive(cmd, values[:4])

    def drive(self, cmd, duty):
        self.car_mode = 1
        self.moving = any(duty)
        if cmd == self.command.CMD_CAR_ROTATE and duty[3] != 0:
            if self.rotation_thread is None and not self.stop_event.is_set():
                self.rotation_stop.clear()
                self.rotation_thread = self.start_worker(
                    "rotation", self.car.mode_rotate, duty[2], self.rotation_stop
                )
            return

        self.stop_rotation()
        if cmd == self.command.CMD_MOTOR:
            self.car.motor.set_motor_model(*(round(value * 0.8) for value in duty))
            return
        left_x = -int(duty[1] * math.sin(math.radians(duty[0])))
        left_y = int(duty[1] * math.cos(math.radians(duty[0])))
        right_x = int(duty[3] * math.sin(math.radians(duty[2])))
        self.car.motor.set_motor_model(
            left_y + left_x - right_x,
            left_y - left_x - right_x,
            left_y - left_x + right_x,
            left_y + left_x + right_x,
        )

    def run_car(self):
        while not self.stop_event.is_set():
            with self.motion_lock:
                self.expire_drive(time.monotonic())
                mode = self.car_mode
                if mode == 2:
                    self.car.mode_light()
                elif mode == 3:
                    self.car.mode_infrared()
                elif mode == 4:
                    self.car.mode_ultrasonic()
            if mode == 2:
                self.send_light_data()
            elif mode == 4:
                self.send_sonic_data()
            self.stop_event.wait(0.01)

    def take_photo(self, host):
        with self.camera_lock:
            servers = (self.tcp_server.command_server, self.tcp_server.video_server)
            if not self.camera.streaming or not all(
                any(addr[0] == host for addr in list(server.client_sockets.values()))
                for server in servers
            ):
                return b""
            with self.motion_lock:
                if self.car_mode != 1 or self.moving or self.rotation_thread is not None:
                    return b""
                self.capturing = True
            try:
                return self.camera.capture_photo()
            except Exception:
                logging.exception("Photo capture failed")
                return b""
            finally:
                with self.motion_lock:
                    self.capturing = False

    def serve_photos(self, port=8001):
        with socket.create_server((self.tcp_server.ip_address, port), backlog=1) as listener:
            listener.settimeout(0.2)
            while not self.stop_event.is_set():
                try:
                    client, address = listener.accept()
                except socket.timeout:
                    continue
                with client:
                    try:
                        client.settimeout(2)
                        with client.makefile("rb") as request:
                            command = request.readline(6)
                        if command != b"PHOTO\n":
                            continue
                        jpeg = self.take_photo(address[0])
                        client.settimeout(10)
                        client.sendall(struct.pack("<I", len(jpeg)))
                        client.sendall(jpeg)
                    except OSError as exc:
                        logging.warning("Photo transfer failed: %s", exc)

    def send_video(self):
        while not self.stop_event.is_set():
            if not self.tcp_server.is_video_server_connected():
                self.stop_event.wait(0.1)
                continue
            with self.camera_lock:
                self.camera.start_stream()
            try:
                while not self.stop_event.is_set() and self.tcp_server.is_video_server_connected():
                    if not self.camera.streaming:
                        with self.camera_lock:
                            if not self.camera.streaming:
                                self.camera.start_stream()
                    frame = self.camera.get_frame(timeout=0.1)
                    if frame:
                        self.tcp_server.send_data_to_video_client(struct.pack('<I', len(frame)) + frame)
            finally:
                with self.camera_lock:
                    self.camera.stop_stream()

    def run_led(self):
        animations = {
            2: self.led.following,
            3: self.led.colorBlink,
            4: self.led.rainbowbreathing,
            5: self.led.rainbowCycle,
        }
        while not self.stop_event.is_set():
            try:
                message = self.queue_led.get(timeout=0.005)
            except Empty:
                message = None
            if message is not None:
                self.led_parse.parse(message)
                values = self.led_parse.int_parameter
                if self.led_parse.command_string == self.command.CMD_LED and self.led_mode == 1:
                    if len(values) >= 4 and None not in values[:4]:
                        self.led.ledIndex(*values[:4])
                elif self.led_parse.command_string == self.command.CMD_LED_MOD and values:
                    self.led_mode = values[0] if values[0] in range(1, 6) else 0
                    if self.led_mode == 0:
                        self.led.colorBlink(0)
            if self.led_mode in animations:
                animations[self.led_mode]()


def main():
    parser = argparse.ArgumentParser(description="Freenove 4WD Smart Car Server")
    parser.add_argument("-t", "--terminal", "-n", "--no-gui", action="store_true",
                        help="Compatibility option for headless mode (the default)")
    parser.add_argument("--configure", action="store_true", help="Configure the car hardware and exit")
    parser.add_argument("--bind-address", help="IPv4 address to listen on (defaults to wlan0)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    stop_requested = False

    def request_stop(signum, frame):
        nonlocal stop_requested
        stop_requested = True

    try:
        if args.configure:
            ParameterManager(configure=True)
            return 0
        ParameterManager(interactive=False)
        signal.signal(signal.SIGINT, request_stop)
        signal.signal(signal.SIGTERM, request_stop)
        server = CarServer()
        with ExitStack() as resources:
            server.start(args.bind_address, resources)
            while not stop_requested and not server.stop_event.wait(0.1):
                if not server.tcp_server.listeners_running():
                    raise RuntimeError("A TCP listener stopped unexpectedly")
            logging.info("Stopping car server")
        return int(server.worker_failed)
    except Exception:
        logging.exception("Car server failed")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
