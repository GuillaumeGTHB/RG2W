# Installation

> **Statut honnête** : ce guide reprend les étapes qui ont servi à monter la guitare d'origine, nettoyées et
> réordonnées pour utiliser `tools/deploy.py`. Le script de déploiement est testé sur un faux système de
> fichiers (voir `tests/`), mais **l'ensemble n'a pas encore été rejoué sur une carte SD vierge**. Chaque
> étape indique comment vérifier qu'elle a fonctionné ; en cas de doute, ouvrez une *issue* avec la sortie
> de la commande qui échoue.

Tout se fait en SSH depuis un PC (PuTTY, Terminal, etc.). Aucune étape ne demande de copier des fichiers à la
main : on clone le dépôt sur le Pi et on lance un script.

## 0. Prérequis

- Le matériel monté et vérifié ([`materiel.md`](materiel.md)).
- Une carte microSD, un PC avec le logiciel *Raspberry Pi Imager*, un réseau WiFi 2,4 GHz avec accès Internet
  pour l'installation.
- L'utilisateur du système **doit s'appeler `rg2w`** et avoir l'identifiant 1000 (c'est le premier utilisateur créé
  par l'Imager) : `/home/rg2w` et `/run/user/1000` sont écrits dans le code et dans les services.

## 1. Préparer la carte SD

Dans *Raspberry Pi Imager* : appareil **Raspberry Pi Zero 2 W**, système **Raspberry Pi OS Lite (64 bits)**
(Debian 13 « Trixie »). Dans les options de personnalisation :

| Option | Valeur |
|---|---|
| Nom d'hôte | `RG2W` (la page sera alors joignable sur `http://rg2w.local`) |
| Utilisateur | `rg2w` + un **mot de passe de votre choix** (ne le réutilisez pas ailleurs) |
| WiFi | votre réseau (2,4 GHz) et son mot de passe ; pays de régulation = votre pays |
| Services | SSH activé (mot de passe, ou mieux : clé publique) |

Écrivez la carte, insérez-la dans le Pi, mettez sous tension et attendez 1 à 2 minutes.

```bash
ssh rg2w@rg2w.local          # ou l'adresse IP donnée par votre box
```

## 2. Paquets système

```bash
sudo apt update && sudo apt full-upgrade -y
sudo DEBIAN_FRONTEND=noninteractive apt install -y \
  pipewire pipewire-pulse pipewire-jack pipewire-alsa pipewire-audio-client-libraries wireplumber \
  libspa-0.2-bluetooth pulseaudio-utils bluez bluez-tools rfkill iw psmisc upower alsa-utils ffmpeg \
  calf-plugins guitarix-lv2 zam-plugins lilv-utils \
  python3-flask python3-rpi.gpio python3-smbus python3-aubio python3-pip i2c-tools netcat-openbsd \
  git build-essential pkg-config libreadline-dev liblilv-dev liblo-dev libfftw3-dev libjack-jackd2-dev
python3 -m pip install pi-ina219 --break-system-packages     # en tant que rg2w (pas sudo)
```

`calf-plugins`, `guitarix-lv2`, `zam-plugins` et `lilv-utils` sont **obligatoires** : le catalogue de plugins
proposés est fixe (`guitarfx_lv2.py`) et les réglages de chacun sont lus avec `lv2info` (paquet `lilv-utils`).
`ffmpeg` sert à l'enregistrement.

`python3-aubio` sert aux deux accordeurs (guitare et page web) ; versions de référence sur la guitare d'origine :
`python3-aubio` 0.4.9 (paquet Debian) et `pi-ina219` 1.4.1 (installé par `pip`, avec ses dépendances, dans `~/.local`).

> Note : `python3-aubio` ne figurait pas dans la procédure d'origine alors que le code l'importe ; il est ajouté ici.
> Sans lui, les accordeurs ne fonctionnent pas.

Vérification : `python3 -c "import flask, RPi.GPIO, ina219, aubio; print('ok')"` doit afficher `ok`.

## 3. ToobAmp (amplis et pédales supplémentaires)

