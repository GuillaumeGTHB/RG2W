# API HTTP

Le serveur (`guitarfx-web.py`, Flask, port 80) sert la page et une API JSON : la page n'utilise rien d'autre, vous pouvez
donc piloter la guitare avec `curl`. **Il n'y a aucune authentification** (sauf le mot de passe du terminal) : voir
[`securite.md`](securite.md).

Conventions : les réponses sont du JSON ; les erreurs ont la forme `{"ok": false, "error": "message en anglais"}` (la page
les traduit). Les requêtes `POST` envoient un corps JSON (`Content-Type: application/json`). Le détail des paramètres se lit
dans le code : une fonction par route, dans `src/usr/local/bin/guitarfx-web.py`.

```bash
curl -s http://rg2w.local/api/state
curl -s -X POST http://rg2w.local/api/presets/load -H 'Content-Type: application/json' \
     -d '{"file": "/usr/local/share/guitarfx/presets/1_clean.json"}'
```

## État et système

| Route | Rôle |
|---|---|
| `GET /` | la page |
| `GET /api/state` | chaîne en cours, preset actif, couleur, bornes de volume, volume matériel |
| `GET /api/ip` | adresses IPv4 de la guitare (affichées sous le logo de la page) |
| `GET /api/cpu`, `/api/temp` | charge et température du processeur |
| `GET /api/instant` | tension, courant, puissance, énergie (INA219) |
| `GET /api/bt_status` | un appareil Bluetooth est-il connecté ? |
| `POST /api/restart_service` | redémarre le service `guitarfx` |
| `POST /api/shutdown` | éteint la guitare proprement (amplis coupés, statistiques sauvegardées) |

## Presets et chaîne d'effets

| Route | Rôle |
|---|---|
| `GET /api/presets` | liste des presets (nom, fichier, couleur, ordre, volumes, `on_button`, `is_custom`) |
| `POST /api/presets/load` | charge un preset (`file`) ; `origin` : `web` (défaut), `gpio` (déjà chargé par la guitare : statistiques seulement) |
| `POST /api/presets/color`, `move`, `on_button`, `rename`, `create`, `delete` | gestion de la liste |
| `POST /api/preset/save` | enregistre la chaîne actuelle dans un preset |
| `POST /api/presets/save_backup`, `restore_backup`, `save_factory`, `factory_reset`, `reset` | copies de sécurité des presets ; `reset` supprime les presets `custom_*` |
| `GET /api/plugins`, `GET/POST /api/plugins_ui` | catalogue de plugins, présentation des plugins dans la page |
| `POST /api/plugin/bypass` | active / désactive un plugin de la chaîne |
| `POST /api/chain/add`, `remove`, `move`, `param` | modifie la chaîne en direct |

## Réglages

| Route | Rôle |
|---|---|
| `POST /api/settings/defvol`, `GET …/get` | volume par défaut au démarrage |
| `POST /api/settings/sink`, `sink_headphone`, `GET …/get` | niveaux de sortie (haut-parleurs / casque) |
| `POST /api/settings/quantum` | taille de buffer PipeWire |
| `GET/POST /api/settings/sleep` | veille automatique |
| `POST /api/settings/bt_gain`, `bt_sound_vol`, `bt-buffer`, `GET …/get` | Bluetooth |
| `GET /bt/<fichier>`, `POST /api/bt/sound` | téléchargement / remplacement des sons de connexion (fichier WAV) |

## WiFi

| Route | Rôle |
|---|---|
| `GET /api/wifi/config` | `{"ok", "ssid", "has_password"}` — **jamais le mot de passe** |
| `POST /api/wifi/save` | `{"ssid", "password"?}` ; sans `password`, le mot de passe actuel est gardé (réseau inchangé) |
| `POST /api/wifi/apply` | relance le service WiFi (la connexion peut être coupée) |

## Batterie, statistiques, accordeur

| Route | Rôle |
|---|---|
| `GET /api/stats`, `POST /api/stats/save`, `/api/stats/reset` | statistiques d'usage et historique de consommation |
| `POST /api/battery/reset` | recale l'estimation du niveau sur la tension et efface l'historique |
| `GET /api/tuner/start`, `/api/tuner/stop`, `/api/tuner` | accordeur de la page |

## Enregistrements, sauvegardes, fichiers

| Route | Rôle |
|---|---|
| `GET /api/recorder/status`, `POST /api/recorder/start`, `/api/recorder/stop` | enregistreur |
| `GET /api/recordings`, `GET /recordings/<fichier>` | liste, téléchargement |
| `GET /api/backups/list`, `POST /api/backups/create`, `GET /backups/<fichier>` | sauvegardes (voir [`securite.md`](securite.md)) |
| `GET /api/logs/list`, `GET /logs/<fichier>` | journaux de problèmes (`Log_probleme_*.txt`) |
| `POST /api/files/delete` | supprime une sauvegarde, un journal ou un enregistrement (`type`, `name`) |
| `GET /api/procedure` | texte de la procédure d'installation intégrée à la page |
| `GET /api/langs`, `GET /lang/<fichier>` | langues disponibles et fichiers de traduction |

## Terminal

| Route | Rôle |
|---|---|
| `GET /api/terminal/status` | `{"ok": true, "enabled": bool}` : le mot de passe est-il défini ? |
| `POST /api/terminal` | `{"cmd", "pwd"}` → `{"ok", "output"}` ; `ok: false` avec `output` = `Terminal disabled`, `Access denied`, `Too many attempts…` ou `Timeout (15s)` |

Voir [`securite.md`](securite.md) pour les protections et leurs limites.
