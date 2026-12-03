"""Shared fixture: the real web server module (guitarfx-web.py) loaded with every path redirected to a temporary
folder and every call to mod-host / PipeWire / the GPIO daemon replaced by a recorder.

Used by test_web.py (Flask test client) and test_ui.py (real browser against a real HTTP server).
"""
import atexit
import importlib.util
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SRC = os.path.join(REPO, 'src')
BIN = os.path.join(SRC, 'usr/local/bin')
sys.dont_write_bytecode = True
sys.path.insert(0, BIN)

TMP = tempfile.mkdtemp(prefix='rg2w_web_')
HOME = os.path.join(TMP, 'home')
SHARE = os.path.join(TMP, 'share')
shutil.copytree(os.path.join(SRC, 'usr/local/share/guitarfx'), SHARE)
os.makedirs(HOME)
os.makedirs(os.path.join(HOME, 'Audio Backup'))

import guitarfx_chain             # noqa: E402
import guitarfx_lv2               # noqa: E402

guitarfx_chain.STATE_FILE = os.path.join(SHARE, 'current_chain.json')
guitarfx_lv2.CACHE_FILE = os.path.join(SHARE, 'plugins_cache.json')      # never write the real /usr/local

spec = importlib.util.spec_from_file_location('guitarfx_web', os.path.join(BIN, 'guitarfx-web.py'))
web = importlib.util.module_from_spec(spec)
spec.loader.exec_module(web)
atexit.unregister(web._save_stats_now)           # it would write into the real /usr/local at exit

web.SHARE_DIR = SHARE
web.PRESETS_DIR = SHARE + '/presets'
web.STATS_FILE = SHARE + '/stats.json'
web.WEB_DIR = SHARE + '/web'
web.PLUGINS_UI_FILE = SHARE + '/plugins_ui.json'
web.HOME_DIR = HOME
web.AUDIO_DIR = HOME + '/Audio Backup'
web.WIFI_FILE = TMP + '/wifi.txt'
web.TERMINAL_PW_FILE = TMP + '/terminal_password'
web.HEADPHONE_FLAG = TMP + '/headphone'
web.SHUTDOWN_FLAG = TMP + '/shutdown'
web.REC_STATE_FILE = TMP + '/recording'
web.START_SCRIPT = TMP + '/guitarfx-start.sh'
web.WP_BT_CONF = TMP + '/53-bt-hfp.conf'

CALLS = {'notify': 0, 'loaded': [], 'sink': [], 'sleeps': []}
web._notify_gpio = lambda: CALLS.__setitem__('notify', CALLS['notify'] + 1)
web.load_preset_to_chain = lambda path: CALLS['loaded'].append(path)
web._set_sink_percent = lambda pct: CALLS['sink'].append(pct)
web.reconnect_io_only = lambda: None

