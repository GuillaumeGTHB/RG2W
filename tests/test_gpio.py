#!/usr/bin/env python3
"""Tests of the GPIO controller (src/usr/local/bin/guitarfx-gpio.py) with a fake RPi.GPIO.

The real button / encoder / push-pull threads are run against scripted pin levels, in real time (the timings in
the code are the ones being tested: 0.6 s double-click window, 1 s long press, 2 s push-pull...). mod-host, PipeWire,
the web server and `shutdown` are replaced by recorders, and every file is redirected to a temporary folder.
"""
import contextlib
import importlib.util
import os
import shutil
import sys
import tempfile
import threading
import time
import types
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SRC = os.path.join(REPO, 'src')
BIN = os.path.join(SRC, 'usr/local/bin')
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
sys.path.insert(0, BIN)

from harness import Checker       # noqa: E402

TMP = tempfile.mkdtemp(prefix='rg2w_gpio_')
SHARE = os.path.join(TMP, 'share')
shutil.copytree(os.path.join(SRC, 'usr/local/share/guitarfx'), SHARE)
PRESETS = SHARE + '/presets'


# ----------------------------------------------------------------------------------------------- fake RPi.GPIO
class FakePWM:
    def __init__(self, pin, freq):
        self.pin, self.duty = pin, 0.0

    def start(self, duty):
        self.duty = duty

    def ChangeDutyCycle(self, duty):                # noqa: N802  (name of the real API)
        self.duty = duty


class FakeGPIO(types.ModuleType):
    BCM, IN, OUT, PUD_UP, HIGH, LOW = 11, 1, 0, 22, 1, 0

    def __init__(self):
        super().__init__('RPi.GPIO')
        self.sources = {}                           # pin -> callable returning the level (default: HIGH, pull-up)
        self.out_log = []                           # (pin, level) in order
        self.pwm = {}

    def setwarnings(self, flag):
        pass

    def setmode(self, mode):
        pass

    def setup(self, pin, mode, **kw):
        if 'initial' in kw:
            self.out_log.append((pin, kw['initial']))

    def input(self, pin):
        src = self.sources.get(pin)
        return src() if src else 1

    def output(self, pin, level):
        self.out_log.append((pin, level))

    def PWM(self, pin, freq):                       # noqa: N802
        self.pwm[pin] = FakePWM(pin, freq)
        return self.pwm[pin]

    def last_output(self, pin):
        for p, v in reversed(self.out_log):
            if p == pin:
                return v
        return None


GPIO = FakeGPIO()
rpi = types.ModuleType('RPi')
rpi.GPIO = GPIO
sys.modules['RPi'] = rpi
sys.modules['RPi.GPIO'] = GPIO

import guitarfx_chain             # noqa: E402

guitarfx_chain.STATE_FILE = SHARE + '/current_chain.json'

spec = importlib.util.spec_from_file_location('guitarfx_gpio', os.path.join(BIN, 'guitarfx-gpio.py'))
gpio = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gpio)

for name in ('PRESETS_DIR', 'CHAIN_FILE', 'LAST_PRESET_FILE', 'VOLUME_FILE', 'DEFAULT_VOL_FILE', 'SINK_HP_FILE',
             'SINK_SPK_FILE', 'SLEEP_CONFIG_FILE'):
    setattr(gpio, name, getattr(gpio, name).replace('/usr/local/share/guitarfx', SHARE))
gpio.SHUTDOWN_FLAG = TMP + '/shutdown'
gpio.HEADPHONE_FLAG = TMP + '/headphone'
gpio.REC_STATE_FILE = TMP + '/recording'
gpio.SAVE_DIR = TMP + '/audio'

# ----------------------------------------------------------------------------------------------- recorders
RUNS, POSTS, LOADED, LED, POPEN = [], [], [], [], []
RUN_STDOUT = ['']
STATE = {'chain': [], 'preset_name': 'Custom'}

gpio._web_post = lambda path, payload=None, timeout=2: POSTS.append((path, payload))
gpio._web_get = lambda path, timeout=3: {'percent': 80, 'current': 0}
gpio.load_preset_to_chain = lambda path: LOADED.append(path)
gpio.get_state = lambda: STATE
_real_set_led = gpio.set_led


