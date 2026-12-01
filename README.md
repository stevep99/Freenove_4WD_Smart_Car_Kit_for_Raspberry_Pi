## Freenove 4WD Smart Car Kit for Raspberry Pi


> A 4WD smart car kit for Raspberry Pi.

<div style="text-align: center;">
  <img src='Picture/icon.png' width='45%' style='display:inline-block; margin-right:5px;'/>
  <img src='Picture/icon1.png' width='40%' style='display:inline-block;'/>
</div>

### Connection Board Version
<table>
  <tr>
    <th>PCB Version</th>
    <th>PCB Picture</th>
  </tr>
  <tr>
    <td>V1.0</td>
    <td align="center">
      <img src='Picture/PCB_V1.0.png' width='30%' alt='V1.0'/>
    </td>
  </tr>
  <tr>
    <td>V2.0</td>
    <td align="center">
      <img src='Picture/PCB_V2.0.png' width='30%' alt='V2.0'/>
    </td>
  </tr>
</table>


### Download

* **Use command in console**

	Run following command to download all the files in this repository.

	`git clone https://github.com/Freenove/Freenove_4WD_Smart_Car_Kit_for_Raspberry_Pi.git`

* **Manually download in browser**

	Click the green "Clone or download" button, then click "Download ZIP" button in the pop-up window.
	Do NOT click the "Open in Desktop" button, it will lead you to install Github software.

> If you meet any difficulties, please contact our support team for help.

### Run the Raspberry Pi server

Run `python3 setup.py` from `Code/` for the initial Pi setup and reboot when
prompted. From `Code/Server/`, use `python3 main.py --configure` to create or
update `params.json` with the car's connection board and PCB versions. You can
reuse an existing valid file. Then run `python3 main.py` to start the server in
the foreground and press Ctrl+C to stop it. The server listens on the IPv4
address of `wlan0` by default. Pass `--bind-address ADDRESS` to select a
different local IPv4 address. The client uses TCP ports 5000 and 8000.

#### Start at boot with systemd

1. Copy `Code/Server/freenove-car.service` to
   `/etc/systemd/system/freenove-car.service` with administrator privileges.
   Set `User=` to the Pi account that can run the server manually. This account
   needs access to the camera, GPIO, I²C and the installed LED backend.
   Match `WorkingDirectory=` and the script path in `ExecStart=` to the actual
   checkout. Keep `params.json` in the service working directory and make it
   readable by that account.
2. For the default `wlan0` binding, check that your network manager's wait-online
   service waits for Wi-Fi. To use a different local address, add
   `--bind-address ADDRESS` to `ExecStart=`. Use a trusted network for the two
   client ports, which accept connections without authentication.
3. Stop any manually running server, then validate and start the unit.

   ```sh
   sudo systemd-analyze verify /etc/systemd/system/freenove-car.service
   sudo systemctl daemon-reload
   sudo systemctl start freenove-car.service
   sudo journalctl -u freenove-car.service -b
   ```

4. Confirm the journal reports that both listeners are ready and connect the
   desktop client to check controls, telemetry and video. With the wheels clear
   of the bench, test stopping and restarting the service. Enable it for future
   boots with `sudo systemctl enable freenove-car.service`, then verify the
   client can reconnect after reboot without a desktop login. Use
   `sudo systemctl disable --now freenove-car.service` to stop it and disable
   autostart.

### Support

Freenove provides free and quick customer support. Including but not limited to:

* Quality problems of products
* Using Problems of products
* Questions of learning and creation
* Opinions and suggestions
* Ideas and thoughts

Please send an email to:

[support@freenove.com](mailto:support@freenove.com)

We will reply to you within one working day.

### Purchase

Please visit the following page to purchase our products:

http://store.freenove.com

Business customers please contact us through the following email address:

[sale@freenove.com](mailto:sale@freenove.com)

### Copyright

All the files in this repository are released under [Creative Commons Attribution-NonCommercial-ShareAlike 3.0 Unported License](http://creativecommons.org/licenses/by-nc-sa/3.0/).

![markdown](https://i.creativecommons.org/l/by-nc-sa/3.0/88x31.png)

This means you can use them on your own derived works, in part or completely. But NOT for the purpose of commercial use.
You can find a copy of the license in this repository.

Freenove brand and logo are copyright of Freenove Creative Technology Co., Ltd. Can't be used without formal permission.


### About

Freenove is an open-source electronics platform.

Freenove is committed to helping customer quickly realize the creative idea and product prototypes, making it easy to get started for enthusiasts of programing and electronics and launching innovative open source products.

Our services include:

* Robot kits
* Learning kits for Arduino, Raspberry Pi and micro:bit
* Electronic components and modules, tools
* Product customization service

Our code and circuit are open source. You can obtain the details and the latest information through visiting the following web site:

http://www.freenove.com
