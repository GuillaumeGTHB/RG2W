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
    c.eq(gpio.hex_to_rgb('#00ffff'), (0.0, 1.0, 1.0), 'cyan: exact calibration colour')
    r, g, b = gpio.hex_to_rgb('#ff2200')
    c.eq((round(r * 255), round(g * 255), round(b * 255)), (204, 0, 0), 'page red -> calibrated LED value')
    c.eq(gpio.hex_to_rgb('#12345'), (0, 1, 1), 'invalid colour: cyan')
    r, g, b = gpio.hex_to_rgb('#808080')
    c.check(all(0 <= x <= 1 for x in (r, g, b)), 'intermediate colour: values between 0 and 1')
    c.eq(gpio.get_led_color('red'), (1, 0, 0), 'named colour')
    c.eq(gpio.get_led_color('unknown'), (0, 1, 1), 'unknown name: fallback')
    c.eq(gpio.get_led_color('unknown', (1, 1, 1)), (1, 1, 1), 'custom fallback')
    c.eq(gpio.get_led_color('#zzzzzz'), (0, 1, 1), 'invalid hexadecimal: fallback')
    c.eq(gpio.get_led_color(None), (0, 1, 1), 'None: fallback')


def t_preset_params(c):
    c.eq(gpio._preset_params({'name': 'A', 'led_color': 'red', 'vol_min': 30, 'vol_max': 100, 'vol_step': 3}),
         ('A', 'red', 30, 100, 3), 'normal preset')
    c.eq(gpio._preset_params({'led_color': 'red', 'led_color_hex': '#112233'})[1], '#112233', 'the hexadecimal colour wins')
    c.eq(gpio._preset_params({'vol_min': 90, 'vol_max': 40})[2:4], (25, 127), 'reversed bounds: default values')
    c.eq(gpio._preset_params({'vol_min': 50, 'vol_max': 50})[2:4], (25, 127), 'equal bounds: default values')
    c.eq(gpio._preset_params({'vol_min': -5, 'vol_max': 9999})[2:4], (0, 127), 'bounds limited to 0..127')
    c.eq(gpio._preset_params({'vol_min': 'x', 'vol_step': 0})[2:5], (25, 127, 1), 'invalid values and zero step')
    c.eq(gpio._preset_params({})[2:5], (25, 127, 1), 'empty preset')


def t_menu(c):
    c.eq(gpio.get_menu_files(), ['1_clean.json', '2_chorus.json', '3_lead.json', '4_metal.json', '5_crunch.json'],
         'factory menu in order')
    import json
    p = PRESETS + '/4_metal.json'
    with open(p) as f:
        d = json.load(f)
    d['on_button'] = False
    with open(p, 'w') as f:
        json.dump(d, f)
    c.check('4_metal.json' not in gpio.get_menu_files(), 'a preset removed from the button is no longer in the menu')
    d['on_button'] = True
    d['order'] = -1
    with open(p, 'w') as f:
        json.dump(d, f)
    c.eq(gpio.get_menu_files()[0], '4_metal.json', 'the order is that of the "order" field')
    with open(PRESETS + '/zz.json', 'w') as f:
        f.write('{ not json')
    c.check('zz.json' in gpio.get_menu_files(), 'an unreadable preset does not break the menu (order 99)')
    os.remove(PRESETS + '/zz.json')
    shutil.copy(os.path.join(SRC, 'usr/local/share/guitarfx/presets/4_metal.json'), p)
    save = gpio.PRESETS_DIR
    gpio.PRESETS_DIR = TMP + '/empty'
    os.makedirs(gpio.PRESETS_DIR, exist_ok=True)
    c.eq(gpio.get_menu_files(), gpio.PRESET_FILES_BASE, 'no preset: factory list')
    gpio.PRESETS_DIR = save
    c.eq(os.path.basename(gpio._find_preset_file('Lead')), '3_lead.json', 'preset found by its name')
    c.eq(gpio._find_preset_file('Unknown'), None, 'unknown name')


