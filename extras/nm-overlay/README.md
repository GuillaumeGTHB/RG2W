# Protection facultative des profils NetworkManager

Cette protection est **facultative** et n'est pas installée par `tools/deploy.py`.

## À quoi ça sert

Sur la guitare d'origine, les profils WiFi de NetworkManager (`/etc/NetworkManager/system-connections/`) sont montés
en **overlay** : un dossier « doré » (`/etc/NetworkManager/system-connections-golden/`) contient le profil sûr, et toute
modification faite par-dessus est stockée en mémoire (`/run/nm-overlay/`) et disparaît à l'arrêt. L'idée : un profil perdu ou
abîmé par une coupure de courant ne peut pas empêcher la guitare de retrouver son WiFi au démarrage suivant.
C'est une hypothèse de conception, pas une panne reproduite.

Conséquence à connaître : **tant que l'overlay est actif, un profil créé ou modifié avec `nmcli` n'est pas conservé après un
redémarrage**. C'est voulu ; c'est aussi pourquoi le service `guitarfx-wifi` recrée ses profils à chaque démarrage à partir de
`wifi.txt`.

## Installation

```bash
# 1. le profil sûr : un fichier .nmconnection pour votre réseau, dans le dossier « doré »
sudo mkdir -p /etc/NetworkManager/system-connections-golden
sudo tee /etc/NetworkManager/system-connections-golden/MonReseau.nmconnection > /dev/null <<EOF2
[connection]
id=MonReseau
uuid=$(cat /proc/sys/kernel/random/uuid)
type=wifi
autoconnect=true

[wifi]
mode=infrastructure
ssid=MonReseau

[wifi-security]
auth-alg=open
key-mgmt=wpa-psk
psk=MonMotDePasse

[ipv4]
method=auto

[ipv6]
addr-gen-mode=default
method=auto
EOF2
sudo chmod 600 /etc/NetworkManager/system-connections-golden/MonReseau.nmconnection
sudo chown root:root /etc/NetworkManager/system-connections-golden/MonReseau.nmconnection

# 2. les deux fichiers systemd de ce dossier
sudo cp extras/nm-overlay/etc/systemd/system/nm-connections-overlay.service /etc/systemd/system/
sudo mkdir -p /etc/systemd/system/NetworkManager.service.d
sudo cp extras/nm-overlay/etc/systemd/system/NetworkManager.service.d/overlay-dependency.conf /etc/systemd/system/NetworkManager.service.d/

# 3. activation
sudo systemctl daemon-reload
sudo systemctl enable nm-connections-overlay
sudo reboot
```

Vérification : `mount | grep system-connections` doit montrer un système `overlay`, et `ping 8.8.8.8` doit répondre.

> Le dossier « doré » contient un mot de passe WiFi : ne le copiez jamais dans un dépôt public.
> **Test conseillé avant d'en dépendre** : gardez un accès console ou le point d'accès `RG2W` sous la main.

## Retour en arrière

```bash
sudo systemctl disable nm-connections-overlay
sudo rm /etc/systemd/system/nm-connections-overlay.service /etc/systemd/system/NetworkManager.service.d/overlay-dependency.conf
sudo systemctl daemon-reload && sudo reboot
```
