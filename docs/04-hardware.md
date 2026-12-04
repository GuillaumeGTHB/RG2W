# Hardware and wiring

This document describes what the **code** expects, with the prototype's wiring diagram below. Any component that is
electrically equivalent to those in the list will do. **Check the wiring with a multimeter before applying power**: a
mistake on a lithium battery is not one you get to make twice.

## Wiring diagram

![RG2W wiring diagram: Raspberry Pi Zero 2 W + WM8960 HAT, iRig UA, two XYSP-5W amplifier modules, 2×18650 battery with 2S BMS, 2S charger, MP1584 converter, INA219, RGB button, EC11 encoder, push-pull potentiometers and LED](images/schema-cablage.jpg)

*Diagram drawn by the author of the project (file: [`images/schema-cablage.jpg`](images/schema-cablage.jpg); open it full size, the text is readable).*

The red stars mark the guitar's **original components** that were kept as they are (output jack, volume and tone
potentiometers): their original connections are preserved even though they are not drawn.

What the diagram shows, in short:

- **Audio**: guitar → output jack → **iRig UA** interface → the Pi's USB data port. The headphone output (`EARPHONE`) of the
  **WM8960** HAT feeds the two **XYSP‑5W** amplifier modules and a 3.5 mm "headphones" jack on the panel.
- **Power**: 2 × 18650 in series → **2S 8.4 V BMS** → (push‑pull switch of the volume potentiometer) → **MP1584**
  converter **set to 5 V** → the Pi's power input. A **2S MRB045 charger** with a panel-mounted USB‑C socket recharges the pack,
  with its own LED.
- **Measurement**: **INA219** module on the battery line, read over I²C by the Pi (5 V on pin 2, ground on pin 6, SCL GPIO3, SDA GPIO2).
- **Amplifiers**: 5 V taken from pin 4 of the Pi; the mute pin of both modules is driven by **GPIO 22**.
- **Controls**: illuminated RGB button, status LED, EC11 encoder and the tone push‑pull potentiometer (GPIO 4); see the
  pinout below.

## The prototype during the build

<p align="center">
<a href="images/photos/rg2w-build.jpg"><img src="images/photos/rg2w-build.jpg" height="480" alt="The body of the author's guitar, seen from the back with the covers off: two small speakers, boards and wiring in the cavities, and below the body two 18650 cells in a holder"></a>
</p>

*The body of the author's guitar, opened during the build: the two small speakers, the boards and the wiring in the cavities of the body; below it, two 18650 cells in a holder, and a USB-C connector on its cable. Open the picture to see it full size.*

## Parts list

