#!/usr/bin/env python3
"""RG2W - serveur web (guitarfx-web.py) : interface de réglage, API, batterie et statistiques.

Port 80. Prévient guitarfx-gpio.py par SIGUSR1 quand le preset actif ou la liste
des presets change (voir _notify_gpio) ; la guitare en retour lui notifie ses
changements de preset par POST /api/presets/load avec origin=gpio (statistiques).
"""
import atexit
import copy
import datetime
import fnmatch
import glob
import hmac
import json
import os
import re
import shutil
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
import wave

sys.path.insert(0, '/usr/local/bin')
from flask import Flask, jsonify, request, send_file, send_from_directory
from guitarfx_chain import (get_state, save_state, apply_chain, reconnect_io_only,
                            load_preset_to_chain, add_plugin, remove_plugin,
                            move_plugin, set_param, get_cache, toggle_plugin,
                            INPUT_SOURCE, OUTPUT_L, OUTPUT_R)
from guitarfx_preset import ModHostSession

app = Flask(__name__)

SHARE_DIR       = '/usr/local/share/guitarfx'
PRESETS_DIR     = f'{SHARE_DIR}/presets'
STATS_FILE      = f'{SHARE_DIR}/stats.json'
WEB_DIR         = f'{SHARE_DIR}/web'
PLUGINS_UI_FILE = f'{SHARE_DIR}/plugins_ui.json'
START_SCRIPT    = '/usr/local/bin/guitarfx-start.sh'
WP_BT_CONF      = '/home/rg2w/.config/wireplumber/wireplumber.conf.d/53-bt-hfp.conf'
HOME_DIR        = '/home/rg2w'
AUDIO_DIR       = f'{HOME_DIR}/Audio Backup'
WIFI_FILE       = '/boot/firmware/wifi.txt'
TERMINAL_PW_FILE = '/etc/guitarfx/terminal_password'   # absent ou trop court = terminal désactivé
TERMINAL_PW_MIN  = 8
HEADPHONE_FLAG  = '/tmp/guitarfx_headphone'       # écrit par gpio : '1' = mode casque
SHUTDOWN_FLAG   = '/tmp/guitarfx_shutdown_web'    # lu par gpio avant l'extinction
REC_STATE_FILE  = '/tmp/guitarfx_recording'       # pid + fichier de l'enregistrement en cours
REC_SRC_NAME    = OUTPUT_L.split(':')[0] + '.monitor'
DEFAULT_VOL_MIN = 25
DEFAULT_VOL_MAX = 127
CSS_LED = {'cyan': '#00ffff', 'blue': '#1144ff', 'violet': '#cc00ff', 'red': '#ff2200',
           'green': '#00ee44', 'white': '#ffffff', 'yellow': '#ffee00', 'orange': '#ff6600'}


# ============================================================
# UTILITAIRES
# ============================================================
def _read_json(path):
    with open(path) as f:
        return json.load(f)


def _write_json(path, data, ensure_ascii=True):
    """Écriture atomique : un lecteur ne voit jamais un fichier à moitié écrit."""
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(data, f, indent=2, ensure_ascii=ensure_ascii)
    os.replace(tmp, path)


def _read_int(path, default):
    try:
        with open(path) as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return default


def _body():
    return request.get_json(silent=True) or {}


def _int_param(data, key, default, lo, hi):
    """Entier de la requête borné à [lo, hi] ; ValueError si ce n'est pas un nombre."""
    value = data.get(key, default)
    return max(lo, min(hi, int(float(value))))


def _fail(error, **extra):
    return jsonify({'ok': False, 'error': str(error), **extra})


def _gpio_pid():
    """PID du processus guitarfx-gpio.py (les éditeurs ou `tail` qui l'ont ouvert sont exclus)."""
    try:
        out = subprocess.check_output(
            ['pgrep', '-f', r'^([^ ]*/)?python3? [^ ]*guitarfx-gpio\.py'], timeout=2).decode().split()
        return int(out[0])
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None


def _notify_gpio():
    """Prévient guitarfx-gpio.py (SIGUSR1) : liste des presets ou preset actif modifiés."""
    pid = _gpio_pid()
    if pid:
        try:
            os.kill(pid, signal.SIGUSR1)
        except OSError:
            pass


def _preset_path(fp):
    """Chemin absolu d'un preset existant directement dans PRESETS_DIR (nom ou chemin), sinon None."""
    if not fp or not isinstance(fp, str):
        return None
    path = os.path.realpath(fp if os.path.isabs(fp) else os.path.join(PRESETS_DIR, fp))
    if (os.path.dirname(path) != os.path.realpath(PRESETS_DIR)
            or not path.endswith('.json') or not os.path.isfile(path)):
        return None
    return path


def _preset_files():
    """Presets triés par 'order' puis par nom de fichier."""
    def order(f):
        try:
            return _read_json(f).get('order', 99)
        except (OSError, ValueError):
            return 99
    return sorted(sorted(glob.glob(f'{PRESETS_DIR}/*.json')), key=order)


def _preset_for_name(name):
    """(chemin, contenu) du preset dont le champ 'name' vaut `name`, sinon (None, None)."""
    for f in sorted(glob.glob(f'{PRESETS_DIR}/*.json')):
        try:
            d = _read_json(f)
        except (OSError, ValueError):
            continue
        if d.get('name') == name:
            return f, d
    return None, None


def _headphone_mode():
    try:
        with open(HEADPHONE_FLAG) as f:
            return f.read().strip() == '1'
    except OSError:
        return False


def _set_sink_percent(pct):
    subprocess.run(['pactl', 'set-sink-volume', '@DEFAULT_SINK@', f'{pct}%'],
                   capture_output=True, timeout=3)


# ============================================================
# STATISTIQUES D'USAGE
# ============================================================
_stats_lock      = threading.RLock()
_session_start   = time.monotonic()   # démarrage de ce processus
_session_saved   = [0]                # minutes de cette session déjà ajoutées à total_min
_session_counted = [False]            # session déjà comptée dans 'sessions'
_preset_changes  = [0]                # changements de preset pas encore écrits dans stats.json
_preset_counts   = {}
_hist = {'avg_power': 0.0, 'sessions': 0}   # copie en mémoire de stats.json pour l'autonomie

DEFAULT_STATS = {'total_min': 0, 'sessions': 0, 'avg_power': 0.0, 'preset_counts': {},
                 'total_preset_changes': 0, 'power_history': []}


def _load_stats():
    try:
        saved = _read_json(STATS_FILE)
        if not isinstance(saved, dict):
            raise ValueError
    except (OSError, ValueError):
        saved = {}
    return {**copy.deepcopy(DEFAULT_STATS), **saved}


def _write_stats(saved):
    _write_json(STATS_FILE, saved)
    _hist['avg_power'] = saved.get('avg_power', 0.0)
    _hist['sessions'] = saved.get('sessions', 0)


def _count_preset(name):
    with _stats_lock:
        _preset_changes[0] += 1
        _preset_counts[name] = _preset_counts.get(name, 0) + 1


def _session_minutes():
    return int((time.monotonic() - _session_start) / 60)


def _push_power(saved):
    """Ajoute la puissance moyenne lissée à l'historique (20 dernières valeurs) et recalcule la moyenne."""
    if _p_ema[0] > 0.1:
        ph = saved.get('power_history', [])
        ph.append(round(_p_ema[0], 2))
        saved['power_history'] = ph[-20:]
    if saved.get('power_history'):
        ph = saved['power_history']
        saved['avg_power'] = round(sum(ph) / len(ph), 2)


