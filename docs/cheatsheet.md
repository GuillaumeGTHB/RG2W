# Command cheat sheet

Every command of the guides, in one place. They are typed on the Raspberry Pi over SSH (`ssh rg2w@rg2w.local`), from the
`~/RG2W` folder when they start with `tools/` or `tests/`. The chapter that explains each one is in the right-hand column.

## Connect

| Command | What it does | See |
|---|---|---|
| `ssh rg2w@rg2w.local` | opens a session on the guitar (or use the IP address instead of the name) | [`installation.md`](installation.md) |
| `ssh rg2w@192.168.4.1` | the same, when you are on the guitar's own network `RG2W` | [`wifi.md`](wifi.md) |
| `scp "rg2w@rg2w.local:Audio Backup/*.wav" .` | copies the recordings to the current folder of your computer | [`tour.md`](tour.md#recording) |

## Is it working?

| Command | What it does | See |
|---|---|---|
| `systemctl is-active guitarfx guitarfx-wifi` | `active` twice when both services run | [`installation.md`](installation.md) |
| `systemctl status guitarfx --no-pager` | state of the main service | [`troubleshooting.md`](troubleshooting.md) |
| `curl -s localhost/api/state \| head -c 300` | the web server answers | [`api.md`](api.md) |
| `aplay -l \| grep -i wm8960` | the sound card of the HAT is seen | [`installation.md`](installation.md) |
| `pw-cli info 0 >/dev/null && echo "PipeWire OK"` | PipeWire runs | [`installation.md`](installation.md) |
| `pw-link -o \| grep -i irig` | the guitar input is seen | [`installation.md`](installation.md) |
| `pw-link -l` | the links of the audio chain | [`troubleshooting.md`](troubleshooting.md) |
| `which mod-host` | prints `/usr/local/bin/mod-host` | [`installation.md`](installation.md) |
| `i2cdetect -y 1` | must show `40` (the battery sensor) | [`troubleshooting.md`](troubleshooting.md) |
| `grep -c -i toob /usr/local/share/guitarfx/plugins_cache.json` | above 0 when ToobAmp was found | [`installation.md`](installation.md) |
| `python3 -c "import flask, RPi.GPIO, ina219, aubio; print('ok')"` | the Python modules are installed | [`installation.md`](installation.md) |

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
| `journalctl -u guitarfx -n 100 --no-pager` | the main program | [`maintenance.md`](maintenance.md#logs) |
| `journalctl -u guitarfx-wifi -n 50 --no-pager` | the WiFi service | [`wifi.md`](wifi.md#troubleshooting) |
| `tail -n 30 /tmp/mod-host.log /tmp/gpio.log` | the plugin engine and the controls | [`maintenance.md`](maintenance.md#logs) |
| `ls /home/rg2w/Log_problem_*.txt` | problem logs written by the guitar | [`maintenance.md`](maintenance.md#logs) |

## Install and update

| Command | What it does | See |
|---|---|---|
| `sudo python3 tools/deploy.py --dry-run` | lists what would be installed, changes nothing | [`installation.md`](installation.md) |
| `sudo python3 tools/deploy.py --first-install` | installs the files and prepares the system (new system) | [`installation.md`](installation.md) |
| `sudo python3 tools/deploy.py` | updates the files | [`maintenance.md`](maintenance.md#updating-the-software) |
| `sudo python3 tools/deploy.py --force-data` | also overwrites presets, `plugins_ui.json` and the Bluetooth sounds (with a backup) | [`maintenance.md`](maintenance.md#updating-the-software) |
| `sudo python3 tools/deploy.py --no-restart` | does not restart the `guitarfx` service | |
| `sudo python3 tools/deploy.py --restore /var/backups/rg2w/<date>` | undoes one run | [`maintenance.md`](maintenance.md#undoing-an-update) |
| `git pull && sudo python3 tools/deploy.py` | updates from GitHub | [`maintenance.md`](maintenance.md#updating-the-software) |

## Web terminal password

| Command | What it does | See |
|---|---|---|
| `sudo python3 tools/deploy.py --random-terminal-password` | enables the terminal, shows a password once | [`security.md`](security.md#the-web-terminal) |
| `sudo python3 tools/deploy.py --set-terminal-password` | enables it with a password you type | [`security.md`](security.md#the-web-terminal) |
| `sudo python3 tools/deploy.py --disable-terminal` | disables it | [`security.md`](security.md#the-web-terminal) |

## WiFi

| Command | What it does | See |
|---|---|---|
| `sudo nano /boot/firmware/wifi.txt` | edit the network (then restart `guitarfx-wifi`) | [`wifi.md`](wifi.md#the-wifitxt-file) |
| `nmcli device status` | state of `wlan0` | [`wifi.md`](wifi.md#troubleshooting) |
| `nmcli connection show --active` | active connections | [`wifi.md`](wifi.md#troubleshooting) |
| `iw dev wlan0 station dump` | devices connected to the access point | [`wifi.md`](wifi.md#troubleshooting) |
| `iw dev wlan0 get power_save` | must answer `off` | [`wifi.md`](wifi.md#no-wifi-power-saving) |

## Plugins and presets

| Command | What it does | See |
|---|---|---|
| `sudo rm /usr/local/share/guitarfx/plugins_cache.json && sudo systemctl restart guitarfx` | rebuilds the plugin catalogue | [`customising.md`](customising.md#add-a-plugin-to-the-catalogue) |
| `LV2_PATH=/usr/lib/lv2 lv2ls` | lists the installed LV2 plugins | [`customising.md`](customising.md#add-a-plugin-to-the-catalogue) |
| `LV2_PATH=/usr/lib/lv2 lv2info <URI>` | describes one plugin | [`customising.md`](customising.md#add-a-plugin-to-the-catalogue) |
| `cp -a /usr/local/share/guitarfx/presets ~/presets-copy` | copies your presets | [`maintenance.md`](maintenance.md#saving-and-restoring-presets) |
| `sudo cp examples/presets/custom_jcm800.json /usr/local/share/guitarfx/presets/` | installs a sample preset (then `chown rg2w:rg2w`, restart) | [`customising.md`](customising.md#write-or-edit-a-preset-by-hand) |

## Audio and Bluetooth

| Command | What it does | See |
|---|---|---|
| `pactl set-sink-volume @DEFAULT_SINK@ 200%` | sets the output level by hand (test) | [`troubleshooting.md`](troubleshooting.md#very-quiet-after-a-reboot) |
| `pactl list short sources` | lists the audio inputs | [`customising.md`](customising.md#use-another-usb-audio-interface) |
| `bluetoothctl show` | `Powered: yes` when Bluetooth is on | [`troubleshooting.md`](troubleshooting.md#bluetooth) |
| `python3 tools/i18n_audit.py` | checks the French translation | [`customising.md`](customising.md#add-a-language) |

## Backups and tests

| Command | What it does | See |
|---|---|---|
| `tar tzf Backup_<date>.tar.gz \| head` | looks inside a system backup | [`maintenance.md`](maintenance.md#restoring-a-system-backup) |
| `sudo tar xzf Backup_<date>.tar.gz -C /` | puts a system backup back | [`maintenance.md`](maintenance.md#restoring-a-system-backup) |
| `bash tests/run_all.sh` | all the automated tests (about a minute) | [`maintenance.md`](maintenance.md#tests) |
| `bash tests/run_all.sh --quick` | without the real-time and browser tests | [`maintenance.md`](maintenance.md#tests) |

## Control the guitar from a script

```bash
curl -s http://rg2w.local/api/state
curl -s -X POST http://rg2w.local/api/presets/load -H 'Content-Type: application/json' \
     -d '{"file": "/usr/local/share/guitarfx/presets/1_clean.json"}'
```

All the routes are in [`api.md`](api.md).
