#!/usr/bin/env python3
"""RG2W - contrôleur GPIO (guitarfx-gpio.py)

Entrées
  - bouton RGB (GPIO17)    : 1 clic = preset suivant, 2 clics = précédent,
                             appui long (1 s) = extinction
  - encodeur (GPIO23/24)   : volume ; clic (GPIO25) : 1 clic = niveau de
                             batterie sur la LED, appui long = accordeur
  - potard push-pull (GPIO4): tiré = amplis coupés + niveau « casque » ;
                             relâché en moins de 2 s = enregistrement
Sorties
  - LED RGB (GPIO5/6/13, PWM logiciel), LED d'état (GPIO16)
  - mute des amplis SP5W (GPIO22, HIGH = coupé)

Le serveur web (guitarfx-web.py) prévient ce processus par SIGUSR1 quand le
preset actif change (ou avant une extinction demandée depuis l'interface).
"""
import contextlib
import datetime
import glob
import json
import math
import os
import select
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.request


def _on_sigusr1(signum, frame):
    # Le travail se fait dans un thread : le handler s'exécute dans le thread
    # principal, qui peut tenir un verrou (chargement de preset au démarrage)
    threading.Thread(target=_handle_web_signal, daemon=True).start()


# Installé avant tout le reste : le signal par défaut de SIGUSR1 tue le processus
signal.signal(signal.SIGUSR1, _on_sigusr1)

import RPi.GPIO as GPIO

os.environ.setdefault('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}')
sys.path.insert(0, '/usr/local/bin')
from guitarfx_chain import load_preset_to_chain, get_state, INPUT_SOURCE, OUTPUT_L, OUTPUT_R
from guitarfx_preset import ModHostSession

# ============================================================
# CONSTANTES
# ============================================================
SHARE_DIR        = '/usr/local/share/guitarfx'
PRESETS_DIR      = f'{SHARE_DIR}/presets'
CHAIN_FILE       = f'{SHARE_DIR}/current_chain.json'
LAST_PRESET_FILE = f'{SHARE_DIR}/last_preset.txt'
VOLUME_FILE      = f'{SHARE_DIR}/current_volume.txt'
DEFAULT_VOL_FILE = f'{SHARE_DIR}/default_volume.txt'
SINK_HP_FILE     = f'{SHARE_DIR}/sink_headphone.txt'
SINK_SPK_FILE    = f'{SHARE_DIR}/sink_speakers.txt'
SLEEP_CONFIG_FILE = f'{SHARE_DIR}/sleep_config.txt'
SHUTDOWN_FLAG    = '/tmp/guitarfx_shutdown_web'   # posé par le serveur avant SIGUSR1
HEADPHONE_FLAG   = '/tmp/guitarfx_headphone'      # '1' = mode casque (lu par le serveur)
REC_STATE_FILE   = '/tmp/guitarfx_recording'      # pid + fichier de l'enregistrement en cours
WEB              = 'http://127.0.0.1'

BTN_PIN    = 17
LED_R      = 5
LED_G      = 6
LED_B      = 13
ENC_A      = 23
ENC_B      = 24
ENC_SW     = 25
READY_LED  = 16
SP5W_MUTE  = 22   # HIGH = amplis coupés
GPIO4_PIN  = 4    # potard push-pull : HIGH au repos, LOW = tiré

VOL_MIN = 25
VOL_MAX = 127

PRESET_FILES_BASE = ['1_clean.json', '2_chorus.json', '3_lead.json', '4_metal.json', '5_crunch.json']
PRESET_COLORS = {0: (0, 1, 1), 1: (1, 0, 1), 2: (0, 0, 1), 3: (1, 0, 0), 4: (0, 1, 0)}
LED_COLORS = {
    'cyan': (0, 1, 1), 'blue': (0, 0, 1), 'violet': (1, 0, 1),
    'red': (1, 0, 0), 'green': (0, 1, 0), 'white': (1, 1, 1),
    'yellow': (1, 1, 0), 'orange': (1, 0.3, 0),
}
# Calibration LED : couleur affichée dans l'interface web -> valeur envoyée à la LED
_LED_CAL = [
    ((255, 102, 0),   (255, 5, 0)),
    ((255, 238, 0),   (255, 102, 0)),
    ((204, 0, 255),   (51, 0, 68)),
    ((0, 255, 255),   (0, 255, 255)),
    ((17, 68, 255),   (0, 0, 136)),
    ((255, 34, 0),    (204, 0, 0)),
    ((0, 238, 68),    (0, 136, 0)),
    ((255, 255, 255), (255, 170, 136)),
]

# Enregistreur (le flux est celui de la sortie, avant les amplis)
SAVE_DIR     = '/home/rg2w/Audio Backup'
REC_SRC_NAME = OUTPUT_L.split(':')[0] + '.monitor'
IRIG_SRC_NAME = INPUT_SOURCE.split(':')[0]
SLEEP_AMPLITUDE_THRESHOLD = 300   # amplitude min pour considérer qu'on joue

# ============================================================
# UTILITAIRES
# ============================================================
def _read_json(path):
    with open(path) as f:
        return json.load(f)


def _read_int(path, default):
    try:
        with open(path) as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return default


