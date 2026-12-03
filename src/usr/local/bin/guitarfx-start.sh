#!/bin/bash
echo "Starting GuitarFX (PipeWire)..."

export XDG_RUNTIME_DIR=/run/user/$(id -u)

# CPU performance
echo performance | sudo tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor > /dev/null 2>&1 || true

killall jackd alsa_in mod-host 2>/dev/null

# Wait for PipeWire
for i in $(seq 1 15); do
    pw-cli info 0 >/dev/null 2>&1 && echo "PipeWire OK" && break
    echo "Waiting for PipeWire... $i"
    sleep 1
done

# Minimum latency
pw-metadata -n settings 0 clock.force-quantum 256

# WM8960 - reload the driver if needed
if ! aplay -l 2>/dev/null | grep -q wm8960; then
    echo "WM8960 missing - trying to reload..."
    sudo modprobe -r snd_soc_simple_card 2>/dev/null
    sudo modprobe -r snd_soc_wm8960 2>/dev/null
    sudo modprobe -r snd_soc_bcm2835_i2s 2>/dev/null
    sleep 2
    sudo modprobe snd_soc_bcm2835_i2s 2>/dev/null
    sleep 1
    sudo modprobe snd_soc_wm8960 2>/dev/null
    sleep 2
    sudo modprobe snd_soc_simple_card 2>/dev/null
    sleep 3
fi

# WM8960
amixer -c wm8960soundcard sset 'Playback' 100%
amixer -c wm8960soundcard sset 'Speaker' 100%
amixer -c wm8960soundcard sset 'Left Output Mixer PCM' on
amixer -c wm8960soundcard sset 'Right Output Mixer PCM' on

# Default devices
pactl set-default-sink alsa_output.platform-soc_sound.stereo-fallback
SINK_PCT=$(cat /usr/local/share/guitarfx/sink_speakers.txt 2>/dev/null || echo 200)
pactl set-sink-volume @DEFAULT_SINK@ ${SINK_PCT}%
pactl set-default-source alsa_input.usb-IK_Multimedia_iRig_UA-00.analog-stereo
pactl set-source-volume alsa_input.usb-IK_Multimedia_iRig_UA-00.analog-stereo 100%
pactl set-sink-volume alsa_output.platform-soc_sound.stereo-fallback 100%

# mod-host via PipeWire (AUDIO FIRST)
LV2_PATH=/usr/lib/lv2 taskset -c 3 pw-jack mod-host > /tmp/mod-host.log 2>&1 &
sleep 1

# Wait for the iRig UA to be available in PipeWire
for i in $(seq 1 15); do
    pw-link -o 2>/dev/null | grep -q "iRig" && echo "iRig OK" && break
    echo "Waiting for iRig UA... $i"
    sleep 1
done
# Load the audio chain
python3 -c "
import sys
sys.path.insert(0, '/usr/local/bin')
from guitarfx_chain import apply_chain, get_state, load_preset_to_chain
import glob
state = get_state()
if state['chain']:
    apply_chain()
else:
    files = sorted(glob.glob('/usr/local/share/guitarfx/presets/*.json'))
    if files:
        load_preset_to_chain(files[0])
print('Chain OK')
"

pactl set-default-sink alsa_output.platform-soc_sound.stereo-fallback
SINK_PCT=$(cat /usr/local/share/guitarfx/sink_speakers.txt 2>/dev/null || echo 200)
pactl set-sink-volume @DEFAULT_SINK@ ${SINK_PCT}%
echo "Guitar ready!"

# Bluetooth in the background
(
    sleep 10
    rfkill unblock bluetooth
    bluetoothctl power on
    bluetoothctl system-alias "RG2W"
    bluetoothctl discoverable-timeout 0
    bluetoothctl discoverable on
    bluetoothctl pairable on
    setsid /usr/local/bin/guitarfx-bt-trust.sh >> /tmp/bt-trust.log 2>&1 &
    setsid /usr/local/bin/guitarfx-bt-notify.sh >> /tmp/bt-notify.log 2>&1 &
    bt-agent -c NoInputNoOutput >> /tmp/bt-agent.log 2>&1
) &

# Start GPIO after the audio chain
(sleep 5 && python3 /usr/local/bin/guitarfx-gpio.py >> /tmp/gpio.log 2>&1) &

python3 /usr/local/bin/guitarfx-web.py