Installer le paquet `.deb` précompilé (ne **pas** compiler ToobAmp : c'est long et fragile sur un Pi Zero) :

```bash
cd /tmp
# Page des versions : https://github.com/rerdavies/ToobAmp/releases
# Choisir le fichier .deb pour Raspberry Pi 64 bits (son nom se termine par arm64 ou aarch64).
wget <adresse du fichier .deb copiée depuis la page des versions>
sudo apt-get install -y ./toobamp_<version>_<architecture>.deb       # apt-get, pas « apt »
ls /usr/lib/lv2 | grep -i toob                                       # doit lister des dossiers *.lv2
```

La version qui a servi au développement est la **1.2.75**. Une version plus récente devrait convenir mais n'a pas
été essayée ; une version « expérimentale » (pré‑version) est à éviter. Le nom exact du fichier peut varier d'une
version à l'autre : prenez celui qui est affiché sur la page.

## 4. mod-host (le moteur de plugins)

`mod-host` n'est pas fourni en binaire dans ce dépôt (licence GPL‑3.0 : on ne redistribue pas un binaire sans
ses sources). On le compile :

```bash
cd /tmp
git clone https://github.com/mod-audio/mod-host.git
cd mod-host
make
sudo make install            # installe /usr/local/bin/mod-host
which mod-host               # doit afficher /usr/local/bin/mod-host
```

> La version/le commit de `mod-host` utilisé dans la guitare d'origine n'est pas connu (le programme n'affiche pas
> sa version) ; ces commandes n'ont pas été rejouées sur le Pi. Si la compilation échoue, copiez le message d'erreur dans une *issue*.

## 5. Récupérer le dépôt et déployer

```bash
cd ~
git clone https://github.com/GuillaumeGTHB/RG2W.git
cd RG2W
sudo python3 tools/deploy.py --dry-run          # lit seulement : liste ce qui serait installé
sudo python3 tools/deploy.py --first-install
```

`--first-install` fait, en plus de la copie des fichiers de `src/` :

- ajoute (s'ils manquent) les lignes de `config.txt` (I²S, WM8960, I²C, USB hôte) et `isolcpus=3 rcu_nocbs=3`
  à `cmdline.txt` (en gardant une seule ligne) ; les doublons exacts de ces lignes sont supprimés ;
- crée `/boot/firmware/wifi.txt` s'il n'existe pas, avec un **mot de passe aléatoire** pour le point d'accès de
  secours (il est affiché une fois) ;
- autorise Python à écouter sur le port 80 (`setcap cap_net_bind_service`) ;
- active la session utilisateur persistante (`loginctl enable-linger rg2w`) pour que PipeWire démarre sans connexion ;
- active les services `guitarfx`, `guitarfx-wifi` et `upower` (ils démarrent au prochain démarrage) ;
- vérifie chaque fichier `sudoers` avec `visudo -c` **avant** de l'installer ;
- sauvegarde dans `/var/backups/rg2w/<date>/` tout fichier qu'il remplace (`--restore <dossier>` pour revenir en arrière).

Ce que le script **ne fait pas** : il ne touche jamais au réseau en cours, ne redémarre pas le service WiFi, et
n'écrase pas vos presets (voir [`fonctionnement.md`](fonctionnement.md)).

Les fichiers de `src/` qui sont des **données** (presets, `plugins_ui.json`, sons Bluetooth) ne sont installés que
s'ils n'existent pas encore ; `--force-data` les écrase (avec sauvegarde).

## 6. Mot de passe du terminal web (facultatif)

Sans mot de passe, l'onglet *Terminal* de la page est **désactivé** (c'est le réglage sûr par défaut).

```bash
sudo python3 tools/deploy.py --random-terminal-password     # génère et affiche UNE fois un mot de passe
# ou, pour choisir le vôtre :
sudo python3 tools/deploy.py --set-terminal-password
# pour le désactiver à nouveau :
sudo python3 tools/deploy.py --disable-terminal
```

Le mot de passe est stocké dans `/etc/guitarfx/terminal_password` (lisible par `rg2w` seulement) et relu à chaque
requête : pas besoin de redémarrer. Lire [`securite.md`](securite.md) avant de l'activer.

## 7. WiFi

Si vous avez renseigné votre WiFi dans l'Imager, il fonctionne déjà. Pour le configurer ou le changer : éditez
`/boot/firmware/wifi.txt` (créé par `--first-install`, modèle dans `examples/wifi.txt.example`), ou faites-le
depuis la page (*Réglages → Network*). Détails dans [`wifi.md`](wifi.md).

```bash
sudo nano /boot/firmware/wifi.txt
```

## 8. Redémarrer et vérifier

```bash
sudo reboot
```

Après environ 45 secondes, la LED d'état s'éteint et la page répond sur `http://rg2w.local` (ou l'adresse IP
affichée par votre box). Contrôles :

