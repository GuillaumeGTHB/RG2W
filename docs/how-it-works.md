# How it works

## Overview

```
                         ┌──────────────────────── Raspberry Pi Zero 2 W ─────────────────────────┐
 guitar ─▶ iRig UA ─USB─▶  PipeWire ─▶ mod-host (core 3) ─▶ PipeWire ─▶ WM8960 ─I²S─▶ 2 × XYSP-5W ─▶ speakers
                         │      ▲            ▲                                  ▲                  │
                         │      │       TCP commands :5555                   GPIO 22 = mute        │
                         │      │            │                                                    │
                         │  guitarfx_chain.py (chain state, pw-link connections)                   │
                         │      ▲                           ▲                                      │
                         │  guitarfx-web.py  ◀── SIGUSR1 ──▶ guitarfx-gpio.py ◀── button, encoder, pot
                         │  (Flask, port 80)                 (LEDs, battery, sleep, tuner)          │
                         │      ▲                                                                  │
                         │  guitarfx-wifi.py (network / access point)         bluetooth (A2DP)      │
                         └──────┼──────────────────────────────────────────────────────────────────┘
                          phone / PC: http://rg2w.local
```

## The programs (`src/usr/local/bin/`)

| File | Role |
|---|---|
| `guitarfx-start.sh` | started by the `guitarfx` service: configures PipeWire and the WM8960 card, starts `mod-host` on core 3, loads the audio chain, starts Bluetooth, starts the GPIO daemon, then the web server (in the foreground) |
| `guitarfx-web.py` | Flask server (port 80): settings page, API, battery measurement (INA219), statistics, tuner, recorder, backups |
| `guitarfx-gpio.py` | daemon for the physical controls: button, encoder, push-pull pot, LEDs, amplifier mute, sleep mode, the guitar's tuner |
| `guitarfx_chain.py` | state of the plugin chain (`current_chain.json`), loading a preset, PipeWire connections (`pw-link`) |
| `guitarfx_preset.py` | dialogue with `mod-host` (local TCP socket, port 5555); restarts `mod-host` if it stops answering |
| `guitarfx_lv2.py` | **fixed** catalogue of LV2 plugins by category; reads each plugin's settings with `lv2info` and caches them (`plugins_cache.json`) |
| `guitarfx-wifi.py` | WiFi supervision (see [`wifi.md`](wifi.md)): the `guitarfx-wifi` service, separate from the rest |
| `guitarfx-bt-trust.sh`, `guitarfx-bt-notify.sh` | Bluetooth: automatic trusted devices; connection / disconnection sounds and gain of the incoming stream |

## Startup

1. systemd starts `guitarfx.service` (user `rg2w`, `XDG_RUNTIME_DIR=/run/user/1000`; the persistent session
   `enable-linger` makes PipeWire start without a login), which runs `guitarfx-start.sh`.
2. The script sets the CPU to "performance" mode, waits for PipeWire, sets the buffer size (256 by default), checks the
   WM8960 card (reloads its drivers if it is missing) and sets its volumes.
3. `mod-host` is started on the reserved core 3 (`isolcpus=3`) with `LV2_PATH=/usr/lib/lv2`. The script waits for the iRig,
   then loads either the saved chain (`current_chain.json`) or the first preset.
4. In the background: Bluetooth (alias "RG2W", always visible, pairing without a code), then the GPIO daemon (5 s later).
   The web server stays in the foreground: if it stops with an error, systemd restarts the service after 10 s.

The status LED (GPIO 16) is on during this time and goes out when everything is ready.

## The audio chain

A **preset** is a JSON file (`/usr/local/share/guitarfx/presets/*.json`):

| Field | Meaning |
|---|---|
| `name` | displayed name |
| `led_color` / `led_color_hex` | colour of the RGB LED (a name, or `#rrggbb` chosen in the page) |
| `order` | position in the list (the button steps through the presets in this order) |
| `vol_min`, `vol_max`, `vol_step` | hardware volume range for this preset |
| `quantum` | PipeWire buffer size applied with this preset |
| `on_button` | `false` = the preset is excluded from the button clicks (still reachable from the page) |
| `plugins` | ordered list: LV2 `uri`, `params` (values), `enabled`, `instance`, input/output port names |
| `connections` | (optional) explicit links between ports |

The file is named `N_name.json` for the base presets (`1_clean`, `2_chorus`, `3_lead`, `4_metal`, `5_crunch`) and
`custom_*.json` for the ones you create from the page. Loading a preset: `guitarfx_chain.py` loads each plugin into
`mod-host` by TCP command, sets its parameters, then links the ports with `pw-link`
(`iRig → plugin 1 → … → plugin N → WM8960`). An empty chain = silence.

