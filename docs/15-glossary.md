# Glossary

The words of this project, in alphabetical order.

| Term | Meaning |
|---|---|
| **18650** | a cylindrical lithium-ion cell (18 mm × 65 mm). The guitar uses two, in series. |
| **2S1P** | two cells in series, one string in parallel: the voltages add, the capacity stays that of one cell. The pack of the guitar works between 6.0 V (empty) and 8.2 V (full). |
| **A2DP** | the Bluetooth profile that streams stereo music. The guitar behaves as a Bluetooth **speaker**: the phone plays through it. |
| **access point** | a WiFi network created by a device. When the guitar finds no known network it creates the access point `RG2W` (address `192.168.4.1`). |
| **ALSA** | the sound layer of the Linux kernel. The sound card of the HAT (`wm8960soundcard`) and the USB interface go through it. |
| **amplifier model** | a plugin that imitates the sound of a guitar amplifier (a preamp, a tone stack, a power stage). |
| **aubio** | a library for analysing sound, used here to detect the pitch for the tuners. |
| **BCM numbering** | the numbering of the Raspberry Pi pins used by the code (GPIO 17, GPIO 22…), as opposed to the position of the pin on the connector. |
| **BMS** | *battery management system*: the **protection board** of the pack. It cuts the battery when it is empty (about 6.0 V) and stops the charge when it is full (8.4 V). Essential: the software only measures. |
| **buffer** | the number of audio samples that the system handles at once (see *quantum*). Small = short delay, demanding; large = stable, longer delay. |
| **cabinet simulator** | a plugin that imitates the speaker and its box, placed after an amplifier model. |
| **cent** | one hundredth of a semitone. A string within 5 cents is in tune for the tuner. |
| **chain** | the ordered list of plugins that the sound goes through. |
| **codec** | a chip that converts digital audio to analogue and back. The **WM8960** is the codec of the guitar. |
| **coulomb counting** | estimating the charge left in a battery by adding up the current that flows in and out of it. |
| **DC-DC converter** | a circuit that changes a voltage. The **MP1584** turns the 6 to 8.4 V of the battery into the 5 V that the Pi needs. |
| **encoder** | a knob that turns endlessly and sends pulses. On the guitar it sets the volume; its push switch gives the battery level and the tuner. |
| **Flask** | the Python web framework used by the web server of the guitar. |
| **GPIO** | *general purpose input/output*: the pins of the Raspberry Pi that the program reads (button, encoder) or drives (LEDs, mute). |
| **Guitarix, Calf, Zam, ToobAmp, MDA** | the families of LV2 plugins in the catalogue ([`02-sound.md`](02-sound.md#the-plugin-catalogue)). |
| **HAT** | *hardware attached on top*: a board that plugs onto the pins of the Pi. Here, the audio HAT with the WM8960. |
| **hostname** | the network name of the Pi. Named `RG2W` in the Imager, it makes the page reachable at `http://rg2w.local`. |
| **I²C** | a two-wire bus. The Pi reads the INA219 battery sensor through it (pins 2 and 3). |
| **I²S** | a digital audio bus. The Pi sends the sound to the WM8960 through it (pins 18 to 21). |
| **INA219** | a sensor that measures the voltage and the current of the battery line, read over I²C at address `0x40`. |
| **iRig UA** | the USB interface of IK Multimedia that brings the signal of the guitar to the Pi. |
| **journal** | the log of systemd, read with `journalctl`. On the guitar it is lost at power-off. |
| **LV2** | an open format for audio plugins. All the effects of the guitar are LV2 plugins. |
| **`lv2info`, `lv2ls`** | the tools (package `lilv-utils`) that read the description of an LV2 plugin, and list the installed ones. |
| **mDNS / `.local`** | the way a computer finds a device by its name on a local network, without a server: `rg2w.local`. |
| **mod-host** | the program that loads LV2 plugins and links them into a chain. It is driven by text commands on a local TCP port (5555). It runs on the processor core reserved for audio. |
| **NetworkManager** | the Linux program that manages network connections. Its **profiles** describe the networks; `nmcli` is its command line. |
| **overlay (file system)** | a layer that stores changes in memory on top of a protected folder. The optional protection of the WiFi profiles uses one. |
| **PipeWire** | the audio server of the system. It moves the sound between the interface, `mod-host`, the HAT and Bluetooth. |
| **plugin** | a small audio program (an effect, an amplifier model) loaded into the chain. |
| **preset** | a saved chain: plugins, order, settings, LED colour, volume range, buffer size. One JSON file each. |
| **pull-up** | a resistor (here inside the Pi) that keeps an input high until the button or switch pulls it to ground. |
| **push-pull potentiometer** | a potentiometer whose shaft can also be pulled and pushed to operate a switch. The guitar has two: volume (power switch) and tone (headphones and recording). |
| **PWM** | *pulse-width modulation*: switching a pin on and off very fast to set the brightness of an LED. |
| **quantum** | PipeWire's name for the buffer size, in samples (128, 256, 512, 1024 in the page). |
| **Raspberry Pi OS Lite** | the version of Debian made for the Pi, without a desktop. The guitar uses the 64-bit version (Debian 13, *Trixie*). |
| **real-time priority** | a scheduling privilege that lets the audio programs run on time. The `audio` group has it on the guitar. |
| **sink, source** | in the audio system, a **sink** is an output (the HAT, Bluetooth) and a **source** is an input (the iRig). The *sink level* is the gain of an output. |
| **SSH** | *secure shell*: a way to type commands on the Pi from another computer over the network. |
| **status LED** | the small LED of the guitar: on while starting, off when ready, blinking for an error or for Bluetooth ([`01-tour.md`](01-tour.md#the-two-leds)). |
| **systemd** | the program that starts the services of the system. The guitar runs two: `guitarfx` and `guitarfx-wifi`. |
| **tone stack** | the bass, middle and treble controls of an amplifier. |
| **tuner (YIN)** | the pitch detection method (the *YIN* algorithm, in `aubio`) used by both tuners. |
| **WirePlumber** | the program that decides how PipeWire connects devices. The guitar adds rules to it (for the iRig and for Bluetooth). |
| **WM8960** | the audio codec chip of the HAT. It has the volume control that the encoder moves, and the headphone output that feeds the amplifiers. |
| **XYSP-5W** | the small 5 W amplifier modules of the guitar. Their mute pin is driven by the Pi (GPIO 22). |
