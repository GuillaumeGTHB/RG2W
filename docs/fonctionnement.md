# Fonctionnement

## Vue d'ensemble

```
                         ┌──────────────────────── Raspberry Pi Zero 2 W ─────────────────────────┐
 guitare ─▶ iRig UA ─USB─▶  PipeWire ─▶ mod-host (cœur 3) ─▶ PipeWire ─▶ WM8960 ─I²S─▶ 2 × XYSP-5W ─▶ HP
                         │      ▲            ▲                                  ▲                  │
                         │      │       commandes TCP :5555                  GPIO 22 = mute        │
                         │      │            │                                                    │
                         │  guitarfx_chain.py (état de la chaîne, liens pw-link)                   │
                         │      ▲                           ▲                                      │
                         │  guitarfx-web.py  ◀── SIGUSR1 ──▶ guitarfx-gpio.py ◀── bouton, encodeur, potard
                         │  (Flask, port 80)                 (LEDs, batterie, veille, accordeur)    │
                         │      ▲                                                                  │
                         │  guitarfx-wifi.py (réseau / point d'accès)         bluetooth (A2DP)      │
                         └──────┼──────────────────────────────────────────────────────────────────┘
                          téléphone / PC : http://rg2w.local
```

## Les programmes (`src/usr/local/bin/`)

| Fichier | Rôle |
|---|---|
| `guitarfx-start.sh` | lancé par le service `guitarfx` : règle PipeWire et la carte WM8960, lance `mod-host` sur le cœur 3, charge la chaîne audio, démarre le Bluetooth, lance le démon GPIO, puis le serveur web (au premier plan) |
| `guitarfx-web.py` | serveur Flask (port 80) : page de réglage, API, mesure de la batterie (INA219), statistiques, accordeur, enregistreur, sauvegardes |
| `guitarfx-gpio.py` | démon des commandes physiques : bouton, encodeur, potard push-pull, LEDs, mute des amplis, veille, accordeur de la guitare |
| `guitarfx_chain.py` | état de la chaîne de plugins (`current_chain.json`), chargement d'un preset, branchements PipeWire (`pw-link`) |
| `guitarfx_preset.py` | dialogue avec `mod-host` (socket TCP local, port 5555) ; relance `mod-host` s'il ne répond plus |
| `guitarfx_lv2.py` | catalogue **fixe** de plugins LV2 par catégorie ; lit les réglages de chacun avec `lv2info` et les met en cache (`plugins_cache.json`) |
| `guitarfx-wifi.py` | supervision du WiFi (voir [`wifi.md`](wifi.md)) — service `guitarfx-wifi`, séparé du reste |
| `guitarfx-bt-trust.sh`, `guitarfx-bt-notify.sh` | Bluetooth : appareils de confiance automatiquement ; sons de connexion / déconnexion et gain du flux entrant |

## Démarrage

1. systemd lance `guitarfx.service` (utilisateur `rg2w`, `XDG_RUNTIME_DIR=/run/user/1000` ; la session persistante
   `enable-linger` fait démarrer PipeWire sans connexion), qui exécute `guitarfx-start.sh`.
2. Le script met le CPU en mode « performance », attend PipeWire, fixe la taille de buffer (256 par défaut), vérifie la
   carte WM8960 (recharge ses pilotes si elle est absente) et règle ses volumes.
3. `mod-host` est lancé sur le cœur 3 réservé (`isolcpus=3`) avec `LV2_PATH=/usr/lib/lv2`. Le script attend l'iRig puis
   charge soit la chaîne sauvegardée (`current_chain.json`), soit le premier preset.
4. En arrière-plan : Bluetooth (alias « RG2W », visible en permanence, appairage sans code), puis le démon GPIO (5 s plus
   tard). Le serveur web reste au premier plan : s'il s'arrête en erreur, systemd relance le service après 10 s.

La LED d'état (GPIO 16) est allumée pendant ce temps et s'éteint quand tout est prêt.

## La chaîne audio

Un **preset** est un fichier JSON (`/usr/local/share/guitarfx/presets/*.json`) :

| Champ | Sens |
|---|---|
| `name` | nom affiché |
| `led_color` / `led_color_hex` | couleur de la LED RGB (nom ou `#rrggbb` choisi dans la page) |
| `order` | place dans la liste (le bouton parcourt les presets dans cet ordre) |
| `vol_min`, `vol_max`, `vol_step` | plage du volume matériel pour ce preset |
| `quantum` | taille de buffer PipeWire appliquée avec ce preset |
| `on_button` | `false` = le preset est exclu des clics du bouton (reste accessible depuis la page) |
| `plugins` | liste ordonnée : `uri` LV2, `params` (valeurs), `enabled`, `instance`, noms des ports d'entrée/sortie |
| `connections` | (facultatif) liens explicites entre ports |

