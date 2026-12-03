#!/bin/bash
export XDG_RUNTIME_DIR=/run/user/1000
sleep 5
CONNECTED=false

play_sound(){
    FILE=$1
    (
        flock -x 200
        VOL=$(cat /usr/local/share/guitarfx/bt_sound_vol.txt 2>/dev/null)
        [ -z "$VOL" ] && VOL=120
        CUR=$(amixer -c wm8960soundcard sget Headphone 2>/dev/null | grep -oP '\d+(?= \[\d+%\])' | head -1)
        amixer -c wm8960soundcard sset Headphone "$VOL" 2>/dev/null
        pw-cat --playback "$FILE" 2>/dev/null
        [ -n "$CUR" ] && amixer -c wm8960soundcard sset Headphone "$CUR" 2>/dev/null
    ) 200>/tmp/guitarfx_btsound.lock
}

apply_bt_gain(){
    GAIN=$(cat /usr/local/share/guitarfx/bt_gain.txt 2>/dev/null)
    [ -z "$GAIN" ] && GAIN=1.5
    ID=$(wpctl status 2>/dev/null | grep "bluez_input" | grep -oP '^\s*\K[0-9]+' | head -1)
    [ -n "$ID" ] && wpctl set-volume "$ID" "$GAIN" 2>/dev/null
}

while true; do
    if bluetoothctl devices Connected 2>/dev/null | grep -q "Device"; then
        if [ "$CONNECTED" = "false" ]; then
            CONNECTED=true
            play_sound /usr/local/share/guitarfx/bt_connect.wav &
        fi
                # Re-apply the gain continuously while connected: covers the case
                # where the audio stream does not exist yet (slow boot, music paused
                # then resumed...) without depending on a fixed time window
        apply_bt_gain
    else
        if [ "$CONNECTED" = "true" ]; then
            CONNECTED=false
            play_sound /usr/local/share/guitarfx/bt_disconnect.wav &
        fi
    fi
    sleep 1
done
