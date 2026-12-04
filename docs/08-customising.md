# Customising and extending

This chapter says **where to change things**: a preset by hand, a new plugin, a new language, another audio interface, another
battery, other pins, other thresholds. It is written for someone who is comfortable with a text editor and an SSH session.
Everything here is done on the Raspberry Pi, in the files of the repository or of the guitar.

## Two ways to change a program, and which one to use

The programs of the guitar are the files of `src/usr/local/bin/` in the repository (`guitarfx-web.py`, `guitarfx-gpio.py`,
`guitarfx_chain.py`, `guitarfx_lv2.py`, `guitarfx-start.sh`, …). They are installed in `/usr/local/bin/` by
`tools/deploy.py`.

- **Recommended**: edit the file **in your copy of the repository** (`~/RG2W/src/usr/local/bin/…`), then run
  `sudo python3 tools/deploy.py`. The script copies what changed (with a backup of the replaced file) and restarts the guitar
  service. Your change survives the next update, because it is part of your copy (if you also run `git pull`, commit your
  change first, so that git can merge the two).
- **Quick test**: edit the file directly in `/usr/local/bin/`, then `sudo systemctl restart guitarfx`. The **next** run of
  `deploy.py` will put the repository version back (the replaced file is kept in `/var/backups/rg2w/<date>/`).