def _recording_set_led(r, g, b):
    LED.append((r, g, b))
    _real_set_led(r, g, b)


gpio.set_led = _recording_set_led


def fake_run(args, **kw):
    RUNS.append(list(args))
    return mock.Mock(returncode=0, stdout=RUN_STDOUT[0], stderr='')


mock.patch.object(gpio.subprocess, 'run', fake_run).start()
mock.patch.object(gpio.subprocess, 'Popen', lambda args, **kw: POPEN.append(list(args)) or mock.Mock(pid=4242)).start()


def read(path):
    with open(path) as f:
        return f.read()


def wait_for(cond, timeout=3.0, step=0.02):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(step)
    return bool(cond())


@contextlib.contextmanager
def fast_time():
    """Sleeps return at once (for functions that end by themselves; never for the worker threads)."""
    real = gpio.time
    gpio.time = types.SimpleNamespace(time=real.time, sleep=lambda s: None, monotonic=real.monotonic)
    try:
        yield
    finally:
        gpio.time = real


def reset_state(idx=0, volume=60, vmin=25, vmax=127, step=1):
    gpio._mute_hold = 0
    gpio._pulled = False
    gpio._boot_mode[0] = True
    gpio._led_locked[0] = False
    gpio._last_btn_click[0] = 0.0
    gpio._last_enc_click[0] = 0.0
    gpio.PRESET_FILES = gpio.get_menu_files()
    gpio._menu_idx = idx
    gpio.current_volume, gpio.current_vol_min, gpio.current_vol_max, gpio.current_vol_step = volume, vmin, vmax, step
    gpio._volume_ready = True
    LOADED.clear()
    POSTS.clear()
    LED.clear()
    RUNS.clear()
    GPIO.out_log.clear()


class Script:
    """Plays pin levels in real time: play({pin: [(offset_s, level), ...]}) ; pins not listed stay HIGH."""

    def play(self, timelines):
        start = time.monotonic()

        def make(tl):
            def level():
                now = time.monotonic() - start
                lvl = 1
                for off, lv in tl:
                    if now >= off:
                        lvl = lv
                return lvl
            return level
        for pin in (gpio.BTN_PIN, gpio.ENC_A, gpio.ENC_B, gpio.ENC_SW, gpio.GPIO4_PIN):
            GPIO.sources[pin] = make(timelines[pin]) if pin in timelines else None
            if GPIO.sources[pin] is None:
                del GPIO.sources[pin]

    def idle(self):
        self.play({})


script = Script()


def press(*spans):
    """[(start, end), ...] -> timeline LOW between start and end."""
    tl = [(0.0, 1)]
    for a, b in spans:
        tl += [(a, 0), (b, 1)]
    return tl


# ----------------------------------------------------------------------------------------------- pure logic
def t_colors(c):
    c.eq(gpio.hex_to_rgb('#00ffff'), (0.0, 1.0, 1.0), 'cyan : couleur d\'étalonnage exacte')
    r, g, b = gpio.hex_to_rgb('#ff2200')
    c.eq((round(r * 255), round(g * 255), round(b * 255)), (204, 0, 0), 'rouge de la page -> valeur étalonnée de la LED')
    c.eq(gpio.hex_to_rgb('#12345'), (0, 1, 1), 'couleur invalide : cyan')
    r, g, b = gpio.hex_to_rgb('#808080')
    c.check(all(0 <= x <= 1 for x in (r, g, b)), 'couleur intermédiaire : valeurs entre 0 et 1')
    c.eq(gpio.get_led_color('red'), (1, 0, 0), 'couleur nommée')
    c.eq(gpio.get_led_color('inconnue'), (0, 1, 1), 'nom inconnu : repli')
    c.eq(gpio.get_led_color('inconnue', (1, 1, 1)), (1, 1, 1), 'repli personnalisé')
    c.eq(gpio.get_led_color('#zzzzzz'), (0, 1, 1), 'hexadécimal invalide : repli')
    c.eq(gpio.get_led_color(None), (0, 1, 1), 'None : repli')


