# RG2W — a smart electric guitar built on a Raspberry Pi Zero 2 W

> An electric guitar with its own **multi-effects processor, amplifiers, battery and web page**. Switch it on, play, and shape
> the sound from your phone: no computer, no pedalboard.

<p align="center">
<a href="docs/images/photos/rg2w-front.jpg"><img src="docs/images/photos/rg2w-front.jpg" width="22%" alt="The RG2W guitar on its stand, seen from the front: a black electric guitar with a small blue light ring on the body"></a>
<a href="docs/images/photos/rg2w-inside.jpg"><img src="docs/images/photos/rg2w-inside.jpg" width="40%" alt="The back of the guitar with its covers off: two small speakers, and boards and wiring in the cavities of the body"></a>
<a href="docs/images/photos/rg2w-side.jpg"><img src="docs/images/photos/rg2w-side.jpg" width="34%" alt="The lower edge of the guitar: a USB-C charging socket with a cable plugged in, the jack socket and the RG2W plate"></a>
</p>

*From the front, an ordinary electric guitar. The electronics are in the back of the body, with two small speakers; on the lower edge, the USB-C socket that charges it, the jack socket and the RG2W plate.*

<!-- videos:start -->



https://github.com/user-attachments/assets/432e971f-b276-42d7-a189-15433611baeb



https://github.com/user-attachments/assets/c0cf70bb-756c-45c9-873b-7d38b957bd2e



https://github.com/user-attachments/assets/83556681-98ae-400c-8df8-abea9b31a792



https://github.com/user-attachments/assets/bb3f1c7c-6759-43a1-9247-0611d40552e2



https://github.com/user-attachments/assets/4f98ffc9-b7de-41c3-b8c6-d40e8d78dec5



