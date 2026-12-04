# A tour of the guitar

This chapter is about **playing**. It assumes that the guitar is built ([`04-hardware.md`](04-hardware.md)) and installed
([`05-installation.md`](05-installation.md)). It follows a session from the moment you switch on to the moment you switch off:
what the guitar does by itself, what each control does, what the two LEDs say, and how to reach the web page. Every
section points to the chapter that explains the details.

## Switching on

The **power switch** is the push-pull switch of the *volume* potentiometer: it sits between the battery protection board
and the 5 V converter that powers the Raspberry Pi (see [`04-hardware.md`](04-hardware.md)). Nothing in the software reads it.

What happens next, in order:

| Step | What you see or hear | What is going on |
|---|---|---|
| 1 | the **status LED** (the small LED) lights up and stays on | Raspberry Pi OS starts, then PipeWire; the `guitarfx` service runs `guitarfx-start.sh` |
| 2 | nothing | the plugin engine (`mod-host`) is started on its own processor core and the audio chain is loaded |
| 3 | the **RGB button** flashes three times | the colour is the **battery level**: red up to 25 %, orange up to 50 %, blue up to 75 %, green above |
| 4 | the RGB button stays lit in one colour | the first preset is loaded; its colour is the preset's colour (the amplifiers are muted while a preset loads) |
| 5 | the **status LED goes out** | the guitar is ready: play |

The whole sequence takes about 45 seconds. The very first start after an installation is longer (one to two minutes),
because the guitar builds its catalogue of plugins (see [`05-installation.md`](05-installation.md), step 8).

> **Note**: after a start, the guitar always begins on the **first preset of the button list** (the one with the lowest
> *order* among the presets that are reachable with the button), not on the one you were using when you switched off. To
> get your last preset back, **double-click** the button: while you have not changed preset yourself, a double click goes
> back to the preset that was active at the last shutdown. After that, a double click means *previous preset*, as usual.

## The controls

| Control | Action | Result |
|---|---|---|
| **RGB button** | one click | next preset (the guitar waits 0.6 s to be sure that it is not a double click) |
| | double click | previous preset (or, just after a start, your last preset: see the note above) |
| | long press (1 second or more) | **clean shutdown**: three red flashes, amplifiers muted, statistics saved, then the red LED blinks until the power goes off |
| **Encoder** (knob with a push switch) | turn | volume, **within the volume range of the active preset** (see [`02-sound.md`](02-sound.md)); the LED blinks **white** when you reach the minimum and **red** when you reach the maximum |
| | one short click | shows the battery level on the RGB LED (see below) |
| | long press (1 second or more) | starts or stops the **tuner** of the guitar (see below) |
| **Tone push-pull potentiometer** | pull it | amplifiers **muted**, sound to the headphones, at the headphone level |
| | push it back in less than 2 seconds | starts or stops a **recording** (see below) |
| | push it back after more than 2 seconds | the sound comes back to the amplifiers, nothing else |
| **Volume push-pull potentiometer** | pull or push | the **power switch** (hardware) |

The tone potentiometer itself, when you turn it, is the guitar's original tone control: the software does not read it.

The long press on the button and the long press on the encoder both last **one second**: keep the button pressed until the
LED flashes.

## The two LEDs

**RGB LED (in the button)**: its steady colour is the colour of the active preset. The colours used by the guitar:

| Colour | Where it is used |
|---|---|
| steady colour of the preset | normal state |
| three flashes at start-up | battery level (red, orange, blue, green as above) |
| one short flash, white | the volume reached its minimum |
| one short flash, red | the volume reached its maximum |
| three flashes after an encoder click | battery level: **red** up to 25 %, **yellow** up to 50 %, **blue** up to 75 %, **green** above |
| blinking (preset colour, pushed towards red) | **low battery**: 15 % or below, and not charging |
| three red flashes then red blinking | the guitar is shutting down |
| three violet flashes | the tone potentiometer was pulled, or released after more than two seconds; also when the tuner is left |
| three blue flashes | the tuner is starting |
| red blinking for 3 seconds | a recording is about to start |
| green blinking for 3 seconds | a recording is about to stop (press the button now to cancel and delete it) |

