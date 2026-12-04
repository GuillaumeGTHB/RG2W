# Installation

> **Status**: `tools/deploy.py` is tested on a simulated file system (see `tests/`). The complete procedure, from a
> blank SD card to a working guitar, has **not been replayed end to end** in this form: the last full rebuild on real
> hardware restored the application files, and the compiled `mod-host`, from a backup archive, whereas this guide
> installs the files with `tools/deploy.py` and builds `mod-host` (step 4). Each step says how to check that it
> worked; if in doubt, open an *issue* with the output of the failing command.

Everything is done over SSH from a PC (PuTTY, Terminal, etc.). No step asks you to copy files by hand: you clone the
repository on the Pi and run a script.

## 0. Prerequisites

- The hardware assembled and checked ([`04-hardware.md`](04-hardware.md)).
- A microSD card, a PC with *Raspberry Pi Imager*, and a 2.4 GHz WiFi network with Internet access for the
  installation.
- The system user **must be called `rg2w`** and have ID 1000 (it is the first user created by the Imager):
  `/home/rg2w` and `/run/user/1000` are written in the code and in the services.

## 1. Prepare the SD card

In *Raspberry Pi Imager*: device **Raspberry Pi Zero 2 W**, system **Raspberry Pi OS Lite (64-bit)**
(Debian 13 "Trixie"). In the customisation options:

| Option | Value |
|---|---|
| Hostname | `RG2W` (the page will then be reachable at `http://rg2w.local`) |
| User | `rg2w` + a **password of your choice** (do not reuse it elsewhere) |
| WiFi | your network (2.4 GHz) and its password; regulatory country = your country |
| Services | SSH enabled (password, or better: public key) |

Write the card, insert it into the Pi, power it on and wait 1 to 2 minutes.

```bash
ssh rg2w@rg2w.local          # or the IP address given by your router
```

### SSH in two minutes

**SSH** lets you type commands on the Pi from your own computer: what you type goes to the guitar, and what the guitar answers
appears in your window. Every command of these guides is typed that way.

| Your computer | How to open the session |
|---|---|
| Windows 10 or 11 | open *Terminal* or *PowerShell* and type `ssh rg2w@rg2w.local` (SSH is built in). Or use **PuTTY**: *Host Name* `rg2w.local`, *Port* 22, *Connection type* SSH, **Open**, then the user `rg2w` |
| macOS, Linux | open the *Terminal* and type `ssh rg2w@rg2w.local` |

What you will see and do:

- The **first time**, the computer asks whether to trust the guitar (*"The authenticity of host … can't be established"*, or in
  PuTTY a *Security Alert*): answer `yes` (PuTTY: **Accept**).
- When it asks for the **password**, type the one you gave in the Imager. **Nothing appears while you type**, not even dots: this
  is normal. Press Enter.
- When the line ends with `rg2w@RG2W:~ $`, you are in. Everything you type now runs **on the guitar**.
- To **paste** a command: in PuTTY, a right-click; in a Windows terminal, right-click or `Ctrl+V`; on macOS, `Cmd+V`. A block of
  several lines can be pasted at once. The text after a `#` is a comment and can be pasted too.
- **Do not close the window** while a long command (the installation of the packages, the build of `mod-host`) is running. If the
  session drops, open it again and run the command again; most of them can be repeated safely.
- To **leave** the session, type `exit`.
- A command that starts with `sudo` runs with administrator rights. If it asks for a password, it is the same one as the login.

If `rg2w.local` is **not found**, use the IP address of the guitar instead: look for the device named `RG2W` in the list of your
router's connected devices, then `ssh rg2w@<that address>`. When your computer is connected to the guitar's own network `RG2W`,
the address is always `192.168.4.1` ([`06-wifi.md`](06-wifi.md)).

If you reinstall the SD card and the computer refuses to connect (*"REMOTE HOST IDENTIFICATION HAS CHANGED"*), the guitar has a
new identity: run `ssh-keygen -R rg2w.local` on your computer, then connect again.