def t_preset_params(c):
    c.eq(gpio._preset_params({'name': 'A', 'led_color': 'red', 'vol_min': 30, 'vol_max': 100, 'vol_step': 3}),
         ('A', 'red', 30, 100, 3), 'préset normal')
    c.eq(gpio._preset_params({'led_color': 'red', 'led_color_hex': '#112233'})[1], '#112233', 'la couleur hexadécimale l\'emporte')
    c.eq(gpio._preset_params({'vol_min': 90, 'vol_max': 40})[2:4], (25, 127), 'bornes inversées : valeurs par défaut')
    c.eq(gpio._preset_params({'vol_min': 50, 'vol_max': 50})[2:4], (25, 127), 'bornes égales : valeurs par défaut')
    c.eq(gpio._preset_params({'vol_min': -5, 'vol_max': 9999})[2:4], (0, 127), 'bornes limitées à 0..127')
    c.eq(gpio._preset_params({'vol_min': 'x', 'vol_step': 0})[2:5], (25, 127, 1), 'valeurs invalides et pas nul')
    c.eq(gpio._preset_params({})[2:5], (25, 127, 1), 'preset vide')


def t_menu(c):
    c.eq(gpio.get_menu_files(), ['1_clean.json', '2_chorus.json', '3_lead.json', '4_metal.json', '5_crunch.json'],
         'menu d\'usine dans l\'ordre')
    import json
    p = PRESETS + '/4_metal.json'
    with open(p) as f:
        d = json.load(f)
    d['on_button'] = False
    with open(p, 'w') as f:
        json.dump(d, f)
    c.check('4_metal.json' not in gpio.get_menu_files(), 'un preset retiré du bouton n\'est plus dans le menu')
    d['on_button'] = True
    d['order'] = -1
    with open(p, 'w') as f:
        json.dump(d, f)
    c.eq(gpio.get_menu_files()[0], '4_metal.json', 'l\'ordre est celui du champ « order »')
    with open(PRESETS + '/zz.json', 'w') as f:
        f.write('{ pas du json')
    c.check('zz.json' in gpio.get_menu_files(), 'un preset illisible ne casse pas le menu (ordre 99)')
    os.remove(PRESETS + '/zz.json')
    shutil.copy(os.path.join(SRC, 'usr/local/share/guitarfx/presets/4_metal.json'), p)
    save = gpio.PRESETS_DIR
    gpio.PRESETS_DIR = TMP + '/vide'
    os.makedirs(gpio.PRESETS_DIR, exist_ok=True)
    c.eq(gpio.get_menu_files(), gpio.PRESET_FILES_BASE, 'aucun preset : liste d\'usine')
    gpio.PRESETS_DIR = save
    c.eq(os.path.basename(gpio._find_preset_file('Lead')), '3_lead.json', 'preset retrouvé par son nom')
    c.eq(gpio._find_preset_file('Inconnu'), None, 'nom inconnu')


def t_volume_follows_presets(c):
    reset_state()
    gpio._volume_ready = False
    gpio.current_volume = 103
    gpio._apply_preset_params({'name': 'A', 'led_color': 'red', 'vol_min': 75, 'vol_max': 120}, (0, 1, 1))
    c.eq(gpio.current_volume, 103, 'premier preset : le volume par défaut est gardé')
    c.eq(gpio.current_preset_color, (1, 0, 0), 'couleur du preset appliquée')
    c.eq(read(gpio.VOLUME_FILE), '103', 'volume écrit dans current_volume.txt')
    c.check(any(r[:5] == ['amixer', '-c', 'wm8960soundcard', 'sset', 'Headphone'] and r[-1] == '103' for r in RUNS),
            'volume envoyé au codec')
    gpio._apply_preset_params({'name': 'B', 'led_color': 'blue', 'vol_min': 25, 'vol_max': 127}, (0, 1, 1))
    c.eq(gpio.current_volume, 88, 'preset suivant : le volume garde sa position relative dans la plage')
    gpio._apply_preset_params({'name': 'C', 'vol_min': 100, 'vol_max': 110}, (0, 1, 1))
    c.check(100 <= gpio.current_volume <= 110, 'et reste dans les nouvelles bornes (%d)' % gpio.current_volume)
    gpio.set_hw_volume(999)
    c.eq(read(gpio.VOLUME_FILE), '127', 'volume limité à 127')
    gpio.set_hw_volume(-4)
    c.eq(read(gpio.VOLUME_FILE), '0', 'et à 0')


