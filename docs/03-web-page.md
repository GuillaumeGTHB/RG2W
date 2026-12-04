# Web interface guide

Everything on the guitar that is not a physical control is done from a web page served by the guitar itself
(`guitarfx-web.py`, port 80): choose and edit the sound, manage the presets, record, tune, change the settings, make
backups, read the statistics. This guide goes through the page one step at a time.

- **Whole pages first.** Each tab's section starts with **the whole tab as it looks on a phone, with nothing framed**, so that you
  see the page before the steps.
- **How to read the steps.** Each step has **one picture with one red frame**: the frame marks exactly the zone the text talks about.
- **Pop-up windows** of the browser (questions with *OK / Cancel*, notices) cannot be captured: their text is quoted
  in the step, and all of them are listed again in [appendix A](#appendix-a--every-message-of-the-page).
- **The screenshots** were made on the real page (the real `index.html` served by the real `guitarfx-web.py`) in a virtual
  browser, with the five shipped presets and demonstration values: 72 % battery, CPU 12 %, 45 °C, no Bluetooth device.
  Your own values will differ.

## Contents

1. [Opening the page](#1-opening-the-page)
2. [The header](#2-the-header)
3. [Effects tab](#3-effects-tab)
4. [Presets tab](#4-presets-tab)
5. [Recordings tab](#5-recordings-tab)
6. [Tuner tab](#6-tuner-tab)
7. [Settings tab](#7-settings-tab)
8. [Terminal tab](#8-terminal-tab)
9. [Stats tab](#9-stats-tab)
10. [Appendix A – every message of the page](#appendix-a--every-message-of-the-page)

---

## 1. Opening the page

1. Switch the guitar on and wait about 45 seconds: the status LED is on during startup and goes out when the guitar is ready
   (see [`05-installation.md`](05-installation.md) and [`04-hardware.md`](04-hardware.md)).
2. Connect the phone or the computer to **the same WiFi network** as the guitar and open `http://rg2w.local`
   (or the IP address of the guitar if your system does not resolve `.local` names).
3. If the guitar cannot join a network it creates its own one, `RG2W`: connect to it and open `http://192.168.4.1`
   (see [`06-wifi.md`](06-wifi.md)).

The page is made for a phone held upright (it also works on a computer). The seven tabs, side by side, as they look on a phone:

<img src="images/web/pg-00-overview.png" width="880" alt="The seven tabs of the page on a phone: Effects, Presets, Recordings, Tuner, Settings, Terminal and Stats">

The page is one screen wide: a header that stays at the top, a row of tabs, and the content of the tab that scrolls under them.
On a computer it is the same page, spread over the width of the window. Each of the sections 3 to 9 starts with its tab shown
whole, on a phone (1080 x 1920 pixels, the 16:9 screen of a phone held upright) and on a computer (1920 x 1200 pixels); click an
image to see it full size.
It refreshes itself: you never have to reload it, except after *Restart GuitarFX* (see [step 7.42](#742-restart-guitarfx)).

---

## 2. The header

The header stays at the top of every tab.

<img src="images/web/pg-01-header.png" width="430" alt="The whole header: logo, address, preset, status pills and the row of tabs">

### 2.1 IP address

<img src="images/web/hdr-01-ip.png" width="430" alt="The IP address under the RG2W logo">

The address of the guitar on the network you are connected to, refreshed every 15 seconds. On a computer, pointing at it
shows the host name and the other addresses. It reads *No network* when the guitar has no address yet.

### 2.2 Active preset

<img src="images/web/hdr-02-preset.png" width="430" alt="The active preset in the header">

The dot has the **colour of the preset's LED**, next to the preset name. A `*` after the name means that the sound has been
modified and **not saved yet** (see [step 3.24](#324-the-preset-is-marked-as-modified)). Tapping the pill opens the *Presets*
tab.

### 2.3 Battery

<img src="images/web/hdr-03-battery.png" width="430" alt="The battery pill">

`72% 7.6V 2.9W | 5h41min` = charge, battery voltage, power drawn right now, and **estimated remaining runtime** at the
average consumption. While the battery is charging the pill starts with ⚡ and the last figure is the time to full. `--` means that no
measurement is available yet. The values are averaged over the last few measurements so that the display does not jump.

### 2.4 Volume

<img src="images/web/hdr-04-volume.png" width="430" alt="The volume pill">

The current volume, as a percentage of the volume range of the active preset (see [step 3.21](#321-volume-range-of-the-preset)).
Red below 20 %, yellow below 40 %, green above. The volume itself is changed with the **encoder** of the guitar.

### 2.5 CPU load

<img src="images/web/hdr-05-cpu.png" width="430" alt="The CPU pill">

Processor load. Green up to 50 %, yellow above 50 %, red above 80 %. If it stays red, remove a heavy plugin
([step 3.17](#317-cpu-load-of-a-plugin)) or increase the buffer size ([step 3.22](#322-buffer-size)).

### 2.6 Temperature

<img src="images/web/hdr-06-temp.png" width="430" alt="The temperature pill">

Temperature of the processor. Yellow above 60 °C, red above 75 °C.

### 2.7 Bluetooth, nothing connected

<img src="images/web/hdr-07-bt-off.png" width="430" alt="The Bluetooth pill, grey">

The *BT* pill is **grey** when no Bluetooth device is connected.

### 2.8 Bluetooth, device connected

<img src="images/web/hdr-08-bt-on.png" width="430" alt="The Bluetooth pill, green">

It turns **green** when a device (a phone playing music, for example) is connected to the guitar.

### 2.9 Tabs

<img src="images/web/hdr-09-tabs.png" width="430" alt="The row of tabs">

Seven tabs: *Effects*, *Presets*, *Recordings*, *Tuner*, *Settings*, *Terminal*, *Stats*. On a narrow screen the row scrolls
sideways. The page remembers the tab you were on while the browser tab stays open. While a recording is running a blinking
**● REC** pill is added to the header ([step 5.5](#55-the-rec-pill)).

---

## 3. Effects tab

The *Effects* tab shows the **chain of effects** of the active preset: the sound of the guitar goes through the plugins
from the top of the list to the bottom, then to the amplifiers.

The whole tab, all plugins closed, on a phone (left) and on a computer (right):

<table>
<tr>
<td valign="top" align="center"><a href="images/web/pg-effects-phone.png"><img src="images/web/pg-effects-phone.png" width="240" alt="The whole Effects tab on a phone (1080 x 1920 pixels)"></a><br><em>Phone, 1080 x 1920</em></td>
<td valign="top" align="center"><a href="images/web/pg-effects-pc.png"><img src="images/web/pg-effects-pc.png" width="510" alt="The whole Effects tab on a computer (1920 x 1200 pixels)"></a><br><em>Computer, 1920 x 1200</em></td>
</tr>
</table>

### 3.1 The chain

<img src="images/web/fx-01-chain.png" width="430" alt="The list of plugins of the chain">

One row per plugin: its number, its name, its type in grey between brackets, then four buttons: **ON/OFF**, **↑**, **↓**, **x**. The
clean preset used here has five plugins: a noise gate, a compressor, an amplifier, a cabinet simulation and a reverb.

### 3.2 Open a plugin

<img src="images/web/fx-02-tap-plugin.png" width="430" alt="Tapping the name of a plugin">

Tap the row (the name) of a plugin to open its controls. Only one plugin is open at a time: opening another one closes the
first. Tap the row again to close it.

### 3.3 The controls of a plugin

<img src="images/web/fx-03-params.png" width="430" alt="The controls of the open plugin">

The open plugin shows its controls: here a choice of amplifier model, three tone knobs (*Bass*, *Mid*, *Treble*) and a *Gain* knob. Which controls
exist, their name and their scale come from the plugin and from the *Plugins Library* ([step 7.8](#78-plugins-library)).

### 3.4 Choices

<img src="images/web/fx-04-model-radio.png" width="430" alt="The Model choice of the tone stack">

A choice between a few values (*Fender*, *Marshall*, *Vox* here) is a row of round buttons: tap the one you want.
The sound changes immediately.

### 3.5 Turn a knob

<img src="images/web/fx-05-knob.png" width="408" alt="One knob">

Put a finger on the knob and **slide it up or down**: up increases, down decreases. A drag of 150 pixels covers the whole
range, so a long slide is a big change and a short one is a fine adjustment. The value is applied to the sound **while you move**.

### 3.6 Type a value

<img src="images/web/fx-06-knob-type.png" width="132" alt="The value of a knob in edit mode">

Tap the **number under a knob** to type an exact value. Confirm with *Enter* (or by tapping elsewhere), cancel with *Esc*.
A value outside the range of the knob is brought back to the nearest limit.

### 3.7 Advanced settings

<img src="images/web/fx-07-advanced.png" width="400" alt="The Advanced settings line of a plugin">

Technical settings are hidden by default. Tap **⚙ Advanced settings** to show them (not every plugin has some).

### 3.8 Advanced settings, open

<img src="images/web/fx-08-advanced-open.png" width="400" alt="The advanced settings of the noise gate">

The advanced settings can be choices (*Bypass*, *Detection*, *Stereo* here) and additional knobs (*Knee*). They work like
the others.

### 3.9 Back to the default advanced settings

<img src="images/web/fx-09-default.png" width="400" alt="The Default button of the advanced settings">

**↺ Default** (visible when the advanced settings are open) puts *all the advanced settings of this plugin* back to their
default value. A message *↺ Advanced settings reset* is shown for two seconds. The ordinary knobs are not touched.

### 3.10 Switch a plugin on

<img src="images/web/fx-10-bypass-on.png" width="430" alt="The ON button of a plugin">

**ON** (green): the plugin is active.

### 3.11 Switch a plugin off

<img src="images/web/fx-11-bypass-off.png" width="430" alt="The OFF button of a plugin">

Tap it: the button becomes **OFF** (red). The plugin stays in the chain with its settings, but the sound no longer goes
through it. Tap again to switch it back on. This marks the preset as modified (step 3.24).

### 3.12 Move a plugin

<img src="images/web/fx-12-move.png" width="430" alt="The up and down arrows">

**↑** moves the plugin one place **earlier** in the chain, **↓** one place **later**. The order matters: for example a noise
gate before the amplifier, the reverb at the end.

### 3.13 Remove a plugin

<img src="images/web/fx-13-delete.png" width="430" alt="The x button of a plugin">

**x** removes the plugin from the chain, after a confirmation:
*Delete this plugin?* (*OK* / *Cancel*).

### 3.14 Add a plugin: open the list

<img src="images/web/fx-14-add-choose.png" width="430" alt="The Choose a plugin button">

Under the chain, tap **Choose a plugin...** to open or close the list of available plugins.

### 3.15 Add a plugin: the categories

<img src="images/web/fx-15-add-list.png" width="430" alt="The list of categories">

The plugins are grouped by category: *Amp / Simulation*, *Cabinet IR*, *Cabinet*, *Noise Gate / Dynamics*,
*Distortion / Overdrive*, *Chorus / Modulation*, *Delay*, *Reverb*, *EQ / Filter*, and a few more further down (the list
scrolls).

### 3.16 Add a plugin: a category

<img src="images/web/fx-16-add-category.png" width="430" alt="An open category">

Tap a category (here *Distortion / Overdrive*, the framed header) to open it: its plugins are listed under it, each with a short
description. Opening another category closes the first.

### 3.17 CPU load of a plugin

<img src="images/web/fx-17-add-cpu.png" width="430" alt="The three dots of a plugin">

The three small dots on the right of each plugin are an **estimate of its CPU load**: one dot filled in green = light, two dots
filled in yellow = medium, three dots filled in red = heavy. The Pi Zero 2 W has limited power: watch the CPU pill ([step 2.5](#25-cpu-load)) when you add
heavy plugins (neural amplifiers, convolution reverbs, multiband effects).

### 3.18 Add a plugin: choose one

<img src="images/web/fx-18-add-selected.png" width="430" alt="The selected plugin">

Tap the plugin you want. It is shown with a tick, *✓ GxTubeScreamer* here.

### 3.19 Add a plugin: validate

<img src="images/web/fx-19-add-button.png" width="430" alt="The Add button">

Tap **Add**. If no plugin is selected the page says *Choose a plugin first*.

### 3.20 The new plugin

<img src="images/web/fx-20-added.png" width="430" alt="The plugin added at the end of the chain">

The plugin is added **at the end of the chain**, shown immediately, and a message *✓ GxTubeScreamer added* appears for two
seconds. Use **↑** to move it where you want. If the guitar cannot load it, the page shows *Error: Could not add the plugin*.

### 3.21 Volume range of the preset

<img src="images/web/fx-21-volume.png" width="430" alt="The Min volume and Max volume fields">

**Min volume** and **Max volume** are the limits of the hardware volume **for this preset**, on a scale from 0 to 127. The
encoder of the guitar moves the volume between these two values; the *Vol* pill of the header shows where you are in this
range. A quiet clean preset can for example have a higher minimum than a loud lead preset.

### 3.22 Buffer size

<img src="images/web/fx-22-buffer.png" width="430" alt="The Buffer choice">

The size of the audio buffer, a compromise between delay and stability: **128 – Low latency**, **256 – Balanced**,
**512 – Stable** (default of the shipped presets), **1024 – Very stable**. A small buffer reduces the delay between the
string and the sound but asks more of the processor; if you hear crackles, choose a larger one. The change is applied at once;
it is stored in the preset when you save it.

### 3.23 Save the preset

<img src="images/web/fx-23-save.png" width="430" alt="The Save button">

**Save** writes the active preset: its chain, the value of every knob, the volume range and the buffer. A notice confirms it:
*Preset "Clean" saved!* (the name of your preset). Until then, the changes live only in the running sound and are lost
when you change preset or restart.

### 3.24 The preset is marked as modified

<img src="images/web/fx-24-modified.png" width="430" alt="The preset name followed by a star">

As soon as you change anything (knob, ON/OFF, order, add, remove), the name in the header gets a `*`: the sound is
**no longer identical to the saved preset**.

### 3.25 Cancel the changes

<img src="images/web/fx-25-cancel.png" width="430" alt="The Cancel button">

**↩ Cancel** appears next to the title *Effects chain* while the preset is modified. It reloads the saved preset and
forgets your changes, after a confirmation: *Discard changes and reload the preset?*

---

## 4. Presets tab

A preset is a complete sound: effects chain, settings, volume range, buffer, and the colour of the guitar's LED. Pressing the
button of the guitar changes preset: **1 click = next preset, 2 clicks = previous preset** (in the order of this list).

The whole tab, on a phone (left) and on a computer (right):

<table>
<tr>
<td valign="top" align="center"><a href="images/web/pg-presets-phone.png"><img src="images/web/pg-presets-phone.png" width="240" alt="The whole Presets tab on a phone (1080 x 1920 pixels)"></a><br><em>Phone, 1080 x 1920</em></td>
<td valign="top" align="center"><a href="images/web/pg-presets-pc.png"><img src="images/web/pg-presets-pc.png" width="510" alt="The whole Presets tab on a computer (1920 x 1200 pixels)"></a><br><em>Computer, 1920 x 1200</em></td>
</tr>
</table>

### 4.1 The list

<img src="images/web/pr-01-list.png" width="430" alt="The list of presets">

One row per preset, in the order the button steps through them. The five presets delivered with the guitar are *Clean*,
*Chorus*, *Lead*, *Metal* and *Crunch*.

### 4.2 Load a preset

<img src="images/web/pr-02-load.png" width="430" alt="The name of a preset">

Tap the **name** to load the preset: the sound changes immediately and the page goes to the *Effects* tab. If the current
preset has unsaved changes, the page first asks: *Preset modified without saving. Switch anyway?*

### 4.3 The colour dot

<img src="images/web/pr-03-dot.png" width="430" alt="The colour dot of a preset">

The dot is the **colour of the LED** of the guitar when this preset is active. Tap it to change it quickly.

### 4.4 The quick palette

<img src="images/web/pr-04-palette.png" width="430" alt="The palette of LED colours">

Eight colours: cyan, blue, violet, red, green, white, yellow, orange. Tap one to apply it (the current one has a white ring). To
choose any other colour use the *Edit* window ([step 4.11](#411-the-edit-window)).

### 4.5 Show: reachable with the button

<img src="images/web/pr-05-show.png" width="430" alt="The Show button of a preset">

**Show** (green): the preset is part of the **button cycle** of the guitar.

### 4.6 Hide: not reachable with the button

<img src="images/web/pr-06-hide.png" width="430" alt="The Hide button of a preset">

Tap it: the button becomes **Hide** (red). The preset is **skipped when you click the button** of the guitar, but you can still
load it from this page. Useful for presets you do not want to meet in the middle of a song.

### 4.7 Move a preset

<img src="images/web/pr-07-reorder.png" width="430" alt="The up and down arrows of a preset">

**▲** moves the preset one place up the list, **▼** one place down. This is the order the button of the guitar follows.

### 4.8 Delete a preset

<img src="images/web/pr-08-delete.png" width="430" alt="The x button of a preset">

**x** deletes the preset after a confirmation: *Delete this preset?*

### 4.9 Edit a preset

<img src="images/web/pr-09-edit-button.png" width="430" alt="The pencil button of a preset">

The **pencil** opens the *Edit preset* window, to rename the preset and to choose its colour.

### 4.10 New preset

<img src="images/web/pr-10-new.png" width="430" alt="The New preset button">

**+ New preset** creates a preset **based on the sound currently running**. The page asks for its name
(*Enter new preset name (based on current preset):*) and confirms with *Preset "…" created!*. Presets created this way are the
*custom* presets (step 7.36).

### 4.11 The edit window

<img src="images/web/pr-11-edit-window.png" width="280" alt="The Edit preset window">

The window has a name, a colour (dot, picker, tint) and two buttons. The next steps go through it.

### 4.12 Rename

<img src="images/web/pr-12-edit-name.png" width="280" alt="The name field of the Edit window">

Type the new name. The dot on the left shows the colour being chosen.

### 4.13 Choose the colour

<img src="images/web/pr-13-edit-colour.png" width="280" alt="The colour square">

Tap or drag in the square: horizontally the colour goes from white (left) to the full colour (right), vertically from bright
(top) to dark (bottom).

### 4.14 Choose the tint

<img src="images/web/pr-14-edit-tint.png" width="280" alt="The tint slider">

The **Tint** slider chooses the basic colour (red, yellow, green, cyan, blue, violet...). The square above takes this tint.

### 4.15 Apply or cancel

<img src="images/web/pr-15-edit-buttons.png" width="280" alt="The Cancel and Apply buttons">

**Apply** saves the new name and colour. **Cancel** closes the window without any change.

### 4.16 Result

<img src="images/web/pr-16-edited.png" width="430" alt="The renamed preset in the list">

The preset is renamed and has its new colour (here *Clean Rhythm*, violet).

---

## 5. Recordings tab

The page can record **what the guitar plays** (the sound after the effects, as it goes to the amplifiers). The same recorder
can be started and stopped from the guitar itself (tone push-pull pot, see [`04-hardware.md`](04-hardware.md)): the page notices it
within a few seconds.

The whole tab, with the list of recordings open, on a phone (left) and on a computer (right):

<table>
<tr>
<td valign="top" align="center"><a href="images/web/pg-recordings-phone.png"><img src="images/web/pg-recordings-phone.png" width="240" alt="The whole Recordings tab on a phone (1080 x 1920 pixels)"></a><br><em>Phone, 1080 x 1920</em></td>
<td valign="top" align="center"><a href="images/web/pg-recordings-pc.png"><img src="images/web/pg-recordings-pc.png" width="510" alt="The whole Recordings tab on a computer (1920 x 1200 pixels)"></a><br><em>Computer, 1920 x 1200</em></td>
</tr>
</table>

### 5.1 Record

<img src="images/web/rec-01-record-button.png" width="426" alt="The Record button">

Tap **⏺ Record**. Below it the page says *Ready to record*; the timer on the right reads `00:00`.

### 5.2 Countdown

<img src="images/web/rec-02-countdown.png" width="95" alt="The 3... message of the countdown">

A countdown **3... 2... 1... Go!** is displayed (one second each) so that you have time to put your hands on the guitar. The
recording then starts.

### 5.3 Recording in progress

<img src="images/web/rec-03-recording.png" width="426" alt="The Stop button during a recording">

The button becomes grey **⏹ Stop** and the status is *Recording in progress...*. Tap it to stop.

### 5.4 The timer

<img src="images/web/rec-04-timer.png" width="426" alt="The recording timer">

The timer counts the duration of the recording (minutes:seconds).

### 5.5 The REC pill

<img src="images/web/rec-05-header-pill.png" width="430" alt="The REC pill of the header">

While recording, a blinking **● REC** pill is shown in the header, **in every tab**: you can go and tune or change the
settings without losing track of it.

### 5.6 Recording saved

<img src="images/web/rec-06-saved.png" width="426" alt="The Recording saved message">

After *Stop* the status is **Recording saved** and the file appears in the list below.

### 5.7 The list of recordings

<img src="images/web/rec-07-accordion.png" width="426" alt="The Recordings header">

Tap **Recordings** to open or close the list of recorded files.

### 5.8 The files

<img src="images/web/rec-08-list.png" width="426" alt="The list of recordings">

The files are `Rec_DD_MM_YY_HHhMMmSS.wav` (day, month, year, time of the start), in the folder `Audio Backup` of the guitar. They
are listed by name, the highest name first. Because the name starts with the day, the order is not strictly chronological from one
month to the next. The same list is shown in *Settings → Recordings & Logs* (step 7.38).

### 5.9 One recording

<img src="images/web/rec-09-row.png" width="418" alt="A row of the list">

A row shows the file name, then the **date and time** of the end of the recording, the **duration** and the **size**; on the right,
three buttons: play, download, delete.

### 5.10 Select recordings

<img src="images/web/rec-10-select.png" width="418" alt="A selected recording">

Tap a row (outside the buttons) to **select** it: it turns green. Tap again to unselect. Selected rows are the ones the *delete*
button acts on (step 5.15).

### 5.11 Listen

<img src="images/web/rec-11-play.png" width="418" alt="The play button of a recording">

**▶** opens a player under the row and starts playing.

### 5.12 The player

<img src="images/web/rec-12-player.png" width="418" alt="The audio player">

The player is the one of your browser: pause, a progress bar (tap it to jump), volume and its own menu. Tap **▶** again to close it.

### 5.13 Download

<img src="images/web/rec-13-download.png" width="418" alt="The download button of a recording">

**⇓** downloads the `.wav` file to your phone or computer.

### 5.14 Delete one recording

<img src="images/web/rec-14-delete.png" width="418" alt="The delete button of a recording">

**✕** deletes the recording after a confirmation: *Delete "Rec_….wav"?*. The deletion is final. Read the name in the question: if
other rows are selected (step 5.10), the selected rows are the ones that are deleted (step 5.15).

### 5.15 Delete several recordings

<img src="images/web/rec-15-multi.png" width="418" alt="Two selected recordings">

Select several rows (step 5.10) then tap the **✕** of any row: the page asks *Delete these 2 recordings?* and lists their names.
If no row is selected, **✕** deletes only its own row.

---

## 6. Tuner tab

The tuner listens to the guitar and tells you which string it hears and how far you are from the right note. **While the tuner
is on, the effects are removed: you hear the plain guitar.** When you stop it, or when you leave the tab, the preset is
restored.

The whole tab, listening to a string that is in tune, on a phone (left) and on a computer (right):

<table>
<tr>
<td valign="top" align="center"><a href="images/web/pg-tuner-phone.png"><img src="images/web/pg-tuner-phone.png" width="240" alt="The whole Tuner tab on a phone (1080 x 1920 pixels)"></a><br><em>Phone, 1080 x 1920</em></td>
<td valign="top" align="center"><a href="images/web/pg-tuner-pc.png"><img src="images/web/pg-tuner-pc.png" width="510" alt="The whole Tuner tab on a computer (1920 x 1200 pixels)"></a><br><em>Computer, 1920 x 1200</em></td>
</tr>
</table>

### 6.1 Choose the tuning

<img src="images/web/tn-01-tuning.png" width="426" alt="The tuning choice">

Choose your tuning, from low string to high string: **Standard** (E A D G B E), **Drop D** (D A D G B E), **Open G**
(D G D G B D), **DADGAD** (D A D G A D), **Open D** (D A D F# A D) or **Half step down** (Eb Ab Db Gb Bb Eb).

### 6.2 The strings of the tuning

<img src="images/web/tn-02-strings.png" width="430" alt="The strings of the selected tuning">

The six notes of the tuning are shown under the choice (here Drop D, whose low string is a D). Notes are written with English
letters (E, A, D, G, B) and an octave number; with the French language they read *Mi, La, Re, Sol, Si*.

### 6.3 Start

<img src="images/web/tn-03-start.png" width="426" alt="The Start button">

Tap **Start**: the effects are removed from the sound and the tuner listens to the guitar.

### 6.4 Stop

<img src="images/web/tn-04-stop.png" width="426" alt="The Stop button">

The button is now a red **Stop**. Tap it when you have finished.

### 6.5 Play a string, a bit too high

<img src="images/web/tn-05-close.png" width="430" alt="The tuner reading a string slightly sharp">

Play **one string at a time**. The tuner chooses by itself the closest string of the tuning and shows it in large letters.
Here *E2* with **+10 cents**: slightly sharp, shown in yellow. A *cent* is one hundredth of a semitone.

### 6.6 Too low

<img src="images/web/tn-06-flat.png" width="430" alt="The tuner reading a string far too flat">

Here the string is **-62 cents**: far too low, shown in red. Tighten the string.

### 6.7 In tune

<img src="images/web/tn-07-intune.png" width="430" alt="The tuner reading an in-tune string">

Within **±5 cents** the note turns **green**: the string is in tune. Yellow means within 15 cents, red further than that.

### 6.8 The note

<img src="images/web/tn-08-note.png" width="430" alt="The large note">

The note of the closest string. It shows `--` while nothing clear is heard (the tuner ignores frequencies under 50 Hz and
unstable sounds).

### 6.9 Frequency and string

<img src="images/web/tn-09-freq.png" width="430" alt="The frequency and the string">

On the left, the **frequency** heard (in hertz). On the right, the **string** of the tuning that it is compared to (*String: E2*).

### 6.10 The meter

<img src="images/web/tn-10-meter.png" width="430" alt="The tuner meter">

The bar goes from -50 cents (left) to +50 cents (right). It fills **from the left** up to the pitch heard, and the small green
mark in the middle is the perfect pitch: the end of the fill is exactly on the mark when the string is in tune, beyond the mark
(right) when it is too high, before the mark (left) when it is too low. The scale *-50c / IN TUNE / +50c* is written under the
bar, and the number of cents under it.

---

## 7. Settings tab

The settings are grouped in **drawers**. Opening one closes the previous one.

The whole tab, all drawers closed, on a phone (left) and on a computer (right):

<table>
<tr>
<td valign="top" align="center"><a href="images/web/pg-settings-phone.png"><img src="images/web/pg-settings-phone.png" width="240" alt="The whole Settings tab on a phone (1080 x 1920 pixels)"></a><br><em>Phone, 1080 x 1920</em></td>
<td valign="top" align="center"><a href="images/web/pg-settings-pc.png"><img src="images/web/pg-settings-pc.png" width="510" alt="The whole Settings tab on a computer (1920 x 1200 pixels)"></a><br><em>Computer, 1920 x 1200</em></td>
</tr>
</table>

### 7.1 The seven drawers

<img src="images/web/st-01-sections.png" width="430" alt="The seven drawers of the Settings tab">

*General*, *Plugins Library*, *Audio*, *Network*, *Bluetooth*, *Backup* and *Recordings & Logs*. Two buttons under the drawers,
*Shutdown* and *Restart GuitarFX*, are described at the end of this section (steps 7.41 and 7.42).

### 7.2 General

<img src="images/web/st-02-general.png" width="430" alt="The General drawer">

Tap **General** to open it.

### 7.3 Language

<img src="images/web/st-03-language.png" width="426" alt="The Language choice">

The language of the page: *English (default)*, and one more entry for each translation file found in the `lang` folder (the
repository delivers *Français*). The choice applies at once and is remembered **in this browser**. To add a language see
[`11-how-it-works.md`](11-how-it-works.md).

### 7.4 Theme

<img src="images/web/st-04-theme.png" width="426" alt="The Theme choice">

**Dark** (default) or **Light**.

### 7.5 Light theme

<img src="images/web/st-05-theme-light.png" width="426" alt="The Light theme selected">

With **Light** the whole page switches to light colours (here the *Effects* tab). The choice is remembered in this browser.


### 7.6 Auto shutdown

<img src="images/web/st-06-auto-shutdown.png" width="426" alt="The Auto shutdown setting">

*Shutdown if no sound detected for the selected duration.* Tick the box to enable it and choose **5, 10, 15 or 30 minutes**.
It protects the battery when the guitar is left on. A message *✓ Auto shutdown enabled* (or *disabled*) confirms each change.

### 7.7 Reset battery counter

<img src="images/web/st-07-battery-reset.png" width="426" alt="The Reset battery counter setting">

**Reset** (red) makes the guitar **recompute the battery charge** from the voltage and forget the consumption history on which
the runtime estimate is based. Use it after changing the cells or if the percentage no longer looks right. A confirmation is
asked: *Reset the battery calculation?* then *Battery calculation reset*.

### 7.8 Plugins Library

<img src="images/web/st-08-plugins-library.png" width="430" alt="The Plugins Library editor">

This drawer contains the file `plugins_ui.json`, which describes **how each plugin is shown**: for each control its label, whether
it is shown, whether it is an advanced setting, the type of control (knob or choice), the step and the default value. It is
for advanced users. If the JSON is invalid the page says *Invalid JSON: ...* and saves nothing.

### 7.9 Reload and Save

<img src="images/web/st-09-plugins-library-buttons.png" width="396" alt="The Reload and Save buttons">

**Reload** reads the file again from the guitar (cancels what you typed). **Save** checks the text, writes the file and
redraws the chain (*✓ Saved*).

### 7.10 Audio

<img src="images/web/st-10-audio.png" width="430" alt="The Audio drawer">

Three volume settings. Each one has its own **Apply** button.

### 7.11 Default startup volume

<img src="images/web/st-11-startup-volume.png" width="426" alt="The Default startup volume setting">

*Volume applied to each preset at boot.* Choose a percentage of the volume range and tap **Apply** (*✓ Default volume: 76%*).

### 7.12 Speaker sink level

<img src="images/web/st-12-speaker-sink.png" width="426" alt="The Speaker sink level setting">

*General audio output volume (SP5W)*, from 0 to 400 %. This is the overall gain of the audio output towards the
speakers; it is applied at once when the guitar is in speaker mode.

### 7.13 Headphone sink level

<img src="images/web/st-13-headphone-sink.png" width="426" alt="The Headphone sink level setting">

*Sink volume when SP5W muted (headphone mode)*, from 0 to 400 %. Used when the tone push-pull pot is pulled (speakers muted,
sound to the headphones). Applied at once if the guitar is in that mode.

### 7.14 Network

<img src="images/web/st-14-network.png" width="430" alt="The Network drawer">

The WiFi network the guitar joins. The details of how the guitar handles WiFi are in [`06-wifi.md`](06-wifi.md).

### 7.15 Current network

<img src="images/web/st-15-wifi-current.png" width="426" alt="The current WiFi network line">

The network that is configured: its name, and whether a password is stored (dots). **The password itself is never sent
back to the page.**

### 7.16 Network name

<img src="images/web/st-16-wifi-ssid.png" width="426" alt="The network name field">

The name of the network (SSID) to join; the field already contains the current one. 32 bytes at most.

### 7.17 Password

<img src="images/web/st-17-wifi-password.png" width="426" alt="The password field">

Type the password (8 to 63 characters). If you keep the same network name, leave the field empty to **keep the current
password**.

### 7.18 Save the network

<img src="images/web/st-18-wifi-save.png" width="426" alt="The Save button of the Network drawer">

**Save** asks for confirmation (*Change the WiFi network to "…"?*; for an empty password also *No password: join "…" as an open
network?*), then writes the settings. The page then asks *WiFi saved. Apply now?*: with **OK** the guitar changes network immediately
and **the page loses its connection** (the new address will be shown in the header once you have reconnected to the right
network); with **Cancel** the new network is used at the next startup.

### 7.19 Bluetooth

<img src="images/web/st-19-bluetooth.png" width="430" alt="The Bluetooth drawer">

Settings of the Bluetooth audio: the guitar can play the sound of a phone through its speakers.

### 7.20 Bluetooth volume boost

<img src="images/web/st-20-bt-boost.png" width="426" alt="The Bluetooth volume boost setting">

*Increases the volume of Bluetooth audio (music) independently of the guitar signal*, from 100 % to 300 %. **Apply** (*✓ Bluetooth
boost: 150%*).

### 7.21 Connection sound volume

<img src="images/web/st-21-bt-sound-volume.png" width="426" alt="The BT connect/disconnect sound volume setting">

*Volume of the connection/disconnection notification sound*, from 0 to 100 %. **Apply** (*✓ BT sound volume: 94%*).

### 7.22 Bluetooth buffer

<img src="images/web/st-22-bt-buffer.png" width="426" alt="The Bluetooth buffer choice">

*Increases BT buffer to reduce dropouts. Higher setting means fewer dropouts but more latency.* From 6 packets (45 ms) up to 60
packets (450 ms). The change is applied immediately (*Applying buffer change...* then *✓ BT buffer changed*); the audio is
interrupted for a second while it is applied.

### 7.23 Connection sound

<img src="images/web/st-23-bt-connect-sound.png" width="426" alt="The BT connection sound setting">

The WAV file played when a Bluetooth device connects. **Download** gets the current one; the file chooser of your browser (its
button is called *Choose File* in English) then **Send** replaces it. With no file chosen the page says *Select a WAV file*; a file
that is not a WAV file is refused (*Error: Not a WAV file*); on success: *BT connection sound updated!*.

### 7.24 Disconnection sound

<img src="images/web/st-24-bt-disconnect-sound.png" width="426" alt="The BT disconnection sound setting">

The same thing for the sound played when the device disconnects.

### 7.25 Backup

<img src="images/web/st-25-backup.png" width="430" alt="The two parts of the Backup drawer">

Two parts: **System** (a backup of the whole guitar) and **Presets** (safety copies of your presets). Opening one closes the
other.

### 7.26 System backup: the files

<img src="images/web/st-26-backup-files.png" width="430" alt="The System part, backup files">

The *Backup files* part: the list of the backups of the guitar, followed by two buttons (steps 7.29 and 7.31). Each file is
`Backup_DD_MM_YY_HHhMM.tar.gz` in the home folder of the guitar and contains the programs, the settings, the presets, the
statistics **and the WiFi settings**.

> **Never publish a backup**: it contains your WiFi password (see [`07-security.md`](07-security.md)).

### 7.27 A backup

<img src="images/web/st-27-backup-row.png" width="396" alt="A backup in the list">

A row shows the name and the size. Like the recordings, a row can be selected (tap outside the buttons).

### 7.28 Download or delete a backup

<img src="images/web/st-28-backup-buttons.png" width="396" alt="The download and delete buttons of a backup">

**⇓** downloads the backup (keep it on your computer, **not** on a public site). **✕** deletes it after a confirmation:
*Delete "Backup_….tar.gz"?*. As for the recordings, when rows are selected the question is *Delete these N backups?* and the
selected rows are the ones deleted.

### 7.29 Create a backup

<img src="images/web/st-29-backup-create.png" width="396" alt="The Create backup button">

**+ Create backup** makes a new backup. The button reads *In progress...* during the operation (a few seconds), then the list is
refreshed and a message *✓ Backup created: Backup_….tar.gz* is shown. If it fails: *✗ Backup failed*.

### 7.30 The new backup

<img src="images/web/st-30-backup-created.png" width="396" alt="The new backup at the top of the list">

The new backup is in the list.

### 7.31 Refresh

<img src="images/web/st-31-backup-refresh.png" width="396" alt="The Refresh button">

**Refresh** reads the list again (useful if a backup was made from the terminal).

### 7.32 Restore procedure

<img src="images/web/st-32-procedure.png" width="426" alt="The restore procedure">

**Show procedure** displays, inside the page, the complete **procedure to rebuild the guitar from scratch** (the file
`procedure.txt`), so that it is at hand even when you cannot open this guide. Tap the button again to hide it.

### 7.33 Commands you can send to the terminal

<img src="images/web/st-33-procedure-command.png" width="370" alt="A command line of the procedure">

The lines that are commands are shown on a dark background in green. **Tap one**: it is copied into the command field of the
*Terminal* tab ([step 8.4](#84-type-a-command)), ready to be run once you have entered the terminal password.

### 7.34 My backup (presets)

<img src="images/web/st-34-presets-my-backup.png" width="426" alt="The My backup setting">

*Save all your current presets as your personal backup point.* **Save my presets** (*Save current configuration?* then
*Configuration saved!*) stores a copy of all your presets. **Restore my backup** (*Restore from backup? Current presets will be
replaced.* then *Backup restored!*) brings them back.

### 7.35 Factory version

<img src="images/web/st-35-presets-factory.png" width="426" alt="The Factory version setting">

*A separate, permanent reference set of presets — untouched by your backup.* **Save as factory** (*Set current presets as
factory version?* then *✓ Factory version saved*) records the current presets as the reference. **Restore factory version**
(*Restore all presets to factory version?* then *Presets restored!*) puts that reference back.

### 7.36 Delete custom presets

<img src="images/web/st-36-presets-delete.png" width="426" alt="The Delete custom presets setting">

*Permanently deletes all your custom presets* (the ones created with **+ New preset**, step 4.10), after the question
*Delete all custom presets? This cannot be undone.* (then *✓ Custom presets deleted*). The five presets delivered with the
guitar are kept.

### 7.37 Recordings & Logs

<img src="images/web/st-37-recordings-logs.png" width="430" alt="The Recordings & Logs drawer">

Two lists of files stored on the guitar.

### 7.38 Saved recordings

<img src="images/web/st-38-saved-recordings.png" width="426" alt="The Saved recordings list">

*Manually recorded audio files*: the same list and the same buttons as in the *Recordings* tab (steps 5.8 to 5.15).

### 7.39 Problem logs

<img src="images/web/st-39-problem-logs.png" width="426" alt="The Problem logs list">

*Created automatically on serious error*: when the guitar meets a serious audio problem that it could not repair by itself (the
plugin engine no longer answers, or the audio chain is no longer linked) it writes a file `Log_problem_YYYYMMDD-HHMMSS.txt` (the date and time of the problem) in the home folder. Keep it when you ask for help.

### 7.40 Open, download, delete a log

<img src="images/web/st-40-log-buttons.png" width="396" alt="The buttons of a log">

**Open** shows the text in a new browser tab, **⇓** downloads it, **✕** deletes it.

### 7.41 Shutdown

<img src="images/web/st-41-shutdown.png" width="239" alt="The Shutdown button">

**Shutdown** switches the guitar off cleanly after the question *Shut down the RG2W?*: statistics saved, amplifiers
muted, the LED blinks, then power-off (*Shutting down...*). The same as a long press on the button of the guitar.

### 7.42 Restart GuitarFX

<img src="images/web/st-42-restart.png" width="239" alt="The Restart GuitarFX button">

**Restart GuitarFX** restarts the audio chain, the page and the controls of the guitar (not the Raspberry Pi) after the question
*Restart GuitarFX?* (then *Restarting...*). The page is unavailable for a few seconds: reload it.

---

## 8. Terminal tab

A small terminal to type commands on the guitar from the page. **It is disabled until a password is set**, because anyone who
can reach the page could otherwise run commands on the guitar (see [`07-security.md`](07-security.md)).

The whole tab, enabled and after two commands, on a phone (left) and on a computer (right). The tab as delivered, with the
terminal disabled, is shown in step 8.1.

<table>
<tr>
<td valign="top" align="center"><a href="images/web/pg-terminal-phone.png"><img src="images/web/pg-terminal-phone.png" width="240" alt="The whole Terminal tab on a phone (1080 x 1920 pixels)"></a><br><em>Phone, 1080 x 1920</em></td>
<td valign="top" align="center"><a href="images/web/pg-terminal-pc.png"><img src="images/web/pg-terminal-pc.png" width="510" alt="The whole Terminal tab on a computer (1920 x 1200 pixels)"></a><br><em>Computer, 1920 x 1200</em></td>
</tr>
</table>

### 8.1 Terminal disabled

<img src="images/web/tm-01-disabled.png" width="430" alt="The notice shown when the terminal is disabled">

*The web terminal is disabled. To enable it, run on the guitar:* `sudo python3 tools/deploy.py --random-terminal-password`.
The password is created on the guitar and shown **once**. A password of fewer than 4 characters keeps the terminal disabled.

### 8.2 Password

<img src="images/web/tm-02-password-field.png" width="430" alt="The terminal password field">

When the terminal is enabled, type its password in this field.

### 8.3 Password typed

<img src="images/web/tm-03-password-typed.png" width="430" alt="The password typed">

The password is hidden. It stays in the field (it is not stored) until you leave the page. After **5 wrong passwords in a row**
the terminal refuses everything for one minute.

### 8.4 Type a command

<img src="images/web/tm-04-command.png" width="430" alt="The command field">

Type the command, for example `hostname`. On a computer keyboard the **↑** and **↓** keys bring back the previous commands (the last 50 are kept while the page is open).

### 8.5 Run it

<img src="images/web/tm-05-ok.png" width="430" alt="The OK button">

Tap **OK** (or press *Enter*). Without a password the page says *Enter the terminal password first*. A command lasts at most 15
seconds, then it is stopped (*Timeout (15s)*).

### 8.6 The result

<img src="images/web/tm-06-result.png" width="430" alt="The terminal output">

Each command is repeated after the prompt `rg2w@RG2W:~ $`, followed by its result.

### 8.7 Wrong password

<img src="images/web/tm-07-denied.png" width="430" alt="The Access denied message">

A wrong password gives **Access denied** in red (after a one-second delay that slows down attempts). The command stays in the
field so that you can try again.

### 8.8 Copy the last response

<img src="images/web/tm-08-copy.png" width="430" alt="The Copy last response button">

**Copy last response** opens a small window with the text of the last result, selected, to copy it. When there is nothing to
copy the page says *Nothing to copy*.

### 8.9 The copy window

<img src="images/web/tm-10-copy-window.png" width="387" alt="The window with the text to copy">

Copy the text with your system's usual way (select, then copy) and tap **Close**.

### 8.10 Clear

<img src="images/web/tm-09-clear.png" width="430" alt="The Clear button">

**Clear** empties the screen (the password stays).

### 8.11 Screen cleared

<img src="images/web/tm-11-cleared.png" width="430" alt="The empty terminal">

Only the prompt remains.

---

## 9. Stats tab

The statistics of use, kept on the guitar. They are updated while you use it and saved regularly and at shutdown.

The whole tab, on a phone (left) and on a computer (right):

<table>
<tr>
<td valign="top" align="center"><a href="images/web/pg-stats-phone.png"><img src="images/web/pg-stats-phone.png" width="240" alt="The whole Stats tab on a phone (1080 x 1920 pixels)"></a><br><em>Phone, 1080 x 1920</em></td>
<td valign="top" align="center"><a href="images/web/pg-stats-pc.png"><img src="images/web/pg-stats-pc.png" width="510" alt="The whole Stats tab on a computer (1920 x 1200 pixels)"></a><br><em>Computer, 1920 x 1200</em></td>
</tr>
</table>

### 9.1 Reset

<img src="images/web/sd-01-reset.png" width="430" alt="The Reset button of the statistics">

**Reset** sets the usage statistics back to zero, after *Reset all statistics?*: the session counter starts again at 1, the current
session at 0, the count of presets used is cleared. The charge of the battery is kept.

### 9.2 Estimated runtime

<img src="images/web/sd-02-runtime.png" width="211" alt="The Estimated runtime card">

How long the battery can still last at the average consumption (same figure as in the header). Turns yellow under 1 hour,
red under 30 minutes.

### 9.3 Current session

<img src="images/web/sd-03-session.png" width="211" alt="The Current session card">

Time since the guitar was switched on.

### 9.4 Total usage

<img src="images/web/sd-04-total.png" width="211" alt="The Total usage card">

Cumulated time of use since the first start (or since the last reset).

### 9.5 Sessions

<img src="images/web/sd-05-boots.png" width="211" alt="The Sessions card">

Number of times the guitar has been started (*boots*).

### 9.6 Real-time consumption

<img src="images/web/sd-06-consumption.png" width="211" alt="The Real-time consumption card">

The power drawn at this moment, in watts, measured by the INA219 sensor.

### 9.7 Session consumption

<img src="images/web/sd-07-session-consumption.png" width="211" alt="The Session consumption card">

The average power since the guitar was switched on.

### 9.8 Voltage

<img src="images/web/sd-08-voltage.png" width="211" alt="The Voltage card">

Battery voltage. Yellow under 7.0 V, red under 6.5 V (a 2S battery goes from 8.4 V full to about 6 V empty).

### 9.9 Current

<img src="images/web/sd-09-current.png" width="211" alt="The Current card">

The current drawn from the battery, in milliamperes.

---

## Appendix A – every message of the page

Native pop-up windows (they cannot be captured) and the short messages that appear at the bottom of the screen for two
seconds. `{name}`, `{ssid}`, `{n}` stand for the name, the network or the number.

| Where | Kind | Message | Meaning |
|---|---|---|---|
| Delete a plugin (3.13) | question | Delete this plugin? | confirms the removal |
| Add a plugin (3.19) | notice | Choose a plugin first | nothing selected |
| Add a plugin (3.20) | message | ✓ {name} added | plugin added |
| Add a plugin (3.20) | notice | Error: Could not add the plugin | the guitar refused the plugin |
| Cancel (3.25) | question | Discard changes and reload the preset? | confirms the cancellation |
| Advanced settings (3.9) | message | ↺ Advanced settings reset | defaults restored |
| Save the preset (3.23) | notice | Preset "{name}" saved! | preset saved |
| Save the preset | notice | No preset loaded | nothing to save |
| Load a preset (4.2) | question | Preset modified without saving. Switch anyway? | unsaved changes would be lost |
| New preset (4.10) | prompt | Enter new preset name (based on current preset): | name of the new preset |
| New preset (4.10) | notice | Preset "{name}" created! | preset created |
| Delete a preset (4.8) | question | Delete this preset? | confirms the deletion |
| Edit window (4.12) | notice | Empty name | the name must not be empty |
| Edit window (4.15) | notice | Rename failed: ... | the new name was refused |
| Edit window (4.9) | notice | Preset not found / No preset selected | the preset no longer exists |
| Recording (5.2) | message | 3... 2... 1... Go! | countdown |
| Recording (5.6) | status | Recording saved | file written |
| Delete a recording (5.14) | question | Delete "{name}"? | confirms the deletion |
| Delete several (5.15) | question | Delete these {n} recordings? (+ names) | confirms the deletion |
| Auto shutdown (7.6) | message | ✓ Auto shutdown enabled / disabled | setting saved |
| Reset battery (7.7) | question | Reset the battery calculation? | confirms |
| Reset battery (7.7) | message | Battery calculation reset | done |
| Plugins Library (7.9) | message | ✓ Saved | file written |
| Plugins Library (7.8) | notice | Invalid JSON: ... | the text is not valid JSON, nothing saved |
| Audio (7.11 to 7.13) | message | ✓ Default volume: N% / ✓ Speaker sink level: N% / ✓ Headphone sink level: N% | setting saved and applied |
| Network (7.18) | notice | SSID required | the network name is empty |
| Network (7.18) | question | Change the WiFi network to "{ssid}"? | first confirmation |
| Network (7.18) | question | No password: join "{ssid}" as an open network? | only with an empty password |
| Network (7.18) | question | WiFi saved. Apply now? This page loses its connection while the Pi changes network; its new IP is shown at the top of the page. Cancel to apply at the next startup. | apply now or at next startup |
| Network (7.18) | notice | Applying the WiFi settings. Reconnect to your network, then reopen the page. | after *OK* |
| Network (7.18) | notice | WiFi updated — restart to apply | after *Cancel* |
| Bluetooth (7.20) | message | ✓ Bluetooth boost: N% | setting saved |
| Bluetooth (7.21) | message | ✓ BT sound volume: N% | setting saved |
| Bluetooth (7.22) | message | Applying buffer change... / ✓ BT buffer changed | buffer applied |
| Bluetooth (7.23, 7.24) | notice | Select a WAV file | no file chosen |
| Bluetooth (7.23, 7.24) | notice | Error: Not a WAV file | the chosen file is not a WAV file |
| Bluetooth (7.23, 7.24) | notice | BT connection sound updated! / BT disconnection sound updated! | sound replaced |
| Backup (7.29) | message | ✓ Backup created: {name} / ✗ Backup failed | result of the backup |
| Delete a backup (7.28) | question | Delete "{name}"? / Delete these {n} backups? | confirms the deletion |
| My backup (7.34) | question | Save current configuration? | confirms |
| My backup (7.34) | notice | Configuration saved! | done |
| My backup (7.34) | question | Restore from backup? Current presets will be replaced. | confirms |
| My backup (7.34) | notice | Backup restored! | done |
| Factory (7.35) | question | Set current presets as factory version? | confirms |
| Factory (7.35) | message | ✓ Factory version saved | done |
| Factory (7.35) | question | Restore all presets to factory version? | confirms |
| Factory (7.35) | notice | Presets restored! | done |
| Custom presets (7.36) | question | Delete all custom presets? This cannot be undone. | confirms |
| Custom presets (7.36) | message | ✓ Custom presets deleted | done |
| Shutdown (7.41) | question | Shut down the RG2W? | confirms |
| Shutdown (7.41) | message | Shutting down... | in progress |
| Restart (7.42) | question | Restart GuitarFX? | confirms |
| Restart (7.42) | message | Restarting... | in progress |
| Terminal (8.5) | notice | Enter the terminal password first | the password field is empty |
| Terminal (8.7) | output | Access denied / Too many attempts, try again in a minute / Timeout (15s) | refused or stopped command |
| Terminal (8.8) | notice | Nothing to copy | no result yet |
| Statistics (9.1) | question | Reset all statistics? | confirms |
| Restore procedure (7.32) | text | File not found | `procedure.txt` is missing on the guitar |
| Problem logs (7.39) | text | No log available | no problem was ever logged |
| Any tab | notice | Error: followed by a reason | an action was refused by the guitar |

Each message is translated by the file `lang/Français.txt`; a missing translation shows the English text.
