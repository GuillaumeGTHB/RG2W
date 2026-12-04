# Frequently asked questions

Short answers, with the chapter that explains more. If your question is about something that **does not work**, go to
[`10-troubleshooting.md`](10-troubleshooting.md).

## The project

**What is RG2W?**
An electric guitar with its own effects processor, amplifiers, battery and web page, built around a Raspberry Pi Zero 2 W.
You play, and you shape the sound from your phone. See the [README](../README.md) and [`01-tour.md`](01-tour.md).

**Is it a finished product?**
No. It is **one guitar, one prototype**, shared with its code, its wiring diagram and its guides so that you can understand it,
reuse parts of it or build your own. Installing from a blank SD card with these guides has not been replayed end to end yet: if
you try, your feedback is welcome. See *Project status* in the [README](../README.md).

**Do I need a particular guitar?**
No. The diagram is the one of the author's guitar. Any electric guitar with enough room for the electronics will do; the
original output jack, volume potentiometer and tone potentiometer are kept ([`04-hardware.md`](04-hardware.md)).

**What do I need to know to build it?**
On the hardware side: soldering, measuring with a multimeter, and respect for lithium cells (a mistake there is dangerous). On the
software side: opening an SSH session and pasting commands. No programming is needed to build or use it; the code is open if you
want to change it.

**Can I use another Raspberry Pi, or another sound card?**
The code is written for the **Raspberry Pi Zero 2 W** with a **WM8960** HAT and an **iRig UA** interface. Other boards or
interfaces have not been tried; for another USB interface see [`08-customising.md`](08-customising.md#use-another-usb-audio-interface).

**What is the licence? Can I reuse it?**
The code is under the **MIT** licence: you may use, modify and share it, keeping the copyright notice. The third-party software
it uses (PipeWire, mod-host, the plugins, Flask…) keeps its own licence and is installed from its official sources. The names of
the sample presets cite guitarists and songs only as an indication of style. See *Author, licence and credits* in the
[README](../README.md). This is not legal advice.

**Is there a French version?**
The guides are in English. The page of the guitar can be switched to **French** in *Settings → General → Language*, and you
can add other languages ([`08-customising.md`](08-customising.md#add-a-language)).

## Sound

**How many plugins can I use at once?**
It depends on the plugins: the header of the page shows the processor load, and each plugin of the *Add a plugin* list has a
three-dot estimate of its load. Heavy plugins (neural amplifiers, convolution reverbs, multiband effects) use a lot of a Pi
Zero 2 W. If the sound crackles, raise the buffer size ([`02-sound.md`](02-sound.md#buffer-size-and-delay)).

**What is the delay between the string and the sound?**
It depends on the buffer size: 128, 256, 512 (the default of the delivered presets) or 1024. A smaller buffer gives a shorter
delay and asks more of the processor. The total delay has not been measured for this project.

**Can I add my own amplifiers or pedals?**
Any **LV2** plugin that you can install on the Pi can be added to the catalogue
([`08-customising.md`](08-customising.md#add-a-plugin-to-the-catalogue)). The catalogue delivered with the guitar has 94 plugins
([`02-sound.md`](02-sound.md#the-plugin-catalogue)).

**Can I use a footswitch or MIDI?**
No: the code has no MIDI or footswitch support. The controls are the RGB button, the encoder and the two push-pull
potentiometers ([`01-tour.md`](01-tour.md#the-controls)).

**What does the recording contain?**
The sound that the guitar produces: the effects chain, as it goes to the output (before the amplifiers). A dry recording of the
bare guitar is not offered. Music that you play from a phone over Bluetooth is mixed into the same output, so it should be in
the recording too.

**Where are my recordings?**
In `/home/rg2w/Audio Backup/`. Download them from the *Recordings* tab, or copy them with `scp`.

**Why does the guitar start on the same preset every time?**
It starts on the first preset of the button list. Double-click the button just after the start to go back to the one you used last
([`01-tour.md`](01-tour.md#switching-on)).

## Power

**How long does the battery last?**
The page shows an estimate of the runtime left in the *Stats* tab, computed from the measured consumption. The pack of the
prototype is 2 × 18650 cells of 3,500 mAh in series, about 21.5 Wh usable. The real duration depends on the volume and on the
plugins you use.

**Can I use a different battery?**
Yes: set the capacity and the voltages of your pack in the code ([`08-customising.md`](08-customising.md#change-the-battery-pack)). The
**protection board** is not optional: the software measures, it does not protect ([`04-hardware.md`](04-hardware.md)).

**Is it safe to just cut the power?**
No: shut the guitar down first (long press on the button), as for any Raspberry Pi
([`09-maintenance.md`](09-maintenance.md#everyday-care)).

## Network and security

**Do I need Internet access?**
Only to **install** the guitar and to update it. Once installed, the guitar works without any network: it creates its own WiFi
network, `RG2W`, which your phone joins ([`06-wifi.md`](06-wifi.md)).

**Why is the Pi on 2.4 GHz only?**
The Raspberry Pi Zero 2 W has no 5 GHz WiFi.

**How do I find the address of the guitar?**
`http://rg2w.local` if your system resolves `.local` names; the IP address is shown at the top of the page and in your
router; on the guitar's own network it is `http://192.168.4.1`.

**Is the page protected by a password?**
No, except the *Terminal* tab. Anyone who can reach the guitar on the network can change the presets and the settings. Use it on a
network you trust, and read [`07-security.md`](07-security.md).

**I forgot the terminal password.**
Over SSH: `sudo python3 tools/deploy.py --set-terminal-password` (or `--random-terminal-password`), or
`--disable-terminal` to switch the terminal off.

**I can no longer reach the guitar at all.**
Look for the `RG2W` WiFi network. If there is none, put the SD card in a computer: the file `wifi.txt` is on the boot partition
and can be edited there ([`06-wifi.md`](06-wifi.md)).

## Using and maintaining

**How do I update the software?**
`git pull`, then `sudo python3 tools/deploy.py`; your presets are not overwritten
([`09-maintenance.md`](09-maintenance.md#updating-the-software)).

**How do I go back to the original presets?**
*Settings → Backup → Presets*: *Restore factory version* works **once you have saved one** with *Save as factory*; *Delete custom
presets* removes everything you created and keeps the five delivered presets ([`09-maintenance.md`](09-maintenance.md#saving-and-restoring-presets)).

**How do I make a backup, and what do I do with it?**
*Settings → Backup → System → + Create backup*, then download it with the **⇓** button and keep it **private**: it contains your
WiFi password ([`09-maintenance.md`](09-maintenance.md#the-kinds-of-backup)).

**Why does the Pi need a user called `rg2w`?**
The name and the identifier 1000 of that user are written in the code and in the services (`/home/rg2w`, `/run/user/1000`).

**Why is `mod-host` not included?**
It is under the GPL-3.0 licence: a compiled version is not redistributed without its sources. You build it in one step of the
installation ([`05-installation.md`](05-installation.md)).

**Why does the guitar reserve a processor core?**
Core 3 is reserved (`isolcpus=3`) so that `mod-host` can process the sound without being disturbed by the rest of the system
([`04-hardware.md`](04-hardware.md#system-settings-tied-to-the-hardware)).

**What are `guitarfx` and `GuitarFX`?**
The name of the software that runs in the guitar (the services, the programs, the data folder). RG2W is the name of the
project and of the guitar.

**Where can I report a problem or ask a question?**
Open an *issue* on the repository, with the information listed in [`10-troubleshooting.md`](10-troubleshooting.md#asking-for-help),
and without any password.
