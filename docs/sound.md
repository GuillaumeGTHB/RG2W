# Sound: presets, plugins and tunings

This chapter explains **what you hear**: how the guitar builds its sound, what is inside the presets that come with it,
which plugins you can add, how the three levels of volume work, what the buffer size does, and which tunings the tuner knows.
How to *do* these things, button by button, is in [`web-interface.md`](web-interface.md); how to change them by hand is in
[`customising.md`](customising.md).

## How the sound is built

The signal of your guitar goes through a **chain of plugins**, one after the other, then to the amplifiers:

```
guitar ─▶ iRig UA ─▶ plugin 1 ─▶ plugin 2 ─▶ … ─▶ plugin N ─▶ WM8960 ─▶ 2 amplifiers ─▶ speakers (or headphones)
```

Each plugin is an **LV2 plugin**: a small audio program (a compressor, an overdrive, an amplifier model, a reverb…) with
its own knobs. The plugins of the chain are run by `mod-host`; the order of the chain is the order in which the sound goes
through them, and **the order matters**. A chain with no active plugin is silence: nothing is connected to the output.

A **preset** is a saved chain: which plugins, in which order, with which settings, plus the colour of the LED, the range of the
volume and the buffer size ([`how-it-works.md`](how-it-works.md#the-audio-chain) lists the fields). The guitar keeps one
file per preset. Changes you make in the *Effects* tab are **not** saved until you press *Save*: until then they live only in
the running sound.

### A chain that usually works

The guitar lets you put the plugins in any order. The order below is the usual one for an electric guitar and a good starting
point (it is common practice, not a rule of this project):

| Stage | What it does | Groups of the catalogue (table below) |
|---|---|---|
| 1. Gate and dynamics | removes the hiss between notes; evens out the level | *Dynamics*, *Dynamics/Guitarix* |
| 2. Wah, filters | a wah usually comes before the distortion | *Wah/Filter/Guitarix*, *EQ/Filter* |
| 3. Boost, overdrive, distortion, fuzz | drives the next stage | *Gain/Boost*, *Distortion/Overdrive*, *Fuzz* |
| 4. Amplifier (preamp, tone stack, power stage) | the character of the amplifier | *Amp/Guitarix*, *Amp/Simulation* |
| 5. Cabinet simulator | the sound of the speaker and its box | *Amp/Simulation* (TooB Cab Simulator), *Amp/Guitarix* (GxCabinet) |
| 6. Modulation | chorus, flanger, phaser, tremolo | *Modulation*, *Modulation/Guitarix*, *Effects/ToobAmp* |
| 7. Delay and reverb | echoes and space | *Reverb/Delay*, *Reverb/Delay/Guitarix*, *Effects/ToobAmp* |

## The five presets delivered with the guitar

The button steps through them in this order. Every one of them uses a buffer of 512.

| Preset | LED | Volume range | On the button | Chain (`off` = present in the chain but switched off) |
|---|---|---|---|---|
| **Clean** | cyan | 80–127 | yes | Calf Gate → Calf Compressor → TooB Tone Stack → TooB Cab Simulator → Calf Reverb |
| **Chorus** | violet | 75–120 | yes | Calf Gate (off) → TooB Tone Stack → TooB Cab Simulator → Calf Multi Chorus → Calf Reverb |
| **Lead** | blue | 75–100 | yes | TooB Noise Gate → GxTubeScreamer → GxAmplifier-X → Calf Reverb |
| **Metal** | red | 70–127 | yes | TooB Noise Gate → GxTubeScreamer → GxAmplifier-X → Calf Reverb |
| **Crunch** | green | 75–120 | yes | TooB Noise Gate → GxAmplifier-X → Calf Reverb |

Notes: **Clean** is a clean sound with a compressor and a little reverb. **Chorus** keeps a gate in the chain but switched off.
**Metal** has the same four plugins as **Lead**, with the plugins' own default settings (the preset stores no value of its own).
The *Volume range* is the part of the volume scale (0 to 127) that the encoder moves in this preset: see *Volume* below.

## The six sample presets

They live in the `examples/` folder and are **not installed by default**: they are the custom presets of the author's
guitar. Their names cite guitarists or songs **as a mere indication of style**; no recording is included. To install one,
see [`../examples/README.md`](../examples/README.md).

| Preset | LED | Volume range | On the button | Chain |
|---|---|---|---|---|
| **JCM800** | red | 75–127 | no | TooB Noise Gate → GxTubeScreamer → TooB Tone Stack → TooB Cab Simulator → Calf Reverb |
| **Slash Lead** | #ff6600 | 75–100 | no | TooB Noise Gate → GxTubeScreamer → GxAmplifier-X → Calf Reverb |
| **Scorpions Lead** | white | 75–90 | yes | TooB Noise Gate → GxTubeScreamer → GxAmplifier-X → Calf Multi Chorus → Calf Reverb |
| **Floods Solo** | red | 75–110 | yes | TooB Noise Gate → GxTubeScreamer → GxAmplifier-X → Calf Multi Chorus → TooB Delay → Calf Reverb |
| **Uli Roth - Sails of Charon** | yellow | 75–127 | yes | TooB Noise Gate → GxWah → GxAmplifier-X → Calf Reverb |
| **Becker - Altitudes Clean** | green | 75–127 | yes | TooB Noise Gate → GxAmplifier-X → Calf Multi Chorus → Calf Reverb |

**JCM800** and **Slash Lead** are marked *not on the button*: the button skips them, and they can be loaded only from the page.
The *Volume range* column is the range of the encoder in that preset.

## The plugin catalogue

The page offers a **fixed catalogue of 94 plugins**, written in the program `guitarfx_lv2.py` in 14 groups (to add a plugin,
see [`customising.md`](customising.md)). They come from five families:

| Family | Names in the page | Debian package or source |
|---|---|---|
| **Calf** | *Calf …* | `calf-plugins` |
| **Guitarix** | *Gx …* | `guitarix-lv2` |
| **Zam** | *Zam …* | `zam-plugins` |
| **ToobAmp** | *TooB …* | the `.deb` of the ToobAmp release (installation step 3) |
| **MDA** | *Overdrive*, *MDA Delay* | `mda-lv2` (**not** in the installation list: the presets of the guitar do not use them; if they do not load, install this package, which has not been tried) |

| Group | Plugins | Names |
|---|---|---|
| Gain/Boost | 1 | ZamAutoSat |
| Dynamics | 5 | Calf Compressor; Calf Gate; Calf Limiter; ZamComp; ZamGate |
| Distortion/Overdrive | 11 | GxTubeScreamer; GxMXR Distortion; GxMultiBandDistortion; GxBoss DS1; GxBigMuffPi; GxScreamingBird; GxBooster; GxRat; GxColorSound Tonebender; Overdrive; Calf Saturator |
| Fuzz | 4 | GxFuzz; GxFuzzFaceJH2; GxFuzzFaceFuller; GxMuff |
| Amp/Guitarix | 12 | GxMetalHead; GxMetalAmp; GxAmplifier-X; Gxjcm800pre; Gx Alembic; Gx Studio Preamp Mono; GxRedeye Big Chump; GxRedeye Chump; Gx w20; GxHogsFoot; GxHornet; GxCabinet |
| Wah/Filter/Guitarix | 8 | GxAutoWah; GxWah; GxWahwah; Gxgcb_95; GxTiltTone; GxHF_Brightener; GxGraphicEQ; GxBarkGraphicEQ |
| Modulation/Guitarix | 12 | GxFlanger; GxPhaser; GxChorus-Stereo; GxTremolo; Gxswitched_tremolo; GxTubeTremelo; GxTubeVibrato; Gxdetune; Gxoc_2; GxRangeMaster; GxEchoCat; GxRedeye Vibro Chump |
| Reverb/Delay/Guitarix | 13 | GxTubeDelay; Gxdigital_delay; GxDelay-Stereo; Gxduck_delay; GxEcho-Stereo; GxMultiBandDelay; GxMultiBandEcho; GxReverb-Stereo; GxMultiBandReverb; Gxroom_simulator; Gxshimmizita; GxZita_rev1-Stereo; GxTape |
| Dynamics/Guitarix | 6 | GxCompressor; GxMultiBandCompressor; GxExpander; GxSustainer; GxFuzzMaster; GxMole |
| Modulation | 5 | Calf Flanger; Calf Phaser; Calf Multi Chorus; Calf Pulsator; Calf Rotary Speaker |
| Reverb/Delay | 4 | Calf Reverb; Calf Vintage Delay; ZamDelay; MDA Delay |
| EQ/Filter | 4 | Calf Equalizer 5 Band; Calf Equalizer 8 Band; ZamEQ2; Calf Filter |
| Amp/Simulation | 4 | TooB Noise Gate; TooB Tone Stack; TooB Power Stage; TooB Cab Simulator |
| Effects/ToobAmp | 5 | TooB CE-2 Chorus; TooB Delay; TooB Freeverb; TooB Parametric EQ (Mono); TooB BF-2 Flanger |

The *Add a plugin* list of the page arranges the same plugins under its own headings (*Amp / Simulation*, *Cabinet*,
*Noise Gate / Dynamics*, *Distortion / Overdrive*, *Chorus / Modulation*, *Delay*, *Reverb*, *EQ / Filter* and a few more), each
with a short description and **three dots that estimate the processor load** of the plugin
([`web-interface.md`](web-interface.md#317-cpu-load-of-a-plugin)). The Raspberry Pi Zero 2 W has limited power: watch the CPU
pill of the header when you add heavy plugins. The guitar reserves one processor core for the sound.

## Volume: the four levels

| Level | Where | Range | What it is |
|---|---|---|---|
| **Hardware volume** | the encoder of the guitar, and the *Vol* pill of the page | 0 to 127, **limited to the range of the preset** | the volume control of the WM8960 audio chip |
| **Startup volume** | *Settings → Audio → Default startup volume* | a percentage of the range of the preset | where the encoder starts after a power-on |
| **Output level** (*sink level*) | *Settings → Audio*: speakers, and headphones | 0 to 400 % (default **200 %** for the speakers, **80 %** for the headphones) | the general gain of the output of the computer, applied when the tone potentiometer is released (speakers) or pulled (headphones) |
| **Bluetooth boost** | *Settings → Bluetooth* | 100 to 300 % | the volume of the music that comes from a phone, **independent** of the guitar signal |

When you change preset, the encoder keeps its **relative position** in the new range (halfway in the old range stays halfway
in the new one). If the sound is too quiet everywhere, raise the output level; if it distorts even with no effect, lower it:
above 100 % the signal is amplified digitally and a high value can clip.

## Buffer size and delay

The buffer is the number of audio samples that the system handles at once. A **small buffer** means a short delay between the
string and the sound, but it asks more from the processor; a **large buffer** is more stable but delays the sound more. The page
offers four values (*Effects* tab, [`web-interface.md`](web-interface.md#322-buffer-size)):

| Value | Name in the page | Note |
|---|---|---|
| 128 | Low latency | the shortest delay, the most demanding |
| 256 | Balanced | the value set at startup, before any preset is loaded |
| 512 | Stable | **the value of all the delivered presets** |
| 1024 | Very stable | the longest delay, the most robust |

If you hear crackles, choose a larger buffer or remove a plugin. The value is stored in the preset (press *Save*) and applied
every time the preset is loaded. The guitar also keeps a separate buffer for Bluetooth sound
([`web-interface.md`](web-interface.md#722-bluetooth-buffer)).

## Tunings

The *Tuner* tab knows six tunings (from the low string to the high one; frequencies in hertz, A = 440 Hz). The tuner **of the
guitar** (long press on the encoder) knows only the standard tuning.

| Tuning | Notes | Frequencies |
|---|---|---|
| Standard | E2 A2 D3 G3 B3 E4 | 82.41 / 110 / 146.83 / 196 / 246.94 / 329.63 |
| Drop D | D2 A2 D3 G3 B3 E4 | 73.42 / 110 / 146.83 / 196 / 246.94 / 329.63 |
| Open G | D2 G2 D3 G3 B3 D4 | 73.42 / 98 / 146.83 / 196 / 246.94 / 293.66 |
| DADGAD | D2 A2 D3 G3 A3 D4 | 73.42 / 110 / 146.83 / 196 / 220 / 293.66 |
| Open D | D2 A2 D3 F#3 A3 D4 | 73.42 / 110 / 146.83 / 185 / 220 / 293.66 |
| Half step down | Eb2 Ab2 Db3 Gb3 Bb3 Eb4 | 77.78 / 103.83 / 138.59 / 185 / 233.08 / 311.13 |

The tuner listens to the guitar with the YIN pitch detector (`aubio`). It ignores sounds under 50 Hz and unstable sounds. The
note is **green** within 5 cents, yellow within 15 cents and red beyond ([`web-interface.md`](web-interface.md#6-tuner-tab)).
With the French language the notes read *Mi, La, Re, Sol, Si*.

## Building your own sound

1. Start from a preset that is close to what you want (*Presets → + New preset* makes a copy of the active preset).
2. Open the *Effects* tab. Use the switch of each plugin to hear it with and without.
3. Turn the knobs while you play. Raise the gain of an amplifier or a drive little by little: a high gain makes the hiss
   louder, which is what a gate placed **first** in the chain is for.
4. Add a plugin from the *Add a plugin* list: pick a category, then a plugin; it joins the end of the chain, and you can move
   it ([`web-interface.md`](web-interface.md#314-add-a-plugin-open-the-list)).
5. Set the volume range of the preset (a quiet clean sound can start higher than a loud lead) and the buffer size.
6. Press **Save**. Give the preset a colour in the *Presets* tab: the LED of the button shows it.
7. Make a safety copy: *Settings → Backup → Presets → Save my presets* ([`maintenance.md`](maintenance.md)).