def t_volume_follows_presets(c):
    reset_state()
    gpio._volume_ready = False
    gpio.current_volume = 103
    gpio._apply_preset_params({'name': 'A', 'led_color': 'red', 'vol_min': 75, 'vol_max': 120}, (0, 1, 1))
    c.eq(gpio.current_volume, 103, 'first preset: the default volume is kept')
    c.eq(gpio.current_preset_color, (1, 0, 0), 'preset colour applied')
    c.eq(read(gpio.VOLUME_FILE), '103', 'volume written to current_volume.txt')
    c.check(any(r[:5] == ['amixer', '-c', 'wm8960soundcard', 'sset', 'Headphone'] and r[-1] == '103' for r in RUNS),
            'volume sent to the codec')
    gpio._apply_preset_params({'name': 'B', 'led_color': 'blue', 'vol_min': 25, 'vol_max': 127}, (0, 1, 1))
    c.eq(gpio.current_volume, 88, 'next preset: the volume keeps its relative position in the range')
    gpio._apply_preset_params({'name': 'C', 'vol_min': 100, 'vol_max': 110}, (0, 1, 1))
    c.check(100 <= gpio.current_volume <= 110, 'and stays within the new bounds (%d)' % gpio.current_volume)
    gpio.set_hw_volume(999)
    c.eq(read(gpio.VOLUME_FILE), '127', 'volume limited to 127')
    gpio.set_hw_volume(-4)
    c.eq(read(gpio.VOLUME_FILE), '0', 'and to 0')


def t_load_and_step(c):
    reset_state(idx=0)
    gpio._mute_hold = 0
    gpio.load_preset(2, user=True)
    path = os.path.join(PRESETS, '3_lead.json')
    c.eq(LOADED, [path], 'the preset is loaded into the chain')
    c.eq(gpio._menu_idx, 2, 'menu index updated')
    c.eq(read(gpio.LAST_PRESET_FILE), path, 'last preset remembered (double click at startup)')
    c.eq(gpio._boot_mode[0], False, 'no longer in boot mode')
    c.eq(LED[-1], (0, 0, 1), 'blue LED (Lead)')
    c.eq([round(p.duty) for p in GPIO.pwm.values()][:3], [0, 0, 100], 'LED PWM duty cycle')
    c.eq([v for p, v in GPIO.out_log if p == gpio.SP5W_MUTE], [1, 0], 'amplifiers muted during the load, reopened after')
    c.check(wait_for(lambda: ('/api/presets/load', {'file': path, 'origin': 'gpio'}) in POSTS), 'the server is notified (origin=gpio)')

    reset_state(idx=0)
    gpio._pulled = True
    gpio.load_preset(1, user=False)
    c.eq(GPIO.last_output(gpio.SP5W_MUTE), 1, 'pot pulled: the amplifiers stay muted after the load')
    c.eq(read(gpio.LAST_PRESET_FILE), path, 'automatic load: last preset unchanged')
    time.sleep(0.1)
    c.eq(POSTS, [], 'and the server is not notified')

    reset_state(idx=0)
    STATE.update(chain=[{'uri': 'x', 'enabled': True}], preset_name='Clean')
    gpio.load_preset(0, user=False, boot=True)
    c.eq(LOADED, [], 'at startup, the preset already mounted by start.sh is not reloaded')
    STATE.update(chain=[], preset_name='Custom')

    reset_state(idx=0)

    def boom(path):
        raise RuntimeError('mod-host down')
    gpio.load_preset_to_chain = boom
    with fast_time():
        gpio.load_preset(1, user=True)
    gpio.load_preset_to_chain = lambda p: LOADED.append(p)
    time.sleep(0.1)
    c.eq(POSTS, [], 'load error: no statistic')
    c.eq(gpio._menu_idx, 1, 'but the index advances (LED and volume follow)')

    reset_state(idx=0)
    gpio.step_preset(+1)
    c.eq(gpio._menu_idx, 1, 'next preset')
    reset_state(idx=4)
    gpio.step_preset(+1)
    c.eq(gpio._menu_idx, 0, 'after the last: back to the first')
    reset_state(idx=0)
    gpio.step_preset(-1)
    c.eq(gpio._menu_idx, 4, 'before the first: the last')
    time.sleep(0.1)


def t_sync_from_web(c):
    import json
    reset_state(idx=0)
    with open(gpio.CHAIN_FILE, 'w') as f:
        json.dump({'preset_name': 'Metal', 'chain': []}, f)
    gpio._applied_key = None
    gpio._sync_active_preset()
    c.eq(gpio._menu_idx, 3, 'preset chosen from the page: the button index follows')
    c.eq(gpio.current_preset_color, (1, 0, 0), 'and the LED too')
    c.eq(gpio._boot_mode[0], False, 'no longer in boot mode')
    for name in ('Custom', '', 'Inexistant'):
        gpio._menu_idx = 1
        with open(gpio.CHAIN_FILE, 'w') as f:
            json.dump({'preset_name': name}, f)
        gpio._sync_active_preset()
        c.eq(gpio._menu_idx, 1, 'name %r: nothing changes' % name)
    os.remove(gpio.CHAIN_FILE)
    gpio._sync_active_preset()
    c.eq(gpio._menu_idx, 1, 'missing file: nothing changes')