def t_load_and_step(c):
    reset_state(idx=0)
    gpio._mute_hold = 0
    gpio.load_preset(2, user=True)
    path = os.path.join(PRESETS, '3_lead.json')
    c.eq(LOADED, [path], 'le preset est chargé dans la chaîne')
    c.eq(gpio._menu_idx, 2, 'index du menu mis à jour')
    c.eq(read(gpio.LAST_PRESET_FILE), path, 'dernier preset mémorisé (double clic au démarrage)')
    c.eq(gpio._boot_mode[0], False, 'plus en mode démarrage')
    c.eq(LED[-1], (0, 0, 1), 'LED bleue (Lead)')
    c.eq([round(p.duty) for p in GPIO.pwm.values()][:3], [0, 0, 100], 'rapport cyclique PWM de la LED')
    c.eq([v for p, v in GPIO.out_log if p == gpio.SP5W_MUTE], [1, 0], 'amplis coupés pendant le chargement, rouverts après')
    c.check(wait_for(lambda: ('/api/presets/load', {'file': path, 'origin': 'gpio'}) in POSTS), 'le serveur est prévenu (origin=gpio)')

    reset_state(idx=0)
    gpio._pulled = True
    gpio.load_preset(1, user=False)
    c.eq(GPIO.last_output(gpio.SP5W_MUTE), 1, 'potard tiré : les amplis restent coupés après le chargement')
    c.eq(read(gpio.LAST_PRESET_FILE), path, 'chargement automatique : dernier preset inchangé')
    time.sleep(0.1)
    c.eq(POSTS, [], 'et le serveur n\'est pas prévenu')

    reset_state(idx=0)
    STATE.update(chain=[{'uri': 'x', 'enabled': True}], preset_name='Clean')
    gpio.load_preset(0, user=False, boot=True)
    c.eq(LOADED, [], 'au démarrage, le preset déjà monté par start.sh n\'est pas rechargé')
    STATE.update(chain=[], preset_name='Custom')

    reset_state(idx=0)

    def boom(path):
        raise RuntimeError('mod-host down')
    gpio.load_preset_to_chain = boom
    with fast_time():
        gpio.load_preset(1, user=True)
    gpio.load_preset_to_chain = lambda p: LOADED.append(p)
    time.sleep(0.1)
    c.eq(POSTS, [], 'chargement en erreur : pas de statistique')
    c.eq(gpio._menu_idx, 1, 'mais l\'index avance (LED et volume suivent)')

    reset_state(idx=0)
    gpio.step_preset(+1)
    c.eq(gpio._menu_idx, 1, 'preset suivant')
    reset_state(idx=4)
    gpio.step_preset(+1)
    c.eq(gpio._menu_idx, 0, 'après le dernier : retour au premier')
    reset_state(idx=0)
    gpio.step_preset(-1)
    c.eq(gpio._menu_idx, 4, 'avant le premier : le dernier')
    time.sleep(0.1)


def t_sync_from_web(c):
    import json
    reset_state(idx=0)
    with open(gpio.CHAIN_FILE, 'w') as f:
        json.dump({'preset_name': 'Metal', 'chain': []}, f)
    gpio._applied_key = None
    gpio._sync_active_preset()
    c.eq(gpio._menu_idx, 3, 'preset choisi depuis la page : l\'index du bouton suit')
    c.eq(gpio.current_preset_color, (1, 0, 0), 'et la LED aussi')
    c.eq(gpio._boot_mode[0], False, 'plus en mode démarrage')
    for name in ('Custom', '', 'Inexistant'):
        gpio._menu_idx = 1
        with open(gpio.CHAIN_FILE, 'w') as f:
            json.dump({'preset_name': name}, f)
        gpio._sync_active_preset()
        c.eq(gpio._menu_idx, 1, 'nom %r : rien ne change' % name)
    os.remove(gpio.CHAIN_FILE)
    gpio._sync_active_preset()
    c.eq(gpio._menu_idx, 1, 'fichier absent : rien ne change')