def _to_int(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _write_text(path, text):
    try:
        with open(path, 'w') as f:
            f.write(text)
    except OSError:
        pass


def _web_get(path, timeout=3):
    with urllib.request.urlopen(WEB + path, timeout=timeout) as r:
        return json.loads(r.read())


def _web_post(path, payload=None, timeout=2):
    req = urllib.request.Request(WEB + path, method='POST')
    if payload is None:
        req.data = b''
    else:
        req.data = json.dumps(payload).encode()
        req.add_header('Content-Type', 'application/json')
    with urllib.request.urlopen(req, timeout=timeout) as r:
        r.read()


def hex_to_rgb(h):
    """'#rrggbb' (couleur de l'interface) -> (r, g, b) 0..1 pour la LED."""
    h = h.lstrip('#')
    if len(h) != 6:
        return (0, 1, 1)
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))

    def dist(a, b):
        return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))
    inp = (r, g, b)
    top = sorted((dist(inp, src), src, led) for src, led in _LED_CAL)[:4]
    weights = []
    for d, src, led in top:
        if d < 1:
            return tuple(c / 255.0 for c in led)
        weights.append(1.0 / d ** 2)
    total = sum(weights)
    rl = sum(w * led[0] for w, (_, _, led) in zip(weights, top)) / total
    gl = sum(w * led[1] for w, (_, _, led) in zip(weights, top)) / total
    bl = sum(w * led[2] for w, (_, _, led) in zip(weights, top)) / total
    return (min(1, rl / 255.0), min(1, gl / 255.0), min(1, bl / 255.0))


def get_led_color(color_name, fallback=(0, 1, 1)):
    try:
        if isinstance(color_name, str) and color_name.startswith('#'):
            return hex_to_rgb(color_name)
    except ValueError:
        return fallback
    return LED_COLORS.get(color_name, fallback)


# ============================================================
# ÉTAT PARTAGÉ
# ============================================================
# Drapeaux sous forme de listes : modifiables depuis n'importe quel thread
# sans déclaration `global`.
_led_locked   = [False]    # une animation LED prioritaire est en cours
_boot_mode    = [True]     # vrai tant que l'utilisateur n'a pas touché aux presets
_system_ok    = [True]
_system_ready = [False]
_last_sound_time = [time.time()]

PRESET_FILES = list(PRESET_FILES_BASE)   # remplacé par refresh_menu()
_menu_idx    = 0                         # index dans PRESET_FILES du preset actif
_load_lock   = threading.Lock()          # un seul chargement de preset à la fois

current_preset_color = (0, 1, 1)
current_volume   = max(0, min(127, _read_int(DEFAULT_VOL_FILE, 103)))
current_vol_min  = VOL_MIN
current_vol_max  = VOL_MAX
current_vol_step = 1
_volume_ready    = False                 # faux jusqu'au premier preset appliqué
_applied_key     = None                  # (nom, couleur, min, max, pas) du preset appliqué
_vol_lock        = threading.RLock()


# ============================================================
# INITIALISATION DES BROCHES
# ============================================================
GPIO.setwarnings(False)
GPIO.setmode(GPIO.BCM)
GPIO.setup(BTN_PIN,   GPIO.IN, pull_up_down=GPIO.PUD_UP)
GPIO.setup(ENC_A,     GPIO.IN, pull_up_down=GPIO.PUD_UP)
GPIO.setup(ENC_B,     GPIO.IN, pull_up_down=GPIO.PUD_UP)
GPIO.setup(ENC_SW,    GPIO.IN, pull_up_down=GPIO.PUD_UP)
GPIO.setup(GPIO4_PIN, GPIO.IN, pull_up_down=GPIO.PUD_UP)
GPIO.setup(LED_R, GPIO.OUT)
GPIO.setup(LED_G, GPIO.OUT)
GPIO.setup(LED_B, GPIO.OUT)
GPIO.setup(READY_LED, GPIO.OUT, initial=GPIO.HIGH)   # allumée pendant le boot
GPIO.setup(SP5W_MUTE, GPIO.OUT, initial=GPIO.HIGH)   # amplis coupés jusqu'à la fin du boot

_pwms = [GPIO.PWM(pin, 200) for pin in (LED_R, LED_G, LED_B)]
for _p in _pwms:
    _p.start(0)
_led_lock = threading.Lock()


# ============================================================
# LED RGB
# ============================================================
def set_led(r, g, b):
    vals = [min(1.0, max(0.0, float(c))) for c in (r, g, b)]
    with _led_lock:
        for pwm, v in zip(_pwms, vals):
            pwm.ChangeDutyCycle(v * 100)


def blink_once(color):
    set_led(*color)
    time.sleep(0.08)
    set_led(0, 0, 0)
    time.sleep(0.05)
    set_led(*current_preset_color)


def flash(color, n=3, on_ms=0.1, off_ms=0.1):
    for _ in range(n):
        set_led(*color)
        time.sleep(on_ms)
        set_led(0, 0, 0)
        time.sleep(off_ms)
    set_led(*current_preset_color)


# ============================================================
# MUTE DES AMPLIS (GPIO22) + NIVEAU CASQUE
# ============================================================
# La broche est à HIGH (coupé) si le potard push-pull est tiré OU si une coupure
# temporaire est en cours (chargement de preset, extinction...). Relâcher une
# coupure temporaire ne rouvre donc jamais les amplis quand le potard est tiré.
_mute_lock = threading.Lock()
_pulled    = GPIO.input(GPIO4_PIN) == GPIO.LOW
_mute_hold = 1            # la coupure du boot est relâchée par main()


def _apply_mute_pin():
    GPIO.output(SP5W_MUTE, GPIO.HIGH if (_pulled or _mute_hold > 0) else GPIO.LOW)


def _hold_mute(delta):
    global _mute_hold
    with _mute_lock:
        _mute_hold += delta
        _apply_mute_pin()


@contextlib.contextmanager
def speakers_muted():
    _hold_mute(+1)
    try:
        yield
    finally:
        _hold_mute(-1)


def _set_pulled(value):
    global _pulled
    with _mute_lock:
        _pulled = value
        _apply_mute_pin()


