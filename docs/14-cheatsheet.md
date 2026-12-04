# Command cheat sheet

Every command of the guides, in one place. They are typed on the Raspberry Pi over SSH (`ssh rg2w@rg2w.local`), from the
`~/RG2W` folder when they start with `tools/` or `tests/`. The chapter that explains each one is in the right-hand column.

## Connect

| Command | What it does | See |
|---|---|---|
| `ssh rg2w@rg2w.local` | opens a session on the guitar (or use the IP address instead of the name) | [`05-installation.md`](05-installation.md) |
| `ssh rg2w@192.168.4.1` | the same, when you are on the guitar's own network `RG2W` | [`06-wifi.md`](06-wifi.md) |
| `scp "rg2w@rg2w.local:Audio Backup/*.wav" .` | copies the recordings to the current folder of your computer | [`01-tour.md`](01-tour.md#recording) |

## Is it working?

| Command | What it does | See |
|---|---|---|
| `systemctl is-active guitarfx guitarfx-wifi` | `active` twice when both services run | [`05-installation.md`](05-installation.md) |
| `systemctl status guitarfx --no-pager` | state of the main service | [`10-troubleshooting.md`](10-troubleshooting.md) |
| `curl -s localhost/api/state \| head -c 300` | the web server answers | [`12-api.md`](12-api.md) |
| `aplay -l \| grep -i wm8960` | the sound card of the HAT is seen | [`05-installation.md`](05-installation.md) |
| `pw-cli info 0 >/dev/null && echo "PipeWire OK"` | PipeWire runs | [`05-installation.md`](05-installation.md) |
| `pw-link -o \| grep -i irig` | the guitar input is seen | [`05-installation.md`](05-installation.md) |
| `pw-link -l` | the links of the audio chain | [`10-troubleshooting.md`](10-troubleshooting.md) |
| `which mod-host` | prints `/usr/local/bin/mod-host` | [`05-installation.md`](05-installation.md) |
| `i2cdetect -y 1` | must show `40` (the battery sensor) | [`10-troubleshooting.md`](10-troubleshooting.md) |
| `grep -c -i toob /usr/local/share/guitarfx/plugins_cache.json` | above 0 when ToobAmp was found | [`05-installation.md`](05-installation.md) |
| `python3 -c "import flask, RPi.GPIO, ina219, aubio; print('ok')"` | the Python modules are installed | [`05-installation.md`](05-installation.md) |

## Restart and shut down

| Command | What it does |
|---|---|
| `sudo systemctl restart guitarfx` | restarts the audio chain, the page and the controls (not the Pi) |
| `sudo systemctl restart guitarfx-wifi` | restarts the WiFi service (the connection may drop) |
| `sudo shutdown now` | shuts the Pi down (prefer the long press on the button, which also mutes the amplifiers and saves the statistics) |
| `sudo reboot` | restarts the Pi |

## Logs

| Command | What it shows | See |
|---|---|---|
| `journalctl -u guitarfx -n 100 --no-pager` | the main program | [`09-maintenance.md`](09-maintenance.md#logs) |
| `journalctl -u guitarfx-wifi -n 50 --no-pager` | the WiFi service | [`06-wifi.md`](06-wifi.md#troubleshooting) |
| `tail -n 30 /tmp/mod-host.log /tmp/gpio.log` | the plugin engine and the controls | [`09-maintenance.md`](09-maintenance.md#logs) |
| `ls /home/rg2w/Log_problem_*.txt` | problem logs written by the guitar | [`09-maintenance.md`](09-maintenance.md#logs) |

## Install and update

| Command | What it does | See |
|---|---|---|
| `sudo python3 tools/deploy.py --dry-run` | lists what would be installed, changes nothing | [`05-installation.md`](05-installation.md) |
| `sudo python3 tools/deploy.py --first-install` | installs the files and prepares the system (new system) | [`05-installation.md`](05-installation.md) |
| `sudo python3 tools/deploy.py` | updates the files | [`09-maintenance.md`](09-maintenance.md#updating-the-software) |
| `sudo python3 tools/deploy.py --force-data` | also overwrites presets, `plugins_ui.json` and the Bluetooth sounds (with a backup) | [`09-maintenance.md`](09-maintenance.md#updating-the-software) |
| `sudo python3 tools/deploy.py --no-restart` | does not restart the `guitarfx` service | |
| `sudo python3 tools/deploy.py --restore /var/backups/rg2w/<date>` | undoes one run | [`09-maintenance.md`](09-maintenance.md#undoing-an-update) |
| `git pull && sudo python3 tools/deploy.py` | updates from GitHub | [`09-maintenance.md`](09-maintenance.md#updating-the-software) |

## Web terminal password

| Command | What it does | See |
|---|---|---|
| `sudo python3 tools/deploy.py --random-terminal-password` | enables the terminal, shows a password once | [`07-security.md`](07-security.md#the-web-terminal) |
| `sudo python3 tools/deploy.py --set-terminal-password` | enables it with a password you type | [`07-security.md`](07-security.md#the-web-terminal) |
| `sudo python3 tools/deploy.py --disable-terminal` | disables it | [`07-security.md`](07-security.md#the-web-terminal) |

## WiFi

| Command | What it does | See |
|---|---|---|
| `sudo nano /boot/firmware/wifi.txt` | edit the network (then restart `guitarfx-wifi`) | [`06-wifi.md`](06-wifi.md#the-wifitxt-file) |
| `nmcli device status` | state of `wlan0` | [`06-wifi.md`](06-wifi.md#troubleshooting) |
| `nmcli connection show --active` | active connections | [`06-wifi.md`](06-wifi.md#troubleshooting) |
| `iw dev wlan0 station dump` | devices connected to the access point | [`06-wifi.md`](06-wifi.md#troubleshooting) |
| `iw dev wlan0 get power_save` | must answer `off` | [`06-wifi.md`](06-wifi.md#no-wifi-power-saving) |

## Plugins and presets

| Command | What it does | See |
|---|---|---|
| `sudo rm /usr/local/share/guitarfx/plugins_cache.json && sudo systemctl restart guitarfx` | rebuilds the plugin catalogue | [`08-customising.md`](08-customising.md#add-a-plugin-to-the-catalogue) |
| `LV2_PATH=/usr/lib/lv2 lv2ls` | lists the installed LV2 plugins | [`08-customising.md`](08-customising.md#add-a-plugin-to-the-catalogue) |
| `LV2_PATH=/usr/lib/lv2 lv2info <URI>` | describes one plugin | [`08-customising.md`](08-customising.md#add-a-plugin-to-the-catalogue) |
| `cp -a /usr/local/share/guitarfx/presets ~/presets-copy` | copies your presets | [`09-maintenance.md`](09-maintenance.md#saving-and-restoring-presets) |
| `sudo cp examples/presets/custom_jcm800.json /usr/local/share/guitarfx/presets/` | installs a sample preset (then `chown rg2w:rg2w`, restart) | [`08-customising.md`](08-customising.md#write-or-edit-a-preset-by-hand) |

## Audio and Bluetooth

| Command | What it does | See |
|---|---|---|
| `pactl set-sink-volume @DEFAULT_SINK@ 200%` | sets the output level by hand (test) | [`10-troubleshooting.md`](10-troubleshooting.md#very-quiet-after-a-reboot) |
| `pactl list short sources` | lists the audio inputs | [`08-customising.md`](08-customising.md#use-another-usb-audio-interface) |
| `bluetoothctl show` | `Powered: yes` when Bluetooth is on | [`10-troubleshooting.md`](10-troubleshooting.md#bluetooth) |
| `python3 tools/i18n_audit.py` | checks the French translation | [`08-customising.md`](08-customising.md#add-a-language) |

## Backups and tests

| Command | What it does | See |
|---|---|---|
| `tar tzf Backup_<date>.tar.gz \| head` | looks inside a system backup | [`09-maintenance.md`](09-maintenance.md#restoring-a-system-backup) |
| `sudo tar xzf Backup_<date>.tar.gz -C /` | puts a system backup back | [`09-maintenance.md`](09-maintenance.md#restoring-a-system-backup) |
| `bash tests/run_all.sh` | all the automated tests (about a minute) | [`09-maintenance.md`](09-maintenance.md#tests) |
| `bash tests/run_all.sh --quick` | without the real-time and browser tests | [`09-maintenance.md`](09-maintenance.md#tests) |

## Control the guitar from a script

```bash
curl -s http://rg2w.local/api/state
curl -s -X POST http://rg2w.local/api/presets/load -H 'Content-Type: application/json' \
     -d '{"file": "/usr/local/share/guitarfx/presets/1_clean.json"}'
```

All the routes are in [`12-api.md`](12-api.md).