def t_sink_and_misc(c):
    reset_state()
    gpio.apply_sink_casque(True)
    c.eq(read(gpio.HEADPHONE_FLAG), '1', 'drapeau casque posé')
    c.eq(RUNS[-1], ['pactl', 'set-sink-volume', '@DEFAULT_SINK@', '80%'], 'niveau casque par défaut : 80 %')
    gpio.apply_sink_casque(False)
    c.eq((read(gpio.HEADPHONE_FLAG), RUNS[-1][-1]), ('0', '200%'), 'haut-parleurs : 200 % par défaut')
    with open(gpio.SINK_HP_FILE, 'w') as f:
        f.write('55')
    gpio.apply_sink_casque(True)
    c.eq(RUNS[-1][-1], '55%', 'niveau casque réglé depuis la page')

    c.eq(gpio._find_closest_string(82.41), ('E2', 0), 'accordeur : mi grave juste')
    c.eq(gpio._find_closest_string(110.0), ('A2', 0), 'accordeur : la')
    n, cents = gpio._find_closest_string(100.0)
    c.eq((n, cents), ('A2', -165), 'accordeur : trop grave (cents)')
    c.eq(gpio._find_closest_string(331.0)[0], 'E4', 'accordeur : mi aigu')

    c.eq([gpio._boot_battery_color(p) for p in (10, 25, 40, 60, 80)],
         [(1, 0, 0), (1, 0, 0), (1, 0.3, 0), (0, 0, 1), (0, 1, 0)], 'couleur de batterie au démarrage')

    with open(gpio.SLEEP_CONFIG_FILE, 'w') as f:
        f.write('1:20')
    c.eq(gpio._read_sleep_config(), (True, 20), 'veille activée, 20 minutes')
    with open(gpio.SLEEP_CONFIG_FILE, 'w') as f:
        f.write('0:0')
    c.eq(gpio._read_sleep_config(), (False, 1), 'au moins une minute')
    with open(gpio.SLEEP_CONFIG_FILE, 'w') as f:
        f.write('n\'importe quoi')
    c.eq(gpio._read_sleep_config(), (False, 15), 'fichier invalide : valeurs par défaut')
    os.remove(gpio.SLEEP_CONFIG_FILE)
    c.eq(gpio._read_sleep_config(), (False, 15), 'fichier absent : valeurs par défaut')

    import struct
    for samples, want, msg in ((struct.pack('<1024h', *([2000, -2000] * 512)), True, 'signal fort : on joue'),
                               (struct.pack('<1024h', *([20, -20] * 512)), False, 'signal faible : silence'),
                               (b'\0\0' * 10, False, 'données incomplètes : silence')):
        r, w = os.pipe()
        os.write(w, samples)
        os.close(w)
        proc = mock.Mock(stdout=os.fdopen(r, 'rb'))
        with mock.patch.object(gpio.subprocess, 'Popen', mock.Mock(return_value=proc)):
            c.eq(gpio._sample_has_sound(), want, msg)
        proc.stdout.close()

    with fast_time():
        gpio.show_battery_on_led()
    c.eq(LED[-1], gpio.current_preset_color, 'affichage batterie : la LED reprend la couleur du preset')
    c.check(gpio.hex_to_rgb('#00ee44') in LED, 'batterie à 80 % : vert')
    LED.clear()
    gpio._web_get = lambda path, timeout=3: {'percent': 10}
    with fast_time():
        gpio.show_battery_on_led()
    c.check(gpio.hex_to_rgb('#ff2200') in LED, 'batterie à 10 % : rouge')
    gpio._web_get = lambda path, timeout=3: {'percent': 80, 'current': 0}