After a change, run the automated tests of your copy: `bash tests/run_all.sh --quick` (a few seconds,
[`09-maintenance.md`](09-maintenance.md#tests)).

The data files (presets, `plugins_ui.json`, the Bluetooth sounds) are different: `deploy.py` never overwrites them (see
[`11-how-it-works.md`](11-how-it-works.md#data-files-usrlocalshareguitarfx)).

## Write or edit a preset by hand

A preset is a JSON file in `/usr/local/share/guitarfx/presets/`. The fields are listed in
[`11-how-it-works.md`](11-how-it-works.md#the-audio-chain). The easiest way to start is to copy a sample preset:

```bash
sudo cp ~/RG2W/examples/presets/custom_jcm800.json /usr/local/share/guitarfx/presets/
sudo chown rg2w:rg2w /usr/local/share/guitarfx/presets/custom_jcm800.json
sudo systemctl restart guitarfx
```

Rules that matter:

| Rule | Why |
|---|---|
| name a file you create `custom_<something>.json` | the page treats these as *your* presets (they can be deleted from *Settings → Backup*); the five delivered presets are `1_clean` … `5_crunch` |
| the `order` field decides the position in the list | the button steps through the presets by increasing `order`; equal values are sorted by file name |
| `on_button: false` hides a preset from the button | it stays available from the page |
| `vol_min` < `vol_max`, both between 0 and 127 | otherwise the guitar falls back to its default range (25 to 127) |
| `led_color` is a name (`cyan`, `blue`, `violet`, `red`, `green`, `white`, `yellow`, `orange`) or `led_color_hex` is `#rrggbb` | the LED is calibrated so that the colour of the page and the colour of the LED look alike |
| a plugin whose URI is not installed is skipped | the rest of the preset loads |

The page does the same work without a text editor: *Presets → + New preset*, *Effects → Save*.

## Add a plugin to the catalogue

The catalogue of the page is the list `PLUGIN_CATEGORIES` in `guitarfx_lv2.py`: a group name, then the **URIs** of its plugins.

1. Install the plugin (an LV2 plugin, for example from an `apt` package).
2. Find its URI and check that the system can read it:

   ```bash
   LV2_PATH=/usr/lib/lv2 lv2ls | grep -i <part of the name>
   LV2_PATH=/usr/lib/lv2 lv2info <the URI>      # must print the name and the ports
   ```

3. Add the URI to the group you want in `guitarfx_lv2.py` (in your copy of the repository, then `deploy.py`).
4. Delete the cache and restart, so that the guitar reads the plugin's settings again:

   ```bash
   sudo rm /usr/local/share/guitarfx/plugins_cache.json
   sudo systemctl restart guitarfx
   ```

   The first start after this takes a minute or two (the guitar runs `lv2info` for every plugin).

5. Optional: describe how the page should draw the plugin's controls (labels, which ones are hidden, knobs or choices) in
   *Settings → Plugins Library* ([`03-web-page.md`](03-web-page.md#78-plugins-library)), which edits `plugins_ui.json`.

The guitar connects the **first audio input** and the **first one or two audio outputs** of each plugin: a plugin without an
audio input or without an audio output cannot be used in the chain.

## Add a language

The page is written in English; a language is a text file `web/lang/<Language>.txt` in `/usr/local/share/guitarfx/`. The file
name (without `.txt`) is what appears in *Settings → General → Language*: copy a file there and reload the page.

Format, one line per text (see `Français.txt`, which is complete):

```
# lines starting with # are ignored
Effects = Effets
Delete "{name}"? = Supprimer "{name}" ?
```

- the left part is the **exact English text** of the page; the right part is your translation; the two are separated by
  ` = ` (a line without it is ignored);
- `{name}`, `{ssid}`, `{n}` stand for a value inserted by the program: **keep them** in the translation;
- the choice is stored in the browser of each user.

`tools/i18n_audit.py` checks the **French** file against the page: texts without a translation, translations that nothing
uses, duplicates, placeholders that do not match.

```bash
python3 tools/i18n_audit.py
```

For a new language, copy `Français.txt` to `<Language>.txt` and translate the right part of every line. A text that has no
line in your file is simply shown in English. To share your language, put the file in
`src/usr/local/share/guitarfx/web/lang/` of the repository and open a pull request.

## Use another USB audio interface

The code is written for the **IK Multimedia iRig UA**. The name of its sound card appears in five places; change them all
(use the name of your interface, which you can read with `pactl list short sources`):

| File | What to change |
|---|---|
| `guitarfx_chain.py` | `INPUT_SOURCE`: the port that feeds the chain, for example `alsa_input.usb-…:capture_FL` |
| `guitarfx-start.sh` | the two `pactl set-default-source` / `set-source-volume` lines, and the wait loop that looks for the text `iRig` in `pw-link -o` |
| `1_clean.json` and `2_chorus.json` | their `connections` list contains the input port name (the other presets have no `connections` list) |
| `etc/wireplumber/wireplumber.conf.d/55-no-auto-irig.conf` | the node name, so that PipeWire does not connect the interface by itself |
| `home/rg2w/.config/wireplumber/wireplumber.conf.d/55-irig-nosplit.conf` | the node name; this rule also forces the input to **one channel (front left)**, which is how the iRig is used |

This has not been tried with another interface. If your interface has two channels or other port names, adjust the
channel in `INPUT_SOURCE` (`capture_FL`, `capture_FR`, …).

## Use other GPIO pins

The pins are constants at the top of `guitarfx-gpio.py`, with the numbers of the BCM numbering
([`04-hardware.md`](04-hardware.md#gpio-pinout-bcm-numbering)):

| Constant | Pin | Role |
|---|---|---|
| `BTN_PIN` | 17 | main button |
| `LED_R`, `LED_G`, `LED_B` | 5, 6, 13 | RGB LED |
| `ENC_A`, `ENC_B`, `ENC_SW` | 23, 24, 25 | encoder and its switch |
| `READY_LED` | 16 | status LED |
| `SP5W_MUTE` | 22 | amplifier mute (high = muted) |
| `GPIO4_PIN` | 4 | tone push-pull potentiometer |

The I²C pins (2 and 3, INA219) and the I²S pins (18 to 21, WM8960) are fixed by the Raspberry Pi and cannot be moved.

## Change the battery pack

The constants are at the top of the *BATTERY* section of `guitarfx-web.py`:

| Constant | Default | Meaning |
|---|---|---|
| `CELL_MAH` | 3500 | **real** capacity of one cell, in mAh |
| `CELLS_SERIES`, `CELLS_PARALLEL` | 2, 1 | the wiring of the pack (2S1P) |
| `V_MIN`, `V_MAX` | 6.0, 8.2 | voltage when empty (the protection cuts there) and when full |
| `R_INTERNAL` | 0.15 | resistance of the pack in ohms: the voltage drop under load that the estimate compensates |

The measurement itself (INA219 at address `0x40` on bus 1, shunt of 0.1 ohm) is in the function `_track_power`. After a change,
use *Settings → General → Reset* (battery counter) so that the estimate starts from the voltage.

## Change a threshold or a delay

These values are numbers in the code, not settings. They are listed here so that you know where to look.

| What | Where | Value |
|---|---|---|
| a click or a double click on the button | `button_thread`, `_single_click_timer` in `guitarfx-gpio.py` | 0.6 s window |
| a long press (shutdown, tuner) | `button_thread`, `encoder_switch_thread` | 1 s |
| recording by the potentiometer: short release | `pushpull_watcher` | under 2 s |
| countdown before and after a recording | `start_recorder`, `stop_recorder` | 3 s |
| the "someone is playing" level for the automatic shutdown | `SLEEP_AMPLITUDE_THRESHOLD` | 300 (on a scale of 32768) |
| low battery alert | `battery_low_alert_thread` | 15 %, checked every 30 s |
| tuner of the guitar: strings and range | `TUNER_STRINGS`, `_tuner_worker` | standard tuning, 70 to 400 Hz |
| volume limits when a preset has none | `VOL_MIN`, `VOL_MAX` | 25, 127 |
| fallback access point | `guitarfx-wifi.py` | channel 6 (see [`06-wifi.md`](06-wifi.md)) |
| terminal: minimum password length, attempts | `guitarfx-web.py` | 4 characters, 5 attempts then one minute |

## Replace the Bluetooth sounds

*Settings → Bluetooth* has a button for each sound: choose a **WAV file** (the delivered ones are stereo, 44.1 kHz, 16 bit,
under half a second). You can also replace `/usr/local/share/guitarfx/bt_connect.wav` and `bt_disconnect.wav` by hand.

## Change the name of the guitar

- the **network name** `rg2w.local` is the hostname: change it with `sudo raspi-config` (*System Options → Hostname*) and
  reboot. Nothing in the code depends on it.
- the **WiFi access point** name and password: `AP_SSID` and `AP_PASSWORD` in `wifi.txt` ([`06-wifi.md`](06-wifi.md)).
- the **Bluetooth name** `RG2W` is set in `guitarfx-start.sh` (`bluetoothctl system-alias`).

What cannot be changed without editing several files: the user name (`rg2w`, written in the services and the code) and the
port of the page (80, in the last line of `guitarfx-web.py`, plus the `setcap` of the installation).

## Contribute

The repository is open to issues and pull requests. Before you send a change: run `bash tests/run_all.sh`, keep the text of the
page in English (translations go in `web/lang/`), and never put a password, a WiFi profile or a backup in the repository
([`07-security.md`](07-security.md#before-publishing-or-sharing-anything)).