def t_sink_and_misc(c):
    reset_state()
    gpio.apply_sink_headphone(True)
    c.eq(read(gpio.HEADPHONE_FLAG), '1', 'headphone flag set')
    c.eq(RUNS[-1], ['pactl', 'set-sink-volume', '@DEFAULT_SINK@', '80%'], 'default headphone level: 80 %')
    gpio.apply_sink_headphone(False)
    c.eq((read(gpio.HEADPHONE_FLAG), RUNS[-1][-1]), ('0', '200%'), 'speakers: 200 % by default')
    with open(gpio.SINK_HP_FILE, 'w') as f:
        f.write('55')
    gpio.apply_sink_headphone(True)
    c.eq(RUNS[-1][-1], '55%', 'headphone level set from the page')

    c.eq(gpio._find_closest_string(82.41), ('E2', 0), 'tuner: low E in tune')
    c.eq(gpio._find_closest_string(110.0), ('A2', 0), 'tuner: A')
    n, cents = gpio._find_closest_string(100.0)
    c.eq((n, cents), ('A2', -165), 'tuner: too low (cents)')
    c.eq(gpio._find_closest_string(331.0)[0], 'E4', 'tuner: high E')

    c.eq([gpio._boot_battery_color(p) for p in (10, 25, 40, 60, 80)],
         [(1, 0, 0), (1, 0, 0), (1, 0.3, 0), (0, 0, 1), (0, 1, 0)], 'battery colour at startup')

    with open(gpio.SLEEP_CONFIG_FILE, 'w') as f:
        f.write('1:20')
    c.eq(gpio._read_sleep_config(), (True, 20), 'sleep enabled, 20 minutes')
    with open(gpio.SLEEP_CONFIG_FILE, 'w') as f:
        f.write('0:0')
    c.eq(gpio._read_sleep_config(), (False, 1), 'at least one minute')
    with open(gpio.SLEEP_CONFIG_FILE, 'w') as f:
        f.write('n\'importe quoi')
    c.eq(gpio._read_sleep_config(), (False, 15), 'invalid file: default values')
    os.remove(gpio.SLEEP_CONFIG_FILE)
    c.eq(gpio._read_sleep_config(), (False, 15), 'missing file: default values')

    import struct
    for samples, want, msg in ((struct.pack('<1024h', *([2000, -2000] * 512)), True, 'strong signal: playing'),
                               (struct.pack('<1024h', *([20, -20] * 512)), False, 'weak signal: silence'),
                               (b'\0\0' * 10, False, 'incomplete data: silence')):
        r, w = os.pipe()
        os.write(w, samples)
        os.close(w)
        proc = mock.Mock(stdout=os.fdopen(r, 'rb'))
        with mock.patch.object(gpio.subprocess, 'Popen', mock.Mock(return_value=proc)):
            c.eq(gpio._sample_has_sound(), want, msg)
        proc.stdout.close()

    with fast_time():
        gpio.show_battery_on_led()
    c.eq(LED[-1], gpio.current_preset_color, 'battery display: the LED goes back to the preset colour')
    c.check(gpio.hex_to_rgb('#00ee44') in LED, 'battery at 80 %: green')
    LED.clear()
    gpio._web_get = lambda path, timeout=3: {'percent': 10}
    with fast_time():
        gpio.show_battery_on_led()
    c.check(gpio.hex_to_rgb('#ff2200') in LED, 'battery at 10 %: red')
    gpio._web_get = lambda path, timeout=3: {'percent': 80, 'current': 0}