def t_health(c):
    reset_state()
    gpio._tuner_mode = True
    c.eq(gpio.check_system_health(), True, 'pendant l\'accordeur : pas d\'alerte')
    gpio._tuner_mode = False
    with mock.patch.object(gpio.socket, 'create_connection', mock.Mock(side_effect=OSError('refused'))):
        c.eq(gpio.check_system_health(), False, 'mod-host ne répond pas : panne')
    with mock.patch.object(gpio.socket, 'create_connection', mock.Mock()):
        STATE.update(chain=[], preset_name='Clean')
        c.eq(gpio.check_system_health(), True, 'chaîne vide : rien à relier, pas de panne')
        STATE['chain'] = [{'uri': 'x', 'enabled': False}]
        c.eq(gpio.check_system_health(), True, 'plugins tous désactivés : pas de panne')
        STATE['chain'] = [{'uri': 'x'}]
        RUN_STDOUT[0] = 'alsa_input:capture_FL\n'
        c.eq(gpio.check_system_health(), False, 'plugin actif mais aucun lien PipeWire : panne')
        RUN_STDOUT[0] = 'effect_0:out\n'
        c.eq(gpio.check_system_health(), True, 'liens présents : sain')
    RUN_STDOUT[0] = ''
    STATE.update(chain=[], preset_name='Custom')

    import json
    with open(gpio.CHAIN_FILE, 'w') as f:
        json.dump({'preset_name': 'Lead'}, f)
    with mock.patch.object(gpio, 'check_system_health', lambda: True), fast_time():
        c.eq(gpio._try_recover_audio(), True, 'récupération : le preset actif est rechargé via le serveur')
    c.eq(POSTS[-1][1]['origin'], 'recover', 'avec origin=recover (pas de statistique)')
    with open(gpio.CHAIN_FILE, 'w') as f:
        json.dump({'preset_name': 'Inconnu'}, f)
    c.eq(gpio._try_recover_audio(), False, 'preset inconnu : récupération impossible')


def t_web_signal(c):
    reset_state()
    calls = []
    with mock.patch.object(gpio, 'do_shutdown', lambda save_stats=True: calls.append(('shutdown', save_stats))), \
            mock.patch.object(gpio, '_sync_active_preset', lambda: calls.append(('sync',))):
        gpio._handle_web_signal()
        with open(gpio.SHUTDOWN_FLAG, 'w') as f:
            f.write('1')
        gpio._handle_web_signal()
    c.eq(calls, [('sync',), ('shutdown', False)], 'SIGUSR1 : synchronisation, ou extinction si le drapeau est posé (stats déjà sauvegardées)')
    c.check(not os.path.exists(gpio.SHUTDOWN_FLAG), 'drapeau supprimé')


# ----------------------------------------------------------------------------------------------- real threads
def t_button(c):
    """Single click, double click (boot and normal), long press, ignored while the LED is locked."""
    reset_state(idx=0)
    script.play({gpio.BTN_PIN: press((0.1, 0.18))})
    c.check(wait_for(lambda: gpio._menu_idx == 1, 2.5), 'un clic : preset suivant')
    c.eq(len(LOADED), 1, 'un seul chargement')
    c.eq(gpio._boot_mode[0], False, 'plus en mode démarrage')
    script.idle()
    time.sleep(0.4)

    reset_state(idx=0)
    gpio._boot_last_preset = os.path.join(PRESETS, '3_lead.json')
    script.play({gpio.BTN_PIN: press((0.1, 0.18), (0.35, 0.43))})
    c.check(wait_for(lambda: gpio._menu_idx == 2, 2.5), 'double clic juste après le démarrage : retour au dernier preset utilisé')
    time.sleep(0.9)
    c.eq(len(LOADED), 1, 'sans chargement supplémentaire (le clic simple est annulé)')
    script.idle()
    time.sleep(0.3)

    reset_state(idx=2)
    gpio._boot_mode[0] = False
    script.play({gpio.BTN_PIN: press((0.1, 0.18), (0.35, 0.43))})
    c.check(wait_for(lambda: gpio._menu_idx == 1, 2.5), 'double clic : preset précédent')
    time.sleep(0.9)
    c.eq(gpio._menu_idx, 1, 'et un seul pas en arrière')
    script.idle()
    time.sleep(0.3)

    reset_state(idx=0)
    gpio._led_locked[0] = True
    script.play({gpio.BTN_PIN: press((0.1, 0.18))})
    time.sleep(1.2)
    c.eq(gpio._menu_idx, 0, 'animation de LED en cours (enregistreur) : le bouton est ignoré')
    script.idle()
    gpio._led_locked[0] = False
    time.sleep(0.3)

    reset_state(idx=0)
    calls = []
    with mock.patch.object(gpio, 'do_shutdown', lambda *a, **k: calls.append(1)):
        script.play({gpio.BTN_PIN: press((0.1, 1.4))})
        c.check(wait_for(lambda: calls, 3.0), 'appui long (1 s) : extinction')
        time.sleep(0.3)
        c.eq(len(calls), 1, 'une seule extinction')
        c.eq(gpio._menu_idx, 0, 'sans changer de preset')
    script.idle()
    time.sleep(0.3)


