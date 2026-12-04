# The RG2W guide

Everything about the guitar, in one place: how it is used, how it is built, how it is installed, how it works inside, what to do
when something goes wrong.

The guides are **numbered in the order to read them**: read them one after the other, or pick the one you need. The numbers
are also the **chapter numbers of the PDF edition** (`RG2W-Guide.pdf`, attached to each release). The introduction of the book is
[RG2W at a glance](../README.md), the README at the root of the repository.

## Where to start

| You want to… | Read |
|---|---|
| **understand what the guitar does**, and play it | [01 · A tour of the guitar](01-tour.md), then [02 · The sound](02-sound.md) |
| **know every button of the web page** | [03 · The web page, tab by tab](03-web-page.md) |
| **build it** | [04 · Hardware and wiring](04-hardware.md), then [05 · Installation](05-installation.md) |
| **connect it to your WiFi** | [06 · WiFi](06-wifi.md) |
| **play along with your phone** (Bluetooth) | [01 · A tour of the guitar](01-tour.md#reaching-the-page-the-network-and-bluetooth) |
| **change something**: a preset, a plugin, a pin, the battery pack | [08 · Customising](08-customising.md) |
| **keep it healthy**: update, back up, read the logs | [09 · Maintenance](09-maintenance.md) |
| **fix a problem** | [10 · Troubleshooting](10-troubleshooting.md) |
| **look for a command** | [14 · Command cheat sheet](14-cheatsheet.md) |
| **understand a word** | [15 · Glossary](15-glossary.md) |
| **know what a file is for** | [16 · The files of the project](16-files.md) |
| **read the code** | [11 · How it works](11-how-it-works.md), then [12 · The HTTP API](12-api.md) |
| **share or publish your guitar safely** | [07 · Security and privacy](07-security.md) |
| **ask a quick question** | [13 · Frequently asked questions](13-faq.md) |

## The guides, in reading order

| | Guide | What it covers |
|---|---|---|
| **Part&nbsp;1** | **Meet the guitar** | what the guitar is, what it does, how to play it and how to shape its sound |
| 01 | [A tour of the guitar](01-tour.md) | switch on, play, change the sound: the whole guitar in one sitting |
| 02 | [The sound](02-sound.md) | how the sound is built, what the presets and the plugins are, how to build your own |
| 03 | [The web page, tab by tab](03-web-page.md) | every tab and every button, with a screenshot for each step |
| **Part&nbsp;2** | **Build the guitar** | the parts and the wiring, the software, the network and its security; follow these in order |
| 04 | [Hardware and wiring](04-hardware.md) | parts, wiring diagram, pinout and the first power-up |
| 05 | [Installation](05-installation.md) | from a blank SD card to a working guitar, step by step |
| 06 | [WiFi](06-wifi.md) | how the guitar joins your network, or creates its own |
| 07 | [Security and privacy](07-security.md) | what the guitar protects, what it does not, and what to check before sharing anything |
| **Part&nbsp;3** | **Live with the guitar** | change the sound and the settings, keep the guitar healthy, fix what goes wrong |
| 08 | [Customising](08-customising.md) | edit presets, add plugins, change a pin, the battery pack or the language |
| 09 | [Maintenance](09-maintenance.md) | update the guitar, back it up, read its logs |
| 10 | [Troubleshooting](10-troubleshooting.md) | symptoms, causes and fixes |
| **Part&nbsp;4** | **Inside the guitar** | for those who want to read, check or change the code |
| 11 | [How it works](11-how-it-works.md) | the programs, the start-up and the audio chain |
| 12 | [The HTTP API](12-api.md) | every route of the web server |
| **Part&nbsp;5** | **Reference** | quick answers, every command, the words and the files of the project |
| 13 | [Frequently asked questions](13-faq.md) | short answers to the usual questions |
| 14 | [Command cheat sheet](14-cheatsheet.md) | every command of the guide, in one place |
| 15 | [Glossary](15-glossary.md) | the words of the project |
| 16 | [The files of the project](16-files.md) | what each file is for, and where it ends up |

## Conventions

- `commands in this font` are typed on the Raspberry Pi over SSH ([SSH in two minutes](05-installation.md#ssh-in-two-minutes)),
  unless a chapter says otherwise.
- **Settings → Backup → System** means: open the *Settings* tab of the page, then the *Backup* section, then *System*.
- *A note* marks something to know; a **Warning** marks something that can damage the hardware, lose data or expose a secret.
- The project is **one prototype**. Whatever has been tested on the real guitar is said so; whatever has not been is said too.

## The PDF edition

This guide is also published as **a single PDF**, with a table of contents, page numbers and bookmarks. It is attached to each
release on GitHub as a file of its own (`RG2W-Guide.pdf`): you do not have to download the zip to read it. The release zip holds
the same PDF, with the software. The script that builds it from these files is in [`book/`](book/README.md).