def t_health(c):
    reset_state()
    gpio._tuner_mode = True
    c.eq(gpio.check_system_health(), True, 'during the tuner: no alert')
    gpio._tuner_mode = False
    with mock.patch.object(gpio.socket, 'create_connection', mock.Mock(side_effect=OSError('refused'))):
        c.eq(gpio.check_system_health(), False, 'mod-host does not answer: failure')
    with mock.patch.object(gpio.socket, 'create_connection', mock.Mock()):
        STATE.update(chain=[], preset_name='Clean')
        c.eq(gpio.check_system_health(), True, 'empty chain: nothing to link, no failure')
        STATE['chain'] = [{'uri': 'x', 'enabled': False}]
        c.eq(gpio.check_system_health(), True, 'all plugins disabled: no failure')
        STATE['chain'] = [{'uri': 'x'}]
        RUN_STDOUT[0] = 'alsa_input:capture_FL\n'
        c.eq(gpio.check_system_health(), False, 'active plugin but no PipeWire link: failure')
        RUN_STDOUT[0] = 'effect_0:out\n'
        c.eq(gpio.check_system_health(), True, 'links present: healthy')
    RUN_STDOUT[0] = ''
    STATE.update(chain=[], preset_name='Custom')

    import json
    with open(gpio.CHAIN_FILE, 'w') as f:
        json.dump({'preset_name': 'Lead'}, f)
    with mock.patch.object(gpio, 'check_system_health', lambda: True), fast_time():
        c.eq(gpio._try_recover_audio(), True, 'recovery: the active preset is reloaded through the server')
    c.eq(POSTS[-1][1]['origin'], 'recover', 'with origin=recover (no statistic)')
    with open(gpio.CHAIN_FILE, 'w') as f:
        json.dump({'preset_name': 'Inconnu'}, f)
    c.eq(gpio._try_recover_audio(), False, 'unknown preset: recovery impossible')


def t_web_signal(c):
    reset_state()
    calls = []
    with mock.patch.object(gpio, 'do_shutdown', lambda save_stats=True: calls.append(('shutdown', save_stats))), \
            mock.patch.object(gpio, '_sync_active_preset', lambda: calls.append(('sync',))):
        gpio._handle_web_signal()
        with open(gpio.SHUTDOWN_FLAG, 'w') as f:
            f.write('1')
        gpio._handle_web_signal()
    c.eq(calls, [('sync',), ('shutdown', False)], 'SIGUSR1: synchronisation, or shutdown if the flag is set (stats already saved)')
    c.check(not os.path.exists(gpio.SHUTDOWN_FLAG), 'flag removed')


# ----------------------------------------------------------------------------------------------- real threads
def t_button(c):
    """Single click, double click (boot and normal), long press, ignored while the LED is locked."""
    reset_state(idx=0)
    script.play({gpio.BTN_PIN: press((0.1, 0.18))})
    c.check(wait_for(lambda: gpio._menu_idx == 1, 2.5), 'one click: next preset')
    c.eq(len(LOADED), 1, 'a single load')
    c.eq(gpio._boot_mode[0], False, 'no longer in boot mode')
    script.idle()
    time.sleep(0.4)

    reset_state(idx=0)
    gpio._boot_last_preset = os.path.join(PRESETS, '3_lead.json')
    script.play({gpio.BTN_PIN: press((0.1, 0.18), (0.35, 0.43))})
    c.check(wait_for(lambda: gpio._menu_idx == 2, 2.5), 'double click just after startup: back to the last preset used')
    time.sleep(0.9)
    c.eq(len(LOADED), 1, 'without an extra load (the single click is cancelled)')
    script.idle()
    time.sleep(0.3)

    reset_state(idx=2)
    gpio._boot_mode[0] = False
    script.play({gpio.BTN_PIN: press((0.1, 0.18), (0.35, 0.43))})
    c.check(wait_for(lambda: gpio._menu_idx == 1, 2.5), 'double click: previous preset')
    time.sleep(0.9)
    c.eq(gpio._menu_idx, 1, 'and a single step back')
    script.idle()
    time.sleep(0.3)

    reset_state(idx=0)
    gpio._led_locked[0] = True
    script.play({gpio.BTN_PIN: press((0.1, 0.18))})
    time.sleep(1.2)
    c.eq(gpio._menu_idx, 0, 'LED animation in progress (recorder): the button is ignored')
    script.idle()
    gpio._led_locked[0] = False
    time.sleep(0.3)

    reset_state(idx=0)
    calls = []
    with mock.patch.object(gpio, 'do_shutdown', lambda *a, **k: calls.append(1)):
        script.play({gpio.BTN_PIN: press((0.1, 1.4))})
        c.check(wait_for(lambda: calls, 3.0), 'long press (1 s): shutdown')
        time.sleep(0.3)
        c.eq(len(calls), 1, 'a single shutdown')
        c.eq(gpio._menu_idx, 0, 'without changing preset')
    script.idle()
    time.sleep(0.3)