def _save_stats_now():
    """Écrit stats.json : minutes d'usage, sessions, changements de presets, puissance, SOC."""
    with _stats_lock:
        try:
            saved = _load_stats()
            session_min = _session_minutes()
            saved['total_min'] += max(0, session_min - _session_saved[0])
            _push_power(saved)
            if _soc[0] >= 0:
                saved['last_soc'] = round(_soc[0], 4)   # point de départ du prochain boot
            if not _session_counted[0]:
                saved['sessions'] += 1
            saved['total_preset_changes'] += _preset_changes[0]
            for name, n in _preset_counts.items():
                saved['preset_counts'][name] = saved['preset_counts'].get(name, 0) + n
            _write_stats(saved)
        except Exception as e:
            print(f"Save stats error: {e}")
            return
        _session_saved[0] = session_min
        _session_counted[0] = True
        _preset_changes[0] = 0
        _preset_counts.clear()


def _autosave_stats():
    """Toutes les 5 min : SOC et puissance seulement (les compteurs d'usage restent pour l'écriture finale)."""
    while True:
        time.sleep(300)
        with _stats_lock:
            try:
                saved = _load_stats()
                if _soc[0] >= 0:
                    saved['last_soc'] = round(_soc[0], 4)
                _push_power(saved)
                _write_stats(saved)
            except Exception as e:
                print(f"Autosave stats error: {e}")


# ============================================================
# BATTERIE : comptage coulombien + recalage sur la tension
# ============================================================
# Pack 2S1P : deux 18650 en SÉRIE -> les tensions s'additionnent mais la capacité
# reste celle d'une cellule. Pour un pack 2S2P, mettre CELLS_PARALLEL = 2.
CELL_MAH       = 3500
CELLS_SERIES   = 2
CELLS_PARALLEL = 1
Q_TOTAL_AH     = CELL_MAH * CELLS_PARALLEL / 1000.0     # 3,5 Ah
V_MIN          = 6.0     # tension vide (coupure BMS)
V_MAX          = 8.2     # tension pleine (le BMS coupe la charge à 8,2 V)
BATTERY_WH     = Q_TOTAL_AH * V_MAX * 0.75   # énergie utilisable (~21,5 Wh)
R_INTERNAL     = 0.15    # Ω : chute de tension sous charge, compensée dans les recalages
TICK_S         = 3       # intervalle de _track_power
ANCHOR_JUMP    = 0.20    # écart max toléré entre le SOC sauvegardé et la tension au boot
EMPTY_GUARD_V  = V_MIN + 0.25   # en dessous (tension compensée), la batterie est quasi vide
EMPTY_GUARD_SOC = 0.05


def _soc_from_voltage(v):
    return max(0.0, min(1.0, (v - V_MIN) / (V_MAX - V_MIN)))


def _load_soc():
    try:
        return float(_read_json(STATS_FILE).get('last_soc', -1.0))   # -1 = inconnu
    except (OSError, ValueError, TypeError, AttributeError):
        return -1.0


_soc             = [_load_soc()]   # état de charge 0.0-1.0
_p_ema           = [0.0]           # puissance moyenne lissée (très lente)
_session_pw      = [0.0, 0]        # somme et nombre des puissances de cette session
_power_readings  = []              # (V, mA, W) des 300 dernières mesures
_v_smooth        = [0.0]           # tension lissée (affichage)
_pct_smooth      = [-1.0]          # % affiché, avec limiteur de vitesse (-1 = pas encore prêt)
_soc_anchor      = {'done': False, 'force': False, 'vals': []}

_boot_stats = _load_stats()
_hist.update(avg_power=_boot_stats['avg_power'], sessions=_boot_stats['sessions'])


def _update_soc(v_raw, current_ma):
    """Un pas de TICK_S : lissage de la tension, ancrage, comptage coulombien, recalages."""
    _v_smooth[0] = v_raw if _v_smooth[0] == 0.0 else _v_smooth[0] * 0.95 + v_raw * 0.05

    # Ancrage au démarrage (ou à la demande) : la guitare a pu être rechargée éteinte,
    # le comptage ne l'a pas vu. Moyenne des 5 premières mesures compensées de la chute
    # de tension ; recalage si l'écart avec le SOC sauvegardé dépasse ANCHOR_JUMP.
    if not _soc_anchor['done']:
        _soc_anchor['vals'].append(v_raw + (current_ma / 1000.0) * R_INTERNAL)
        if len(_soc_anchor['vals']) < 5:
            return
        v_c = sum(_soc_anchor['vals']) / len(_soc_anchor['vals'])
        v_est = _soc_from_voltage(v_c)
        if _soc_anchor['force'] or _soc[0] < 0 or abs(v_est - _soc[0]) > ANCHOR_JUMP:
            print(f"SOC re-ancre: sauvegarde={_soc[0]:.2f} -> tension {v_c:.2f}V = {v_est:.2f}")
            _soc[0] = v_est
            _pct_smooth[0] = -1.0     # affichage direct, sans rampe
        _soc_anchor.update(done=True, force=False, vals=[])

    # Comptage coulombien : le signe du courant gère charge (<0) et décharge (>0)
    _soc[0] -= (current_ma / 1000.0) * (TICK_S / 3600.0) / Q_TOTAL_AH
    _soc[0] = max(0.0, min(1.0, _soc[0]))
    # Recalage plein : tension proche de V_MAX et quasi plus de courant de charge
    if v_raw >= V_MAX - 0.05 and -50 < current_ma < 50:
        _soc[0] = 1.0
    # Recalage vide : tension lissée compensée très basse -> jamais plus de 5 %
    if _v_smooth[0] + (current_ma / 1000.0) * R_INTERNAL < EMPTY_GUARD_V:
        _soc[0] = min(_soc[0], EMPTY_GUARD_SOC)

    pct_raw = int(_soc[0] * 100)
    if _pct_smooth[0] < 0:
        _pct_smooth[0] = pct_raw
    else:
        # limiteur de vitesse d'affichage : 0,5 % par pas de 3 s (~10 %/min)
        _pct_smooth[0] += max(-0.5, min(0.5, pct_raw - _pct_smooth[0]))


def _reset_battery():
    """Recale le SOC sur la tension (5 prochaines mesures) et efface l'historique de consommation."""
    _soc_anchor.update(done=False, force=True, vals=[])
    _p_ema[0] = 0.0
    _session_pw[:] = [0.0, 0]
    _power_readings.clear()
    with _stats_lock:
        saved = _load_stats()
        saved['power_history'] = []
        saved['avg_power'] = 0.0
        _write_stats(saved)


def _track_power():
    from ina219 import INA219
    ina = None
    while True:
        try:
            if ina is None:
                ina = INA219(0.1, address=0x40, busnum=1)
                ina.configure()
            v, c = ina.voltage(), ina.current()
            p = v * c / 1000
            _power_readings.append((v, c, p))
            if len(_power_readings) > 300:
                _power_readings.pop(0)
            p_abs = abs(p)
            _p_ema[0] = p_abs if _p_ema[0] == 0.0 else _p_ema[0] * 0.99 + p_abs * 0.01
            _session_pw[0] += p_abs
            _session_pw[1] += 1
            _update_soc(v, c)
        except Exception as e:
            print("track_power ERR:", e)
            ina = None
            time.sleep(1)
            continue
        time.sleep(TICK_S)


def _compute_autonomy(avg_power_w):
    """Autonomie restante en minutes : SOC réel x énergie utilisable / puissance moyenne (max 15 h)."""
    if avg_power_w < 0.1 or _soc[0] < 0:
        return 0
    return min(900, int(_soc[0] * BATTERY_WH / avg_power_w * 60))


def _recent_avg_power(n=12):
    recent = [r[2] for r in _power_readings[-n:]]
    return round(sum(recent) / len(recent), 2) if len(recent) >= 2 else 0.0


def _historical_avg_power():
    """Puissance moyenne pour l'autonomie : historique multi-sessions pondéré par la mesure récente."""
    hist = _hist['avg_power']
    cur = _recent_avg_power()
    if hist < 0.1 and cur > 0.1:
        return round(cur, 2)            # pas encore d'historique
    if hist > 0.1 and cur > 0.1:
        w_hist = min(0.9, 0.5 + max(1, _hist['sessions']) * 0.05)   # 0,5 -> 0,9 sur 8 sessions
        return round(hist * w_hist + cur * (1.0 - w_hist), 2)
    if hist > 0.1:
        return round(hist, 2)
    if _power_readings:
        return max(2.0, round(abs(_power_readings[-1][2]), 2))   # aucune donnée : estimation minimale
    return 2.0


