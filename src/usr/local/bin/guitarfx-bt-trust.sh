#!/bin/bash
bluetoothctl | while IFS= read -r line; do
    if [[ "$line" =~ "Device" ]] && [[ "$line" =~ "Connected: yes" ]]; then
        MAC=$(echo "$line" | grep -oE '([0-9A-F]{2}:){5}[0-9A-F]{2}')
        [ -n "$MAC" ] && bluetoothctl trust "$MAC"
    fi
done