```bash
systemctl is-active guitarfx guitarfx-wifi          # active / active
pw-cli info 0 >/dev/null && echo "PipeWire OK"
aplay -l | grep -i wm8960                           # la carte son WM8960 est vue
pw-link -o | grep -i irig                           # l'entrée guitare est vue (iRig branché)
curl -s localhost/api/state | head -c 300            # le serveur répond
journalctl -u guitarfx -n 60 --no-pager             # pas de « Traceback »
```

Au premier démarrage, la guitare lit les réglages de chaque plugin avec `lv2info` et les range dans
`plugins_cache.json` ; cela peut prendre une à deux minutes sur un Pi Zero. Les journaux de `mod-host`, du démarrage GPIO et du Bluetooth sont dans `/tmp/`
(`mod-host.log`, `gpio.log`, `bt-*.log`) ; le journal systemd est volatil (perdu à l'extinction).

## 9. Réglages du système (déjà faits par `--first-install`, rappelés pour mémoire)

| Réglage | Fichier |
|---|---|
| Connexion automatique sur la console | `etc/systemd/system/getty@tty1.service.d/autologin.conf` |
| Bluetooth sans session graphique | `etc/wireplumber/wireplumber.conf.d/51-bluetooth-headless.conf`, `…/53-no-suspend.conf`, `upower.service.d/headless.conf`, et `~/.config/wireplumber/scripts/monitors/bluez.lua` |
| L'iRig n'est pas repris automatiquement par PipeWire | `etc/wireplumber/wireplumber.conf.d/55-no-auto-irig.conf` |
| Priorité temps réel pour le groupe `audio` | `etc/security/limits.d/audio.conf` |
| Droits sudo limités (extinction, sauvegardes, gouverneur CPU) | `etc/sudoers.d/guitarfx-*` |
| WiFi : pas d'économie d'énergie | `etc/NetworkManager/conf.d/99-rg2w-wifi-powersave.conf` |

`bluez.lua` est une copie modifiée du script de WirePlumber qui gère le Bluetooth : si WirePlumber est mis à jour par
`apt`, cette copie continue de passer avant la version du système. Si le Bluetooth se comporte étrangement après une
mise à jour, essayez sans ce fichier (il se trouve dans `/home/rg2w/.config/wireplumber/scripts/monitors/`).

Les profils NetworkManager peuvent en plus être protégés par un overlay en RAM : voir
[`../extras/nm-overlay/README.md`](../extras/nm-overlay/README.md) (facultatif).

## Dépannage rapide

| Symptôme | Piste |
|---|---|
| Pas de son | `aplay -l` montre-t-il `wm8960` ? `journalctl -u guitarfx` ; `/tmp/mod-host.log` ; l'iRig est‑il branché au démarrage ? |
| La page ne répond pas | `systemctl status guitarfx` ; le port 80 exige le `setcap` de l'étape 5 (`getcap $(readlink -f $(which python3))`) ; après une mise à jour de `python3`, relancer `sudo python3 tools/deploy.py --first-install` |
| Le Pi est injoignable | attendre 2 min ; chercher le réseau WiFi `RG2W` (point d'accès de secours, voir `wifi.md`) |
| `mod-host` absent | `which mod-host` ; refaire l'étape 4 |
| Liste de plugins vide ou incomplète | supprimer `/usr/local/share/guitarfx/plugins_cache.json` puis `sudo systemctl restart guitarfx` ; `lv2info <URI>` doit répondre pour chaque plugin (paquets Calf, Guitarix, Zam, ToobAmp installés ?) |
| Le Bluetooth ne se connecte pas | `bluetoothctl show` (Powered: yes) ; `/tmp/bt-agent.log` |
| La batterie affiche n'importe quoi | `i2cdetect -y 1` doit montrer `40` ; vérifier le shunt et `CELL_MAH`/`V_MIN`/`V_MAX` |

## À ne jamais faire

- Ne pas mettre `systemd.run=` dans `cmdline.txt` (le démarrage se bloque).
- Ne pas compiler ToobAmp depuis les sources (utiliser le `.deb`).
- Ne pas installer le `.deb` avec `apt` (utiliser `apt-get install ./fichier.deb`).
- Ne pas redémarrer au milieu de l'installation.
- Ne pas publier une sauvegarde faite depuis la page : elle contient le mot de passe WiFi (voir `securite.md`).
