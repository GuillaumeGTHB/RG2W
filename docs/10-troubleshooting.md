# Troubleshooting

How to use this chapter: find the **symptom**, try the leads in order, and if nothing works go to
[*Asking for help*](#asking-for-help) at the end. Commands are typed on the Raspberry Pi over SSH
([`05-installation.md`](05-installation.md)); the *Terminal* tab of the page can run most of them once you have set a password
([`07-security.md`](07-security.md)).

## Start with the LEDs

| What you see | What it means | Next |
|---|---|---|
| status LED **on** for a long time (more than two minutes after power-on, apart from the very first start) | the guitar did not finish starting | [The guitar does not become ready](#the-guitar-does-not-become-ready) |
| status LED **blinking fast** for 30 seconds | the guitar detected an audio system error, tried to repair itself, and wrote a problem log | [No sound](#no-sound) and *Problem logs* in [`09-maintenance.md`](09-maintenance.md#logs) |
| status LED flashing once every 5 seconds | a Bluetooth device is connected (this is normal) | |
| RGB button **blinking** in the colour of the preset | battery at 15 % or below and not charging | charge the battery |
| RGB button **red, three flashes then blinking** | the guitar is shutting down | wait |
| RGB button **white, green, red or blue** and changing as you play | the tuner of the guitar is running | long press on the encoder leaves it |

## The guitar does not become ready

1. **Wait.** The first start after an installation takes one to two minutes (the catalogue of plugins is built); the following
   ones take about 45 seconds.
2. Connect with SSH (or look for the `RG2W` WiFi network, see [*The page does not answer*](#the-page-does-not-answer)) and run:

   ```bash
   systemctl status guitarfx --no-pager
   journalctl -u guitarfx -n 80 --no-pager
   aplay -l | grep -i wm8960          # the sound card of the HAT must be listed
   pw-link -o | grep -i irig          # the input of the iRig must be listed
   ```

3. `aplay -l` shows no `wm8960`: the guitar tries to reload the driver by itself during the startup. If it is still missing,
   check `dtparam=i2s=on` and `dtoverlay=wm8960-soundcard` in `/boot/firmware/config.txt`
   ([`04-hardware.md`](04-hardware.md#system-settings-tied-to-the-hardware)), the HAT on its pins, and reboot.
4. No `iRig` in `pw-link -o`: the guitar waits up to 15 seconds for it, then starts without an input. Check the USB connection
   and plug the interface **before** you switch on (the Pi's USB data connector is the one used, see
   [`04-hardware.md`](04-hardware.md)).
5. The service restarts by itself 10 seconds after an error. A `Traceback` in the journal tells you which program failed.

## No sound

Go through this list in order: each line is a different cause.

1. **Is the tone push-pull potentiometer pulled?** Pulled = amplifiers muted (headphone mode). Push it in.
2. **Is the volume at its minimum?** Turn the encoder; the LED blinks white at the minimum. Check the volume range of the
   preset (*Effects* tab, [`03-web-page.md`](03-web-page.md#321-volume-range-of-the-preset)).
3. **Does the chain contain an active plugin?** A chain with no active plugin is silence; look for a plugin switched OFF or an
   empty chain in the *Effects* tab.
4. **Is the output level at 0 %?** *Settings → Audio* (speakers and headphones).
5. **Is the WM8960 card there?** `aplay -l | grep -i wm8960`.
6. **Does the plugin engine answer?** `tail -n 30 /tmp/mod-host.log`, and `which mod-host` must print `/usr/local/bin/mod-host`.
7. **Is the guitar input connected?** `pw-link -l | head -30` must show links from the iRig to the plugins.
8. **Restart the programs**: *Settings → Restart GuitarFX*, or `sudo systemctl restart guitarfx`.

## Very quiet after a reboot

PipeWire resets the output level when `mod-host` starts; the startup script sets it again afterwards, to the level in
*Settings → Audio*. To test by hand: `pactl set-sink-volume @DEFAULT_SINK@ 200%`. If it is always quiet, raise the *Speaker sink
level* (see [`02-sound.md`](02-sound.md#volume-the-four-levels)).

## Crackles, dropouts, delay

| Symptom | Lead |
|---|---|
| crackles that follow the playing | **raise the buffer size** (*Effects* tab: 512 or 1024) or remove a heavy plugin; watch the CPU pill of the header and the three dots of each plugin in the *Add a plugin* list |
| a noticeable delay between the string and the sound | lower the buffer (256, then 128), with a shorter chain; the delay of **Bluetooth** music is set separately in *Settings → Bluetooth* |
| dropouts of Bluetooth music | raise the *Bluetooth buffer* (*Settings → Bluetooth*): fewer dropouts, more delay |
| hiss between notes | put a noise gate **first** in the chain and set its threshold just above the hiss |
| the sound stays "dry" (without effects) | the guitar is probably still in tuner mode: leave the tuner (long press on the encoder, or *Stop* in the *Tuner* tab) |

## The page does not answer

1. **The right address?** `http://rg2w.local` works if your computer resolves `.local` names; if not, use the IP address of the
   guitar given by your router. On the guitar's own network, use `http://192.168.4.1`.
2. **Same network?** The phone or computer must be on the same WiFi as the guitar (not on a guest network that isolates devices).
3. **Is the service running?** `systemctl status guitarfx`.
4. **Port 80**: the program is allowed to listen on port 80 by `setcap`. Check `getcap $(readlink -f $(which python3))`: it
   must show `cap_net_bind_service`. After a `python3` update, run `sudo python3 tools/deploy.py --first-install` again.
5. `curl -s localhost/api/state | head -c 300` on the guitar: if this answers, the problem is the network, not the program.
6. **Plain `http`**: the page is not served over `https`: some browsers add `https://` by themselves; type `http://`.

## WiFi

| Symptom | Lead |
|---|---|
| the guitar does not show up on the network | wait 2 minutes, then look for the `RG2W` network; check the WiFi regulatory country (Raspberry Pi Imager, or `sudo raspi-config`); the Raspberry Pi Zero 2 W has **2.4 GHz only** |
| stuck on the access point although the network is back | normal while a device is connected to the access point; otherwise wait 2 to 3 minutes |
| "Password required" when saving from the page | you changed the network name without entering its password |
| password refused | the log says so (`journalctl -u guitarfx-wifi -n 50 --no-pager`); the service goes back to the known network or to the access point |
| "permission error" when saving from the page | edit `/boot/firmware/wifi.txt` over SSH with `sudo nano` ([`06-wifi.md`](06-wifi.md)) |
| the access point asks for a password you do not know | it is `AP_PASSWORD` in `wifi.txt`; if there is none, the default is `rg2w-guitar`. To read the file, put the SD card in a computer (the file is on the boot partition) |
| WiFi drops out and comes back | `iw dev wlan0 get power_save` must answer `off`; if not, check `/etc/NetworkManager/conf.d/99-rg2w-wifi-powersave.conf` |

More commands: `nmcli device status`, `nmcli connection show --active`, `iw dev wlan0 station dump` (devices connected to the
access point). Details in [`06-wifi.md`](06-wifi.md#troubleshooting).

## Bluetooth

| Symptom | Lead |
|---|---|
| the guitar does not appear on the phone | `bluetoothctl show` must say `Powered: yes`; the name is `RG2W`; the guitar is always visible and pairs **without a code** |
| it appears but does not connect | remove ("forget") the guitar on the phone, then pair again; look at `/tmp/bt-agent.log` |
| connected but no sound | check the *Bluetooth volume boost* and the phone's volume (*Settings → Bluetooth*) |
| Bluetooth behaves strangely after an `apt` update | try without the modified script `/home/rg2w/.config/wireplumber/scripts/monitors/bluez.lua` ([`05-installation.md`](05-installation.md)) |
| the connection sound is missing | *Settings → Bluetooth*: check the *Connection sound volume*; a replacement file must be a WAV file |

## Battery and power

| Symptom | Lead |
|---|---|
| the percentage or the runtime is nonsense | `i2cdetect -y 1` must show `40` (the INA219); check the wiring of the sensor and the shunt; check `CELL_MAH`, `V_MIN`, `V_MAX` ([`08-customising.md`](08-customising.md#change-the-battery-pack)); use *Settings → General → Reset* |
| the guitar switches off by itself | is **Auto shutdown** on? (*Settings → General*: it switches off after 5, 10, 15 or 30 minutes without sound); otherwise the protection board cuts the battery near 6.0 V: recharge it |
| it does not start on battery | measure the pack (it must be between 6.0 V and 8.4 V) and the output of the 5 V converter *with no load* before connecting the Pi ([`04-hardware.md`](04-hardware.md)) |

## Tuner

| Symptom | Lead |
|---|---|
| the *Tuner* tab shows `--` all the time | play **one** string at a time, loud enough, and check that the guitar is the only sound; `python3 -c "import aubio"` must print nothing |
| the guitar's tuner (LED) stays white | the signal is too weak or not stable; the range is 70 to 400 Hz |
| you hear the plain guitar | this is normal during tuning: the effects are removed until you stop the tuner |

## Presets and the page

| Symptom | Lead |
|---|---|
| the plugin list is empty or incomplete | `sudo rm /usr/local/share/guitarfx/plugins_cache.json && sudo systemctl restart guitarfx`; `lv2info <URI>` must answer for each plugin (are the Calf, Guitarix, Zam and ToobAmp packages installed?) |
| ToobAmp plugins are missing | ToobAmp must be installed **before** the first start; install it, then rebuild the cache as above; `grep -c -i toob /usr/local/share/guitarfx/plugins_cache.json` must be above 0 |
| a preset loads without one of its plugins | that plugin is not installed on this system (the rest of the preset loads) |
| the button skips a preset | it is **hidden** from the button: in the *Presets* tab, tap its red *Hide* button so that it reads *Show* ([`03-web-page.md`](03-web-page.md#45-show-reachable-with-the-button)) |
| the changes are lost | they were not saved: press **Save** in the *Effects* tab (the `*` next to the name of the preset marks unsaved changes) |
| the language went back to English | the language is remembered **in each browser**; choose it again (*Settings → General*) |
| *Add* or *Save* answers with an error | the message under it is the reason (see the list in [`03-web-page.md`](03-web-page.md#appendix-a--every-message-of-the-page)) |

## Terminal

| Message | Meaning |
|---|---|
| `Terminal disabled` | no password is set: see [`07-security.md`](07-security.md#the-web-terminal) |
| `Access denied` | wrong password; each wrong attempt is slowed down by a second |
| `Too many attempts, try again in a minute` | five wrong attempts in a row: wait a minute |
| `Timeout (15s)` | a command may run for 15 seconds at most |

## Recording

| Symptom | Lead |
|---|---|
| no file after a recording | the recording was **cancelled** (a press on the RGB button during the three green blinks deletes it); or the card is full: `df -h` |
| the recording starts when you wanted headphones | a short pull-and-release of the tone potentiometer (under 2 seconds) is the recording gesture; pull and hold for the headphones |
| the file has the wrong date | the Raspberry Pi has no clock of its own: without Internet access the date can be wrong (the recording is not affected) |

## Installation problems

| Symptom | Lead |
|---|---|
| `deploy.py` says *run with sudo* | `sudo python3 tools/deploy.py …` |
| *this system does not identify itself as a Raspberry Pi* | the script is made for the Pi; for a test elsewhere see `--not-a-pi` and `--root` (tests only) |
| *user "rg2w" does not exist* / *must have ID 1000* | the first user created by the Raspberry Pi Imager must be called `rg2w` ([`05-installation.md`](05-installation.md)) |
| *sudoers file rejected by visudo* | nothing was copied: the file is damaged; use a fresh copy of the repository |
| `mod-host` is missing | `which mod-host`; redo step 4 of the installation; copy the error of `make` into an issue if it fails |
| `apt` cannot find a package | `sudo apt update`; the Pi needs Internet access during the installation |
| `ssh: could not resolve hostname rg2w.local` | your computer does not resolve `.local` names: use the IP address from your router |
| *ModuleNotFoundError* for `ina219` or `aubio` | `python3 -c "import flask, RPi.GPIO, ina219, aubio; print('ok')"` must print `ok` (step 2) |

## Never do this

- Do not put `systemd.run=` in `cmdline.txt` (the boot hangs).
- Do not build ToobAmp from source (use the `.deb`), and do not install the `.deb` with `apt` (use `apt-get install ./file.deb`).
- Do not reboot in the middle of the installation.
- Do not publish a backup made from the page: it contains the WiFi password.
- Do not edit `/boot/firmware/cmdline.txt` so that it has more than one line.

## Asking for help

Open an *issue* on the repository and paste the output of these commands. **Remove any password first**, and never attach a
backup or `wifi.txt`.

```bash
cat /etc/os-release | head -3
uname -a
systemctl is-active guitarfx guitarfx-wifi
journalctl -u guitarfx -n 80 --no-pager
tail -n 30 /tmp/mod-host.log /tmp/gpio.log
aplay -l | grep -i wm8960
pw-link -o | grep -i irig
i2cdetect -y 1
ls /home/rg2w/Log_problem_*.txt
```

Say what you did, what you expected, what happened, and whether the guitar worked before. If a `Log_problem_*.txt` exists, add its
text.
