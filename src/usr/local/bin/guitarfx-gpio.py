#!/usr/bin/env python3
"""RG2W - GPIO controller (guitarfx-gpio.py)

Inputs
  - RGB button (GPIO17)    : 1 click = next preset, 2 clicks = previous,
                             long press (1 s) = shutdown
  - encoder (GPIO23/24)    : volume; click (GPIO25): 1 click = battery level on
                             the LED, long press = tuner
  - push-pull pot (GPIO4)  : pulled = amplifiers muted + "headphone" level;
                             released in under 2 s = recording
Outputs
  - RGB LED (GPIO5/6/13, software PWM), status LED (GPIO16)
  - SP5W amplifier mute (GPIO22, HIGH = muted)

The web server (guitarfx-web.py) notifies this process with SIGUSR1 when the
active preset changes (or before a shutdown requested from the interface).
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
    # The work is done in a thread: the handler runs in the main thread,
    # which may hold a lock (preset loading at startup)
    threading.Thread(target=_handle_web_signal, daemon=True).start()


# Installed before everything else: the default SIGUSR1 action kills the process
signal.signal(signal.SIGUSR1, _on_sigusr1)

import RPi.GPIO as GPIO

os.environ.setdefault('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}')
sys.path.insert(0, '/usr/local/bin')
from guitarfx_chain import load_preset_to_chain, get_state, INPUT_SOURCE, OUTPUT_L, OUTPUT_R
from guitarfx_preset import ModHostSession

# ============================================================
# CONSTANTS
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
SHUTDOWN_FLAG    = '/tmp/guitarfx_shutdown_web'   # set by the server before SIGUSR1
HEADPHONE_FLAG   = '/tmp/guitarfx_headphone'      # '1' = headphone mode (read by the server)
REC_STATE_FILE   = '/tmp/guitarfx_recording'      # pid + file of the recording in progress
WEB              = 'http://127.0.0.1'

BTN_PIN    = 17
LED_R      = 5
LED_G      = 6
LED_B      = 13
ENC_A      = 23
ENC_B      = 24
ENC_SW     = 25
READY_LED  = 16
SP5W_MUTE  = 22   # HIGH = amplifiers muted
GPIO4_PIN  = 4    # push-pull pot: HIGH at rest, LOW = pulled

VOL_MIN = 25
VOL_MAX = 127

PRESET_FILES_BASE = ['1_clean.json', '2_chorus.json', '3_lead.json', '4_metal.json', '5_crunch.json']
PRESET_COLORS = {0: (0, 1, 1), 1: (1, 0, 1), 2: (0, 0, 1), 3: (1, 0, 0), 4: (0, 1, 0)}
LED_COLORS = {
    'cyan': (0, 1, 1), 'blue': (0, 0, 1), 'violet': (1, 0, 1),
    'red': (1, 0, 0), 'green': (0, 1, 0), 'white': (1, 1, 1),
    'yellow': (1, 1, 0), 'orange': (1, 0.3, 0),
}
# LED calibration: colour shown in the web interface -> value sent to the LED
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

# Recorder (the stream is the output one, before the amplifiers)
SAVE_DIR     = '/home/rg2w/Audio Backup'
REC_SRC_NAME = OUTPUT_L.split(':')[0] + '.monitor'
IRIG_SRC_NAME = INPUT_SOURCE.split(':')[0]
SLEEP_AMPLITUDE_THRESHOLD = 300   # minimum amplitude to consider that someone is playing

# ============================================================
# UTILITIES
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
    """'#rrggbb' (interface colour) -> (r, g, b) 0..1 for the LED."""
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
# SHARED STATE
# ============================================================
# Flags as lists: modifiable from any thread
# without a `global` declaration.
_led_locked   = [False]    # a priority LED animation is in progress
_boot_mode    = [True]     # true as long as the user has not touched the presets
_system_ok    = [True]
_system_ready = [False]
_last_sound_time = [time.time()]

PRESET_FILES = list(PRESET_FILES_BASE)   # replaced by refresh_menu()
_menu_idx    = 0                         # index in PRESET_FILES of the active preset
_load_lock   = threading.Lock()          # only one preset load at a time

current_preset_color = (0, 1, 1)
current_volume   = max(0, min(127, _read_int(DEFAULT_VOL_FILE, 103)))
current_vol_min  = VOL_MIN
current_vol_max  = VOL_MAX
current_vol_step = 1
_volume_ready    = False                 # false until the first preset has been applied
_applied_key     = None                  # (name, colour, min, max, step) of the applied preset
_vol_lock        = threading.RLock()


# ============================================================
# PIN INITIALISATION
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
GPIO.setup(READY_LED, GPIO.OUT, initial=GPIO.HIGH)   # on during boot
GPIO.setup(SP5W_MUTE, GPIO.OUT, initial=GPIO.HIGH)   # amplifiers muted until the end of boot

_pwms = [GPIO.PWM(pin, 200) for pin in (LED_R, LED_G, LED_B)]
for _p in _pwms:
    _p.start(0)
_led_lock = threading.Lock()


# ============================================================
# RGB LED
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
# AMPLIFIER MUTE (GPIO22) + HEADPHONE LEVEL
# ============================================================
# The pin is HIGH (muted) if the push-pull pot is pulled OR if a temporary
# mute is in progress (preset loading, shutdown...). Releasing a temporary
# mute therefore never reopens the amplifiers while the pot is pulled.
_mute_lock = threading.Lock()
_pulled    = GPIO.input(GPIO4_PIN) == GPIO.LOW
_mute_hold = 1            # the boot mute is released by main()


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


def apply_sink_headphone(headphone):
    """PipeWire sink level: low in headphone mode (pot pulled), high on the amplifiers.
    The server reads HEADPHONE_FLAG to know which level setting to modify."""
    with _sink_lock:
        _write_text(HEADPHONE_FLAG, '1' if headphone else '0')
        pct = _read_int(SINK_HP_FILE, 80) if headphone else _read_int(SINK_SPK_FILE, 200)
        try:
            subprocess.run(['pactl', 'set-sink-volume', '@DEFAULT_SINK@', f'{pct}%'],
                           timeout=3, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError) as e:
            print(f"apply_sink_headphone error: {e}")


# ============================================================
# HARDWARE VOLUME
# ============================================================
def set_hw_volume(v):
    v = max(0, min(127, int(v)))
    try:
        subprocess.run(["amixer", "-c", "wm8960soundcard", "sset", "Headphone", str(v)],
                       timeout=5, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as e:
        print(f"Volume error: {e}")
    _write_text(VOLUME_FILE, str(v))



# ============================================================
# PRESETS
# ============================================================
def get_menu_files():
    """Presets reachable with the RGB button (on_button != False), sorted by 'order'."""
    entries = []
    for f in sorted(glob.glob(os.path.join(PRESETS_DIR, '*.json'))):
        try:
            d = _read_json(f)
        except (OSError, ValueError):
            d = {}
        if d.get('on_button', True):
            entries.append((_to_int(d.get('order'), 99), os.path.basename(f)))
    entries.sort(key=lambda e: e[0])          # stable sort: alphabetical order on equal order
    return [name for _, name in entries] or list(PRESET_FILES_BASE)


def _find_preset_file(name):
    """Path of the preset whose 'name' field equals `name`, or None."""
    for f in sorted(glob.glob(os.path.join(PRESETS_DIR, '*.json'))):
        try:
            if _read_json(f).get('name') == name:
                return f
        except (OSError, ValueError):
            pass
    return None


def refresh_menu():
    """Re-read the list of presets for the RGB button (the order may have changed from the web)."""
    global PRESET_FILES
    PRESET_FILES = get_menu_files()
    return PRESET_FILES


def _save_last_preset(path):
    _write_text(LAST_PRESET_FILE, path)


def _preset_params(d):
    """(name, LED colour, vol_min, vol_max, vol_step) of a preset, values clamped."""
    vmin = max(0, min(127, _to_int(d.get('vol_min'), VOL_MIN)))
    vmax = max(0, min(127, _to_int(d.get('vol_max'), VOL_MAX)))
    if vmax <= vmin:
        vmin, vmax = VOL_MIN, VOL_MAX
    step = max(1, _to_int(d.get('vol_step'), 1))
    return (d.get('name'), d.get('led_color_hex') or d.get('led_color'), vmin, vmax, step)


def _apply_preset_params(d, fallback_color):
    """Apply a preset's LED colour, volume bounds and step (JSON dict).
    The volume keeps its relative position in the range; the first preset at
    boot simply keeps the default volume (clamped)."""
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
    """Notify the server (usage statistics) without blocking.
    origin=gpio: the server does NOT reload the chain, it is already done here."""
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
        print(f"Preset {PRESET_FILES[i]} unreadable: {e}")
        d = {}
    error = False
    with speakers_muted():
        # At boot, start.sh has already mounted this preset in mod-host: no need to
        # reload all the plugins a second time
        state = get_state() if boot else {}
        skip_chain = bool(state.get('chain')) and state.get('preset_name') == d.get('name')
        if not skip_chain:
            try:
                load_preset_to_chain(path)
            except Exception as e:
                error = True
                print(f"Preset {i} error: {e}")
                time.sleep(2.0)   # let PipeWire establish the connections
        _apply_preset_params(d, PRESET_COLORS.get(i, (0, 1, 1)))
    _menu_idx = i
    set_led(*current_preset_color)
    if user and not error:
        _notify_stats(path)


def load_preset(i, user=True, boot=False):
    """Load menu preset no. i: mod-host chain, LED, volume.
    user: action done on the guitar (remembers the preset, notifies the server).
    boot: first load at startup."""
    with _load_lock:
        _load_preset_locked(i, user, boot)


def step_preset(delta):
    """Next (+1) / previous (-1) preset in the RGB button menu."""
    with _load_lock:
        idx = (_menu_idx + delta) % len(refresh_menu())
        _load_preset_locked(idx, user=True, boot=False)


def reload_current_preset():
    """Reload the current preset (leaving the tuner)."""
    with _load_lock:
        refresh_menu()
        _load_preset_locked(_menu_idx, user=False, boot=False)


def _goto_boot_preset():
    """Double click just after boot: go back to the preset that was active at the last shutdown."""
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


# Preset that was active at the last shutdown, read at startup
_boot_last_preset = _read_last_preset()


def _sync_active_preset():
    """Align LED, volume and menu index with the active preset described by
    current_chain.json (change coming from the web server)."""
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
                _boot_mode[0] = False   # preset change from the server
            _apply_preset_params(d, (0, 1, 1))
            if not _led_locked[0]:
                set_led(*current_preset_color)
        base = os.path.basename(pfile)
        files = refresh_menu()
        if base in files:
            _menu_idx = files.index(base)


def _watch_signature():
    """mtime of the files describing the active preset (chain + presets)."""
    sig = []
    for p in [CHAIN_FILE] + sorted(glob.glob(os.path.join(PRESETS_DIR, '*.json'))):
        try:
            sig.append((p, os.stat(p).st_mtime_ns))
        except OSError:
            pass
    return tuple(sig)


def web_preset_watcher():
    """Detect preset / colour / volume-bound changes made from the web."""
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
# SHUTDOWN
# ============================================================
_shutdown_lock = threading.Lock()


def do_shutdown(save_stats=True):
    """Mute the sound, save the stats, blink red and shut the Pi down."""
    if not _shutdown_lock.acquire(blocking=False):
        return                      # already in progress
    _led_locked[0] = True           # no other LED animation any more
    _hold_mute(+1)                  # final silence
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
        do_shutdown(save_stats=False)   # the server has already saved
    else:
        _sync_active_preset()


def _on_sigterm(signum, frame):
    # Service stop: amplifiers muted while the audio chain is torn down
    # (without a lock: the handler may interrupt a thread that holds it)
    GPIO.output(SP5W_MUTE, GPIO.HIGH)
    sys.exit(0)


# ============================================================
# RECORDER (push-pull pot released in under 2 s)
# ============================================================
_rec_proc     = [None]
_rec_filepath = [None]
_rec_lock     = threading.Lock()


def _rec_running():
    p = _rec_proc[0]
    return p is not None and p.poll() is None


def _stop_ffmpeg(proc):
    """SIGINT: ffmpeg finishes the WAV file cleanly."""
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
    # 3 seconds of red flash (LED locked) before starting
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
    print(f"Recording started: {filepath}")


def stop_recorder():
    """3 s of green flash; a press on the RGB button cancels and deletes the recording."""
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
            while GPIO.input(BTN_PIN) == GPIO.LOW:   # do not count the end of the press as a click
                time.sleep(0.01)
            print("Recording cancelled and deleted")
        else:
            print("Recording saved")
    finally:
        _led_locked[0] = False
    set_led(*current_preset_color)


def toggle_recorder():
    if not _rec_lock.acquire(blocking=False):
        return                      # start / stop already in progress
    try:
        if _rec_running():
            stop_recorder()
        else:
            start_recorder()
    except Exception as e:
        print(f"Recorder error: {e}")
    finally:
        _rec_lock.release()


# ============================================================
# EADGBE TUNER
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
        BUF = 4096    # large buffer = better accuracy on low frequencies
        HOP = 1024    # smaller hop = faster update
        log = open('/tmp/tuner_pwrecord.log', 'w')
        proc = subprocess.Popen(
            ['pw-record', '--target', IRIG_SRC_NAME,
             '--rate', '44100', '--channels', '1', '--format', 's16', '-'],
            stdout=subprocess.PIPE, stderr=log)
        _tuner_proc[0] = proc
        pitch_o = aubio.pitch('yin', BUF, HOP, RATE)
        pitch_o.set_unit('Hz')
        pitch_o.set_tolerance(0.85)
        freq_history = []   # sliding median over 3 measurements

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
        # Unexpected stop (e.g. pw-record interrupted) without going through
        # exit_tuner_mode(): without this safety net the guitar would stay on the
        # raw signal, without effects, indefinitely.
        was_active = _tuner_mode
        _tuner_mode = False
        if was_active:
            time.sleep(0.3)
            reload_current_preset()
            print("Tuner: unexpected stop detected, preset restored")


def _bypass_effects_gpio():
    """Empty mod-host and connect the guitar input straight to the output."""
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
# BATTERY
# ============================================================
_battery_displaying = False
_battery_low_alert  = False


def battery_low_alert_thread():
    """Blink (preset colour + red) below 15 % when not charging.
    The percentage is smoothed over 5 readings 30 s apart."""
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
                charging = d.get('current', 0) < -100   # negative current = charging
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
            if blinking and idle:     # end of alert: back to the preset colour
                set_led(*current_preset_color)
                blinking = False
            time.sleep(1)


def show_battery_on_led():
    """Encoder click: 3 flashes whose colour shows the battery level."""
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
        print(f"Battery error: {e}")
    finally:
        _battery_displaying = False


# ============================================================
# PUSH-PULL POT (GPIO4)
# ============================================================
def _pushpull_flash():
    time.sleep(0.3)
    if not _led_locked[0]:
        flash((1, 0, 1), n=3, on_ms=0.2, off_ms=0.2)


def pushpull_watcher():
    """Pulled: amplifiers muted + headphone level. Released in under 2 s: recorder.
    Released after longer: simple flash."""
    last = GPIO.input(GPIO4_PIN)
    pulled_at = 0.0
    while True:
        try:
            cur = GPIO.input(GPIO4_PIN)
            if cur != last:
                time.sleep(0.03)    # debounce
                cur = GPIO.input(GPIO4_PIN)
                if cur != last:
                    last = cur
                    now = time.time()
                    if cur == GPIO.LOW:
                        pulled_at = now
                        _set_pulled(True)               # mute first...
                        apply_sink_headphone(True)         # ...then lower the level
                        threading.Thread(target=_pushpull_flash, daemon=True).start()
                    else:
                        apply_sink_headphone(False)        # high level first (amplifiers still muted)...
                        _set_pulled(False)              # ...then reopen
                        if 0 < pulled_at and now - pulled_at < 2.0:
                            threading.Thread(target=toggle_recorder, daemon=True).start()
                        else:
                            threading.Thread(target=_pushpull_flash, daemon=True).start()
                        pulled_at = 0.0
            time.sleep(0.03)
        except Exception as e:
            print(f"Push-pull pot error: {e}")
            time.sleep(1)


# ============================================================
# RGB BUTTON
# ============================================================
def _single_click_timer(ref):
    time.sleep(0.6)
    if _last_btn_click[0] == ref:       # no 2nd click in the meantime
        _last_btn_click[0] = 0.0
        step_preset(+1)


def button_thread():
    while True:
        try:
            if GPIO.input(BTN_PIN) == GPIO.HIGH:
                time.sleep(0.01)
                continue
            if _led_locked[0]:          # animation in progress (recorder...)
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
                do_shutdown()           # does not return
            elif 0 < _last_btn_click[0] and press_time - _last_btn_click[0] < 0.6:
                # Double click: previous preset (or back to the pre-shutdown preset just after boot)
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
            print(f"button_thread error: {e}")
            time.sleep(1)


# ============================================================
# ENCODER (volume)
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
                    edge = None     # colour of the blink at the end stop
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
            print(f"encoder_thread error: {e}")
            time.sleep(1)


# ============================================================
# ENCODER CLICK: single = battery, long = tuner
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
                        _last_enc_click[0] = 0.0     # double click: cancels the battery display
                    else:
                        _last_enc_click[0] = release_time
                        threading.Thread(target=_enc_single_click_timer,
                                         args=(release_time,), daemon=True).start()
            last = cur
            time.sleep(0.03)
        except Exception as e:
            print(f"encoder_switch_thread error: {e}")
            time.sleep(1)


# ============================================================
# STATUS LED
# ============================================================
def ready_led_thread():
    """Steady on at boot, blinks 2x/s for 30 s after a serious error, flash
    every 5 s if a Bluetooth device is connected, off otherwise."""
    error_until = 0.0
    while True:
        now = time.time()
        if not _system_ok[0]:           # error detected by health_monitor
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
# AUDIO SYSTEM MONITORING
# ============================================================
def check_system_health():
    """mod-host answers and, if the chain has active plugins, they are linked."""
    if _tuner_mode:     # mod-host is deliberately empty during the tuner
        return True
    try:
        s = socket.create_connection(('localhost', 5555), timeout=1)
        s.close()
    except OSError:
        return False
    try:
        chain = get_state().get('chain') or []
        if not any(p.get('enabled', True) is not False for p in chain):
            return True     # nothing active = nothing to link, this is not a failure
        r = subprocess.run(['pw-link', '-l'], capture_output=True, text=True, timeout=3)
        return 'effect_' in r.stdout
    except Exception:
        return True         # when in doubt, do not alert


def _write_problem_log():
    ts = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    try:
        with open(f'/home/rg2w/Log_problem_{ts}.txt', 'w') as f:
            try:
                socket.create_connection(('localhost', 5555), timeout=1).close()
                f.write('mod-host: OK\n')
            except OSError as e:
                f.write(f'mod-host: ERROR - {e}\n')
            try:
                r = subprocess.run(['pw-link', '-l'], capture_output=True, text=True, timeout=3)
                if 'effect_' in r.stdout:
                    f.write('Audio chain: OK\n')
                else:
                    f.write('Audio chain: ERROR - no effect_ connection\n')
                    f.write(r.stdout[:500])
            except (OSError, subprocess.SubprocessError) as e:
                f.write(f'Audio chain: ERROR - {e}\n')
            f.write(f'\nDate: {ts}\n')
    except OSError:
        pass


def _try_recover_audio():
    """Reload the active preset through the server; True if the system is healthy again."""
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
# AUTOMATIC SHUTDOWN (prolonged silence)
# ============================================================
def _read_sleep_config():
    try:
        with open(SLEEP_CONFIG_FILE) as f:
            enabled, minutes = f.read().strip().split(':')[:2]
        return enabled == '1', max(1, int(minutes))
    except (OSError, ValueError):
        return False, 15


def _sample_has_sound(chunk=1024):
    """Listen to ~50 ms of the guitar input; True if the signal exceeds the threshold."""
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
                _last_sound_time[0] = time.time()   # the delay only runs from the activation
                time.sleep(10)
                continue
            if _sample_has_sound():
                _last_sound_time[0] = time.time()
            if time.time() - _last_sound_time[0] >= minutes * 60:
                print(f"Sleep mode: {minutes}min without sound -> shutdown")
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
    """Battery percentage as soon as the web server answers (50 by default)."""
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

    # Battery flash at boot
    pct = _wait_battery_percent()
    _led_locked[0] = True
    flash(_boot_battery_color(pct), n=3, on_ms=0.2, off_ms=0.2)
    _led_locked[0] = False

    # WM8960 control numid=13 fully up BEFORE setting 'Headphone'; the amplifiers
    # stay muted during the whole startup
    try:
        subprocess.run(["amixer", "-c", "wm8960soundcard", "cset", "numid=13", "127,127"],
                       timeout=5, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        pass
    apply_sink_headphone(_pulled)
    refresh_menu()
    load_preset(0, user=False, boot=True)
    time.sleep(1)               # let the PipeWire links settle before opening the amplifiers
    _hold_mute(-1)              # end of boot (stays muted if the pot is pulled)
    _system_ready[0] = True

    def _start_health():
        time.sleep(30)          # give the system some time
        health_monitor()

    for target in (ready_led_thread, _start_health, encoder_thread, encoder_switch_thread,
                   pushpull_watcher, web_preset_watcher, battery_low_alert_thread, sleep_monitor):
        threading.Thread(target=target, daemon=True).start()

    print("RG2W GPIO ready")
    while True:
        time.sleep(1)


if __name__ == '__main__':
    main()
