# AirPlay setup (Raspberry Pi 3 / Raspbian Buster)

This setup adds classic, single-speaker AirPlay using Shairport Sync. Shairport
Sync and Pi Radio remain separate services, but AirPlay stops the radio before
claiming the 3.5 mm headphone output.

> Raspbian Buster is no longer a current operating system. Back up the Pi first.
> If its configured package repositories no longer provide `shairport-sync`,
> upgrade Raspberry Pi OS instead of compiling an unsupported version into this
> installation.

## 1. Confirm Pi Radio uses port 5001

AirPlay 1 normally listens on TCP port 5000, so Pi Radio must use port 5001 as
configured at the bottom of `app.py`. Start Pi Radio and verify its local stop
endpoint:

```sh
curl --fail --request POST http://127.0.0.1:5001/api/player/stop
```

A successful call has no response body and returns HTTP 204.

## 2. Install Shairport Sync

```sh
sudo apt update
apt-cache policy shairport-sync
sudo apt install shairport-sync curl
shairport-sync -V
```

The version output should include `ALSA` and `Avahi`. Buster's packaged build is
classic AirPlay; NQPTP and AirPlay 2 support are not needed.

## 3. Identify the headphone output

The working radio setup already proves the analog output is enabled. Find its
explicit ALSA device name so Shairport Sync does not accidentally select HDMI:

```sh
shairport-sync -h
aplay -L
```

Use `hw:Headphones` if it is listed. Otherwise use the hardware device identified
as the analog/headphone output by those commands.

## 4. Configure Shairport Sync

Back up and edit the installed configuration:

```sh
sudo cp /etc/shairport-sync.conf /etc/shairport-sync.conf.before-pi-radio
sudo nano /etc/shairport-sync.conf
```

Set the following values in the existing sections. Shairport Sync versions use
the same option names, although older versions may place the session-control
options in `general` instead of a separate `sessioncontrol` section. Do not add a
second copy of a section that already exists.

```conf
general =
{
    name = "Pi Radio";
    output_backend = "alsa";
};

alsa =
{
    output_device = "hw:Headphones";
    mixer_control_name = "PCM";
};
```

Add these settings to the section in the installed sample that contains
`run_this_before_play_begins`:

```conf
run_this_before_play_begins = "/usr/bin/curl --fail --silent --show-error --request POST http://127.0.0.1:5001/api/player/stop";
wait_for_completion = "yes";
```

If the detected headphone device is not `hw:Headphones`, substitute its exact
name. Leave `password` commented out for password-free use on a trusted home
network.

## 5. Enable and verify both services

Ensure the Pi Radio service starts before Shairport Sync so its handoff endpoint
is ready. Replace `flask_app.service` below if the Pi Radio unit has a different
name:

```sh
sudo systemctl enable flask_app.service shairport-sync.service
sudo systemctl restart flask_app.service
sudo systemctl restart shairport-sync.service
systemctl --no-pager --full status flask_app.service shairport-sync.service
```

If desired, add this ordering to the `[Unit]` section of the installed
`shairport-sync.service` using `sudo systemctl edit shairport-sync.service`:

```ini
[Unit]
After=flask_app.service
Wants=flask_app.service
```

Then run:

```sh
sudo systemctl daemon-reload
sudo systemctl restart shairport-sync.service
```

## 6. Acceptance check

1. Start a station from the Pi Radio web page.
2. On the iPhone, open the AirPlay picker and select **Pi Radio**.
3. Start audio and confirm the radio stops before AirPlay begins.
4. Disconnect AirPlay and confirm the radio remains stopped.
5. Reboot and confirm both the web page and **Pi Radio** receiver return.

For troubleshooting, inspect both logs:

```sh
journalctl --unit=flask_app.service --unit=shairport-sync.service --boot --no-pager
```
