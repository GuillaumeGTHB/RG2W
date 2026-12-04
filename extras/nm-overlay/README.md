# Optional protection of the NetworkManager profiles

This protection is **optional** and is not installed by `tools/deploy.py`.

## What it is for

On the prototype, NetworkManager's WiFi profiles (`/etc/NetworkManager/system-connections/`) are mounted as an
**overlay**: a "golden" folder (`/etc/NetworkManager/system-connections-golden/`) holds the known-good profile, and any
change made on top of it is stored in memory (`/run/nm-overlay/`) and disappears at shutdown. The idea: a profile lost or
damaged by a power cut cannot prevent the guitar from finding its WiFi at the next boot.
This is a design assumption, not a reproduced failure.

A consequence to be aware of: **as long as the overlay is active, a profile created or modified with `nmcli` is not kept
after a reboot**. This is intended; it is also why the `guitarfx-wifi` service recreates its profiles at every startup
from `wifi.txt`.

## Installation

Do it right after the first SSH login, **before** installing any package, and check the network after the reboot
(see [`docs/05-installation.md`](../../docs/05-installation.md), step 1b).

```bash
# 1. the known-good profile: a .nmconnection file for your network, in the "golden" folder
sudo mkdir -p /etc/NetworkManager/system-connections-golden
sudo tee /etc/NetworkManager/system-connections-golden/MyNetwork.nmconnection > /dev/null <<EOF2
[connection]
id=MyNetwork
uuid=$(cat /proc/sys/kernel/random/uuid)
type=wifi
autoconnect=true

[wifi]
mode=infrastructure
ssid=MyNetwork

[wifi-security]
auth-alg=open
key-mgmt=wpa-psk
psk=MyPassword

[ipv4]
method=auto

[ipv6]
addr-gen-mode=default
method=auto
EOF2
sudo chmod 600 /etc/NetworkManager/system-connections-golden/MyNetwork.nmconnection
sudo chown root:root /etc/NetworkManager/system-connections-golden/MyNetwork.nmconnection

# 2. the two systemd files from this folder
sudo cp extras/nm-overlay/etc/systemd/system/nm-connections-overlay.service /etc/systemd/system/
sudo mkdir -p /etc/systemd/system/NetworkManager.service.d
sudo cp extras/nm-overlay/etc/systemd/system/NetworkManager.service.d/overlay-dependency.conf /etc/systemd/system/NetworkManager.service.d/

# 3. enable
sudo systemctl daemon-reload
sudo systemctl enable nm-connections-overlay
sudo reboot
```

Check: `mount | grep system-connections` must show an `overlay` file system, and `ping 8.8.8.8` must answer.

> The "golden" folder contains a WiFi password: never copy it into a public repository.
> **Recommended test before relying on it**: keep console access or the `RG2W` access point at hand.

## Rolling back

```bash
sudo systemctl disable nm-connections-overlay
sudo rm /etc/systemd/system/nm-connections-overlay.service /etc/systemd/system/NetworkManager.service.d/overlay-dependency.conf
sudo systemctl daemon-reload && sudo reboot
```