_sink_lock = threading.Lock()


def apply_sink_casque(headphone):
    """Niveau du sink PipeWire : bas en mode casque (potard tiré), haut sur les amplis.
    Le serveur lit HEADPHONE_FLAG pour savoir quel réglage de niveau modifier."""
    with _sink_lock:
        _write_text(HEADPHONE_FLAG, '1' if headphone else '0')
        pct = _read_int(SINK_HP_FILE, 80) if headphone else _read_int(SINK_SPK_FILE, 200)
        try:
            subprocess.run(['pactl', 'set-sink-volume', '@DEFAULT_SINK@', f'{pct}%'],
                           timeout=3, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError) as e:
            print(f"Erreur apply_sink_casque: {e}")


# ============================================================
# VOLUME MATÉRIEL
# ============================================================
def set_hw_volume(v):
    v = max(0, min(127, int(v)))
    try:
        subprocess.run(["amixer", "-c", "wm8960soundcard", "sset", "Headphone", str(v)],
                       timeout=5, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as e:
        print(f"Erreur volume: {e}")
    _write_text(VOLUME_FILE, str(v))



# ============================================================
# PRESETS
# ============================================================
def get_menu_files():
    """Presets accessibles au bouton RGB (on_button != False), triés par 'order'."""
    entries = []
    for f in sorted(glob.glob(os.path.join(PRESETS_DIR, '*.json'))):
        try:
            d = _read_json(f)
        except (OSError, ValueError):
            d = {}
        if d.get('on_button', True):
            entries.append((_to_int(d.get('order'), 99), os.path.basename(f)))
    entries.sort(key=lambda e: e[0])          # tri stable : à ordre égal, ordre alphabétique
    return [name for _, name in entries] or list(PRESET_FILES_BASE)


def _find_preset_file(name):
    """Chemin du preset dont le champ 'name' vaut `name`, ou None."""
    for f in sorted(glob.glob(os.path.join(PRESETS_DIR, '*.json'))):
        try:
            if _read_json(f).get('name') == name:
                return f
        except (OSError, ValueError):
            pass
    return None


def refresh_menu():
    """Relit la liste des presets du bouton RGB (l'ordre peut avoir changé depuis le web)."""
    global PRESET_FILES
    PRESET_FILES = get_menu_files()
    return PRESET_FILES


def _save_last_preset(path):
    _write_text(LAST_PRESET_FILE, path)


def _preset_params(d):
    """(nom, couleur LED, vol_min, vol_max, vol_step) d'un preset, valeurs bornées."""
    vmin = max(0, min(127, _to_int(d.get('vol_min'), VOL_MIN)))
    vmax = max(0, min(127, _to_int(d.get('vol_max'), VOL_MAX)))
    if vmax <= vmin:
        vmin, vmax = VOL_MIN, VOL_MAX
    step = max(1, _to_int(d.get('vol_step'), 1))
    return (d.get('name'), d.get('led_color_hex') or d.get('led_color'), vmin, vmax, step)


def _apply_preset_params(d, fallback_color):
    """Applique couleur LED, bornes et pas de volume d'un preset (dict JSON).
    Le volume garde sa position relative dans la plage ; le premier preset du
    boot garde simplement le volume par défaut (borné)."""
    global current_preset_color, current_volume, current_vol_min, current_vol_max
    global current_vol_step, _volume_ready, _applied_key
    key = _preset_params(d)
    _, color_name, new_min, new_max, new_step = key
    current_preset_color = get_led_color(color_name, fallback_color)
    with _vol_lock:
        if _volume_ready:
            old_range = max(1, current_vol_max - current_vol_min)
            pct = (current_volume - current_vol_min) / old_range
            vol = round(new_min + pct * (new_max - new_min))
        else:
            vol = current_volume
        current_vol_min, current_vol_max, current_vol_step = new_min, new_max, new_step
        current_volume = max(new_min, min(new_max, vol))
        _volume_ready = True
        _applied_key = key
        set_hw_volume(current_volume)


def _notify_stats(path):
    """Prévient le serveur (statistiques d'usage) sans bloquer.
    origin=gpio : le serveur ne recharge PAS la chaîne, c'est déjà fait ici."""
    def _post():
        try:
            _web_post('/api/presets/load', {'file': path, 'origin': 'gpio'}, timeout=2)
        except Exception:
            pass
    threading.Thread(target=_post, daemon=True).start()


def _load_preset_locked(i, user, boot):
    global _menu_idx
    i %= max(1, len(PRESET_FILES))
    path = os.path.join(PRESETS_DIR, PRESET_FILES[i])
    if user:
        _boot_mode[0] = False
        _save_last_preset(path)
    try:
        d = _read_json(path)
    except (OSError, ValueError) as e:
        print(f"Preset {PRESET_FILES[i]} illisible: {e}")
        d = {}
    error = False
    with speakers_muted():
        # Au boot, start.sh a déjà monté ce preset dans mod-host : inutile de
        # recharger tous les plugins une 2e fois
        state = get_state() if boot else {}
        skip_chain = bool(state.get('chain')) and state.get('preset_name') == d.get('name')
        if not skip_chain:
            try:
                load_preset_to_chain(path)
            except Exception as e:
                error = True
                print(f"Erreur preset {i}: {e}")
                time.sleep(2.0)   # laisser PipeWire établir les connexions
        _apply_preset_params(d, PRESET_COLORS.get(i, (0, 1, 1)))
    _menu_idx = i
    set_led(*current_preset_color)
    if user and not error:
        _notify_stats(path)


def load_preset(i, user=True, boot=False):
    """Charge le preset n°i du menu : chaîne mod-host, LED, volume.
    user : action faite sur la guitare (mémorise le preset, prévient le serveur).
    boot : premier chargement du démarrage."""
    with _load_lock:
        _load_preset_locked(i, user, boot)


def step_preset(delta):
    """Preset suivant (+1) / précédent (-1) dans le menu du bouton RGB."""
    with _load_lock:
        idx = (_menu_idx + delta) % len(refresh_menu())
        _load_preset_locked(idx, user=True, boot=False)


def reload_current_preset():
    """Recharge le preset courant (sortie d'accordeur)."""
    with _load_lock:
        refresh_menu()
        _load_preset_locked(_menu_idx, user=False, boot=False)


def _goto_boot_preset():
    """Double clic juste après le boot : revient au preset actif à la dernière extinction."""
    last = _boot_last_preset
    if not last:
        return
    with _load_lock:
        try:
            idx = refresh_menu().index(os.path.basename(last))
        except ValueError:
            idx = 0
        _load_preset_locked(idx, user=True, boot=False)


def _read_last_preset():
    try:
        with open(LAST_PRESET_FILE) as f:
            p = f.read().strip()
        return p if os.path.exists(p) else None
    except OSError:
        return None


# Preset actif à la dernière extinction, relevé au démarrage
_boot_last_preset = _read_last_preset()


def _sync_active_preset():
    """Aligne LED, volume et index du menu sur le preset actif décrit par
    current_chain.json (changement venu du serveur web)."""
    global _menu_idx
    try:
        name = _read_json(CHAIN_FILE).get('preset_name', '')
    except (OSError, ValueError):
        return
    if not name or name == 'Custom':
        return
    with _load_lock:
        pfile = _find_preset_file(name)
        if not pfile:
            return
        d = _read_json(pfile)
        if _preset_params(d) != _applied_key:
            if _applied_key is None or name != _applied_key[0]:
                _boot_mode[0] = False   # changement de preset depuis le serveur
            _apply_preset_params(d, (0, 1, 1))
            if not _led_locked[0]:
                set_led(*current_preset_color)
        base = os.path.basename(pfile)
        files = refresh_menu()
        if base in files:
            _menu_idx = files.index(base)


def _watch_signature():
    """mtime des fichiers qui décrivent le preset actif (chaîne + presets)."""
    sig = []
    for p in [CHAIN_FILE] + sorted(glob.glob(os.path.join(PRESETS_DIR, '*.json'))):
        try:
            sig.append((p, os.stat(p).st_mtime_ns))
        except OSError:
            pass
    return tuple(sig)


def web_preset_watcher():
    """Détecte les changements de preset / couleur / bornes de volume faits depuis le web."""
    last_sig = None
    while True:
        try:
            sig = _watch_signature()
            if sig != last_sig:
                last_sig = sig
                _sync_active_preset()
        except Exception as e:
            print(f"web_preset_watcher: {e}")
        time.sleep(1)


# ============================================================
# EXTINCTION
# ============================================================
_shutdown_lock = threading.Lock()


def do_shutdown(save_stats=True):
    """Coupe le son, sauvegarde les stats, clignote en rouge et éteint le Pi."""
    if not _shutdown_lock.acquire(blocking=False):
        return                      # déjà en cours
    _led_locked[0] = True           # plus aucune autre animation LED
    _hold_mute(+1)                  # silence définitif
    if save_stats:
        try:
            _web_post('/api/stats/save', timeout=2)
        except Exception:
            pass
    flash((1, 0, 0), n=3, on_ms=0.2, off_ms=0.2)
    set_led(0, 0, 0)
    subprocess.Popen(['sudo', 'shutdown', 'now'])
    while True:
        set_led(1, 0, 0)
        time.sleep(0.3)
        set_led(0, 0, 0)
        time.sleep(0.3)


def _handle_web_signal():
    if os.path.exists(SHUTDOWN_FLAG):
        try:
            os.remove(SHUTDOWN_FLAG)
        except OSError:
            pass
        do_shutdown(save_stats=False)   # le serveur a déjà sauvegardé
    else:
        _sync_active_preset()


def _on_sigterm(signum, frame):
    # Arrêt du service : amplis coupés pendant que la chaîne audio est détruite
    # (sans verrou : le handler peut interrompre un thread qui le tient)
    GPIO.output(SP5W_MUTE, GPIO.HIGH)
    sys.exit(0)


# ============================================================
# ENREGISTREUR (potard push-pull relâché en moins de 2 s)
# ============================================================
_rec_proc     = [None]
_rec_filepath = [None]
_rec_lock     = threading.Lock()


def _rec_running():
    p = _rec_proc[0]
    return p is not None and p.poll() is None


def _stop_ffmpeg(proc):
    """SIGINT : ffmpeg termine proprement le fichier WAV."""
    if proc is None:
        return
    try:
        proc.send_signal(signal.SIGINT)
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)
    except OSError:
        pass