def t_encoder(c):
    """Rotation = volume (4 transitions par cran), butées avec clignotement."""
    cw = [(3, 2), (2, 0), (0, 1), (1, 3)]            # (A<<1)|B states of one clockwise detent
    ccw = [(3, 1), (1, 0), (0, 2), (2, 3)]

    def timeline(states, t0=0.2, dt=0.012):
        tl = {gpio.ENC_A: [(0.0, 1)], gpio.ENC_B: [(0.0, 1)]}
        t = t0
        for _, s in states:
            tl[gpio.ENC_A].append((t, s >> 1))
            tl[gpio.ENC_B].append((t, s & 1))
            t += dt
        return tl

    reset_state(volume=60)
    script.play(timeline(cw))
    c.check(wait_for(lambda: gpio.current_volume == 64, 2.0), 'un cran horaire : +4 (4 transitions)')
    c.eq(read(gpio.VOLUME_FILE), '64', 'volume écrit')
    c.check(any(r[-1] == '64' and r[3] == 'sset' for r in RUNS), 'et envoyé au codec')
    script.idle()
    time.sleep(0.3)

    reset_state(volume=60)
    script.play(timeline(ccw))
    c.check(wait_for(lambda: gpio.current_volume == 56, 2.0), 'un cran anti-horaire : -4')
    script.idle()
    time.sleep(0.3)

    reset_state(volume=60, step=2)
    script.play(timeline(cw))
    c.check(wait_for(lambda: gpio.current_volume == 68, 2.0), 'pas de volume du preset pris en compte (+4 × 2)')
    script.idle()
    time.sleep(0.3)

    reset_state(volume=126, vmax=127)
    script.play(timeline(cw))
    c.check(wait_for(lambda: gpio.current_volume == 127, 2.0), 'butée haute : volume limité au maximum du preset')
    c.check(wait_for(lambda: (1, 0, 0) in LED, 1.0), 'et la LED clignote en rouge')
    script.idle()
    time.sleep(0.4)

    reset_state(volume=26, vmin=25)
    script.play(timeline(ccw))
    c.check(wait_for(lambda: gpio.current_volume == 25, 2.0), 'butée basse : volume limité au minimum')
    c.check(wait_for(lambda: (1, 1, 1) in LED, 1.0), 'et la LED clignote en blanc')
    script.idle()
    time.sleep(0.4)


