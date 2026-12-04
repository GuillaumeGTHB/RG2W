# The files of the project

This chapter answers two questions: **what is each file of the repository for**, and **where does it end up on the guitar**.
It also lists the files that the guitar creates while it runs, because you will meet them when you look for a setting, a log or a
backup.

## The repository at a glance

| Folder or file | What it holds | Needed to build the guitar? |
|---|---|---|
| `src/` | **a mirror of the guitar's file system**: the programs, the services, the configuration, the presets and the web page. `src/usr/local/bin/x` is installed as `/usr/local/bin/x` | **yes**: this is the software |
| `tools/` | `deploy.py` (installs and updates the files) and `i18n_audit.py` (checks the translation), with a short [`README`](../tools/README.md) | **yes**: `deploy.py` is how `src/` reaches the guitar |
| `examples/` | a sample `wifi.txt`, six sample presets and a short explanation. **Nothing in it is installed by default** | no, but the guides use it |
| `extras/` | an optional protection of the WiFi profiles against power cuts (a RAM overlay) | no (optional, [`05-installation.md`](05-installation.md#1b-protect-the-wifi-profile-optional-before-installing-anything)) |
| `docs/` | the guides (this book), **numbered in reading order**, and the pictures they use | no (to read) |
| `tests/` | the automated tests, with a short [`README`](../tests/README.md) that says what each file checks | no (to check the code) |
| `README.md`, `LICENSE` | the presentation of the project and the MIT licence | no |
| `ruff.toml`, `.gitignore` | settings of the code checker; the list of files that git must never record (passwords, backups, logs) | no |

In the release zip, `docs/` and `tests/` are replaced by the PDF guide: see the first pages of this book.

## `src/`: what is installed, and where

### The programs: `/usr/local/bin/`

| File | Role |
|---|---|
| `guitarfx-start.sh` | **the start script**. Waits for PipeWire, sets the buffer, checks that the WM8960 sound card is present (and reloads its driver if not), sets the output levels, starts `mod-host` on the processor core reserved for audio, waits for the iRig, loads the audio chain, starts Bluetooth, starts the controls program 5 seconds later, and finally runs the web server |
| `guitarfx-web.py` | **the web server** (Flask, port 80): the page, the API ([`12-api.md`](12-api.md)), the battery measure and statistics, the recordings, the backups, the terminal |
| `guitarfx-gpio.py` | **the physical controls**: RGB button, encoder, the two push-pull potentiometers, the LEDs, the amplifier mute, the tuner, the shutdown, the sleep timer |
| `guitarfx-wifi.py` | **the WiFi supervisor** (its own service): reads `wifi.txt`, joins your network, or creates the `RG2W` access point ([`06-wifi.md`](06-wifi.md)) |
| `guitarfx_chain.py` | builds and applies the **audio chain** in `mod-host` (the plugins, their order, their settings, the links) |
| `guitarfx_preset.py` | starts `mod-host` if needed and talks to it (text commands on port 5555) |
| `guitarfx_lv2.py` | scans the installed **LV2 plugins** and keeps the catalogue (`plugins_cache.json`), with the categories of the *Add a plugin* list |
| `guitarfx-bt-trust.sh` | marks every Bluetooth device that connects as *trusted*, so that it reconnects by itself |
| `guitarfx-bt-notify.sh` | plays the connection and disconnection sounds |

`mod-host` itself is **not** in the repository: you compile it during the installation
([`05-installation.md`](05-installation.md#4-mod-host-the-plugin-engine)).

### The services: `/etc/systemd/system/`

| File | Role |
|---|---|
| `guitarfx.service` | runs `guitarfx-start.sh` as the user `rg2w`, after PipeWire, WirePlumber and Bluetooth; restarts it 10 seconds after a failure |
| `guitarfx-wifi.service` | runs the WiFi supervisor, always restarted |
| `getty@tty1.service.d/autologin.conf` | logs the user `rg2w` in automatically on the first console |
| `upower.service.d/headless.conf` | part of the setup for Bluetooth without a graphical session (it makes `upower` start at boot) |

### System settings

| File | Role |
|---|---|
| `/etc/sudoers.d/guitarfx-backup` | lets the application user run `tar`, `rm` and `chown` without a password (create a backup, delete a file from the page) |
| `/etc/sudoers.d/guitarfx-cpu` | lets it set the processor to *performance* mode |
| `/etc/sudoers.d/guitarfx-shutdown` | lets it run `shutdown`, `reboot` and `modprobe` (shutdown from the button, reload of the sound driver) |
| `/etc/security/limits.d/audio.conf` | real-time priority and unlimited locked memory for the `audio` group |
| `/etc/modules-load.d/i2c-dev.conf` | loads the I²C module at each start (battery sensor) |
| `/etc/NetworkManager/conf.d/99-rg2w-wifi-powersave.conf` | turns WiFi power saving off ([`06-wifi.md`](06-wifi.md#no-wifi-power-saving)) |
| `/etc/wireplumber/wireplumber.conf.d/51-bluetooth-headless.conf` | makes Bluetooth work without a desktop session |
| `/etc/wireplumber/wireplumber.conf.d/53-no-suspend.conf` | never suspends idle audio devices |
| `/etc/wireplumber/wireplumber.conf.d/55-no-auto-irig.conf` | stops PipeWire from connecting the iRig by itself (the guitar links it) |
| `/home/rg2w/.config/wireplumber/wireplumber.conf.d/` | the same family of rules for the user session: Bluetooth without suspend (`51`), Bluetooth profiles (`53`), iRig as one mono channel (`55`), the default output (`60`), hiding the `mod-host` monitor (`61`) |
| `/home/rg2w/.config/wireplumber/scripts/monitors/bluez.lua` | a modified copy of a WirePlumber script (MIT, the original header is kept) |

### The data: `/usr/local/share/guitarfx/`

| File or folder | Role | Replaced by an update? |
|---|---|---|
| `presets/` | the five delivered presets (`1_clean.json` to `5_crunch.json`) and every preset you create | **no**: it is your data |
| `plugins_ui.json` | how the page shows each plugin: labels, which settings are visible, the type of control | **no** |
| `bt_connect.wav`, `bt_disconnect.wav` | the Bluetooth sounds | **no** |
| `procedure.txt` | the installation procedure, shown by *Settings → Backup → System → Show procedure* | yes |
| `web/index.html` | **the whole web page** in one file | yes |
| `web/favicon.svg` | the icon of the page | yes |
| `web/lang/Français.txt` | the French translation | yes |

*Replaced by an update* means what `deploy.py` does without `--force-data` ([`09-maintenance.md`](09-maintenance.md#updating-the-software)).

## What the guitar creates while it runs

You do not install these files and you must not commit them. They appear when you use the guitar.

| File | What it holds | Written when |
|---|---|---|
| `/usr/local/share/guitarfx/current_chain.json` | the chain that is loaded now (the one the page shows) | each change |
| `/usr/local/share/guitarfx/plugins_cache.json` | the plugin catalogue | first start, or after you delete it |
| `/usr/local/share/guitarfx/stats.json` | the statistics: time played, sessions, battery, use of presets | continuously |
| `/usr/local/share/guitarfx/last_preset.txt` | the preset that was active last | at each preset change |
| `/usr/local/share/guitarfx/current_volume.txt` | the volume position of the encoder | at each turn |
| `/usr/local/share/guitarfx/default_volume.txt` | the *Default volume* setting | when you apply it |
| `/usr/local/share/guitarfx/sink_speakers.txt`, `sink_headphone.txt` | the two output levels (speakers, headphones) | when you apply them |
| `/usr/local/share/guitarfx/bt_gain.txt`, `bt_sound_vol.txt` | the Bluetooth volume boost and the volume of the connection sounds | when you apply them |
| `/usr/local/share/guitarfx/sleep_config.txt` | the *Auto shutdown* setting (`1:15` = on, after 15 minutes) | when you apply it |
| `/usr/local/share/guitarfx/presets/backup/`, `presets/factory/` | your preset backups ([`09-maintenance.md`](09-maintenance.md#the-kinds-of-backup)) | when you save |
| `/etc/guitarfx/terminal_password` | the password of the web terminal (absent = terminal off) | `deploy.py --set-terminal-password` |
| `/boot/firmware/wifi.txt` | your WiFi settings, readable from a computer | first install, or the page |
| `/home/rg2w/Audio Backup/` | your recordings (`.wav`) | each recording |
| `/home/rg2w/Backup_DD_MM_YY_HHhMM.tar.gz` | system backups | *Create backup* |
| `/home/rg2w/Log_problem_*.txt` | problem logs | on a serious audio fault |
| `/var/backups/rg2w/<date>/` | what `deploy.py` replaced, to undo a run | each run that replaces a file |
| `/tmp/*.log` | the logs of the programs (lost at power-off) | continuously |

`.gitignore` lists the passwords, backups, logs and run-time files, so that they cannot be committed by mistake.

## `examples/` and `extras/`

- `examples/wifi.txt.example`: the model of the WiFi file ([`06-wifi.md`](06-wifi.md#the-wifitxt-file)).
- `examples/presets/`: six presets with the sound of famous guitarists, to copy into the presets folder if you want them
  ([`02-sound.md`](02-sound.md#the-six-sample-presets), the folder's own [`README`](../examples/README.md)).
- `extras/nm-overlay/`: three files that keep the NetworkManager profiles in memory and restore them from a known-good copy at
  each start. Optional; the procedure is in its own [`README`](../extras/nm-overlay/README.md).

## `docs/`: the guides

The number of a file is the number of its chapter in the PDF edition. The introduction of the book is the `README.md` at the root of the
repository.

| File | Chapter of the book |
|---|---|
| [`01-tour.md`](01-tour.md) | A tour of the guitar |
| [`02-sound.md`](02-sound.md) | The sound: chain, presets, plugins |
| [`03-web-page.md`](03-web-page.md) | The web page, tab by tab |
| [`04-hardware.md`](04-hardware.md) | Hardware and wiring |
| [`05-installation.md`](05-installation.md) | Installation |
| [`06-wifi.md`](06-wifi.md) | WiFi |
| [`07-security.md`](07-security.md) | Security and privacy |
| [`08-customising.md`](08-customising.md) | Customising |
| [`09-maintenance.md`](09-maintenance.md) | Maintenance |
| [`10-troubleshooting.md`](10-troubleshooting.md) | Troubleshooting |
| [`11-how-it-works.md`](11-how-it-works.md) | How it works |
| [`12-api.md`](12-api.md) | The HTTP API |
| [`13-faq.md`](13-faq.md) | Frequently asked questions |
| [`14-cheatsheet.md`](14-cheatsheet.md) | Command cheat sheet |
| [`15-glossary.md`](15-glossary.md) | Glossary |
| [`16-files.md`](16-files.md) | This chapter |

`docs/images/` holds the wiring diagram, the logo, the QR code of the back cover of the PDF and the screenshots of the page, and `docs/images/photos/` the photos of the
guitar. `docs/videos/` holds the five short videos of the introduction (H.264, under 4 MB, with no location or date); the README
plays the copies hosted by GitHub. The book is built from these files with the
script in `docs/book/` (see [`book/README.md`](book/README.md)).