**Hear it.** Five short clips of the guitar being played, each with one of its presets. **Click a picture to play the clip with its sound** (it opens in your browser's video player).

| Clean | Chorus | Chorus | Disto | Disto |
|:-:|:-:|:-:|:-:|:-:|
| <a href="docs/videos/clean-her.mp4?raw=true"><img src="docs/videos/clean-her.webp" width="150" alt="Play the video: the Clean preset, Her by The American Dawn"></a> | <a href="docs/videos/chorus-toxicity.mp4?raw=true"><img src="docs/videos/chorus-toxicity.webp" width="150" alt="Play the video: the Chorus preset, Toxicity by System of a Down"></a> | <a href="docs/videos/chorus-when-the-smoke-is-going-down.mp4?raw=true"><img src="docs/videos/chorus-when-the-smoke-is-going-down.webp" width="150" alt="Play the video: the Chorus preset, When the Smoke Is Going Down by Scorpions"></a> | <a href="docs/videos/disto-nothing-else-matters.mp4?raw=true"><img src="docs/videos/disto-nothing-else-matters.webp" width="150" alt="Play the video: the Disto preset, Nothing Else Matters by Metallica"></a> | <a href="docs/videos/disto-altitudes.mp4?raw=true"><img src="docs/videos/disto-altitudes.webp" width="150" alt="Play the video: the Disto preset, Altitudes by Jason Becker"></a> |
| Her<br>*The American Dawn* | Toxicity<br>*SOAD* | When the Smoke Is Going Down<br>*Scorpions* | Nothing Else Matters<br>*Metallica* | Altitudes<br>*Jason Becker* |

<!-- videos:end -->

A Raspberry Pi Zero 2 W inside the body of an electric guitar runs PipeWire and [mod-host](https://github.com/mod-audio/mod-host)
with LV2 plugins (Guitarix, Calf, ToobAmp, Zam…): a chain of effects and amplifier simulations that you edit live. The
guitar plays through two small amplifiers (WM8960 codec) and is played and controlled with a button, a rotary encoder and
push-pull pots. Everything else is done from a **web page served by the guitar itself**: effect chain, presets, tuner,
recorder, battery statistics, WiFi. When no known network is in range, the guitar creates its own WiFi access point, so that
it can always be reached.

It is a one-guitar DIY project, shared with its code, its wiring diagram, its installation guide and its tests, so that you
can understand it, reuse parts of it or build your own.
It is **one prototype**: open *Project status* below before you start. Everything the guitar and its page can do is listed in *What it does*.

```
Guitar ─ iRig UA (USB) ─▶ PipeWire ─▶ mod-host (LV2 plugin chain) ─▶ WM8960 ─▶ 2 × XYSP-5W amp ─▶ speakers
                                        ▲
                      web page (Flask, port 80)  ◀── phone / PC (home WiFi or the RG2W access point)
                      GPIO daemon (button, encoder, pot, LEDs)
```

<img src="docs/images/web/pg-00-overview.png" width="880" alt="The seven tabs of the guitar's web page on a phone: Effects, Presets, Recordings, Tuner, Settings, Terminal and Stats">

*The web page served by the guitar, on a phone (seven tabs, above) and on a computer (the Effects tab, below). [Every button is explained, step by step, with screenshots →](docs/03-web-page.md)*

<details>
<summary>The Effects tab on a computer</summary>

<img src="docs/images/web/pg-effects-pc.png" width="880" alt="The Effects tab of the guitar's web page on a computer screen (1920 x 1200 pixels)">

</details>

<details>
<summary><h2>Start here</h2></summary>

**Prefer a book?** The whole guide is a single PDF, with a table of contents, page numbers and bookmarks:
[download the latest release](https://github.com/GuillaumeGTHB/RG2W-The-Open-Source-Guitar/releases/latest), unzip it and open `RG2W-Guide.pdf`.

**Prefer to read it here?** The guides are in [`docs/`](docs/), **numbered in the order to read them**.

**What do you want to do?** (The numbers are those of the guides, and the chapter numbers of the PDF.)

| You want to… | Read |
|---|---|
| **play the guitar and use its web page** | [01 · A tour of the guitar](docs/01-tour.md), then [02 · The sound](docs/02-sound.md) and [03 · The web page, tab by tab](docs/03-web-page.md) |
| **build your own** | [04 · Hardware and wiring](docs/04-hardware.md), then [05 · Installation](docs/05-installation.md), [06 · WiFi](docs/06-wifi.md) and [07 · Security](docs/07-security.md) |
| **change something** (a preset, a plugin, a pin, the battery) **or keep it healthy** | [08 · Customising](docs/08-customising.md) and [09 · Maintenance](docs/09-maintenance.md) |
| **fix a problem** | [10 · Troubleshooting](docs/10-troubleshooting.md), then [13 · Frequently asked questions](docs/13-faq.md) |
| **understand the code** | [11 · How it works](docs/11-how-it-works.md) and [12 · The HTTP API](docs/12-api.md) |
| **look something up** (a command, a word, a file) | [14 · Command cheat sheet](docs/14-cheatsheet.md), [15 · Glossary](docs/15-glossary.md) and [16 · The files of the project](docs/16-files.md) |

</details>

<details>
<summary><h2>Wiring diagram</h2></summary>

[![RG2W wiring diagram](docs/images/schema-cablage.jpg)](docs/images/schema-cablage.jpg)

*Diagram drawn by the author. Details, parts list and GPIO pinout: [`docs/04-hardware.md`](docs/04-hardware.md).*

</details>

<details>
<summary><h2>What it does</h2></summary>

**On the guitar**, with no phone and no computer:

| | |
|---|---|
| **Sound** | a live chain of LV2 plugins (noise gate, compressor, overdrive, amplifier simulations, chorus, delay, reverb…); five presets are delivered, each with its own colour |
| **Presets** | the RGB button steps through them: one click for the next, a double click for the previous one; the LED shows the colour of the active preset |
| **Volume** | the encoder, within the volume range of the active preset; the LED flashes white at the minimum and red at the maximum |
| **Built-in tuner** | a long press on the encoder turns the LED into a tuning light (green: in tune, red: too low, blue: too high) |
| **Mute and headphones** | pull the tone push-pull pot: the two amplifiers are muted and the sound goes to the headphone jack, at its own level |
| **Recording** | push the tone pot back quickly: a three-second countdown on the LED, then the processed sound is recorded to a WAV file; the RGB button cancels it |
| **Bluetooth** | the guitar shows up as an "RG2W" speaker: play along with a track streamed from your phone; a sound and a flash of the status LED tell when a device connects |
| **Battery** | 2 × 18650 (3,500 mAh each) in series, charged through a USB-C socket on the guitar; the level is shown on the LED (one click on the encoder), with a low-battery warning |
| **Shutdown** | a long press on the RGB button shuts the guitar down cleanly; an optional automatic shutdown after 5, 10, 15 or 30 minutes of silence |
| **Status LED** | on while the guitar starts, blinking fast on an audio error, a short flash every five seconds while a Bluetooth device is connected |
| **Speakers** | two small amplifiers and speakers in the body, a headphone jack and the charging socket on the panel |

**On the web page and the server** (`http://rg2w.local`, or `http://192.168.4.1` on the guitar's own WiFi), made for a phone:

| | |
|---|---|
| **Effects** | edit the chain live: knobs, bypass, reorder, add or remove plugins (a catalogue by category, with a processor-load indicator), volume range of the preset, buffer size; save or cancel |
| **Presets** | load, create, rename, recolour, reorder, hide from the button, delete |
| **Recordings** | record with a countdown and a timer, listen, download, delete |
| **Tuner** | six tunings (Standard, Drop D, Open G, DADGAD, Open D, Half step down): the note, the frequency and a meter |
| **Stats** | runtime left, consumption, voltage, current, the current session and the history of sessions |
| **Settings** | language (French provided) and light or dark theme, audio levels, WiFi network, Bluetooth, backups (system and presets), logs, shutdown and restart |
| **Terminal** | type commands on the guitar; protected by a password, disabled until you set one, see [`docs/07-security.md`](docs/07-security.md) |
| **Header** | always shows the address of the guitar, the active preset, the battery, the volume, the processor load, the temperature and the Bluetooth state |
| **Network** | joins the network chosen in `wifi.txt`, otherwise creates its own `RG2W` access point so that you can always reach it |
| **Repair** | if the audio system fails, the guitar tries to repair itself and writes a problem log that you can read from the page |
| **HTTP API** | every action of the page is a documented route ([12 · The HTTP API](docs/12-api.md)) |

Each of these is explained in [01 · A tour of the guitar](docs/01-tour.md) (the guitar) and [03 · The web page, tab by tab](docs/03-web-page.md) (the page).

</details>

<details>
<summary><h2>The web page</h2></summary>

Open `http://rg2w.local` (or `http://192.168.4.1` on the guitar's own WiFi) from a phone or a computer.
[`docs/03-web-page.md`](docs/03-web-page.md) shows **each tab as a whole page, on a phone (1080 x 1920) and on a computer (1920 x 1200)**, then explains **every button, step by
step, with one screenshot per step** (the red frame marks the zone being explained):

| Tab | What you do there |
|---|---|
| [Effects](docs/03-web-page.md#3-effects-tab) | edit the chain of plugins: knobs, order, bypass, add or remove a plugin, volume range, buffer size |
| [Presets](docs/03-web-page.md#4-presets-tab) | load, rename, recolour, reorder, hide or delete the presets the guitar's button steps through |
| [Recordings](docs/03-web-page.md#5-recordings-tab) | record the processed sound, listen, download, delete |
| [Tuner](docs/03-web-page.md#6-tuner-tab) | tune each string, in six tunings |
| [Settings](docs/03-web-page.md#7-settings-tab) | language and theme, audio levels, WiFi, Bluetooth, backups, logs, shutdown |
| [Terminal](docs/03-web-page.md#8-terminal-tab) | type commands on the guitar (disabled until you set a password) |
| [Stats](docs/03-web-page.md#9-stats-tab) | runtime left, consumption, voltage, sessions |

The step-by-step screenshots look like this:

| Effects: knobs of a plugin | Presets: order, colour, hide | Tuner: string in tune |
|---|---|---|
| <img src="docs/images/web/fx-03-params.png" width="250" alt="The knobs of an amplifier plugin in the Effects tab"> | <img src="docs/images/web/pr-01-list.png" width="250" alt="The list of presets in the Presets tab"> | <img src="docs/images/web/tn-07-intune.png" width="250" alt="The tuner showing a string in tune"> |

</details>

<details>
<summary><h2>Project status — please read before you start</h2></summary>

- The code in this repository is **the code running in the guitar** (one guitar, one prototype). Two changes were made
  while preparing this repository: the web terminal password (it used to be hard-coded) and the WiFi page (the server no
  longer sends the WiFi password to the page). They are covered by the automated tests and were installed on the author's
  guitar on 3 December 2026; they have had little real-world use so far. See [`docs/07-security.md`](docs/07-security.md).
- The automated tests (over 2,400 checks) run on a PC with fake hardware: they prove the logic of the code, **not** the
  electrical or audio behaviour. See [`tests/`](tests/) and the *Tests* section below.
- **Installing from a blank SD card with this repository has not been replayed end to end yet**: the deployment script is
  tested on a fake file system, and the procedure ([`docs/05-installation.md`](docs/05-installation.md)) reuses the steps that were
  used to build the guitar, but nobody has followed it from scratch. If you do, your feedback is very welcome (issues
  are open).
- `mod-host` is **not** shipped as a binary: you build it (GPL-3.0), see the guide.
- The web page has **no authentication**, except for the terminal: use it on a network you trust. Read
  [`docs/07-security.md`](docs/07-security.md).

</details>

<details>
<summary><h2>Quick install</h2></summary>

The full procedure, with every step explained, is [05 · Installation](docs/05-installation.md); the parts and the wiring come first ([04 · Hardware and wiring](docs/04-hardware.md)).

In short, once the base system is ready (Raspberry Pi OS Lite 64-bit, user `rg2w`):

```bash
git clone https://github.com/GuillaumeGTHB/RG2W-The-Open-Source-Guitar.git RG2W
cd RG2W
sudo python3 tools/deploy.py --dry-run          # shows what would be copied, changes nothing
sudo python3 tools/deploy.py --first-install    # copies the files, sets up the system, enables the services
sudo python3 tools/deploy.py --random-terminal-password   # (optional) enables the web terminal
sudo reboot
```

To update later: `git pull && sudo python3 tools/deploy.py` (your presets and settings are not overwritten).

</details>

<details>
<summary><h2>Repository layout</h2></summary>

| Folder | What is in it | Do you need it? |
|---|---|---|
| [`docs/`](docs/) | the guides, numbered in reading order (the map is [`docs/README.md`](docs/README.md)), with their pictures, the photos and the videos | to read |
| [`src/`](src/) | **the software**: a mirror of the guitar's file system (`src/usr/local/bin` → `/usr/local/bin`, and so on) | to build the guitar |
| [`tools/`](tools/) | `deploy.py` copies `src/` onto the guitar and sets it up; `i18n_audit.py` checks the translation | to build the guitar |
| [`examples/`](examples/) | a sample `wifi.txt` and six sample presets (nothing in it is installed by default) | optional |
| [`extras/`](extras/nm-overlay/README.md) | an optional protection of the WiFi profiles against power cuts | optional |
| [`tests/`](tests/) | the automated tests (`run_all.sh`) | only to check the code |

What each file is for, and where it ends up on the guitar: [16 · The files of the project](docs/16-files.md).

</details>

<details>
<summary><h2>Tests</h2></summary>

```bash
sudo apt install python3-flask python3-pip     # or: pip install flask
pip install playwright && playwright install chromium   # only for the browser tests
bash tests/run_all.sh            # everything (about 1 minute)
bash tests/run_all.sh --quick    # without the real-time GPIO and browser tests (a few seconds)
```

What is checked: the deployment script on a fake file system (`test_deploy.py`), the web server route by route
(`test_web.py`), the WiFi supervisor against a fake NetworkManager (`test_wifi.py`), the GPIO daemon with fake button,
encoder and pot (`test_gpio.py`), the page in a real browser (`test_ui.py`), and the repository content: presets,
scripts, services, translations, documentation links, absence of personal data (`test_content.py`). None of these
tests touches the network or the system of the machine running them.

</details>

<details>
<summary><h2>Author, licence and credits</h2></summary>

Created by **Guillaume HAOUY**. Code under the **MIT** licence (see [`LICENSE`](LICENSE)). Third-party software
(PipeWire, mod-host, the Guitarix / Calf / ToobAmp / Zam LV2 plugins, Flask, etc.) keeps its own licence; it is installed
from its official sources and is not redistributed here, with one exception:
`src/home/rg2w/.config/wireplumber/scripts/monitors/bluez.lua` is a modified copy of a WirePlumber script (MIT,
© Collabora, the original header is kept). The Bluetooth notification sounds in this repository are plain synthesized
tones created for the project.

The names of the sample presets (`examples/presets/`) cite guitarists and songs as a mere indication of style: the
presets reproduce no recording, and no sheet music is included. The videos of the introduction show the author playing short
passages of the songs named under them.

</details>