### 1b. Protect the WiFi profile (optional, before installing anything)

On a battery-powered build, a power cut can leave NetworkManager's WiFi profile damaged and the Pi unreachable. The
optional overlay in [`../extras/nm-overlay/README.md`](../extras/nm-overlay/README.md) keeps a known-good copy of the
profile. It was the **first** step of the last complete rebuild on real hardware, done before any package was installed,
so that the network was known to be solid before the long downloads. Skip it if you prefer; nothing else depends on it.
After its reboot, `mount | grep system-connections` must show an `overlay` and `ping -c1 8.8.8.8` must answer.

## 2. System packages

```bash
sudo apt update && sudo apt full-upgrade -y
sudo DEBIAN_FRONTEND=noninteractive apt install -y \
  pipewire pipewire-pulse pipewire-jack pipewire-alsa pipewire-audio-client-libraries wireplumber \
  libspa-0.2-bluetooth pulseaudio-utils bluez bluez-tools rfkill iw psmisc upower alsa-utils ffmpeg \
  calf-plugins guitarix-lv2 zam-plugins lilv-utils \
  python3-flask python3-rpi.gpio python3-smbus python3-aubio python3-pip i2c-tools netcat-openbsd \
  git build-essential pkg-config libreadline-dev liblilv-dev liblo-dev libfftw3-dev libjack-jackd2-dev
python3 -m pip install pi-ina219 --break-system-packages     # as rg2w (not sudo)
```

`calf-plugins`, `guitarix-lv2`, `zam-plugins` and `lilv-utils` are **mandatory**: the catalogue of available plugins is
fixed (`guitarfx_lv2.py`) and each plugin's settings are read with `lv2info` (package `lilv-utils`).
`ffmpeg` is used for recording.

`python3-aubio` is **required by both tuners** (the guitar's, started by a long press on the encoder, and the page's
*Tuner* tab): the pitch detection is done with `aubio`, imported when a tuner starts. It is a regular Debian package
for `arm64` in Debian 13. Reference versions on the prototype: `python3-aubio` 0.4.9 (Debian package) and
`pi-ina219` 1.4.1 (installed by `pip`, with its dependencies, in `~/.local`).

Check: `python3 -c "import flask, RPi.GPIO, ina219, aubio; print('ok')"` must print `ok`.

## 3. ToobAmp (extra amps and pedals)

Install the prebuilt `.deb` package (do **not** build ToobAmp: it is slow and fragile on a Pi Zero):

```bash
cd /tmp
# Releases page: https://github.com/rerdavies/ToobAmp/releases
# Pick the .deb file for 64-bit Raspberry Pi (its name ends in arm64 or aarch64).
wget <address of the .deb file copied from the releases page>
sudo apt-get install -y ./toobamp_<version>_<architecture>.deb       # apt-get, not "apt"
ls /usr/lib/lv2 | grep -i toob                                       # must list *.lv2 folders
```

The version used during development is **1.2.75**. A newer version should work but has not been tried; avoid an
"experimental" (pre-release) version. The exact file name may vary from one release to the next: take the one shown on
the page.