def t_encoder(c):
    """Rotation = volume (4 transitions per notch), end stops with blinking."""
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
    c.check(wait_for(lambda: gpio.current_volume == 64, 2.0), 'one clockwise notch: +4 (4 transitions)')
    c.eq(read(gpio.VOLUME_FILE), '64', 'volume written')
    c.check(any(r[-1] == '64' and r[3] == 'sset' for r in RUNS), 'and sent to the codec')
    script.idle()
    time.sleep(0.3)

    reset_state(volume=60)
    script.play(timeline(ccw))
    c.check(wait_for(lambda: gpio.current_volume == 56, 2.0), 'one anticlockwise notch: -4')
    script.idle()
    time.sleep(0.3)

    reset_state(volume=60, step=2)
    script.play(timeline(cw))
    c.check(wait_for(lambda: gpio.current_volume == 68, 2.0), 'preset volume step taken into account (+4 × 2)')
    script.idle()
    time.sleep(0.3)

    reset_state(volume=126, vmax=127)
    script.play(timeline(cw))
    c.check(wait_for(lambda: gpio.current_volume == 127, 2.0), 'upper stop: volume limited to the preset maximum')
    c.check(wait_for(lambda: (1, 0, 0) in LED, 1.0), 'and the LED blinks red')
    script.idle()
    time.sleep(0.4)

    reset_state(volume=26, vmin=25)
    script.play(timeline(ccw))
    c.check(wait_for(lambda: gpio.current_volume == 25, 2.0), 'lower stop: volume limited to the minimum')
    c.check(wait_for(lambda: (1, 1, 1) in LED, 1.0), 'and the LED blinks white')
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
                'pot pulled: headphone mode')
        c.eq(GPIO.last_output(gpio.SP5W_MUTE), 1, 'amplifiers muted')
        c.check(['pactl', 'set-sink-volume', '@DEFAULT_SINK@', '55%'] in RUNS, 'headphone level applied (55 % set above)')
        c.check(wait_for(lambda: rec, 2.0), 'released in under 2 s: recorder toggled')
        c.eq(read(gpio.HEADPHONE_FLAG), '0', 'speaker mode restored')
        c.eq(GPIO.last_output(gpio.SP5W_MUTE), 0, 'amplifiers reopened')
        pactl = [r for r in RUNS if r[0] == 'pactl']
        c.eq([r[-1] for r in pactl], ['55%', '200%'], 'headphone level, then speaker level restored')
        script.idle()
        time.sleep(1.6)                              # let the violet flash finish

        reset_state()
        rec.clear()
        script.play({gpio.GPIO4_PIN: press((0.15, 2.5))})
        c.check(wait_for(lambda: GPIO.last_output(gpio.SP5W_MUTE) == 0 and bool(GPIO.out_log), 4.0), 'pulled for a long time, then released')
        time.sleep(0.4)
        c.eq(rec, [], 'over 2 s: no recording')
        script.idle()
        time.sleep(1.6)


def t_encoder_switch(c):
    """Encoder push: single click = battery, double click = nothing, long press = tuner."""
    shown, tuner = [], []
    with mock.patch.object(gpio, 'show_battery_on_led', lambda: shown.append(1)), \
            mock.patch.object(gpio, 'enter_tuner_mode', lambda: tuner.append(1)):
        reset_state()
        script.play({gpio.ENC_SW: press((0.1, 0.2))})
        c.check(wait_for(lambda: shown, 2.0), 'one click: battery level')
        script.idle()
        time.sleep(0.3)

        reset_state()
        shown.clear()
        script.play({gpio.ENC_SW: press((0.1, 0.2), (0.4, 0.5))})
        time.sleep(1.4)
        c.eq(shown, [], 'double click: no display')
        script.idle()
        time.sleep(0.3)

        reset_state()
        script.play({gpio.ENC_SW: press((0.1, 1.45))})
        c.check(wait_for(lambda: tuner, 3.0), 'long press: tuner')
        script.idle()
        time.sleep(0.3)


def t_shutdown(c):
    """do_shutdown: stats saved, amps muted for good, LED locked, `shutdown now`, only once. Never returns, so last."""
    reset_state()
    POPEN.clear()
    th = threading.Thread(target=gpio.do_shutdown, daemon=True)
    th.start()
    c.check(wait_for(lambda: ['sudo', 'shutdown', 'now'] in POPEN, 5.0), 'shutdown requested from the system')
    c.check(('/api/stats/save', None) in POSTS, 'statistics saved first')
    c.eq(GPIO.last_output(gpio.SP5W_MUTE), 1, 'amplifiers muted')
    c.eq(gpio._led_locked[0], True, 'LED locked: no other animation')
    t0 = time.monotonic()
    c.eq(gpio.do_shutdown(), None, 'a second call does nothing')
    c.check(time.monotonic() - t0 < 0.5, 'and returns at once')
    c.eq(POPEN.count(['sudo', 'shutdown', 'now']), 1, 'a single shutdown command')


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