The catalogue (`guitarfx_lv2.py`) is a list of LV2 URIs: Calf, Guitarix, Zam, ToobAmp and a few others (by category:
dynamics, distortions, amps, cabinet simulators, modulation, delay, reverb…). `plugins_ui.json` describes how the page
presents each plugin (buttons, knobs, display scale 0–10). To add a plugin, add its URI to the desired category, delete
`plugins_cache.json` and restart the service.

## The web server and the GPIO daemon

Every button of the page is explained step by step, with screenshots, in [`web-interface.md`](web-interface.md); the
sections below say what happens behind the page.

- The server notifies the GPIO daemon with **`SIGUSR1`** when the active preset or the list changes, or before a
  shutdown requested from the page (flag files in `/tmp`).
- The GPIO daemon talks to the server over local HTTP (`127.0.0.1`): it notifies it of its preset changes (statistics) and
  reads the battery. **Only the server reads the INA219.**
- The push‑pull pot: the "headphone" state is shared through `/tmp/guitarfx_headphone`; the recording in progress through
  `/tmp/guitarfx_recording` (pid of `ffmpeg` + file name), so the page and the pot see the same state.

## Battery

Coulomb counting (current measured by the INA219) re-synchronised on the voltage. Reference pack: 2 × 18650 in series,
3,500 mAh, range from 6.0 V (empty) to 8.2 V (full). Constants at the top of the "BATTERY" section of `guitarfx-web.py`.
At startup, the RGB LED shows the level: red ≤ 25 %, orange ≤ 50 %, blue ≤ 75 %, green above. The consumption history and
the usage statistics are in `stats.json`.

In the page: the battery pill of the header and the *Stats* tab
([header](web-interface.md#23-battery), [statistics](web-interface.md#9-stats-tab)).

<img src="images/web/hdr-03-battery.png" width="330" alt="The battery pill of the header"> <img src="images/web/sd-02-runtime.png" width="210" alt="The Estimated runtime card of the Stats tab">

## Recording, tuner, Bluetooth

- **Recording**: `ffmpeg` captures the output (with effects, before the amplifiers) to
  `/home/rg2w/Audio Backup/*.wav`; started / stopped from the page or with the push‑pull pot.
- **Tuner**: pitch detection by `aubio` (YIN algorithm) on the guitar input stream, read with `pw-record`.
  There are two tuners: the page's and the guitar's (long press on the encoder, displayed on the LED).
  Note names are shown as letters (E2, A2, ...); with the French language selected, the language file turns them into
  solfege (Mi2, La2, ...).
- **Bluetooth**: the guitar is a "speaker": the phone's sound is mixed with the guitar. Sounds signal a connection and a
  disconnection (`bt_connect.wav` / `bt_disconnect.wav`, replaceable from the page). The gain of the incoming stream and
  the Bluetooth buffer size are set in *Settings*.

In the page: the recorder ([*Recordings* tab](web-interface.md#5-recordings-tab)), the tuner
([*Tuner* tab](web-interface.md#6-tuner-tab)) and the Bluetooth drawer
([*Settings → Bluetooth*](web-interface.md#719-bluetooth)):

<img src="images/web/rec-03-recording.png" width="330" alt="The Stop button while a recording is running">
<img src="images/web/tn-05-close.png" width="330" alt="The tuner reading a string slightly sharp">
<img src="images/web/st-19-bluetooth.png" width="330" alt="The Bluetooth drawer of the Settings tab">

## Data files (`/usr/local/share/guitarfx/`)

Created and modified by the guitar; `tools/deploy.py` does not overwrite them.

| File / folder | Content |
|---|---|
| `presets/*.json` | presets (base ones and `custom_*`); `presets/backup/` and `presets/factory/`: copies created by the page (*save*, *reset*) |
| `current_chain.json` | chain in use (present at the next boot) |
| `current_volume.txt`, `default_volume.txt`, `sink_speakers.txt`, `sink_headphone.txt` | volumes |
| `bt_gain.txt`, `bt_sound_vol.txt`, `bt_connect.wav`, `bt_disconnect.wav` | Bluetooth settings |
| `sleep_config.txt` | automatic sleep |
| `last_preset.txt` | last preset played (for the double click at startup) |
| `stats.json` | usage and battery statistics |
| `plugins_cache.json` | plugin settings read with `lv2info` (rebuilt if missing) |
| `plugins_ui.json` | presentation of the plugins in the page |
| `web/` | `index.html`, `favicon.svg`, `lang/*.txt` (translations) |

Temporary logs in `/tmp/` (lost at power-off): `mod-host.log`, `gpio.log`, `bt-agent.log`, `bt-notify.log`,
`bt-trust.log`.

## Translating the page

The page is written in English. Each file `web/lang/<Language>.txt` contains lines `English text = translation` (the file
name becomes the choice in the language list). `tools/i18n_audit.py` reports texts without a translation, unused
translations, duplicates and `{variables}` that do not match.

In the page: [*Settings → General → Language*](web-interface.md#73-language).

<img src="images/web/st-03-language.png" width="330" alt="The Language choice in Settings, General">
