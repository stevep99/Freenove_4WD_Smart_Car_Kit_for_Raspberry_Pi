import socket  # Import the socket module for network communication
import fcntl   # Import the fcntl module for I/O control
import struct  # Import the struct module for packing and unpacking data
from contextlib import ExitStack
from tcp_server import TCPServer  # Import the TCPServer class from the tcp_server module

class Server:
    def __init__(self, bind_address=None, on_command_disconnect=None):
        """Initialize the TankServer class."""
        self.ip_address = bind_address if bind_address is not None else self.get_interface_ip()
        self.command_server = TCPServer(on_disconnect=on_command_disconnect)
        self.video_server = TCPServer()            # Initialize the video server
        self.command_server_is_busy = False        # Flag to indicate whether the command server is busy
        self.video_server_is_busy = False          # Flag to indicate whether the video server is busy

    def get_interface_ip(self) -> str:
        """Get the IP address of the wlan0 interface."""
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                return socket.inet_ntoa(fcntl.ioctl(
                    sock.fileno(), 0x8915, struct.pack('256s', b'wlan0')
                )[20:24])
        except OSError as exc:
            raise RuntimeError("wlan0 has no IPv4 address. Check Wi-Fi or specify --bind-address.") from exc

    def start_tcp_servers(self, command_port: int = 5000, video_port: int = 8000, max_clients: int = 1, listen_count: int = 1) -> None:
        """Start the TCP servers on specified ports."""
        try:
            self.command_server.start(self.ip_address, command_port, max_clients, listen_count)  # Start the command server
            self.video_server.start(self.ip_address, video_port, max_clients, listen_count)      # Start the video server
        except Exception:
            self.stop_tcp_servers()
            raise

    def stop_tcp_servers(self) -> None:
        """Stop the TCP servers."""
        with ExitStack() as resources:
            resources.callback(self.command_server.close)
            resources.callback(self.video_server.close)

    def listeners_running(self) -> bool:
        return all(server.accept_thread is not None and server.accept_thread.is_alive()
                   for server in (self.command_server, self.video_server))

    def set_command_server_busy(self, state: bool) -> None:
        """Set the busy state of the command server."""
        self.command_server_is_busy = state

    def set_video_server_busy(self, state: bool) -> None:
        """Set the busy state of the video server."""
        self.video_server_is_busy = state

    def get_command_server_busy(self) -> bool:
        """Get the busy state of the command server."""
        return self.command_server_is_busy

    def get_video_server_busy(self) -> bool:
        """Get the busy state of the video server."""
        return self.video_server_is_busy

    def send_data_to_command_client(self, data: bytes, ip_address: str = None) -> None:
        """Send data to the command server client(s)."""
        self.set_command_server_busy(True)
        try:
            if ip_address is not None:
                self.command_server.send_to_client(ip_address, data)  # Send data to a specific client
            else:
                self.command_server.send_to_all_client(data)         # Send data to all connected clients of the command server
        except Exception as e:
            print(e)
        finally:
            self.set_command_server_busy(False)

    def send_data_to_video_client(self, data: bytes, ip_address: str = None) -> None:
        """Send data to the video server client(s)."""
        self.set_video_server_busy(True)
        try:
            if ip_address is not None:
                self.video_server.send_to_client(ip_address, data)  # Send data to a specific client
            else:
                self.video_server.send_to_all_client(data)         # Send data to all connected clients of the video server
        finally:
            self.set_video_server_busy(False)

    def read_data_from_command_server(self) -> 'queue.Queue':
        """Read data from the command server's message queue."""
        return self.command_server.message_queue

    def read_data_from_video_server(self) -> 'queue.Queue':
        """Read data from the video server's message queue."""
        return self.video_server.message_queue

    def is_command_server_connected(self) -> bool:
        """Check if the command server has any active connections."""
        return self.command_server.active_connections > 0

    def is_video_server_connected(self) -> bool:
        """Check if the video server has any active connections."""
        return self.video_server.active_connections > 0

    def get_command_server_client_ips(self) -> list:
        """Get the list of client IP addresses connected to the command server."""
        return self.command_server.get_client_ips()

    def get_video_server_client_ips(self) -> list:
        """Get the list of client IP addresses connected to the video server."""
        return self.video_server.get_client_ips()

if __name__ == '__main__':
    print('Program is starting ... ')  # Print a message indicating the start of the program
    server = Server()              # Create an instance of the TankServer class
    server.start_tcp_servers(5000, 8000)  # Start the TCP servers on specified ports

    try:
        while True:
            cmd_queue = server.read_data_from_command_server()  # Get the command server's message queue
            if cmd_queue.qsize() > 0:  # Check if there are messages in the queue
                _, client_address, message = cmd_queue.get()  # Get a message from the queue
                print(client_address, message)  # Print the client address and message
                server.send_data_to_command_client(message, client_address)  # Send the message back to the client

            video_queue = server.read_data_from_video_server()  # Get the video server's message queue
            if video_queue.qsize() > 0:  # Check if there are messages in the queue
                _, client_address, message = video_queue.get()  # Get a message from the queue
                print(client_address, message)  # Print the client address and message
                server.send_data_to_video_client(message, client_address)  # Send the message back to the client

    except KeyboardInterrupt:  # Catch keyboard interrupt
        print("Received interrupt signal, stopping server...")  # Print interrupt information
        server.stop_tcp_servers()  # Stop the TCP servers
