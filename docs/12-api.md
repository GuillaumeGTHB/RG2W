# HTTP API

The server (`guitarfx-web.py`, Flask, port 80) serves the page and a JSON API: the page uses nothing else, so you can
drive the guitar with `curl`. **There is no authentication** (except the terminal password): see
[`07-security.md`](07-security.md).

Conventions: responses are JSON; errors have the form `{"ok": false, "error": "message in English"}` (the page translates
them). `POST` requests send a JSON body (`Content-Type: application/json`). The details of the parameters are in the code:
one function per route, in `src/usr/local/bin/guitarfx-web.py`.

```bash
curl -s http://rg2w.local/api/state
curl -s -X POST http://rg2w.local/api/presets/load -H 'Content-Type: application/json' \
     -d '{"file": "/usr/local/share/guitarfx/presets/1_clean.json"}'
```

## State and system

| Route | Purpose |
|---|---|
| `GET /` | the page |
| `GET /api/state` | current chain, active preset, colour, volume limits, hardware volume |
| `GET /api/ip` | the guitar's IPv4 addresses (shown under the logo of the page) |
| `GET /api/cpu`, `/api/temp` | processor load and temperature |
| `GET /api/instant` | voltage, current, power, energy (INA219) |
| `GET /api/bt_status` | is a Bluetooth device connected? |
| `POST /api/restart_service` | restarts the `guitarfx` service |
| `POST /api/shutdown` | shuts the guitar down cleanly (amplifiers muted, statistics saved) |

## Presets and effects chain

| Route | Purpose |
|---|---|
| `GET /api/presets` | list of presets (name, file, colour, order, volumes, `on_button`, `is_custom`) |
| `POST /api/presets/load` | loads a preset (`file`); `origin`: `web` (default), `gpio` (already loaded by the guitar: statistics only) |
| `POST /api/presets/color`, `move`, `on_button`, `rename`, `create`, `delete` | list management |
| `POST /api/preset/save` | saves the current chain into a preset |
| `POST /api/presets/save_backup`, `restore_backup`, `save_factory`, `factory_reset`, `reset` | safety copies of the presets; `reset` deletes the `custom_*` presets |
| `GET /api/plugins`, `GET/POST /api/plugins_ui` | plugin catalogue, presentation of the plugins in the page |
| `POST /api/plugin/bypass` | enables / disables a plugin in the chain |
| `POST /api/chain/add`, `remove`, `move`, `param` | edits the chain live |

## Settings

| Route | Purpose |
|---|---|
| `POST /api/settings/defvol`, `GET …/get` | default volume at startup |
| `POST /api/settings/sink`, `sink_headphone`, `GET …/get` | output levels (speakers / headphones) |
| `POST /api/settings/quantum` | PipeWire buffer size |
| `GET/POST /api/settings/sleep` | automatic sleep |
| `POST /api/settings/bt_gain`, `bt_sound_vol`, `bt-buffer`, `GET …/get` | Bluetooth |
| `GET /bt/<file>`, `POST /api/bt/sound` | download / replacement of the connection sounds (WAV file) |

## WiFi

| Route | Purpose |
|---|---|
| `GET /api/wifi/config` | `{"ok", "ssid", "has_password"}`: **never the password** |
| `POST /api/wifi/save` | `{"ssid", "password"?}`; without `password`, the current password is kept (network unchanged) |
| `POST /api/wifi/apply` | restarts the WiFi service (the connection may drop) |

## Battery, statistics, tuner

| Route | Purpose |
|---|---|
| `GET /api/stats`, `POST /api/stats/save`, `/api/stats/reset` | usage statistics and consumption history |
| `POST /api/battery/reset` | re-synchronises the level estimate on the voltage and clears the history |
| `GET /api/tuner/start`, `/api/tuner/stop`, `/api/tuner` | the page's tuner |

## Recordings, backups, files

| Route | Purpose |
|---|---|
| `GET /api/recorder/status`, `POST /api/recorder/start`, `/api/recorder/stop` | recorder |
| `GET /api/recordings`, `GET /recordings/<file>` | list, download |
| `GET /api/backups/list`, `POST /api/backups/create`, `GET /backups/<file>` | backups (see [`07-security.md`](07-security.md)) |
| `GET /api/logs/list`, `GET /logs/<file>` | problem logs (`Log_problem_*.txt`, and the older `Log_probleme_*.txt`) |
| `POST /api/files/delete` | deletes a backup, a log or a recording (`type`, `name`) |
| `GET /api/procedure` | text of the installation procedure built into the page |
| `GET /api/langs`, `GET /lang/<file>` | available languages and translation files |

## Terminal

| Route | Purpose |
|---|---|
| `GET /api/terminal/status` | `{"ok": true, "enabled": bool}`: is the password set? |
| `POST /api/terminal` | `{"cmd", "pwd"}` → `{"ok", "output"}`; `ok: false` with `output` = `Terminal disabled`, `Access denied`, `Too many attempts…` or `Timeout (15s)` |

See [`07-security.md`](07-security.md) for the protections and their limits.