def _start_background():
    threading.Thread(target=_autosave_stats, daemon=True).start()
    threading.Thread(target=_track_power, daemon=True).start()


# ============================================================
# PAGE, ÉTAT, RÉSEAU
# ============================================================
@app.route('/')
def index():
    return send_from_directory(WEB_DIR, 'index.html')


@app.route('/api/state')
def api_state():
    s = get_state()
    name = s.get('preset_name', '')
    color, vol_min, vol_max, quantum, is_custom = 'cyan', DEFAULT_VOL_MIN, DEFAULT_VOL_MAX, 512, False
    if name and name != 'Custom':
        path, d = _preset_for_name(name)
        if d:
            color = d.get('led_color_hex') or d.get('led_color', 'cyan')
            vol_min = d.get('vol_min', DEFAULT_VOL_MIN)
            vol_max = d.get('vol_max', DEFAULT_VOL_MAX)
            quantum = d.get('quantum', 512)
            is_custom = 'custom_' in os.path.basename(path)
    preset_color = color if color.startswith('#') else CSS_LED.get(color, '#00ffff')
    hw_vol = _read_int(f'{SHARE_DIR}/current_volume.txt', 103)
    return jsonify({**s, 'preset_color': preset_color, 'vol_min': vol_min, 'vol_max': vol_max,
                    'quantum': quantum, 'is_custom': is_custom, 'hw_vol': hw_vol})


def _iface_rank(iface):
    if iface.startswith('wl'):
        return 0
    if iface.startswith(('eth', 'en')):
        return 1
    if iface.startswith('usb'):
        return 2
    return 3


@app.route('/api/ip')
def api_ip():
    """Adresses IPv4 actuelles du Pi (elles changent d'un boot à l'autre) : `ip` est la première à essayer."""
    found = []   # (interface, adresse)
    try:
        out = subprocess.run(['ip', '-4', '-o', 'addr', 'show', 'scope', 'global'],
                             capture_output=True, text=True, timeout=2).stdout
        for line in out.splitlines():
            parts = line.split()        # "3: wlan0    inet 192.0.2.23/24 brd ... scope global ..."
            if len(parts) >= 4 and parts[2] == 'inet':
                found.append((parts[1], parts[3].split('/')[0]))
    except (OSError, subprocess.SubprocessError):
        pass
    if not found:                       # `ip` indisponible : adresse de la route par défaut
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(('10.255.255.255', 1))
                found.append(('', s.getsockname()[0]))
        except OSError:
            pass
    found = [f for f in found if not f[1].startswith('127.')]
    found.sort(key=lambda f: _iface_rank(f[0]))
    return jsonify({'ok': True, 'ip': found[0][1] if found else None,
                    'iface': found[0][0] if found else None,
                    'ips': [{'iface': i, 'ip': a} for i, a in found],
                    'hostname': socket.gethostname()})


@app.route('/api/plugins')
def api_plugins():
    return jsonify(get_cache().get('plugins', {}))


@app.route('/api/bt_status')
def api_bt_status():
    try:
        r = subprocess.run(['bluetoothctl', 'devices', 'Connected'],
                           capture_output=True, text=True, timeout=3)
        devs = [l for l in r.stdout.strip().split('\n') if l.strip()]
        return jsonify({'connected': len(devs) > 0, 'count': len(devs)})
    except (OSError, subprocess.SubprocessError):
        return jsonify({'connected': False, 'count': 0})


# ============================================================
# PRESETS
# ============================================================
@app.route('/api/presets')
def api_presets():
    result = []
    for f in _preset_files():
        try:
            d = _read_json(f)
        except (OSError, ValueError) as e:
            print(f"Preset illisible {f}: {e}")
            continue
        result.append({'name': d.get('name', os.path.basename(f)), 'file': f,
                       'color': d.get('led_color_hex') or d.get('led_color', 'cyan'),
                       'order': d.get('order', 0),
                       'vol_min': d.get('vol_min', DEFAULT_VOL_MIN),
                       'vol_max': d.get('vol_max', DEFAULT_VOL_MAX),
                       'on_button': d.get('on_button', True),
                       'is_custom': 'custom_' in os.path.basename(f)})
    return jsonify(result)


@app.route('/api/presets/load', methods=['POST'])
def api_preset_load():
    """origin=web : charge le preset. origin=gpio : la guitare l'a déjà chargé, statistiques seulement.
    Tout autre origin (ex. reprise automatique) : charge sans compter dans les statistiques."""
    data = _body()
    path = _preset_path(data.get('file'))
    if not path:
        return _fail('Preset not found')
    origin = data.get('origin', 'web')
    try:
        name = _read_json(path).get('name', '')
        if name and origin in ('web', 'gpio'):
            _count_preset(name)
        if origin == 'gpio':
            return jsonify({'ok': True})
        load_preset_to_chain(path)
        _notify_gpio()          # resynchronise l'index du bouton RGB, la LED et le volume
    except Exception as e:
        return _fail(e)
    return jsonify({'ok': True})


@app.route('/api/presets/color', methods=['POST'])
def api_preset_color():
    data = _body()
    path = _preset_path(data.get('file'))
    if not path:
        return _fail('Preset not found')
    try:
        d = _read_json(path)
        d['led_color'] = data.get('color')
        if data.get('hex'):
            d['led_color_hex'] = data['hex']
        else:
            d.pop('led_color_hex', None)    # sinon l'ancienne couleur personnalisée l'emporterait
        _write_json(path, d)
    except Exception as e:
        return _fail(e)
    return jsonify({'ok': True})        # gpio relit la couleur tout seul (fichier modifié)


@app.route('/api/presets/move', methods=['POST'])
def api_preset_move():
    data = _body()
    path = _preset_path(data.get('file'))
    if not path:
        return _fail('Preset not found')
    try:
        files = [os.path.realpath(f) for f in _preset_files()]
        idx = files.index(path)
        ni = idx - 1 if data.get('direction') == 'up' else idx + 1
        if 0 <= ni < len(files):
            files[idx], files[ni] = files[ni], files[idx]
            for i, f in enumerate(files):       # renumérote : pas de doublon ni de trou possible
                d = _read_json(f)
                if d.get('order') != i:
                    d['order'] = i
                    _write_json(f, d)
    except Exception as e:
        return _fail(e)
    _notify_gpio()
    return jsonify({'ok': True})


@app.route('/api/presets/on_button', methods=['POST'])
def api_preset_on_button():
    data = _body()
    path = _preset_path(data.get('file'))
    if not path:
        return _fail('Preset not found')
    try:
        d = _read_json(path)
        d['on_button'] = bool(data.get('on_button', True))
        _write_json(path, d)
    except Exception as e:
        return _fail(e)
    _notify_gpio()
    return jsonify({'ok': True})


def _name_taken(name, except_path=None):
    for f in glob.glob(f'{PRESETS_DIR}/*.json'):
        if f == except_path:
            continue
        try:
            if _read_json(f).get('name') == name:
                return True
        except (OSError, ValueError):
            pass
    return False


@app.route('/api/presets/rename', methods=['POST'])
def api_presets_rename():
    data = _body()
    new_name = str(data.get('name', '')).strip()
    path = _preset_path(data.get('file'))
    if not path or not new_name:
        return _fail('Missing parameters')
    try:
        d = _read_json(path)
        old_name = d.get('name')
        if new_name != old_name and _name_taken(new_name, path):
            return _fail('A preset with this name already exists')
        d['name'] = new_name
        _write_json(path, d)
        s = get_state()
        if s.get('preset_name') == old_name:    # le preset actif suit son nouveau nom
            s['preset_name'] = new_name
            save_state()
        _notify_gpio()
        return jsonify({'ok': True})
    except Exception as e:
        return _fail(e)