| Function | Component | Note |
|---|---|---|
| Computer | Raspberry Pi Zero 2 W | 4 cores; core 3 is reserved for audio processing (see [how it works](11-how-it-works.md)) |
| Storage | microSD card, 16 GB or more | Raspberry Pi OS Lite 64-bit (Debian 13 "Trixie") |
| Guitar input | **IK Multimedia iRig UA** USB interface | the name of the sound card (`alsa_input.usb-IK_Multimedia_iRig_UA-00…`) is written in the code; for another USB interface see [customising](08-customising.md#use-another-usb-audio-interface) |
| Audio output | I²S HAT with a **WM8960** codec (Raspberry Pi Zero + WM8960 HAT) | used with the `wm8960-soundcard` overlay; its headphone output feeds the amplifiers |
| Amplification | 2 × **XYSP‑5W** amplifier modules | powered from 5 V; their mute is driven by the Pi (anti-"pop" and headphone mode) |
| Speakers | 2 × speakers matching the amplifiers | |
| Battery measurement | **INA219** module (I²C, address `0x40`) | 0.1 Ω shunt resistor |
| Battery | 2 × **18650** in series (2S1P), 3,500 mAh each (EFEST cells on the author's guitar) | voltage range used: 6.0 V (empty) to 8.2 V (full); ≈ 21.5 Wh usable |
| Protection | **2S 8.4 V BMS** (low cut-off around 6.0 V) | **essential**: the software measures, it does not protect |
| Charging | **2S MRB045** charger + panel USB‑C socket + charge LED | |
| Pi power supply | **MP1584** DC‑DC converter set to 5 V | sized for the Pi + the two amplifiers; **set the no-load voltage before connecting the Pi** |
| Controls | 1 metal **6 V RGB** push button (momentary, built-in RGB LED); 1 **Bourns EC11** encoder with push switch; 2 **push‑pull** potentiometers (volume: power switch; tone: GPIO 4); 1 status LED, 3–6 V | pinout below |

> **Cell capacity**: the author's guitar uses two EFEST 18650 cells of 3,500 mAh, which is what the code counts
> (`CELL_MAH = 3500`). The inscription "ICR18650 1800 mAh" drawn on the cells of the diagram is a drawing mistake. Only the
> **real** capacity of your own cells matters: if it differs, correct `CELL_MAH` (see below), otherwise the percentage and
> the runtime shown will be wrong.

To use a battery pack of a different capacity, edit `CELL_MAH`, `CELLS_SERIES`, `CELLS_PARALLEL`, `V_MIN` and `V_MAX`
at the top of the "BATTERY" section of `guitarfx-web.py` (see [customising](08-customising.md#change-the-battery-pack)).

## GPIO pinout (BCM numbering)

| BCM pin | Function | Details |
|---|---|---|
| **17** | main button | to ground, internal pull‑up enabled |
| **5 / 6 / 13** | RGB LED: red / green / blue | software PWM at 200 Hz; a high level lights the colour |
| **23 / 24** | rotary encoder: A / B | internal pull‑up |
| **25** | encoder push switch | to ground, internal pull‑up enabled |
| **16** | status LED | on during startup; off when everything is fine; blinks fast (30 s) if an audio system error is detected; short flash every 5 s while a Bluetooth device is connected |
| **22** | XYSP‑5W amplifier mute | **high level = amplifiers muted**; set high as soon as the program starts |
| **4** | tone push‑pull potentiometer | high at rest, **low = pot pulled**; the other wire goes to ground (pin 9); internal pull‑up |
| 2 / 3 | I²C (INA219) | bus 1, enabled by `dtparam=i2c_arm=on` |
| 18 / 19 / 20 / 21 | I²S (WM8960) | enabled by `dtparam=i2s=on` and `dtoverlay=wm8960-soundcard` |

USB goes through the Pi's data connector (the controller is forced into "host" mode by
`dtoverlay=dwc2,dr_mode=host`).

## How the controls behave

- **Button**: 1 click = next preset; 2 clicks = previous preset; long press (≥ 1 s) = clean shutdown
  (amplifiers muted, statistics saved, LED blinking, `shutdown now`).
- **Encoder**: rotation = volume; 1 click = shows the battery level on the LED; long press (≥ 1 s) = tuner.
- **Tone push‑pull pot** (GPIO 4): pulled = amplifiers muted and "headphone" volume; released in under 2 s = starts or stops
  the recording; released after more than 2 s = sound resumes normally.
- **Volume push‑pull pot**: **hardware** power on/off switch (it is not read by the software).
- **RGB LED**: colour of the active preset. At startup, colour according to the battery level
  (red ≤ 25 %, orange ≤ 50 %, blue ≤ 75 %, green above).
- **Sleep mode** (adjustable from the page): automatic shutdown after *N* minutes without signal on the guitar input.

The page offers the same functions and more (presets, recorder, tuner, shutdown): see
[`03-web-page.md`](03-web-page.md).

## First power-up

The order below limits the damage of a wiring mistake: you check each stage with the multimeter **before** the next one
receives power. Nothing here is specific to this project; it is the usual way to bring up a lithium-powered build.

1. **Before any power**: with the multimeter in continuity (or resistance) mode, check that there is **no connection between the
   positive and the negative** of the battery wiring, of the converter input, and of the Pi power input.
2. **Cells and protection board**: measure each cell. Put in series only two cells at **about the same voltage** (the same
   charge level). Connect the protection board (BMS) as its own data sheet shows, and measure the output of the pack: it must
   be about twice the voltage of one cell (6.0 to 8.4 V).
3. **Converter alone**: connect the pack to the **input** of the MP1584 only, with **nothing** on its output. Turn the
   adjustment screw until the output reads **5.0 V**. Measure again with the pack at another charge level if you can.
4. **Polarity at the Pi**: with the converter still disconnected from the Pi, check that the wires that will reach the Pi power
   input are marked and wired the way the diagram shows (+5 V and ground).
5. **Pi alone**: with the SD card prepared ([`05-installation.md`](05-installation.md), step 1), connect the converter to the Pi. Leave
   the amplifiers, the iRig and the speakers **unplugged**. The Pi must start (its own LED blinks while it reads the card).

   > **Warning**: never connect a USB power supply to the Pi while the converter feeds it, and never the other way round.
   > Two supplies on one Pi can send current back into one of them.

6. **Install the software** (chapter [Installation](05-installation.md)). Most of it only needs the Pi and a network; the checks
   of step 8 of the installation need the WM8960 HAT and the iRig, so come back to it when they are connected.
7. **Add the other parts one by one**, switching off between steps: the WM8960 HAT; the INA219 (`i2cdetect -y 1` must then
   show `40`); the iRig; then the amplifiers **with the volume at its minimum** and the speakers.
8. **First sound**: turn the volume up slowly. If you hear a loud hum, a buzz or nothing at all, stop and read
   [`10-troubleshooting.md`](10-troubleshooting.md#no-sound).
9. **Charging**: plug the USB-C socket of the panel into a charger and check that the charge LED of the module lights up, then
   that the pack voltage goes up, in the header of the page or with the multimeter. The first time, stay near the guitar and
   feel whether the battery gets hot: it should stay at room temperature or slightly warm.

## System settings tied to the hardware

File `/boot/firmware/config.txt`, `[all]` section (the deployment script adds them if they are missing):

```
dtparam=i2s=on
dtoverlay=wm8960-soundcard
dtparam=i2c_arm=on
dtoverlay=dwc2,dr_mode=host
```

File `/boot/firmware/cmdline.txt` (a single line; append at the end, separated by a space):

```
isolcpus=3 rcu_nocbs=3
```

This reserves core 3: `mod-host` is started on it with `taskset -c 3`, undisturbed by the rest of the system.
`cmdline.txt` must remain on a **single line**; never put `systemd.run=` in it (the boot hangs).

Kernel module: `i2c-dev` (loaded by `/etc/modules-load.d/i2c-dev.conf`) so that the INA219 can be read from Python.

Real-time limits: `/etc/security/limits.d/audio.conf` gives the `audio` group real-time priority 95 and unlimited locked
memory; the `rg2w` user must belong to the `audio` group (this is the case by default for the first user of Raspberry Pi OS).
