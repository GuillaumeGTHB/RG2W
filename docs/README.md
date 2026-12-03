# The RG2W guide

Everything about the guitar, in one place: how it is used, how it is built, how it is installed, how it works inside, what to do
when something goes wrong. The chapters can be read one after the other, or one at a time.

## Where to start

| You want to… | Read |
|---|---|
| **understand what the guitar does**, and play it | [A tour of the guitar](tour.md), then [The sound](sound.md) |
| **know every button of the web page** | [The web page, tab by tab](web-interface.md) |
| **build it** | [Hardware and wiring](hardware.md), then [Installation](installation.md) |
| **connect it to your WiFi** | [WiFi](wifi.md) |
| **play along with your phone** (Bluetooth) | [A tour of the guitar](tour.md#reaching-the-page-the-network-and-bluetooth) |
| **change something**: a preset, a plugin, a pin, the battery pack | [Customising](customising.md) |
| **keep it healthy**: update, back up, read the logs | [Maintenance](maintenance.md) |
| **fix a problem** | [Troubleshooting](troubleshooting.md) |
| **look for a command** | [Command cheat sheet](cheatsheet.md) |
| **understand a word** | [Glossary](glossary.md) |
| **know what a file is for** | [The files of the project](files.md) |
| **read the code** | [How it works](how-it-works.md), then [The HTTP API](api.md) |
| **share or publish your guitar safely** | [Security and privacy](security.md) |
| **ask a quick question** | [Frequently asked questions](faq.md) |

## Reading order of the book

1. **Using the guitar**: [A tour of the guitar](tour.md), [The sound](sound.md), [The web page](web-interface.md)
2. **Building the guitar**: [Hardware and wiring](hardware.md), [Installation](installation.md),
   [WiFi](wifi.md), [Security and privacy](security.md)
3. **Living with the guitar**: [Customising](customising.md), [Maintenance](maintenance.md),
   [Troubleshooting](troubleshooting.md)
4. **Inside the guitar**: [How it works](how-it-works.md), [The HTTP API](api.md)
5. **Reference**: [Frequently asked questions](faq.md), [Command cheat sheet](cheatsheet.md), [Glossary](glossary.md),
   [The files of the project](files.md)

## Conventions

- `commands in this font` are typed on the Raspberry Pi over SSH ([SSH in two minutes](installation.md#ssh-in-two-minutes)),
  unless a chapter says otherwise.
- **Settings → Backup → System** means: open the *Settings* tab of the page, then the *Backup* section, then *System*.
- *A note* marks something to know; a **Warning** marks something that can damage the hardware, lose data or expose a secret.
- The project is **one prototype**. Whatever has been tested on the real guitar is said so; whatever has not been is said too.

## The PDF edition

This guide is also published as **a single PDF**, with a table of contents, page numbers and bookmarks. It is in the release zip
(`RG2W-Guide.pdf`). The script that builds it from these files is in [`book/`](book/README.md).