def _clean_plugins(chain):
    """Plugins de la chaîne sous la forme enregistrée dans un preset."""
    plugins = []
    for p in chain:
        pc = dict(p)
        params = pc.get('param_values') or pc.get('params') or {}
        if isinstance(params, list):
            params = {pr['symbol']: pr.get('default', 0) for pr in params if 'symbol' in pr}
        pc['params'] = params
        plugins.append(pc)
    return plugins


@app.route('/api/presets/create', methods=['POST'])
def api_presets_create():
    try:
        name = str(_body().get('name', '')).strip()
        if not name:
            return _fail('Name required')
        safe = re.sub(r'[^\w-]+', '_', name).strip('_') or 'preset'
        path = os.path.join(PRESETS_DIR, f'custom_{safe}.json')
        if os.path.exists(path) or _name_taken(name):
            return _fail('Preset already exists')
        s = get_state()
        plugins = _clean_plugins(s.get('chain', []))   # la chaîne actuelle sert de base
        for pc in plugins:
            pc['param_values'] = pc['params']
            pc['patch_files'] = {}
        max_order = 0
        for f in glob.glob(f'{PRESETS_DIR}/*.json'):
            try:
                max_order = max(max_order, _read_json(f).get('order', 0))
            except (OSError, ValueError):
                pass
        _write_json(path, {'name': name, 'led_color': 'cyan',
                           'vol_min': s.get('vol_min', 75), 'vol_max': s.get('vol_max', 120),
                           'vol_step': 1, 'quantum': 512, 'order': max_order + 1,
                           'plugins': plugins})
        s['preset_name'] = name
        save_state()
        _notify_gpio()
        return jsonify({'ok': True, 'file': os.path.basename(path), 'name': name})
    except Exception as e:
        return _fail(e)


@app.route('/api/presets/delete', methods=['POST'])
def api_preset_delete():
    path = _preset_path(_body().get('file'))
    if path and os.path.basename(path).startswith('custom_'):
        os.remove(path)
        _notify_gpio()
    return jsonify({'ok': True})


@app.route('/api/preset/save', methods=['POST'])
def api_preset_save():
    """Enregistre la chaîne actuelle (et les réglages envoyés) dans le preset de ce nom."""
    data = _body()
    name = data.get('name', '')
    if not name:
        return _fail('Name required')
    path, d = _preset_for_name(name)
    if not d:
        return _fail(f'Preset {name!r} not found')
    try:
        d['plugins'] = _clean_plugins(get_state().get('chain', []))
        for key in ('vol_min', 'vol_max', 'quantum'):
            if key in data:
                d[key] = _int_param(data, key, 0, 0, 4096)
        _write_json(path, d)
        return jsonify({'ok': True})
    except Exception as e:
        return _fail(e)


def _replace_presets(src_dir, dst_dir, empty_msg):
    """Remplace les *.json de dst_dir par ceux de src_dir ; sans rien toucher si src_dir est vide."""
    src = sorted(glob.glob(f'{src_dir}/*.json'))
    if not src:
        raise ValueError(empty_msg)
    os.makedirs(dst_dir, exist_ok=True)
    staged = []
    for f in src:                       # copie d'abord, pour ne jamais rester sans preset
        dst = os.path.join(dst_dir, os.path.basename(f))
        shutil.copy2(f, dst + '.new')
        staged.append(dst)
    for f in glob.glob(f'{dst_dir}/*.json'):
        os.remove(f)
    for dst in staged:
        os.replace(dst + '.new', dst)


@app.route('/api/presets/save_backup', methods=['POST'])
def api_presets_save_backup():
    try:
        _replace_presets(PRESETS_DIR, PRESETS_DIR + '/backup', 'No presets to save')
        return jsonify({'ok': True})
    except Exception as e:
        return _fail(e)


@app.route('/api/presets/restore_backup', methods=['POST'])
def api_presets_restore_backup():
    try:
        _replace_presets(PRESETS_DIR + '/backup', PRESETS_DIR, 'No backup available')
        _notify_gpio()
        return jsonify({'ok': True})
    except Exception as e:
        return _fail(e)


@app.route('/api/presets/save_factory', methods=['POST'])
def api_presets_save_factory():
    try:
        _replace_presets(PRESETS_DIR, PRESETS_DIR + '/factory', 'No presets to save')
        return jsonify({'ok': True})
    except Exception as e:
        return _fail(e)


@app.route('/api/presets/factory_reset', methods=['POST'])
def api_presets_factory_reset():
    try:
        _replace_presets(PRESETS_DIR + '/factory', PRESETS_DIR, 'No factory version saved')
        _notify_gpio()
        return jsonify({'ok': True})
    except Exception as e:
        return _fail(e)


@app.route('/api/presets/reset', methods=['POST'])
def api_presets_reset():
    """Supprime tous les presets personnalisés (custom_*)."""
    try:
        for f in glob.glob(f'{PRESETS_DIR}/custom_*.json'):
            os.remove(f)
    except OSError as e:
        return _fail(e)
    _notify_gpio()
    return jsonify({'ok': True})


# ============================================================
# CHAÎNE D'EFFETS
# ============================================================
@app.route('/api/plugin/bypass', methods=['POST'])
def api_plugin_bypass():
    data = _body()
    try:
        idx = int(data.get('index', 0))
    except (TypeError, ValueError):
        return _fail('Invalid index')
    threading.Thread(target=toggle_plugin, args=(idx, data.get('enabled', True)), daemon=True).start()
    return jsonify({'ok': True})


@app.route('/api/chain/add', methods=['POST'])
def api_chain_add():
    uri = _body().get('uri')
    try:
        if uri:
            add_plugin(uri)
    except Exception as e:      # ex. plus d'instance libre (20 plugins max)
        return _fail(e, state=get_state())
    return jsonify({'ok': True, 'state': get_state()})


@app.route('/api/chain/remove', methods=['POST'])
def api_chain_remove():
    idx = _body().get('index')
    if idx is not None:
        remove_plugin(int(idx))
    return jsonify({'ok': True, 'state': get_state()})


@app.route('/api/chain/move', methods=['POST'])
def api_chain_move():
    data = _body()
    idx, direction = data.get('index'), data.get('direction')
    if idx is not None and direction:
        move_plugin(int(idx), direction)
    return jsonify({'ok': True, 'state': get_state()})


@app.route('/api/chain/param', methods=['POST'])
def api_chain_param():
    data = _body()
    idx, sym, val = data.get('index'), data.get('symbol'), data.get('value')
    if idx is not None and sym is not None and val is not None:
        try:
            set_param(int(idx), sym, float(val))
        except (TypeError, ValueError):
            return _fail('Invalid value')
    return jsonify({'ok': True})


@app.route('/api/plugins_ui')
def api_plugins_ui():
    try:
        with open(PLUGINS_UI_FILE) as f:
            return app.response_class(f.read(), mimetype='application/json')
    except OSError as e:
        return jsonify({'error': str(e)})


@app.route('/api/plugins_ui', methods=['POST'])
def api_plugins_ui_save():
    try:
        _write_json(PLUGINS_UI_FILE, request.get_json(), ensure_ascii=False)
        return jsonify({'ok': True})
    except Exception as e:
        return _fail(e)


# ============================================================
# SYSTÈME, BATTERIE, STATISTIQUES
# ============================================================
_cpu_last = [None]   # (idle, total) de la dernière lecture


@app.route('/api/cpu')
def api_cpu():
    try:
        with open('/proc/stat') as f:
            vals = [int(x) for x in f.readline().split()[1:]]
        idle, total = vals[3], sum(vals)
        cpu = 0
        if _cpu_last[0] is not None:
            d_idle = idle - _cpu_last[0][0]
            d_total = total - _cpu_last[0][1]
            cpu = round(100 - (d_idle / max(1, d_total) * 100))
        _cpu_last[0] = (idle, total)
        return jsonify({'ok': True, 'cpu': cpu})
    except (OSError, ValueError, IndexError) as e:
        return _fail(e)