Install ToobAmp **before the first start of the guitar** (step 8): the catalogue of plugins is built once, at the
first start, from what is installed. If you add ToobAmp later, rebuild it (see *Quick troubleshooting*: "Plugin list
empty or incomplete").

## 4. mod-host (the plugin engine)

`mod-host` is not shipped as a binary in this repository (GPL‑3.0 licence: a binary is not redistributed without its
sources). You build it:

```bash
cd /tmp
git clone https://github.com/mod-audio/mod-host.git
cd mod-host
make
sudo make install            # installs /usr/local/bin/mod-host
which mod-host               # must print /usr/local/bin/mod-host
```

The build dependencies (`libreadline-dev`, `liblilv-dev`, `libfftw3-dev`, `libjack-jackd2-dev`) are in the package list
of step 2. The version/commit of `mod-host` used on the prototype is not recorded (the program does not print its
version), and this build has not been replayed on a blank card. If it fails, copy the error message into an *issue*.

## 5. Get the repository and deploy

```bash
cd ~
git clone https://github.com/GuillaumeGTHB/RG2W-The-Open-Source-Guitar.git RG2W
cd RG2W
sudo python3 tools/deploy.py --dry-run          # read-only: lists what would be installed
sudo python3 tools/deploy.py --first-install
```

The last word of the `git clone` line, `RG2W`, is the name of the folder that git creates: the rest of this guide calls it `~/RG2W`.

**No git, or no Internet access to GitHub?** The release zip (`RG2W-<version>.zip`) holds the same `src/` and `tools/` folders.
Copy the zip to the Pi (for example with `scp` from your PC), then replace `git clone` and `cd RG2W` above with:

```bash
sudo apt install -y unzip
unzip ~/RG2W-*.zip -d ~/RG2W
cd ~/RG2W
```

The two `deploy.py` commands are the same. Everything else in this guide (packages, `mod-host`, ToobAmp) is downloaded
by the Pi itself during the installation, so the Pi needs Internet access for those steps.

In addition to copying the files from `src/`, `--first-install`:

- adds (if missing) the `config.txt` lines (I²S, WM8960, I²C, USB host) and `isolcpus=3 rcu_nocbs=3` to
  `cmdline.txt` (keeping a single line); exact duplicates of these lines are removed;
- creates `/boot/firmware/wifi.txt` if it does not exist, with a **random password** for the fallback access point
  (it is displayed once);
- allows Python to listen on port 80 (`setcap cap_net_bind_service`);
- enables the persistent user session (`loginctl enable-linger rg2w`) so that PipeWire starts without a login;
- gives the `rg2w` user ownership of `/usr/local/share/guitarfx/` (without it, presets and settings cannot be saved
  from the page);
- enables the `guitarfx`, `guitarfx-wifi` and `upower` services (they start at the next boot);
- checks every `sudoers` file with `visudo -c` **before** installing it;
- backs up every file it replaces into `/var/backups/rg2w/<date>/` (`--restore <folder>` to roll back).

What the script **does not do**: it never touches the running network, does not restart the WiFi service, and does not
overwrite your presets (see [`11-how-it-works.md`](11-how-it-works.md)).

The files in `src/` that are **data** (presets, `plugins_ui.json`, Bluetooth sounds) are only installed if they do not
exist yet; `--force-data` overwrites them (with a backup).

## 6. Web terminal password (optional)

Without a password, the *Terminal* tab of the page is **disabled** (this is the safe default).

```bash
sudo python3 tools/deploy.py --random-terminal-password     # generates a password and shows it ONCE
# or, to choose your own:
sudo python3 tools/deploy.py --set-terminal-password
# to disable it again:
sudo python3 tools/deploy.py --disable-terminal
```

The password is stored in `/etc/guitarfx/terminal_password` (readable by `rg2w` only) and re-read on every request:
no need to restart. Read [`07-security.md`](07-security.md) before enabling it.

## 7. WiFi

If you entered your WiFi in the Imager, it already works. To set it up or change it: edit
`/boot/firmware/wifi.txt` (created by `--first-install`, template in `examples/wifi.txt.example`), or do it from the
page (*Settings → Network*). Details in [`06-wifi.md`](06-wifi.md).

```bash
sudo nano /boot/firmware/wifi.txt
```

## 8. Reboot and check

```bash
sudo reboot
```

After about 45 seconds, the status LED goes out and the page answers at `http://rg2w.local` (or the IP address shown by
your router); what each button of the page does is explained in [`03-web-page.md`](03-web-page.md). Checks:

```bash
systemctl is-active guitarfx guitarfx-wifi          # active / active
pw-cli info 0 >/dev/null && echo "PipeWire OK"
aplay -l | grep -i wm8960                           # the WM8960 sound card is seen
pw-link -o | grep -i irig                           # the guitar input is seen (iRig plugged in)
curl -s localhost/api/state | head -c 300            # the server answers
journalctl -u guitarfx -n 60 --no-pager             # no "Traceback"
```

After the first start, once the plugin catalogue has been built, check that ToobAmp was found (the count must be above 0):

```bash
grep -c -i toob /usr/local/share/guitarfx/plugins_cache.json
```

On first boot, the guitar reads each plugin's settings with `lv2info` and stores them in `plugins_cache.json`; this can
take one to two minutes on a Pi Zero. The logs of `mod-host`, of the GPIO startup and of Bluetooth are in `/tmp/`
(`mod-host.log`, `gpio.log`, `bt-*.log`); the systemd journal is volatile (lost at power-off).

## 9. System settings (already done by `--first-install`, listed for reference)

| Setting | File |
|---|---|
| Automatic login on the console | `etc/systemd/system/getty@tty1.service.d/autologin.conf` |
| Bluetooth without a graphical session | `etc/wireplumber/wireplumber.conf.d/51-bluetooth-headless.conf`, `…/53-no-suspend.conf`, `upower.service.d/headless.conf`, and `~/.config/wireplumber/scripts/monitors/bluez.lua` |
| The iRig is not picked up automatically by PipeWire | `etc/wireplumber/wireplumber.conf.d/55-no-auto-irig.conf` |
| Real-time priority for the `audio` group | `etc/security/limits.d/audio.conf` |
| Limited sudo rights (shutdown, backups, CPU governor) | `etc/sudoers.d/guitarfx-*` |
| WiFi: no power saving | `etc/NetworkManager/conf.d/99-rg2w-wifi-powersave.conf` |

`bluez.lua` is a modified copy of the WirePlumber script that handles Bluetooth: if WirePlumber is updated by `apt`, this
copy still takes precedence over the system version. If Bluetooth behaves strangely after an update, try without this
file (it is in `/home/rg2w/.config/wireplumber/scripts/monitors/`).

NetworkManager profiles can additionally be protected by a RAM overlay: see
[`../extras/nm-overlay/README.md`](../extras/nm-overlay/README.md) (optional).

## Quick troubleshooting

| Symptom | Lead |
|---|---|
| No sound | does `aplay -l` show `wm8960`? `journalctl -u guitarfx`; `/tmp/mod-host.log`; was the iRig plugged in at boot? |
| The page does not answer | `systemctl status guitarfx`; port 80 requires the `setcap` of step 5 (`getcap $(readlink -f $(which python3))`); after a `python3` update, run `sudo python3 tools/deploy.py --first-install` again |
| The Pi cannot be reached | wait 2 min; look for the `RG2W` WiFi network (fallback access point, see [`06-wifi.md`](06-wifi.md)) |
| `mod-host` missing | `which mod-host`; redo step 4 |
| Plugin list empty or incomplete | delete `/usr/local/share/guitarfx/plugins_cache.json` then `sudo systemctl restart guitarfx`; `lv2info <URI>` must answer for every plugin (are the Calf, Guitarix, Zam and ToobAmp packages installed?) |
| Very quiet after a reboot (around 40 %) | PipeWire resets the output level when `mod-host` starts; `guitarfx-start.sh` sets it again afterwards (level in *Settings*). To test by hand: `pactl set-sink-volume @DEFAULT_SINK@ 200%` |
| Bluetooth does not connect | `bluetoothctl show` (Powered: yes); `/tmp/bt-agent.log` |
| The battery shows nonsense | `i2cdetect -y 1` must show `40`; check the shunt and `CELL_MAH`/`V_MIN`/`V_MAX` |

## Never do this

- Do not put `systemd.run=` in `cmdline.txt` (the boot hangs).
- Do not build ToobAmp from source (use the `.deb`).
- Do not install the `.deb` with `apt` (use `apt-get install ./file.deb`).
- Do not reboot in the middle of the installation.
- Do not publish a backup made from the page: it contains the WiFi password (see [`07-security.md`](07-security.md)).
