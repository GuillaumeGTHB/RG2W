# RG2W — a smart electric guitar built on a Raspberry Pi Zero 2 W

> An electric guitar with its own **multi-effects processor, amplifiers, battery and web page**. Switch it on, play, and shape
> the sound from your phone: no computer, no pedalboard.

<p align="center">
<a href="docs/images/photos/rg2w-front.jpg"><img src="docs/images/photos/rg2w-front.jpg" width="22%" alt="The RG2W guitar on its stand, seen from the front: a black electric guitar with a small blue light ring on the body"></a>
<a href="docs/images/photos/rg2w-inside.jpg"><img src="docs/images/photos/rg2w-inside.jpg" width="40%" alt="The back of the guitar with its covers off: two small speakers, and boards and wiring in the cavities of the body"></a>
<a href="docs/images/photos/rg2w-side.jpg"><img src="docs/images/photos/rg2w-side.jpg" width="34%" alt="The lower edge of the guitar: a USB-C charging socket with a cable plugged in, the jack socket and the RG2W plate"></a>
</p>

*From the front, an ordinary electric guitar. The electronics are in the back of the body, with two small speakers; on the lower edge, the USB-C socket that charges it, the jack socket and the RG2W plate.*

A Raspberry Pi Zero 2 W inside the body of an electric guitar runs PipeWire and [mod-host](https://github.com/mod-audio/mod-host)
with LV2 plugins (Guitarix, Calf, ToobAmp, Zam…): a chain of effects and amplifier simulations that you edit live. The
guitar plays through two small amplifiers (WM8960 codec) and is played and controlled with a button, a rotary encoder and
push-pull pots. Everything else is done from a **web page served by the guitar itself**: effect chain, presets, tuner,
recorder, battery statistics, WiFi. When no known network is in range, the guitar creates its own WiFi access point, so that
it can always be reached.

It is a one-guitar DIY project, shared with its code, its wiring diagram, its installation guide and its tests, so that you
can understand it, reuse parts of it or build your own.
It is **one prototype**: open *Project status* below before you start. Everything the guitar and its page can do is listed in *What it does*.

<!-- videos:start -->

<table>
<tr>
<td align="center" valign="bottom" width="20%"><video src="https://github.com/user-attachments/assets/c94adc58-d4fe-4f63-8bb2-a3e6626f220d" width="160" controls playsinline></video><br><b>Clean</b></td>
<td align="center" valign="bottom" width="20%"><video src="https://github.com/user-attachments/assets/68f39693-abe8-479b-a9dd-86fbc4cead30" width="160" controls playsinline></video><br><b>Chorus</b></td>
<td align="center" valign="bottom" width="20%"><video src="https://github.com/user-attachments/assets/461e6564-d42c-4840-9b84-147ced2b16b1" width="160" controls playsinline></video><br><b>Chorus</b></td>
<td align="center" valign="bottom" width="20%"><video src="https://github.com/user-attachments/assets/8fba0020-7ab4-4d6e-96bf-8b2a6aa17ea7" width="160" controls playsinline></video><br><b>Disto</b></td>
<td align="center" valign="bottom" width="20%"><video src="https://github.com/user-attachments/assets/190dc3cd-04b7-41c9-b4be-faba905f29e6" width="160" controls playsinline></video><br><b>Disto</b></td>
</tr>
</table>

<!-- videos:end -->

<img src="docs/images/web/pg-00-overview.png" width="880" alt="The seven tabs of the guitar's web page on a phone: Effects, Presets, Recordings, Tuner, Settings, Terminal and Stats">

*The web page served by the guitar, on a phone (seven tabs, above) and on a computer (the Effects tab, below). [Every button is explained, step by step, with screenshots →](docs/03-web-page.md)*

<details>
<summary>The Effects tab on a computer</summary>

<img src="docs/images/web/pg-effects-pc.png" width="880" alt="The Effects tab of the guitar's web page on a computer screen (1920 x 1200 pixels)">

</details>

<details>
<summary><h2>Start here</h2></summary>

**Prefer a book?** The whole guide is a single PDF, with a table of contents, page numbers and bookmarks:
[download `RG2W-Guide.pdf`](https://github.com/GuillaumeGTHB/RG2W-The-Open-Source-Guitar/releases/latest/download/RG2W-Guide.pdf). It is attached to each [release](https://github.com/GuillaumeGTHB/RG2W-The-Open-Source-Guitar/releases/latest) as a file of its own, so you do **not** have to download or unzip the zip (`RG2W-<version>.zip`, the whole project for an installation without git).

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

The path of the sound, and what controls it:

```
Guitar ─ iRig UA (USB) ─▶ PipeWire ─▶ mod-host (LV2 plugin chain) ─▶ WM8960 ─▶ 2 × XYSP-5W amp ─▶ speakers
                                        ▲
                      web page (Flask, port 80)  ◀── phone / PC (home WiFi or the RG2W access point)
                      GPIO daemon (button, encoder, pot, LEDs)
```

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

Created by **Guillaume HAOUY**, who designed the guitar, built it and tried every part of it on the real instrument, over about
six months, from May to December 2026. Code under the **MIT** licence (see [`LICENSE`](LICENSE)). Third-party software
(PipeWire, mod-host, the Guitarix / Calf / ToobAmp / Zam LV2 plugins, Flask, etc.) keeps its own licence; it is installed
from its official sources and is not redistributed here, with one exception:
`src/home/rg2w/.config/wireplumber/scripts/monitors/bluez.lua` is a modified copy of a WirePlumber script (MIT,
© Collabora, the original header is kept). The Bluetooth notification sounds in this repository are plain synthesized
tones created for the project.

The names of the sample presets (`examples/presets/`) cite guitarists and songs as a mere indication of style: the
presets reproduce no recording, and no sheet music is included. The videos of the introduction show the author playing short
passages of well-known songs, one with each of the presets *Clean*, *Chorus* and *Disto*.

### Built with Claude

The author did not work alone: the project was built in conversation with **Claude**, the AI assistant of Anthropic, who did a
large part of the work. The software of the guitar and of its web page, the tests, the installation tool, the documentation and
this guide were written with Claude, from the author's ideas and requirements, then tried on the real guitar. On 4 December 2026
the conversation held **17,590 messages** (8,784 from the author and 8,806 from Claude). He began with **Claude Sonnet 4.5** and
finished with **Claude Sonnet 5.5** at its *Extra* effort level, a much more capable model: on a comparable task, he reckons
that one day of work with it takes the project about as far as a week with Sonnet 4.5. Claude is credited here as a
contributor to the project.

### Claude in numbers

| | |
|---|---|
| **Period** | 31 May to 4 December 2026: 187 days, 82 of them with work |
| **Messages** | 17,590 (8,784 from the author, 8,806 from Claude) |
| **Active time** | about 140 hours (a pause of up to 30 minutes counts as work), in 176 sessions |
| **Text exchanged** | the author's messages: 3.7 million characters. Claude's replies: 8.0 million, plus 1.3 million of reasoning and 3.4 million of commands. About 4.3 to 4.9 million tokens of text (estimate) |
| **Claude's tools** | 3,111 calls: about 2,100 shell commands, 226 file reads, 108 web searches |
| **Files sent by the author** | 390 (screenshots, photos, backups, plugin models, PDFs) and 99 long texts pasted |
| **The last two days** | 3 and 4 December, the repository and this guide: about 9.5 hours of active work, about 430 million tokens processed (mostly the conversation read again at each step), about 14,400 lines added and 2,000 removed by Claude's editing tools |
| **Approximate cost** | about 135 euros: 22 euros a month for the 187 days of the project |

*Counted on 4 December 2026 from the data export of the author's Claude account, which holds the whole project. Tokens are estimated
from the text (3.5 to 4 characters per token); the export gives neither the tokens billed nor the model of each message. The cost is
the monthly subscription, not a price per token.*

</details>