@app.route('/api/temp')
def api_temp():
    try:
        with open('/sys/class/thermal/thermal_zone0/temp') as f:
            return jsonify({'ok': True, 'temp': round(int(f.read().strip()) / 1000, 1)})
    except (OSError, ValueError) as e:
        return _fail(e)


@app.route('/api/instant')
def api_instant():
    if not _power_readings:
        return _fail('No data yet')
    v, c, p = _power_readings[-1]
    pct = _pct_smooth[0] if _pct_smooth[0] >= 0 else int(_soc_from_voltage(v) * 100)
    return jsonify({'voltage': round(_v_smooth[0] if _v_smooth[0] > 0 else v, 1),
                    'current': round(c, 0), 'power': round(p, 1), 'percent': pct,
                    'autonomy_min': _compute_autonomy(_historical_avg_power()),
                    'battery_wh': round(BATTERY_WH, 1), 'ok': True})


@app.route('/api/battery/reset', methods=['POST'])
def api_battery_reset():
    _reset_battery()
    return jsonify({'ok': True})


@app.route('/api/stats')
def api_stats():
    try:
        with _stats_lock:
            saved = _load_stats()
            session_min = _session_minutes()
            counts = dict(saved['preset_counts'])
            for name, n in _preset_counts.items():
                counts[name] = counts.get(name, 0) + n
            changes = saved['total_preset_changes'] + _preset_changes[0]
            total_min = saved['total_min'] + max(0, session_min - _session_saved[0])
        v, c, cur_p = _power_readings[-1] if _power_readings else (0, 0, 0)
        hist_avg = _historical_avg_power()
        session_avg = _session_pw[0] / _session_pw[1] if _session_pw[1] else 0.0
        return jsonify({'session_min': session_min, 'total_min': total_min,
                        'sessions': saved['sessions'], 'preset_changes': changes,
                        'fav_preset': max(counts, key=counts.get) if counts else '--',
                        'hist_power': round(hist_avg, 1), 'session_power': round(session_avg, 1),
                        'cur_power': round(cur_p, 1),
                        'autonomy_min': _compute_autonomy(hist_avg) if v > 6 else 0,
                        'voltage': v, 'current': c, 'ok': True})
    except Exception as e:
        return _fail(e)


@app.route('/api/stats/save', methods=['POST'])
def api_stats_save():
    _save_stats_now()
    return jsonify({'ok': True})


@app.route('/api/stats/reset', methods=['POST'])
def api_stats_reset():
    """Remet les statistiques d'usage à zéro (le SOC de la batterie est conservé)."""
    with _stats_lock:
        _preset_changes[0] = 0
        _preset_counts.clear()
        _session_saved[0] = _session_minutes()    # la session en cours repart de 0
        _session_counted[0] = True
        fresh = copy.deepcopy(DEFAULT_STATS)
        fresh['sessions'] = 1
        if _soc[0] >= 0:
            fresh['last_soc'] = round(_soc[0], 4)
        try:
            _write_stats(fresh)
        except OSError as e:
            return _fail(e)
    return jsonify({'ok': True})


# ============================================================
# ACCORDEUR WEB
# ============================================================
_tuner_active = False
_tuner_freq   = 0.0
_tuner_proc   = [None]
_tlock        = threading.Lock()