def start_recorder():
    os.makedirs(SAVE_DIR, exist_ok=True)
    ts = datetime.datetime.now().strftime("Rec_%d_%m_%y_%Hh%Mm%S")
    filepath = os.path.join(SAVE_DIR, f"{ts}.wav")
    i = 1
    while os.path.exists(filepath):
        filepath = os.path.join(SAVE_DIR, f"{ts}({i}).wav")
        i += 1
    # 3 secondes de flash rouge (LED verrouillée) avant de démarrer
    _led_locked[0] = True
    try:
        for _ in range(6):
            set_led(1, 0, 0)
            time.sleep(0.25)
            set_led(0, 0, 0)
            time.sleep(0.25)
    finally:
        _led_locked[0] = False
    set_led(*current_preset_color)
    proc = subprocess.Popen(
        ['ffmpeg', '-y', '-f', 'pulse', '-i', REC_SRC_NAME,
         '-af', 'alimiter=limit=0.95:attack=5:release=50', filepath],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    _rec_proc[0] = proc
    _rec_filepath[0] = filepath
    _write_text(REC_STATE_FILE, f"{proc.pid}\n{filepath}\n")
    print(f"Enregistrement demarre : {filepath}")


def stop_recorder():
    """3 s de flash vert ; un appui sur le bouton RGB annule et supprime l'enregistrement."""
    _led_locked[0] = True
    cancelled = False
    try:
        end = time.time() + 3.0
        while time.time() < end and not cancelled:
            for color in ((0, 1, 0), (0, 0, 0)):
                set_led(*color)
                for _ in range(25):
                    if GPIO.input(BTN_PIN) == GPIO.LOW:
                        cancelled = True
                        break
                    time.sleep(0.01)
                if cancelled:
                    break
        _stop_ffmpeg(_rec_proc[0])
        path = _rec_filepath[0]
        _rec_proc[0] = None
        _rec_filepath[0] = None
        try:
            os.remove(REC_STATE_FILE)
        except OSError:
            pass
        if cancelled:
            if path and os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass
            flash((1, 0, 0), n=3, on_ms=0.2, off_ms=0.2)
            while GPIO.input(BTN_PIN) == GPIO.LOW:   # ne pas compter la fin de l'appui comme un clic
                time.sleep(0.01)
            print("Enregistrement annule et supprime")
        else:
            print("Enregistrement sauvegarde")
    finally:
        _led_locked[0] = False
    set_led(*current_preset_color)


def toggle_recorder():
    if not _rec_lock.acquire(blocking=False):
        return                      # démarrage / arrêt déjà en cours
    try:
        if _rec_running():
            stop_recorder()
        else:
            start_recorder()
    except Exception as e:
        print(f"Erreur enregistreur: {e}")
    finally:
        _rec_lock.release()


# ============================================================
# ACCORDEUR EADGBE
# ============================================================
_tuner_mode     = False
_tuner_lock     = threading.Lock()
_tuner_proc     = [None]
_last_enc_click = [0.0]
_last_btn_click = [0.0]

TUNER_STRINGS = [
    ('E2', 82.41),
    ('A2', 110.00),
    ('D3', 146.83),
    ('G3', 196.00),
    ('B3', 246.94),
    ('E4', 329.63),
]


def _find_closest_string(freq):
    best_name, best_cents = 'E2', 9999.0
    for name, target in TUNER_STRINGS:
        cents = 1200 * math.log2(freq / target)
        if abs(cents) < abs(best_cents):
            best_cents = cents
            best_name = name
    return best_name, round(best_cents)


def _tuner_worker():
    global _tuner_mode
    last_signal_time = 0.0
    log = None
    try:
        import aubio
        RATE = 44100
        BUF = 4096    # grand buffer = meilleure précision sur les basses fréquences
        HOP = 1024    # hop plus petit = mise à jour plus rapide
        log = open('/tmp/tuner_pwrecord.log', 'w')
        proc = subprocess.Popen(
            ['pw-record', '--target', IRIG_SRC_NAME,
             '--rate', '44100', '--channels', '1', '--format', 's16', '-'],
            stdout=subprocess.PIPE, stderr=log)
        _tuner_proc[0] = proc
        pitch_o = aubio.pitch('yin', BUF, HOP, RATE)
        pitch_o.set_unit('Hz')
        pitch_o.set_tolerance(0.85)
        freq_history = []   # médiane glissante sur 3 mesures

        while _tuner_mode:
            raw = proc.stdout.read(HOP * 2)
            if not raw or len(raw) < HOP * 2:
                break
            samples = struct.unpack('<' + 'h' * HOP, raw)
            fvec = aubio.fvec(HOP)
            for idx_s, s in enumerate(samples):
                fvec[idx_s] = s / 32768.0
            freq = float(pitch_o(fvec)[0])
            conf = float(pitch_o.get_confidence())
            if not _tuner_mode:
                break

            if conf > 0.6 and 70 < freq < 400:
                freq_history.append(freq)
                if len(freq_history) > 3:
                    freq_history.pop(0)
                sorted_f = sorted(freq_history)
                freq_med = sorted_f[len(sorted_f) // 2]
                last_signal_time = time.time()
                name, cents = _find_closest_string(freq_med)
                if abs(cents) <= 5:
                    set_led(0, 1, 0)
                elif cents < 0:
                    set_led(1, 0, 0)
                else:
                    set_led(0, 0, 1)
            else:
                freq_history.clear()
                if time.time() - last_signal_time > 0.3:
                    set_led(1, 1, 1)
    except Exception as e:
        print(f"Tuner error: {e}")
    finally:
        p = _tuner_proc[0]
        if p:
            try:
                p.terminate()
                p.wait(timeout=2)
            except (OSError, subprocess.SubprocessError):
                pass
            _tuner_proc[0] = None
        if log:
            log.close()
        set_led(0, 0, 0)
        print("Tuner worker stopped")
        # Arrêt inattendu (ex : pw-record interrompu) sans passer par
        # exit_tuner_mode() : sans ce rattrapage la guitare resterait en signal
        # brut, sans effets, indéfiniment.
        was_active = _tuner_mode
        _tuner_mode = False
        if was_active:
            time.sleep(0.3)
            reload_current_preset()
            print("Tuner: arret inattendu detecte, preset restaure")


def _bypass_effects_gpio():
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


def enter_tuner_mode():
    global _tuner_mode
    with _tuner_lock:
        if _tuner_mode:
            return
        _tuner_mode = True
    _boot_mode[0] = False
    flash((0, 0, 1), n=3, on_ms=0.2, off_ms=0.2)
    set_led(0, 0, 0)
    _bypass_effects_gpio()
    threading.Thread(target=_tuner_worker, daemon=True).start()
    print("Tuner: actif")


def exit_tuner_mode():
    global _tuner_mode
    with _tuner_lock:
        if not _tuner_mode:
            return
        _tuner_mode = False
    p = _tuner_proc[0]
    if p:
        try:
            p.terminate()
        except OSError:
            pass

    def _restore():
        time.sleep(0.3)
        flash((1, 0, 1), n=3, on_ms=0.2, off_ms=0.2)
        set_led(0, 0, 0)
        reload_current_preset()
        print("Tuner: desactive")
    threading.Thread(target=_restore, daemon=True).start()


# ============================================================
# BATTERIE
# ============================================================
_battery_displaying = False
_battery_low_alert  = False


def battery_low_alert_thread():
    """Clignote (couleur du preset + rouge) sous 15 % hors charge.
    Le pourcentage est lissé sur 5 lectures espacées de 30 s."""
    global _battery_low_alert
    pct_history = []
    next_poll = 0.0
    blinking = False
    while True:
        now = time.time()
        if now >= next_poll:
            next_poll = now + 30
            try:
                d = _web_get('/api/instant', timeout=3)
                pct_history = (pct_history + [d.get('percent', 50)])[-5:]
                pct = sum(pct_history) / len(pct_history)
                charging = d.get('current', 0) < -100   # courant négatif = en charge
                _battery_low_alert = pct <= 15 and not charging
            except Exception:
                pass
        idle = not _battery_displaying and not _tuner_mode and not _led_locked[0]
        if _battery_low_alert and idle:
            blinking = True
            r = min(1.0, current_preset_color[0] + 0.5)
            g = max(0.0, current_preset_color[1] - 0.3)
            b = max(0.0, current_preset_color[2] - 0.3)
            set_led(r, g, b)
            time.sleep(0.4)
            set_led(0, 0, 0)
            time.sleep(0.4)
        else:
            if blinking and idle:     # fin d'alerte : retour à la couleur du preset
                set_led(*current_preset_color)
                blinking = False
            time.sleep(1)


def show_battery_on_led():
    """Clic encodeur : 3 flashs dont la couleur indique le niveau de batterie."""
    global _battery_displaying
    if _battery_displaying:
        return
    _battery_displaying = True
    try:
        pct = _web_get('/api/instant', timeout=2).get('percent', 50)
        if pct <= 25:
            color = hex_to_rgb('#ff2200')
        elif pct <= 50:
            color = hex_to_rgb('#ffee00')
        elif pct <= 75:
            color = hex_to_rgb('#1144ff')
        else:
            color = hex_to_rgb('#00ee44')
        flash(color, n=3, on_ms=0.3, off_ms=0.2)
    except Exception as e:
        print(f"Erreur batterie: {e}")
    finally:
        _battery_displaying = False


# ============================================================
# POTARD PUSH-PULL (GPIO4)
# ============================================================
def _pushpull_flash():
    time.sleep(0.3)
    if not _led_locked[0]:
        flash((1, 0, 1), n=3, on_ms=0.2, off_ms=0.2)


def pushpull_watcher():
    """Tiré : amplis coupés + niveau casque. Relâché en moins de 2 s : enregistreur.
    Relâché après plus longtemps : simple flash."""
    last = GPIO.input(GPIO4_PIN)
    pulled_at = 0.0
    while True:
        try:
            cur = GPIO.input(GPIO4_PIN)
            if cur != last:
                time.sleep(0.03)    # anti-rebond
                cur = GPIO.input(GPIO4_PIN)
                if cur != last:
                    last = cur
                    now = time.time()
                    if cur == GPIO.LOW:
                        pulled_at = now
                        _set_pulled(True)               # couper d'abord...
                        apply_sink_casque(True)         # ...puis baisser le niveau
                        threading.Thread(target=_pushpull_flash, daemon=True).start()
                    else:
                        apply_sink_casque(False)        # niveau haut d'abord (amplis encore coupés)...
                        _set_pulled(False)              # ...puis rouvrir
                        if 0 < pulled_at and now - pulled_at < 2.0:
                            threading.Thread(target=toggle_recorder, daemon=True).start()
                        else:
                            threading.Thread(target=_pushpull_flash, daemon=True).start()
                        pulled_at = 0.0
            time.sleep(0.03)
        except Exception as e:
            print(f"Erreur potard push-pull: {e}")
            time.sleep(1)


# ============================================================
# BOUTON RGB
# ============================================================
def _single_click_timer(ref):
    time.sleep(0.6)
    if _last_btn_click[0] == ref:       # pas de 2e clic entre-temps
        _last_btn_click[0] = 0.0
        step_preset(+1)


def button_thread():
    while True:
        try:
            if GPIO.input(BTN_PIN) == GPIO.HIGH:
                time.sleep(0.01)
                continue
            if _led_locked[0]:          # animation en cours (enregistreur...)
                time.sleep(0.05)
                continue
            time.sleep(0.02)
            if GPIO.input(BTN_PIN) == GPIO.HIGH:
                continue
            press_time = time.time()
            long_press = False
            while GPIO.input(BTN_PIN) == GPIO.LOW:
                if time.time() - press_time >= 1:
                    long_press = True
                    break
                time.sleep(0.01)
            while GPIO.input(BTN_PIN) == GPIO.LOW:
                time.sleep(0.01)
            time.sleep(0.05)
            if _tuner_mode or _led_locked[0]:
                continue
            if long_press:
                do_shutdown()           # ne retourne pas
            elif 0 < _last_btn_click[0] and press_time - _last_btn_click[0] < 0.6:
                # Double clic : preset précédent (ou retour au preset d'avant extinction juste après le boot)
                _last_btn_click[0] = 0.0
                if _boot_mode[0]:
                    _boot_mode[0] = False
                    _goto_boot_preset()
                else:
                    step_preset(-1)
            else:
                _last_btn_click[0] = press_time
                threading.Thread(target=_single_click_timer, args=(press_time,), daemon=True).start()
        except Exception as e:
            print(f"Erreur button_thread: {e}")
            time.sleep(1)


# ============================================================
# ENCODEUR (volume)
# ============================================================
def encoder_thread():
    global current_volume
    last_state = (GPIO.input(ENC_A) << 1) | GPIO.input(ENC_B)
    cw  = {(0, 1), (1, 3), (3, 2), (2, 0)}
    ccw = {(0, 2), (2, 3), (3, 1), (1, 0)}
    last_flush = time.time()
    last_move  = time.time()
    delta = 0
    while True:
        try:
            state = (GPIO.input(ENC_A) << 1) | GPIO.input(ENC_B)
            if state != last_state:
                now = time.time()
                if now - last_move > 0.001:
                    t = (last_state, state)
                    if t in cw:
                        delta += 1
                    elif t in ccw:
                        delta -= 1
                    last_move = now
                last_state = state
            if time.time() - last_flush >= 0.1:
                if delta != 0:
                    edge = None     # couleur du clignotement en butée
                    with _vol_lock:
                        target = current_volume + delta * current_vol_step
                        if target <= current_vol_min:
                            current_volume = current_vol_min
                            edge = (1, 1, 1)
                        elif target >= current_vol_max:
                            current_volume = current_vol_max
                            edge = (1, 0, 0)
                        else:
                            current_volume = target
                        set_hw_volume(current_volume)
                    if not _led_locked[0]:
                        if edge:
                            blink_once(edge)
                        set_led(*current_preset_color)
                    delta = 0
                last_flush = time.time()
            time.sleep(0.004)
        except Exception as e:
            print(f"Erreur encoder_thread: {e}")
            time.sleep(1)


# ============================================================
# CLIC ENCODEUR : simple = batterie, long = accordeur
# ============================================================
def _enc_single_click_timer(ref):
    time.sleep(0.6)
    if _last_enc_click[0] == ref:
        _last_enc_click[0] = 0.0
        if not _tuner_mode:
            threading.Thread(target=show_battery_on_led, daemon=True).start()


def encoder_switch_thread():
    last = GPIO.input(ENC_SW)
    while True:
        try:
            cur = GPIO.input(ENC_SW)
            if last == GPIO.HIGH and cur == GPIO.LOW:
                press_time = time.time()
                long_press = False
                while GPIO.input(ENC_SW) == GPIO.LOW:
                    if time.time() - press_time >= 1.0:
                        long_press = True
                        break
                    time.sleep(0.03)
                while GPIO.input(ENC_SW) == GPIO.LOW:
                    time.sleep(0.03)
                release_time = time.time()
                if long_press:
                    target = exit_tuner_mode if _tuner_mode else enter_tuner_mode
                    threading.Thread(target=target, daemon=True).start()
                elif release_time - press_time < 0.5:
                    if 0 < _last_enc_click[0] and release_time - _last_enc_click[0] < 0.4:
                        _last_enc_click[0] = 0.0     # double clic : annule l'affichage batterie
                    else:
                        _last_enc_click[0] = release_time
                        threading.Thread(target=_enc_single_click_timer,
                                         args=(release_time,), daemon=True).start()
            last = cur
            time.sleep(0.03)
        except Exception as e:
            print(f"Erreur encoder_switch_thread: {e}")
            time.sleep(1)


# ============================================================
# LED D'ÉTAT
# ============================================================
def ready_led_thread():
    """Allumée fixe au boot, clignote 2x/s 30 s après une erreur grave, flash
    toutes les 5 s si un appareil Bluetooth est connecté, éteinte sinon."""
    error_until = 0.0
    while True:
        now = time.time()
        if not _system_ok[0]:           # erreur détectée par health_monitor
            error_until = now + 30
            _system_ok[0] = True
        if not _system_ready[0]:
            GPIO.output(READY_LED, GPIO.HIGH)
            time.sleep(0.5)
            continue
        if now < error_until:
            GPIO.output(READY_LED, GPIO.HIGH)
            time.sleep(0.25)
            GPIO.output(READY_LED, GPIO.LOW)
            time.sleep(0.25)
            continue
        try:
            r = subprocess.run(['bluetoothctl', 'devices', 'Connected'],
                               capture_output=True, text=True, timeout=3)
            bt = 'Device' in r.stdout
        except (OSError, subprocess.SubprocessError):
            bt = False
        if bt:
            GPIO.output(READY_LED, GPIO.LOW)
            time.sleep(4.85)
            GPIO.output(READY_LED, GPIO.HIGH)
            time.sleep(0.15)
        else:
            GPIO.output(READY_LED, GPIO.LOW)
            time.sleep(1)


# ============================================================
# SURVEILLANCE DU SYSTÈME AUDIO
# ============================================================
def check_system_health():
    """mod-host répond et, si la chaîne a des plugins actifs, ils sont reliés."""
    if _tuner_mode:     # mod-host est volontairement vide pendant l'accordeur
        return True
    try:
        s = socket.create_connection(('localhost', 5555), timeout=1)
        s.close()
    except OSError:
        return False
    try:
        chain = get_state().get('chain') or []
        if not any(p.get('enabled', True) is not False for p in chain):
            return True     # rien d'actif = rien à relier, ce n'est pas une panne
        r = subprocess.run(['pw-link', '-l'], capture_output=True, text=True, timeout=3)
        return 'effect_' in r.stdout
    except Exception:
        return True         # en cas de doute, ne pas alerter


def _write_problem_log():
    ts = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    try:
        with open(f'/home/rg2w/Log_probleme_{ts}.txt', 'w') as f:
            try:
                socket.create_connection(('localhost', 5555), timeout=1).close()
                f.write('mod-host: OK\n')
            except OSError as e:
                f.write(f'mod-host: ERREUR - {e}\n')
            try:
                r = subprocess.run(['pw-link', '-l'], capture_output=True, text=True, timeout=3)
                if 'effect_' in r.stdout:
                    f.write('Chaine audio: OK\n')
                else:
                    f.write('Chaine audio: ERREUR - aucune connexion effect_\n')
                    f.write(r.stdout[:500])
            except (OSError, subprocess.SubprocessError) as e:
                f.write(f'Chaine audio: ERREUR - {e}\n')
            f.write(f'\nDate: {ts}\n')
    except OSError:
        pass


def _try_recover_audio():
    """Recharge le preset actif via le serveur ; True si le système est de nouveau sain."""
    try:
        name = _read_json(CHAIN_FILE).get('preset_name', '')
        pfile = _find_preset_file(name)
        if not pfile:
            return False
        _web_post('/api/presets/load', {'file': pfile, 'origin': 'recover'}, timeout=8)
        time.sleep(3)
        return check_system_health()
    except Exception:
        return False


def health_monitor():
    was_ok = True
    while True:
        ok = check_system_health()
        if not ok and was_ok:
            ok = _try_recover_audio()
            if ok:
                time.sleep(10)
                continue
            _write_problem_log()
            _system_ok[0] = False
        was_ok = ok
        time.sleep(30)


# ============================================================
# EXTINCTION AUTOMATIQUE (silence prolongé)
# ============================================================
def _read_sleep_config():
    try:
        with open(SLEEP_CONFIG_FILE) as f:
            enabled, minutes = f.read().strip().split(':')[:2]
        return enabled == '1', max(1, int(minutes))
    except (OSError, ValueError):
        return False, 15


def _sample_has_sound(chunk=1024):
    """Écoute ~50 ms de l'entrée guitare ; True si le signal dépasse le seuil."""
    proc = subprocess.Popen(
        ['pw-record', '--target', IRIG_SRC_NAME,
         '--rate', '22050', '--channels', '1', '--format', 's16', '-'],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        if not select.select([proc.stdout], [], [], 3)[0]:
            return False
        raw = proc.stdout.read(chunk * 2)
        if not raw or len(raw) < chunk * 2:
            return False
        samples = struct.unpack('<' + 'h' * chunk, raw)
        return max(abs(s) for s in samples) > SLEEP_AMPLITUDE_THRESHOLD
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=1)
        except (OSError, subprocess.SubprocessError):
            pass


def sleep_monitor():
    while True:
        try:
            enabled, minutes = _read_sleep_config()
            if not enabled:
                _last_sound_time[0] = time.time()   # le délai ne court qu'à partir de l'activation
                time.sleep(10)
                continue
            if _sample_has_sound():
                _last_sound_time[0] = time.time()
            if time.time() - _last_sound_time[0] >= minutes * 60:
                print(f"Sleep mode: {minutes}min sans son -> extinction")
                do_shutdown()
        except Exception as e:
            print(f"sleep_monitor ERR: {e}")
        time.sleep(5)


# ============================================================
# MAIN
# ============================================================
def _boot_battery_color(pct):
    if pct <= 25:
        return (1, 0, 0)
    if pct <= 50:
        return (1, 0.3, 0)
    if pct <= 75:
        return (0, 0, 1)
    return (0, 1, 0)


def _wait_battery_percent(timeout=10):
    """Pourcentage de batterie dès que le serveur web répond (50 par défaut)."""
    end = time.time() + timeout
    while True:
        try:
            return _web_get('/api/instant', timeout=3).get('percent', 50)
        except Exception:
            if time.time() >= end:
                return 50
            time.sleep(0.5)


def main():
    signal.signal(signal.SIGTERM, _on_sigterm)
    threading.Thread(target=button_thread, daemon=True).start()

    # Flash batterie au boot
    pct = _wait_battery_percent()
    _led_locked[0] = True
    flash(_boot_battery_color(pct), n=3, on_ms=0.2, off_ms=0.2)
    _led_locked[0] = False

    # Contrôle WM8960 numid=13 à fond AVANT de régler 'Headphone' ; les amplis
    # restent coupés pendant tout le démarrage
    try:
        subprocess.run(["amixer", "-c", "wm8960soundcard", "cset", "numid=13", "127,127"],
                       timeout=5, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        pass
    apply_sink_casque(_pulled)
    refresh_menu()
    load_preset(0, user=False, boot=True)
    time.sleep(1)               # laisser les liens PipeWire se stabiliser avant d'ouvrir les amplis
    _hold_mute(-1)              # fin du boot (reste coupé si le potard est tiré)
    _system_ready[0] = True

    def _start_health():
        time.sleep(30)          # laisser le temps au système
        health_monitor()

    for target in (ready_led_thread, _start_health, encoder_thread, encoder_switch_thread,
                   pushpull_watcher, web_preset_watcher, battery_low_alert_thread, sleep_monitor):
        threading.Thread(target=target, daemon=True).start()

    print("RG2W GPIO pret")
    while True:
        time.sleep(1)


if __name__ == '__main__':
    main()
