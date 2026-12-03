# RG2W — une guitare électrique intelligente sur Raspberry Pi Zero 2 W

> **English summary** — RG2W is a self-contained electric guitar with a built-in multi-effects
> processor. A Raspberry Pi Zero 2 W runs PipeWire + [mod-host](https://github.com/mod-audio/mod-host)
> with LV2 plugins (Guitarix, Calf, ToobAmp, Zam…). The guitar plays through two small amplifiers
> (WM8960 codec), is controlled with a button, a rotary encoder and a push-pull pot, and is configured
> from a web page served by the guitar itself (effect chain, presets, tuner, recorder, battery
> statistics, WiFi). It falls back to its own WiFi access point when no known network is in range.
> The documentation is currently in French; see [`docs/`](docs/). The code and the web page
> (English labels + a French translation file) are meant to be readable by anyone.
> Licence: MIT.

---

RG2W est une guitare autonome : le processeur d'effets, l'ampli, la batterie et le serveur de réglage
sont **dans la guitare**. Pas d'ordinateur, pas de pédalier : on allume, on joue, et on règle tout depuis
un téléphone.

```
Guitare ─ iRig UA (USB) ─▶ PipeWire ─▶ mod-host (chaîne de plugins LV2) ─▶ WM8960 ─▶ 2 × ampli XYSP-5W ─▶ haut-parleurs
                                         ▲
                       page web (Flask, port 80)  ◀── téléphone / PC (WiFi de la maison ou point d'accès RG2W)
                       daemon GPIO (bouton, encodeur, potard, LEDs)
```

## Schéma de câblage

[![Schéma de câblage de RG2W](docs/images/schema-cablage.jpg)](docs/images/schema-cablage.jpg)

*Schéma réalisé par l'auteur. Détails, liste du matériel et brochage : [`docs/materiel.md`](docs/materiel.md).*

## Ce que fait le projet

| | |
|---|---|
| **Effets** | chaîne de plugins LV2 (noise gate, compresseur, overdrive, amplis, chorus, delay, reverb…) modifiable en direct : ajout, ordre, réglages, bypass |
| **Presets** | enregistrés dans la guitare, rangés, colorés (LED RGB), rappelables au bouton ou depuis la page |
| **Commandes physiques** | bouton RGB (preset suivant / précédent / extinction), encodeur (volume, niveau de batterie, accordeur), potard push-pull (mode casque, enregistrement) |
| **Page web** | onglets Effets, Presets, Enregistrements, Accordeur, Réglages, Terminal, Stats ; interface traduisible (français fourni) |
| **Batterie** | 2 × 18650 en série, mesure par INA219, estimation du pourcentage, historique de consommation, extinction propre |
| **WiFi** | se connecte au réseau choisi dans `wifi.txt`, sinon crée son propre point d'accès `RG2W` pour qu'on puisse toujours le régler |
| **Bluetooth** | la guitare apparaît comme enceinte « RG2W » : on peut jouer par-dessus un morceau envoyé par le téléphone |
| **Enregistrement** | capture du son avec effets en WAV, téléchargeable depuis la page |
| **Sécurité** | terminal web protégé par mot de passe (désactivé tant qu'aucun mot de passe n'est défini), voir [`docs/securite.md`](docs/securite.md) |

## Où en est le projet — à lire avant de se lancer

- Le code de ce dépôt est **celui qui tourne dans la guitare** (une seule guitare, un seul prototype),
  à deux exceptions près, ajoutées en préparant ce dépôt et **pas encore essayées sur la guitare** : le mot de
  passe du terminal web (il était écrit en dur dans le code) et la page WiFi (le serveur ne renvoie plus le mot de
  passe WiFi à la page). Voir [`docs/securite.md`](docs/securite.md).
- Les tests automatiques (plus de 1 500 vérifications) tournent sur un PC avec des faux matériels : ils prouvent
  la logique du code, **pas** le comportement électrique ni audio. Voir [`tests/`](tests/) et la section *Tests*.
- **L'installation depuis une carte SD vierge à l'aide de ce dépôt n'a pas encore été rejouée de bout en
  bout** : le script de déploiement est testé sur un faux système de fichiers, et la procédure
  ([`docs/installation.md`](docs/installation.md)) reprend les étapes qui ont servi à construire la guitare,
  mais personne ne l'a encore suivie à zéro. Si vous la suivez, vos retours sont précieux (issues bienvenues).
- `mod-host` n'est **pas** fourni sous forme de binaire : il se compile (GPL‑3.0), voir le guide.
- La page web n'a **aucune authentification**, sauf le terminal : à utiliser sur un réseau de confiance.
  Lire [`docs/securite.md`](docs/securite.md).

## Pour commencer

1. Le matériel : [`docs/materiel.md`](docs/materiel.md) (liste, câblage, brochage GPIO).
2. L'installation : [`docs/installation.md`](docs/installation.md) (carte SD, paquets, plugins, déploiement des fichiers).
3. Le WiFi : [`docs/wifi.md`](docs/wifi.md).
4. Comprendre le fonctionnement : [`docs/fonctionnement.md`](docs/fonctionnement.md) et [`docs/api.md`](docs/api.md).
5. Sécurité : [`docs/securite.md`](docs/securite.md).

Installation rapide, une fois le système de base prêt (Raspberry Pi OS Lite 64 bits, utilisateur `rg2w`) :

```bash
git clone https://github.com/GuillaumeGTHB/RG2W.git
cd RG2W
sudo python3 tools/deploy.py --dry-run          # montre ce qui serait copié, sans rien changer
sudo python3 tools/deploy.py --first-install    # copie les fichiers, règle le système, active les services
sudo python3 tools/deploy.py --random-terminal-password   # (facultatif) active le terminal web
sudo reboot
```

Mise à jour ultérieure : `git pull && sudo python3 tools/deploy.py` (vos presets et réglages ne sont pas écrasés).

## Arborescence

```
src/        miroir du système de fichiers de la guitare (src/usr/local/bin → /usr/local/bin, etc.)
docs/       guides
examples/   wifi.txt d'exemple, presets d'exemple (non installés par défaut)
extras/     protection facultative des profils NetworkManager (overlay en RAM)
tools/      deploy.py (installation / mise à jour), i18n_audit.py (contrôle des traductions)
tests/      tests automatiques (run_all.sh)
```

## Tests

```bash
sudo apt install python3-flask python3-pip     # ou: pip install flask
pip install playwright && playwright install chromium   # seulement pour les tests de l'interface
bash tests/run_all.sh            # tout (environ 1 minute)
bash tests/run_all.sh --quick    # sans les tests en temps réel du GPIO et du navigateur (quelques secondes)
```

Ce qui est vérifié : le script de déploiement sur un faux système de fichiers (`test_deploy.py`), le serveur web
route par route (`test_web.py`), le superviseur WiFi face à un faux NetworkManager (`test_wifi.py`), le démon GPIO
avec de faux boutons, encodeur et potard (`test_gpio.py`), la page dans un vrai navigateur (`test_ui.py`), et le
contenu du dépôt : presets, scripts, services, traductions, liens de la documentation, absence de données
personnelles (`test_content.py`). Aucun de ces tests ne touche au réseau ni au système de la machine qui les lance.

## Licence et crédits

Code sous licence **MIT** (voir [`LICENSE`](LICENSE)). Les logiciels tiers (PipeWire, mod-host, plugins
LV2 Guitarix / Calf / ToobAmp / Zam, Flask, etc.) gardent leurs propres licences ; ils sont installés depuis
leurs sources officielles et ne sont pas redistribués ici, à une exception près : `src/home/rg2w/.config/wireplumber/scripts/monitors/bluez.lua`
est une copie modifiée d'un script de WirePlumber (MIT, © Collabora, l'en-tête d'origine est conservé). Les sons de notification
Bluetooth du dépôt sont de simples tons de synthèse créés pour le projet.

Les noms de presets d'exemple (`examples/presets/`) citent des guitaristes et des morceaux comme simple
indication de style ; aucun enregistrement ni partition n'est inclus.