def _tuner_worker():
    global _tuner_freq, _tuner_active
    try:
        import aubio
        RATE, HOP = 44100, 1024
        proc = subprocess.Popen(
            ['pw-record', '--target', INPUT_SOURCE.split(':')[0], '--rate', '44100',
             '--channels', '1', '--format', 's16', '-'],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        with _tlock:
            _tuner_proc[0] = proc
        po = aubio.pitch('yin', HOP * 4, HOP, RATE)
        po.set_unit('Hz')
        po.set_tolerance(0.8)
        while _tuner_active:
            raw = proc.stdout.read(HOP * 2)
            if not raw or len(raw) < HOP * 2:
                break
            samples = struct.unpack('<' + 'h' * HOP, raw)
            fv = aubio.fvec(HOP)
            for i, x in enumerate(samples):
                fv[i] = x / 32768.0
            f, conf = float(po(fv)[0]), float(po.get_confidence())
            _tuner_freq = f if (conf > 0.7 and 50 < f < 1500) else 0.0
    except Exception as e:
        print(f"Tuner web error: {e}")
    finally:
        with _tlock:
            p = _tuner_proc[0]
            if p:
                try:
                    p.terminate()
                    p.wait(timeout=2)
                except (OSError, subprocess.SubprocessError) as e:
                    print(f"Tuner web stop: {e}")
                _tuner_proc[0] = None
        _tuner_freq = 0.0
        _tuner_active = False


def _bypass_effects_web():
    """Vide mod-host et relie directement l'entrée guitare à la sortie."""
    try:
        sess = ModHostSession()
        sess.connect()
        for i in range(20):
            sess.cmd(f"remove {i}")
            time.sleep(0.03)
        sess.close()
    except Exception as e:
        print(f"Bypass error: {e}")
    time.sleep(0.3)
    for dst in (OUTPUT_L, OUTPUT_R):
        subprocess.run(['pw-link', INPUT_SOURCE, dst], capture_output=True)


def _restore_preset_web():
    try:
        time.sleep(0.3)
        apply_chain()
    except Exception as e:
        print(f"Restore error: {e}")


@app.route('/api/tuner/start')
def api_tuner_start():
    global _tuner_active
    if not _tuner_active:
        threading.Thread(target=_bypass_effects_web, daemon=True).start()
        time.sleep(1.5)
        _tuner_active = True
        threading.Thread(target=_tuner_worker, daemon=True).start()
    return jsonify({'ok': True})


@app.route('/api/tuner/stop')
def api_tuner_stop():
    global _tuner_active
    _tuner_active = False
    with _tlock:
        p = _tuner_proc[0]
        if p:
            try:
                p.terminate()
            except OSError as e:
                print(f"Tuner web stop: {e}")
    threading.Thread(target=_restore_preset_web, daemon=True).start()
    return jsonify({'ok': True})


@app.route('/api/tuner')
def api_tuner():
    return jsonify({'freq': round(_tuner_freq, 1), 'ok': True})


# ============================================================
# RÉGLAGES
# ============================================================
@app.route('/api/settings/bt_sound_vol', methods=['POST'])
def api_settings_bt_sound_vol():
    try:
        pct = _int_param(_body(), 'percent', 94, 0, 100)
        with open(f'{SHARE_DIR}/bt_sound_vol.txt', 'w') as f:
            f.write(str(round(pct / 100 * 127)))
        return jsonify({'ok': True})
    except (OSError, ValueError) as e:
        return _fail(e)


@app.route('/api/settings/bt_sound_vol/get')
def api_settings_bt_sound_vol_get():
    raw = _read_int(f'{SHARE_DIR}/bt_sound_vol.txt', None)
    return jsonify({'ok': True, 'value': round(raw / 127 * 100) if raw is not None else 94})


@app.route('/api/settings/bt_gain', methods=['POST'])
def api_settings_bt_gain():
    """Gain du flux Bluetooth entrant ; guitarfx-bt-notify.sh le réapplique chaque seconde."""
    try:
        gain = max(1.0, min(3.0, float(_body().get('gain', 1.5))))
        with open(f'{SHARE_DIR}/bt_gain.txt', 'w') as f:
            f.write(str(gain))
        return jsonify({'ok': True})
    except (OSError, ValueError, TypeError) as e:
        return _fail(e)


@app.route('/api/settings/bt_gain/get')
def api_settings_bt_gain_get():
    try:
        with open(f'{SHARE_DIR}/bt_gain.txt') as f:
            return jsonify({'ok': True, 'value': float(f.read().strip())})
    except (OSError, ValueError):
        return jsonify({'ok': True, 'value': 1.5})


@app.route('/api/settings/defvol', methods=['POST'])
def api_settings_defvol():
    try:
        v = _int_param(_body(), 'percent', 103, 0, 127)
        with open(f'{SHARE_DIR}/default_volume.txt', 'w') as f:
            f.write(str(v))
        return jsonify({'ok': True})
    except (OSError, ValueError) as e:
        return _fail(e)


@app.route('/api/settings/defvol/get')
def api_settings_defvol_get():
    return jsonify({'ok': True, 'value': _read_int(f'{SHARE_DIR}/default_volume.txt', 103)})


def _save_sink_level(filename, pct, apply_in_headphone_mode):
    """Enregistre un niveau de sink ; il n'est appliqué tout de suite que s'il correspond au mode en cours
    (haut-parleurs, ou casque quand le potard push-pull est tiré)."""
    with open(f'{SHARE_DIR}/{filename}', 'w') as f:
        f.write(str(pct))
    if _headphone_mode() == apply_in_headphone_mode:
        _set_sink_percent(pct)


@app.route('/api/settings/sink', methods=['POST'])
def api_settings_sink():
    try:
        _save_sink_level('sink_speakers.txt', _int_param(_body(), 'percent', 200, 0, 400), False)
        return jsonify({'ok': True})
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return _fail(e)


@app.route('/api/settings/sink/get')
def api_settings_sink_get():
    return jsonify({'ok': True, 'value': _read_int(f'{SHARE_DIR}/sink_speakers.txt', 200)})


@app.route('/api/settings/sink_headphone', methods=['POST'])
def api_settings_sink_headphone():
    try:
        _save_sink_level('sink_headphone.txt', _int_param(_body(), 'percent', 80, 0, 400), True)
        return jsonify({'ok': True})
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return _fail(e)


@app.route('/api/settings/sink_headphone/get')
def api_settings_sink_headphone_get():
    return jsonify({'ok': True, 'value': _read_int(f'{SHARE_DIR}/sink_headphone.txt', 80)})


@app.route('/api/settings/bt-buffer', methods=['POST'])
def api_bt_buffer():
    try:
        val = _int_param(_body(), 'value', 2, 0, 50)
        with open(WP_BT_CONF) as f:
            lines = f.readlines()
        setting = f'  bluez5.msbc-buffer-delay = {val}\n'
        for i, l in enumerate(lines):
            if 'msbc-buffer-delay' in l:
                lines[i] = setting
                break
        else:
            for i, l in enumerate(lines):
                if '}' in l:
                    lines[i] = setting + '}\n'
                    break
        with open(WP_BT_CONF, 'w') as f:
            f.writelines(lines)
        # mod-host reste connecté au vrai serveur PipeWire (qui ne redémarre jamais) :
        # seul wireplumber redémarre. Ses ports matériels sont recréés, donc seuls les
        # liens entrée/sortie sautent -> une reconnexion légère suffit, sans recharger
        # le moindre plugin.
        subprocess.run(['systemctl', '--user', 'restart', 'wireplumber'], timeout=5)
        time.sleep(1)
        reconnect_io_only()
        return jsonify({'ok': True})
    except Exception as e:
        return _fail(e)


@app.route('/api/bt_buffer/get')
def api_bt_buffer_get():
    try:
        with open(WP_BT_CONF) as f:
            for l in f:
                if 'msbc-buffer-delay' in l:
                    return jsonify({'ok': True, 'value': int(l.split('=')[1].strip())})
        return jsonify({'ok': True, 'value': 2})
    except (OSError, ValueError, IndexError) as e:
        return _fail(e, value=2)


@app.route('/api/settings/quantum', methods=['POST'])
def api_settings_quantum():
    """Taille de buffer PipeWire : appliquée tout de suite et reportée dans le script de démarrage."""
    try:
        val = _int_param(_body(), 'value', 256, 32, 4096)
        subprocess.run(['pw-metadata', '-n', 'settings', '0', 'clock.force-quantum', str(val)],
                       capture_output=True, timeout=3)
        with open(START_SCRIPT) as f:
            script = f.read()
        new_script = re.sub(r'clock\.force-quantum \d+', f'clock.force-quantum {val}', script)
        if new_script != script:
            with open(START_SCRIPT, 'w') as f:      # sur place : /usr/local/bin n'est pas modifiable
                f.write(new_script)
        return jsonify({'ok': True})
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return _fail(e)


@app.route('/api/settings/sleep', methods=['GET', 'POST'])
def api_settings_sleep():
    sleep_file = f'{SHARE_DIR}/sleep_config.txt'
    if request.method == 'POST':
        data = _body()
        try:
            minutes = _int_param(data, 'minutes', 15, 1, 600)
            with open(sleep_file, 'w') as f:
                f.write(f"{int(bool(data.get('enabled', False)))}:{minutes}")
            return jsonify({'ok': True})
        except (OSError, ValueError) as e:
            return _fail(e)
    try:
        with open(sleep_file) as f:
            enabled, minutes = f.read().strip().split(':')[:2]
        return jsonify({'ok': True, 'enabled': enabled == '1', 'minutes': int(minutes)})
    except (OSError, ValueError):
        return jsonify({'ok': True, 'enabled': False, 'minutes': 15})


@app.route('/bt/<filename>')
def bt_download(filename):
    if filename not in ('connect.wav', 'disconnect.wav'):
        return 'Forbidden', 403
    return send_from_directory(SHARE_DIR, f'bt_{filename}', as_attachment=True)


@app.route('/api/bt/sound', methods=['POST'])
def api_bt_sound():
    try:
        kind = request.form.get('type', '')
        if kind not in ('connect', 'disconnect'):
            return _fail('Invalid type')
        f = request.files.get('file')
        if not f:
            return _fail('Missing file')
        head = f.stream.read(12)
        f.stream.seek(0)
        if head[:4] != b'RIFF' or head[8:12] != b'WAVE':
            return _fail('Not a WAV file')
        f.save(f'{SHARE_DIR}/bt_{kind}.wav')
        return jsonify({'ok': True})
    except Exception as e:
        return _fail(e)


def _wifi_lines():
    """Lignes de wifi.txt (BOM et fins de ligne Windows tolérés) ; [] si le fichier est absent."""
    try:
        with open(WIFI_FILE, encoding='utf-8-sig', errors='replace') as f:
            return re.split(r'\r\n|\n|\r', f.read())
    except OSError:
        return []


def _wifi_setting(line):
    """('CLE', 'valeur') pour une ligne CLE=valeur de wifi.txt, sinon None (commentaire, ligne vide)."""
    s = line.lstrip()
    if not s or s.startswith('#') or '=' not in s:
        return None
    key, value = s.split('=', 1)
    return key.strip().upper(), value


@app.route('/api/wifi/config')
def api_wifi_config():
    """Réseau configuré. Le mot de passe n'est jamais renvoyé à la page (seulement : y en a-t-il un ?)."""
    values = {}
    for line in _wifi_lines():
        kv = _wifi_setting(line)
        if kv:
            values[kv[0]] = kv[1]
    return jsonify({'ok': True, 'ssid': values.get('SSID', '').strip(), 'has_password': bool(values.get('PASSWORD', ''))})


@app.route('/api/wifi/save', methods=['POST'])
def api_wifi_save():
    """Enregistre SSID / PASSWORD. Sans clé « password » le mot de passe actuel est conservé (réseau inchangé)."""
    data = _body()
    ssid = str(data.get('ssid', '')).strip()
    current = {}
    for line in _wifi_lines():
        kv = _wifi_setting(line)
        if kv:
            current[kv[0]] = kv[1]
    if not ssid:
        return _fail('SSID required')
    if data.get('password') is None:
        if ssid != current.get('SSID', '').strip():
            return _fail('Password required')       # un autre réseau : l'ancien mot de passe ne lui correspond pas
        password = current.get('PASSWORD', '')
    else:
        password = str(data['password'])
    if any(c in ssid + password for c in '\r\n'):
        return _fail('Invalid characters')
    if len(ssid.encode('utf-8')) > 32:
        return _fail('SSID too long')
    if password and not (8 <= len(password) <= 63 or re.fullmatch(r'[0-9a-fA-F]{64}', password)):
        return _fail('Password must be 8 to 63 characters')
    # SSID / PASSWORD sont remplacés ; commentaires et autres réglages (HIDDEN, AP_SSID, AP_PASSWORD) sont conservés
    others = [line for line in _wifi_lines() if (_wifi_setting(line) or ('', ''))[0] not in ('SSID', 'PASSWORD')]
    while others and not others[-1].strip():
        others.pop()
    text = f'SSID={ssid}\nPASSWORD={password}\n' + ''.join(line + '\n' for line in others)
    try:
        with open(WIFI_FILE, 'w', encoding='utf-8') as f:
            f.write(text)
        return jsonify({'ok': True})
    except OSError as e:
        return _fail(e)


@app.route('/api/wifi/apply', methods=['POST'])
def api_wifi_apply():
    """Applique wifi.txt tout de suite : le service WiFi relit le fichier ; le Pi peut changer de réseau (la page perd alors la connexion)."""
    def do_apply():
        time.sleep(2)             # laisse la réponse partir avant que le réseau change
        subprocess.Popen(['sudo', 'systemctl', 'restart', 'guitarfx-wifi'])
    threading.Thread(target=do_apply, daemon=True).start()
    return jsonify({'ok': True})


# ============================================================
# ENREGISTREMENTS (ffmpeg sur la sortie audio) - partagé avec le potard push-pull de la guitare
# ============================================================
_rec_lock     = threading.Lock()
_rec_web_proc = [None]    # processus lancé d'ici (pour l'attendre et éviter un zombie)


def _pid_is_ffmpeg(pid):
    try:
        with open(f'/proc/{pid}/stat') as f:
            if f.read().rsplit(')', 1)[1].split()[0] == 'Z':
                return False        # terminé mais pas encore récupéré
        with open(f'/proc/{pid}/cmdline', 'rb') as f:
            return b'ffmpeg' in f.read()
    except (OSError, IndexError):
        return False


def _rec_current():
    """{'pid', 'file', 'since'} de l'enregistrement en cours (lancé d'ici ou depuis la guitare), sinon None."""
    p = _rec_web_proc[0]
    if p is not None and p.poll() is not None:
        _rec_web_proc[0] = None
    try:
        with open(REC_STATE_FILE) as f:
            pid_s, path = (f.read().split('\n') + [''])[:2]
        pid = int(pid_s)
        since = os.path.getmtime(REC_STATE_FILE)
    except (OSError, ValueError):
        return None
    if not _pid_is_ffmpeg(pid):
        try:
            os.remove(REC_STATE_FILE)       # fichier d'état périmé
        except OSError:
            pass
        return None
    return {'pid': pid, 'file': path, 'since': since}


@app.route('/api/recorder/status')
def api_recorder_status():
    cur = _rec_current()
    return jsonify({'ok': True, 'recording': bool(cur),
                    'file': os.path.basename(cur['file']) if cur else None,
                    'elapsed': round(max(0.0, time.time() - cur['since']), 1) if cur else 0})


@app.route('/api/recorder/start', methods=['POST'])
def api_recorder_start():
    with _rec_lock:
        if _rec_current():
            return _fail('A recording is already in progress')
        os.makedirs(AUDIO_DIR, exist_ok=True)
        ts = datetime.datetime.now().strftime('Rec_%d_%m_%y_%Hh%Mm%S')
        filepath = f'{AUDIO_DIR}/{ts}.wav'
        i = 1
        while os.path.exists(filepath):
            filepath = f'{AUDIO_DIR}/{ts}({i}).wav'
            i += 1
        try:
            proc = subprocess.Popen(
                ['ffmpeg', '-y', '-f', 'pulse', '-i', REC_SRC_NAME,
                 '-af', 'alimiter=limit=0.95:attack=5:release=50', filepath],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                env={**os.environ, 'XDG_RUNTIME_DIR': f'/run/user/{os.getuid()}'})
        except OSError as e:
            return _fail(e)
        _rec_web_proc[0] = proc
        with open(REC_STATE_FILE, 'w') as f:
            f.write(f'{proc.pid}\n{filepath}\n')
    return jsonify({'ok': True, 'file': os.path.basename(filepath)})


@app.route('/api/recorder/stop', methods=['POST'])
def api_recorder_stop():
    with _rec_lock:
        cur = _rec_current()
        if not cur:
            return jsonify({'ok': True, 'recording': False})
        pid, proc = cur['pid'], _rec_web_proc[0]
        try:
            # SIGINT : ffmpeg termine proprement le fichier WAV (vide le limiteur)
            os.kill(pid, signal.SIGINT)
            deadline = time.time() + 15
            while time.time() < deadline and _pid_is_ffmpeg(pid):
                if proc is not None and proc.pid == pid:
                    proc.poll()         # récupère le processus terminé
                time.sleep(0.1)
            if _pid_is_ffmpeg(pid):     # n'a pas répondu : on garantit l'arrêt
                os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
        if proc is not None and proc.pid == pid:
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
            _rec_web_proc[0] = None
        try:
            os.remove(REC_STATE_FILE)
        except OSError:
            pass
    return jsonify({'ok': True, 'recording': False, 'file': os.path.basename(cur['file'])})


@app.route('/api/recordings')
def api_recordings():
    cur = _rec_current()
    current_file = os.path.basename(cur['file']) if cur else None
    files = []
    for f in sorted(glob.glob(os.path.join(AUDIO_DIR, '*.wav')), reverse=True):
        name = os.path.basename(f)
        size = os.path.getsize(f)
        date_str = datetime.datetime.fromtimestamp(os.path.getmtime(f)).strftime('%d/%m/%Y %H:%M')
        if name == current_file:
            dur_str = '…'
        else:
            try:
                with wave.open(f, 'r') as wf:
                    dur_sec = int(wf.getnframes() / wf.getframerate())
            except (wave.Error, EOFError, OSError, ZeroDivisionError):
                dur_sec = max(0, (size - 44) // 176400)     # stéréo 44,1 kHz 16 bits
            dur_str = f"{dur_sec // 60}m{dur_sec % 60:02d}s" if dur_sec >= 60 else f"{dur_sec}s"
        files.append({'name': name, 'size': size, 'date': date_str, 'duration': dur_str})
    return jsonify({'files': files, 'ok': True})


@app.route('/recordings/<filename>')
def recording_download(filename):
    if not filename.endswith('.wav'):
        return 'Forbidden', 403
    return send_from_directory(AUDIO_DIR, filename, as_attachment=True)


# ============================================================
# SAUVEGARDES, JOURNAUX, FICHIERS
# ============================================================
BACKUP_PATTERNS = ('Backup_*.tar.gz', 'guitarfx-backup-*.tar.gz')
LOG_PATTERNS    = ('Log_probleme_*.txt',)


def _list_home(patterns):
    files = []
    for pattern in patterns:
        files += glob.glob(os.path.join(HOME_DIR, pattern))
    return [{'name': os.path.basename(f), 'size': os.path.getsize(f)} for f in sorted(files, reverse=True)]


def _home_download(filename, patterns):
    name = os.path.basename(filename)
    if not any(fnmatch.fnmatch(name, p) for p in patterns):
        return 'Forbidden', 403
    return send_file(os.path.join(HOME_DIR, name), as_attachment=True)


@app.route('/api/backups/list')
def api_backups_list():
    return jsonify({'files': _list_home(BACKUP_PATTERNS)})


@app.route('/backups/<path:filename>')
def backup_download(filename):
    return _home_download(filename, BACKUP_PATTERNS)


@app.route('/api/logs/list')
def api_logs_list():
    return jsonify({'files': _list_home(LOG_PATTERNS)})


@app.route('/logs/<path:filename>')
def log_download(filename):
    return _home_download(filename, LOG_PATTERNS)


BACKUP_PATHS = [
    '/usr/local/bin/guitarfx-bt-notify.sh',
    '/usr/local/bin/guitarfx-bt-trust.sh',
    '/usr/local/bin/guitarfx_chain.py',
    '/usr/local/bin/guitarfx-gpio.py',
    '/usr/local/bin/guitarfx_lv2.py',
    '/usr/local/bin/guitarfx_preset.py',
    '/usr/local/bin/guitarfx-start.sh',
    '/usr/local/bin/guitarfx-web.py',
    '/usr/local/bin/guitarfx-wifi.py',
    '/usr/local/bin/mod-host',
    '/usr/local/share/guitarfx/',
    '/etc/systemd/system/guitarfx.service',
    '/etc/systemd/system/guitarfx-wifi.service',
    '/etc/systemd/system/nm-connections-overlay.service',
    '/etc/systemd/system/NetworkManager.service.d/',
    '/etc/systemd/system/getty@tty1.service.d/',
    '/etc/systemd/system/upower.service.d/',
    '/etc/NetworkManager/system-connections-golden/',
    '/etc/wireplumber/',
    '/home/rg2w/.config/wireplumber/',
    '/etc/bluetooth/main.conf',
    '/boot/firmware/cmdline.txt',
    '/boot/firmware/config.txt',
    '/boot/firmware/wifi.txt',
    '/etc/sudoers.d/',
    '/etc/security/limits.d/',
    '/home/rg2w/.local/lib/',
]


@app.route('/api/backups/create', methods=['POST'])
def api_backups_create():
    name = 'Backup_' + datetime.datetime.now().strftime('%d_%m_%y_%Hh%M') + '.tar.gz'
    path = f'{HOME_DIR}/{name}'
    try:
        subprocess.run(['sudo', 'tar', 'czf', path] + BACKUP_PATHS, capture_output=True, timeout=180)
    except subprocess.TimeoutExpired:
        return _fail('Backup took too long')
    if os.path.exists(path):
        subprocess.run(['sudo', 'chown', 'rg2w:rg2w', path], capture_output=True)
        return jsonify({'ok': True, 'name': name})
    return jsonify({'ok': False})


@app.route('/api/files/delete', methods=['POST'])
def api_files_delete():
    data = _body()
    kind, name = data.get('type'), data.get('name')
    if not name or not isinstance(name, str) or '/' in name or '..' in name:
        return _fail('Invalid name')
    folder, patterns = {'backup': (HOME_DIR, BACKUP_PATTERNS),
                        'log': (HOME_DIR, LOG_PATTERNS),
                        'recording': (AUDIO_DIR, ('*.wav',))}.get(kind, (None, ()))
    if not folder or not any(fnmatch.fnmatch(name, p) for p in patterns):
        return _fail('File not found')
    path = os.path.join(folder, name)
    if not os.path.exists(path):
        return _fail('File not found')
    try:
        r = subprocess.run(['sudo', 'rm', '--', path], capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError) as e:
        return _fail(e)
    return jsonify({'ok': True}) if r.returncode == 0 else _fail(r.stderr.decode())


@app.route('/api/procedure')
def api_procedure():
    try:
        with open(f'{SHARE_DIR}/procedure.txt') as f:
            return jsonify({'ok': True, 'content': f.read()})
    except OSError:
        return _fail('File not found')


@app.route('/api/langs')
def api_langs():
    langs = []
    for f in sorted(glob.glob(f'{WEB_DIR}/lang/*.txt')):
        name = os.path.basename(f)[:-4]
        langs.append({'name': name, 'file': name})
    return jsonify({'ok': True, 'langs': langs})


@app.route('/lang/<path:filename>')
def serve_lang(filename):
    return send_from_directory(f'{WEB_DIR}/lang', filename)


@app.route('/favicon.svg')
def favicon():
    return send_from_directory(WEB_DIR, 'favicon.svg', mimetype='image/svg+xml')


_term_lock = threading.Lock()
_term_fails = {'count': 0, 'locked_until': 0.0}     # 5 erreurs de suite = 60 s de pause


def _terminal_password():
    """Mot de passe du terminal, relu à chaque requête (inutile de redémarrer après l'avoir changé).
    None = terminal désactivé : fichier absent, illisible ou de moins de TERMINAL_PW_MIN caractères."""
    try:
        with open(TERMINAL_PW_FILE, encoding='utf-8') as f:
            password = f.read().strip()
    except (OSError, UnicodeDecodeError):
        return None
    return password if len(password) >= TERMINAL_PW_MIN else None


@app.route('/api/terminal/status')
def api_terminal_status():
    return jsonify({'ok': True, 'enabled': _terminal_password() is not None})


@app.route('/api/terminal', methods=['POST'])
def api_terminal():
    try:
        data = _body()
        expected = _terminal_password()
        if expected is None:
            return jsonify({'ok': False, 'disabled': True, 'output': 'Terminal disabled'})
        with _term_lock:
            if time.time() < _term_fails['locked_until']:
                return jsonify({'ok': False, 'output': 'Too many attempts, try again in a minute'})
        given = data.get('pwd', '')
        if not isinstance(given, str) or not hmac.compare_digest(given.encode('utf-8'), expected.encode('utf-8')):
            with _term_lock:
                _term_fails['count'] += 1
                if _term_fails['count'] >= 5:
                    _term_fails.update(count=0, locked_until=time.time() + 60)
            time.sleep(1)           # ralentit les essais en rafale
            return jsonify({'ok': False, 'output': 'Access denied'})
        with _term_lock:
            _term_fails['count'] = 0
        cmd = data.get('cmd', '')
        if not cmd:
            return jsonify({'ok': True, 'output': ''})
        result = subprocess.run(
            ['/bin/bash', '-c', cmd], capture_output=True, text=True, timeout=15,
            env={**os.environ, 'XDG_RUNTIME_DIR': f'/run/user/{os.getuid()}'})
        return jsonify({'ok': True, 'output': result.stdout + result.stderr})
    except subprocess.TimeoutExpired:
        return jsonify({'ok': False, 'output': 'Timeout (15s)'})
    except Exception as e:
        return jsonify({'ok': False, 'output': str(e)})


# ============================================================
# SERVICE
# ============================================================
@app.route('/api/restart_service', methods=['POST'])
def api_restart_service():
    def do_restart():
        time.sleep(1)
        subprocess.Popen(['sudo', 'systemctl', 'restart', 'guitarfx'])
    threading.Thread(target=do_restart, daemon=True).start()
    return jsonify({'ok': True})


@app.route('/api/shutdown', methods=['POST'])
def api_shutdown():
    def do_shutdown():
        _save_stats_now()
        pid = _gpio_pid()
        if pid:     # la guitare coupe les amplis et clignote en rouge
            try:
                with open(SHUTDOWN_FLAG, 'w') as f:
                    f.write('1')
                os.kill(pid, signal.SIGUSR1)
            except OSError:
                pass
        time.sleep(1)
        subprocess.Popen(['sudo', 'shutdown', 'now'])
    threading.Thread(target=do_shutdown, daemon=True).start()
    return jsonify({'ok': True})


atexit.register(_save_stats_now)


if __name__ == '__main__':
    # SIGTERM (arrêt/redémarrage du service) : sortie normale pour que atexit
    # écrive les statistiques (par défaut le processus serait tué sans rien sauver)
    signal.signal(signal.SIGTERM, lambda signum, frame: sys.exit(0))
    _start_background()
    os.makedirs(WEB_DIR, exist_ok=True)
    app.run(host='0.0.0.0', port=80, debug=False, threaded=True)
