# Repository Guidelines

## Project Structure

- `Code/Server/` contains the Raspberry Pi server, TCP and camera code, motor control, sensor drivers, and the manual hardware checks in `test.py`.
- `Code/Client/` contains the PyQt5 desktop client, including `Main.py`, the Qt Designer form `Client_Ui.ui`, its generated Python module, and the face-detection model.
- `Code/Libs/` contains the bundled WS281x LED library. `Application/` holds packaged Windows and macOS clients. `Picture/` and `Datasheet/` hold reference images and component documentation. Use the root tutorial PDF for the installed wheel type.

## Setup and Development

- On the Raspberry Pi, run `cd Code && python3 setup.py` for initial setup. The script installs dependencies, updates boot configuration, and prompts for a reboot.
- Run `cd Code/Server && python3 main.py` to start the server interface. On Windows or macOS, use the corresponding `Code/setup_windows.py` or `Code/setup_macos.py` to install client dependencies, then run `python Main.py` from `Code/Client/`. Keeping the client working directory there makes its relative asset paths resolve.

## Coding Style

Use four spaces for indentation in application Python and snake_case for new functions and methods, such as `set_pwm_freq`. Preserve existing filename capitalization and match nearby conventions when editing legacy code. When changing the client layout, update the Qt Designer form and keep its generated Python module in sync. Keep changes focused on the affected modules.

## Testing

Run `python3 -m compileall -q Code/Server Code/Client` from the repository root for a syntax check. On the Pi, run `python3 test.py Ultrasonic` from `Code/Server/` to exercise the distance sensor. Match the existing `test_<Device>` pattern for new hardware checks. For motor checks, lift the wheels clear of the bench. Verify protocol changes with both the client and server running.

## Commits and Pull Requests

Recent commits use short subjects such as `Update server.py`. Use a concise subject that identifies the change. In pull requests, summarize the behavior change, link related issues when available, and describe how you tested it. Include the Pi model, board revision, and wheel type for hardware changes, and screenshots for visible UI changes.

## Scouty lights

The command socket uses Linux TCP keepalive to detect idle link loss. Disconnect queues CMD_LED_MOD#0 after accepted lighting commands under motion_lock. Run python3 -m unittest test_lights in Code/Server for hardware-free coverage.

## Scouty photos

The headless server also listens on TCP 8001. On a trusted LAN, the active command and preview client can send `PHOTO\n` while stationary and read a little-endian uint32 length followed by a native-resolution JPEG (zero length on refusal or capture failure). IP matching is not authentication. Camera.capture_photo temporarily stops recording, captures in memory at quality 93 and restarts the preview. Run `python3 -m unittest test_photo` in Code/Server for hardware-free tests.