**Status LED (small LED)**:

| State | Meaning |
|---|---|
| on | the guitar is starting |
| off | everything is fine |
| blinks fast for 30 seconds | an audio system error was detected (the guitar tries to repair itself and writes a problem log, see [`10-troubleshooting.md`](10-troubleshooting.md)) |
| one short flash every 5 seconds | a Bluetooth device is connected |

## Choosing a sound

The guitar is delivered with five presets: **Clean** (cyan), **Chorus** (violet), **Lead** (blue), **Metal** (red) and
**Crunch** (green). The button steps through them in the order of the list. You can create as many presets as you like
from the web page, rename them, give them a colour, reorder them, and hide the ones that you want to reach only from the
page (a hidden preset is skipped by the button). What is inside each preset, and what you can change, is in
[`02-sound.md`](02-sound.md); the *Presets* and *Effects* tabs are explained step by step in [`03-web-page.md`](03-web-page.md).

## The tuner of the guitar

Long press on the encoder: the LED flashes blue three times, the effects are **removed** (you hear the plain guitar) and
the LED becomes a tuning light for the **standard tuning** (E A D G B E):

| LED | Meaning |
|---|---|
| **green** | the string is in tune (within 5 cents) |
| **red** | the string is too low: tighten it |
| **blue** | the string is too high: loosen it |
| **white** | nothing clear is heard |