def t_pushpull(c):
    """Pulled: amps muted + headphone level. Released < 2 s: recorder; later: nothing."""
    rec = []
    with mock.patch.object(gpio, 'toggle_recorder', lambda: rec.append(1)):
        reset_state()
        if os.path.exists(gpio.HEADPHONE_FLAG):
            os.remove(gpio.HEADPHONE_FLAG)
        script.play({gpio.GPIO4_PIN: press((0.25, 0.9))})
        c.check(wait_for(lambda: os.path.exists(gpio.HEADPHONE_FLAG) and read(gpio.HEADPHONE_FLAG) == '1', 2.0),
                'potard tiré : mode casque')
        c.eq(GPIO.last_output(gpio.SP5W_MUTE), 1, 'amplis coupés')
        c.check(['pactl', 'set-sink-volume', '@DEFAULT_SINK@', '55%'] in RUNS, 'niveau casque appliqué (55 % réglé plus haut)')
        c.check(wait_for(lambda: rec, 2.0), 'relâché en moins de 2 s : enregistreur basculé')
        c.eq(read(gpio.HEADPHONE_FLAG), '0', 'mode haut-parleurs rétabli')
        c.eq(GPIO.last_output(gpio.SP5W_MUTE), 0, 'amplis rouverts')
        pactl = [r for r in RUNS if r[0] == 'pactl']
        c.eq([r[-1] for r in pactl], ['55%', '200%'], 'niveau casque puis niveau haut-parleurs remis')
        script.idle()
        time.sleep(1.6)                              # laisse finir le flash violet

        reset_state()
        rec.clear()
        script.play({gpio.GPIO4_PIN: press((0.15, 2.5))})
        c.check(wait_for(lambda: GPIO.last_output(gpio.SP5W_MUTE) == 0 and bool(GPIO.out_log), 4.0), 'tiré longtemps puis relâché')
        time.sleep(0.4)
        c.eq(rec, [], 'plus de 2 s : pas d\'enregistrement')
        script.idle()
        time.sleep(1.6)


def t_encoder_switch(c):
    """Encoder push: single click = battery, double click = nothing, long press = tuner."""
    shown, tuner = [], []
    with mock.patch.object(gpio, 'show_battery_on_led', lambda: shown.append(1)), \
            mock.patch.object(gpio, 'enter_tuner_mode', lambda: tuner.append(1)):
        reset_state()
        script.play({gpio.ENC_SW: press((0.1, 0.2))})
        c.check(wait_for(lambda: shown, 2.0), 'un clic : niveau de batterie')
        script.idle()
        time.sleep(0.3)

        reset_state()
        shown.clear()
        script.play({gpio.ENC_SW: press((0.1, 0.2), (0.4, 0.5))})
        time.sleep(1.4)
        c.eq(shown, [], 'double clic : pas d\'affichage')
        script.idle()
        time.sleep(0.3)

        reset_state()
        script.play({gpio.ENC_SW: press((0.1, 1.45))})
        c.check(wait_for(lambda: tuner, 3.0), 'appui long : accordeur')
        script.idle()
        time.sleep(0.3)


def t_shutdown(c):
    """do_shutdown: stats saved, amps muted for good, LED locked, `shutdown now`, only once. Never returns, so last."""
    reset_state()
    POPEN.clear()
    th = threading.Thread(target=gpio.do_shutdown, daemon=True)
    th.start()
    c.check(wait_for(lambda: ['sudo', 'shutdown', 'now'] in POPEN, 5.0), 'extinction demandée au système')
    c.check(('/api/stats/save', None) in POSTS, 'statistiques sauvegardées d\'abord')
    c.eq(GPIO.last_output(gpio.SP5W_MUTE), 1, 'amplis coupés')
    c.eq(gpio._led_locked[0], True, 'LED verrouillée : plus d\'autre animation')
    t0 = time.monotonic()
    c.eq(gpio.do_shutdown(), None, 'un deuxième appel ne fait rien')
    c.check(time.monotonic() - t0 < 0.5, 'et revient aussitôt')
    c.eq(POPEN.count(['sudo', 'shutdown', 'now']), 1, 'une seule commande d\'extinction')


def main():
    c = Checker('gpio')
    script.idle()
    gpio._mute_hold = 0
    threads = (gpio.button_thread, gpio.encoder_thread, gpio.encoder_switch_thread, gpio.pushpull_watcher)
    for target in threads:
        threading.Thread(target=target, daemon=True).start()
    for fn in (t_colors, t_preset_params, t_menu, t_volume_follows_presets, t_load_and_step, t_sync_from_web,
               t_sink_and_misc, t_health, t_web_signal, t_button, t_encoder, t_pushpull, t_encoder_switch, t_shutdown):
        print('-', fn.__name__, flush=True)
        c.run(fn)
    shutil.rmtree(TMP, ignore_errors=True)
    c.done()


if __name__ == '__main__':
    main()