Le fichier s'appelle `N_nom.json` pour les presets de base (`1_clean`, `2_chorus`, `3_lead`, `4_metal`, `5_crunch`) et
`custom_*.json` pour ceux que vous créez depuis la page. Charger un preset : `guitarfx_chain.py` charge chaque plugin dans
`mod-host` par commande TCP, règle ses paramètres, puis relie les ports avec `pw-link`
(`iRig → plugin 1 → … → plugin N → WM8960`). Une chaîne vide = silence.

Le catalogue (`guitarfx_lv2.py`) est une liste d'URI LV2 : Calf, Guitarix, Zam, ToobAmp et quelques autres (par catégorie :
dynamique, distorsions, amplis, simulateurs de baffle, modulation, delay, reverb…). `plugins_ui.json` décrit comment la
page présente chaque plugin (boutons, potards, échelle d'affichage 0–10). Pour ajouter un plugin, ajoutez son URI à la
catégorie voulue, supprimez `plugins_cache.json` et redémarrez le service.

## Le serveur web et le démon GPIO

- Le serveur prévient le démon GPIO par **`SIGUSR1`** quand le preset actif ou la liste change, ou avant une extinction
  demandée depuis la page (fichiers-drapeaux dans `/tmp`).
- Le démon GPIO parle au serveur par HTTP local (`127.0.0.1`) : il lui notifie ses changements de preset (statistiques) et
  lit la batterie. **Seul le serveur lit l'INA219.**
- Le potard push‑pull : l'état « casque » est partagé par `/tmp/guitarfx_headphone` ; l'enregistrement en cours par
  `/tmp/guitarfx_recording` (pid de `ffmpeg` + nom du fichier), si bien que la page et le potard voient le même état.

## Batterie

Comptage coulombien (courant mesuré par l'INA219) recalé sur la tension. Pack de référence : 2 × 18650 en série,
3 500 mAh, plage de 6,0 V (vide) à 8,2 V (plein). Constantes en tête de la section « BATTERIE » de `guitarfx-web.py`.
Au démarrage, la LED RGB donne le niveau : rouge ≤ 25 %, orange ≤ 50 %, bleu ≤ 75 %, vert au-delà. L'historique de
consommation et les statistiques d'usage sont dans `stats.json`.

## Enregistrement, accordeur, Bluetooth

- **Enregistrement** : `ffmpeg` capture la sortie (avec effets, avant les amplis) vers
  `/home/rg2w/Audio Backup/*.wav` ; démarrage / arrêt depuis la page ou par le potard push‑pull.
- **Accordeur** : détection de hauteur par `aubio` (algorithme YIN) sur le flux de l'entrée guitare, lue avec `pw-record`.
  Deux accordeurs existent : celui de la page et celui de la guitare (appui long sur l'encodeur, affichage sur la LED).
  Les noms de notes sont en solfège français (limite connue).
- **Bluetooth** : la guitare est un « haut-parleur » : le son du téléphone est mélangé à la guitare. Des sons signalent une
  connexion et une déconnexion (`bt_connect.wav` / `bt_disconnect.wav`, remplaçables depuis la page). Le gain du flux
  entrant et la taille de buffer Bluetooth se règlent dans *Réglages*.

## Fichiers de données (`/usr/local/share/guitarfx/`)

Créés et modifiés par la guitare ; `tools/deploy.py` ne les écrase pas.

| Fichier / dossier | Contenu |
|---|---|
| `presets/*.json` | presets (de base et `custom_*`) ; `presets/backup/` et `presets/factory/` : copies créées par la page (*sauvegarder*, *réinitialiser*) |
| `current_chain.json` | chaîne en cours (présente au prochain démarrage) |
| `current_volume.txt`, `default_volume.txt`, `sink_speakers.txt`, `sink_headphone.txt` | volumes |
| `bt_gain.txt`, `bt_sound_vol.txt`, `bt_connect.wav`, `bt_disconnect.wav` | réglages Bluetooth |
| `sleep_config.txt` | veille automatique |
| `last_preset.txt` | dernier preset joué (pour le double-clic au démarrage) |
| `stats.json` | statistiques d'usage et batterie |
| `plugins_cache.json` | réglages des plugins lus avec `lv2info` (reconstruit si absent) |
| `plugins_ui.json` | présentation des plugins dans la page |
| `web/` | `index.html`, `favicon.svg`, `lang/*.txt` (traductions) |

Journaux temporaires dans `/tmp/` (perdus à l'extinction) : `mod-host.log`, `gpio.log`, `bt-agent.log`, `bt-notify.log`,
`bt-trust.log`.

## Traduire la page

La page est écrite en anglais. Chaque fichier `web/lang/<Langue>.txt` contient des lignes `texte anglais = traduction`
(le nom du fichier devient le choix dans la liste des langues). `tools/i18n_audit.py` signale les textes sans traduction, les
traductions inutilisées, les doublons et les `{variables}` qui ne correspondent pas.