Play one string at a time. A long press on the encoder leaves the tuner (three violet flashes) and brings your preset back.
The tuner of the guitar knows only the standard tuning; the **Tuner tab** of the page offers six tunings and shows the note
and the frequency ([`03-web-page.md`](03-web-page.md#6-tuner-tab)).

## Headphones

Pull the tone push-pull potentiometer: the two amplifiers are muted and the sound goes to the headphone jack of the panel,
at the **headphone level** (80 % by default, adjustable in *Settings → Audio*). Push the potentiometer back to return to the
amplifiers, at the **speaker level** (200 % by default). Both levels are explained in [`02-sound.md`](02-sound.md).

> **Note**: a quick pull-and-release (under two seconds) starts or stops a recording. To listen on headphones, **pull
> and hold** the potentiometer.

## Recording

Two ways to record the sound that the guitar produces (with the effects, before the amplifiers):

- **from the guitar**: pull the tone potentiometer and push it back **in less than two seconds**. The LED blinks red for three
  seconds, then the recording starts. Do the same to stop it: the LED blinks green for three seconds and the file is saved.
  **Pressing the RGB button during these three seconds cancels the recording and deletes the file.**
- **from the page**: the *Recordings* tab ([`03-web-page.md`](03-web-page.md#5-recordings-tab)): *Record*, a three-second
  countdown, then *Stop*.

The files are WAV files, stored in `/home/rg2w/Audio Backup/`, named `Rec_DD_MM_YY_HHhMMmSS.wav`. A limiter keeps the level
from clipping. Download them from the *Recordings* tab, or with `scp`.

> **Note**: the Raspberry Pi has no clock of its own. Without Internet access the date written in the file name may be wrong;
> the recording itself is not affected.

## The battery

- **Level**: one short click on the encoder (the three flashes described above), the battery pill at the top of the page, and
  the *Stats* tab (percentage, runtime left, consumption, voltage).
- **Low battery**: at 15 % or below (and not charging), the RGB LED blinks.
- **Charging**: plug a USB-C charger into the panel socket (the dedicated 2S charger has its own LED). The guitar detects
  charging from the direction of the current, and does not show the low-battery alert while it charges.

  > **Warning**: use only the charger of the guitar, and never charge a lithium pack without its protection board (see
  > [`04-hardware.md`](04-hardware.md)).

- **Estimates** (percentage, runtime) are computed from the voltage and the measured current; they are an estimate, not a
  gauge. If they drift (for instance after changing the cells), use *Settings → General → Reset* (battery counter,
  [`03-web-page.md`](03-web-page.md#77-reset-battery-counter)).

## Switching off

1. **Long press on the RGB button** (or *Settings → Shutdown* on the page). The LED flashes red three times, then blinks red.
2. Give it a few seconds to finish: the red blinking is the shutdown in progress.
3. Then operate the volume push-pull switch to cut the power.

Do not cut the power directly: like every Raspberry Pi, the guitar should be shut down before its power is removed, otherwise
the SD card can be damaged.

**Automatic shutdown**: in *Settings → General*, the guitar can switch itself off after 5, 10, 15 or 30 minutes **without any
sound on the guitar input**. It is disabled by default.

## Reaching the page, the network and Bluetooth

- **Home network**: from a phone or a computer on the same network, open **`http://rg2w.local`** (the name given in the
  Raspberry Pi Imager). If your system does not resolve `.local` names, use the IP address of the guitar, shown by your router.
- **No known network**: the guitar creates its own WiFi network, **`RG2W`**. Join it from your phone (the password is in
  `wifi.txt`, see [`06-wifi.md`](06-wifi.md)), then open **`http://192.168.4.1`**.
- **Bluetooth**: on your phone, pair with **RG2W** (no code). The phone then plays **through the guitar**: its music is mixed
  with your playing, which is handy to play along. A sound is played at each connection and disconnection, and the status LED
  flashes every 5 seconds while a device is connected. The volume of the incoming sound, its buffer and the two sounds are in
  *Settings → Bluetooth* ([`03-web-page.md`](03-web-page.md#719-bluetooth)).

The page has seven tabs. The header at the top always shows the address of the guitar, the active preset, the battery, the
volume, the processor load, the temperature and the Bluetooth state ([`03-web-page.md`](03-web-page.md#2-the-header)).

| Tab | What you do there |
|---|---|
| **Effects** | edit the chain of plugins of the active preset: knobs, order, bypass, add or remove a plugin, volume range, buffer size |
| **Presets** | load, create, rename, recolour, reorder, hide or delete presets |
| **Recordings** | record, listen, download, delete |
| **Tuner** | tune each string, in six tunings |
| **Settings** | language and theme, audio levels, WiFi, Bluetooth, backups, logs, shutdown |
| **Terminal** | type commands on the guitar (disabled until you set a password, see [`07-security.md`](07-security.md)) |
| **Stats** | runtime left, consumption, voltage, sessions |

## A first session in ten steps

1. Switch the guitar on and wait for the status LED to go out (about 45 seconds).
2. Play: turn the encoder to set the volume.
3. Click the button to hear the next preset; double-click to come back.
4. Click the encoder once to read the battery level on the LED.
5. Join your home network or the `RG2W` network and open the page.
6. Open the *Effects* tab and turn a knob while you play.
7. Press *Save* to keep the change (or *Cancel* to forget it).
8. Open the *Tuner* tab, press *Start* and tune a string.
9. Pair your phone with *RG2W* and play a backing track from it.
10. Long press on the button to shut the guitar down.

## Where to go next

| You want to | Read |
|---|---|
| understand each plugin and preset | [`02-sound.md`](02-sound.md) |
| learn every button of the page | [`03-web-page.md`](03-web-page.md) |
| change something (a preset by hand, a language, a pin, another interface) | [`08-customising.md`](08-customising.md) |
| keep it healthy (update, backups, logs) | [`09-maintenance.md`](09-maintenance.md) |
| fix a problem | [`10-troubleshooting.md`](10-troubleshooting.md) and [`13-faq.md`](13-faq.md) |
