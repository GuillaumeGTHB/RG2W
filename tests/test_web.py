#!/usr/bin/env python3
"""Tests of the web server (src/usr/local/bin/guitarfx-web.py) with Flask's test client.

Nothing real is touched: every path is redirected to a temporary folder, mod-host / PipeWire / systemd calls
are replaced by fakes, and the shipped presets and page are copied from src/ (so they are tested too).
"""
import io
import json
import os
import shutil
import subprocess
import sys
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)

from harness import Checker       # noqa: E402
import webfixture                 # noqa: E402

web, guitarfx_chain, CALLS = webfixture.web, webfixture.guitarfx_chain, webfixture.CALLS
TMP, HOME, SHARE, SRC = webfixture.TMP, webfixture.HOME, webfixture.SHARE, webfixture.SRC

client = web.app.test_client()
PRESETS = web.PRESETS_DIR


def get(url, **kw):
    return client.get(url, **kw)


def post(url, body=None, **kw):
    return client.post(url, json=body if body is not None else {}, **kw)


def js(resp):
    return json.loads(resp.get_data(as_text=True))


def names():
    return [p['name'] for p in js(get('/api/presets'))]


def write(path, text, mode='w'):
    with open(path, mode) as f:
        f.write(text)


def read(path):
    with open(path) as f:
        return f.read()


def fresh_state(name='Clean', chain=None):
    """Replace the in-memory chain state and its file."""
    state = {'chain': chain or [], 'preset_name': name}
    guitarfx_chain._state = state
    if hasattr(guitarfx_chain.get_state, '_mtime'):
        del guitarfx_chain.get_state._mtime
    write(guitarfx_chain.STATE_FILE, json.dumps(state))
    return state


# ----------------------------------------------------------------------------------------------- page and state
def t_page_and_state(c):
    c.check(webfixture.guitarfx_lv2.CACHE_FILE.startswith(TMP), 'the tests never write the real plugin cache')
    r = get('/')
    c.eq(r.status_code, 200, 'GET / serves the page')
    c.contains(r.get_data(as_text=True), '<html', 'the page is HTML')
    r.close()
    c.eq(get('/favicon.svg').status_code, 200, 'favicon')
    c.eq(get('/favicon.svg').mimetype, 'image/svg+xml', 'favicon type')

    if os.path.exists(guitarfx_chain.STATE_FILE):
        os.remove(guitarfx_chain.STATE_FILE)
    guitarfx_chain._state = None
    d = js(get('/api/state'))
    c.eq(d['chain'], [], 'initial state: empty chain')
    c.eq(d['preset_name'], 'Custom', 'initial state: Custom preset')
    c.eq(d['vol_min'], web.DEFAULT_VOL_MIN, 'default volume bounds')
    c.eq(d['hw_vol'], 103, 'default hardware volume')

    fresh_state('Lead')
    d = js(get('/api/state'))
    c.eq(d['preset_color'], web.CSS_LED['blue'], 'colour of the Lead preset (blue)')
    c.eq(d['is_custom'], False, 'Lead is a factory preset')
    write(SHARE + '/current_volume.txt', '77\n')
    c.eq(js(get('/api/state'))['hw_vol'], 77, 'hardware volume read from current_volume.txt')

    langs = js(get('/api/langs'))
    c.eq([x['name'] for x in langs['langs']], ['Français'], 'one language: French')
    r = get('/lang/Français.txt')
    c.eq(r.status_code, 200, 'language file served')
    c.contains(r.get_data(as_text=True), ' = ', 'format "English = French"')
    r.close()
    c.eq(get('/lang/missing.txt').status_code, 404, 'unknown language: 404')

    d = js(get('/api/procedure'))
    c.check(d['ok'] and 'STEP 1' in d['content'], 'the built-in procedure is served')
    c.check('git clone https://github.com/GuillaumeGTHB/RG2W-The-Open-Source-Guitar.git RG2W' in d['content'], 'the procedure cites the repository')


def t_ip(c):
    out = ('2: eth0    inet 192.168.1.5/24 brd 192.168.1.255 scope global eth0\n'
           '3: wlan0    inet 192.168.1.23/24 brd 192.168.1.255 scope global dynamic wlan0\n'
           '4: lo    inet 127.0.0.1/8 scope global lo\n')
    fake = mock.Mock(return_value=mock.Mock(stdout=out, returncode=0))
    with mock.patch.object(web.subprocess, 'run', fake):
        d = js(get('/api/ip'))
    c.eq(d['ip'], '192.168.1.23', 'WiFi comes before Ethernet')
    c.eq([x['ip'] for x in d['ips']], ['192.168.1.23', '192.168.1.5'], 'sorted list, without 127.x')
    with mock.patch.object(web.subprocess, 'run', mock.Mock(side_effect=OSError('no ip'))), \
            mock.patch.object(web.socket, 'socket', mock.Mock(side_effect=OSError('no net'))):
        d = js(get('/api/ip'))
    c.eq(d['ip'], None, 'no address: ip is null')


# ----------------------------------------------------------------------------------------------- presets
def t_presets_list_and_load(c):
    lst = js(get('/api/presets'))
    c.eq([p['name'] for p in lst], ['Clean', 'Chorus', 'Lead', 'Metal', 'Crunch'], 'five factory presets, in order')
    c.check(all(not p['is_custom'] for p in lst), 'no custom preset')
    c.check(all(p['on_button'] for p in lst), 'all on the button by default')

    CALLS['loaded'].clear()
    n0 = CALLS['notify']
    f = lst[2]['file']
    c.eq(js(post('/api/presets/load', {'file': f}))['ok'], True, 'loading a preset')
    c.eq(CALLS['loaded'], [os.path.realpath(f)], 'the preset is loaded into the chain')
    c.eq(CALLS['notify'], n0 + 1, 'the guitar is notified (SIGUSR1)')
    c.eq(js(get('/api/stats'))['fav_preset'], 'Lead', 'the load is counted in the statistics')

    CALLS['loaded'].clear()
    c.eq(js(post('/api/presets/load', {'file': '4_metal.json', 'origin': 'gpio'}))['ok'], True, 'gpio origin accepted')
    c.eq(CALLS['loaded'], [], 'gpio origin: nothing is reloaded')
    post('/api/presets/load', {'file': '4_metal.json', 'origin': 'auto'})
    c.eq(len(CALLS['loaded']), 1, 'other origin: loaded')

    for bad in ('/etc/passwd', '../plugins_ui.json', '../current_chain.json', 'nope.json', '', None, 12, '3_lead.json/../../x.json'):
        r = js(post('/api/presets/load', {'file': bad}))
        c.eq(r.get('ok'), False, 'path refused: %r' % (bad,))
    c.eq(js(post('/api/presets/load', {'file': '1_clean.json.bak'}))['ok'], False, 'only existing .json files are loaded')


def t_presets_edit(c):
    first = os.path.join(PRESETS, '1_clean.json')
    post('/api/presets/color', {'file': first, 'color': 'red'})
    c.eq(json.loads(read(first))['led_color'], 'red', 'colour changed')
    post('/api/presets/color', {'file': first, 'color': 'custom', 'hex': '#123456'})
    c.eq(json.loads(read(first))['led_color_hex'], '#123456', 'custom colour')
    post('/api/presets/color', {'file': first, 'color': 'cyan'})
    c.check('led_color_hex' not in json.loads(read(first)), 'a named colour removes the previous custom colour')

    r = post('/api/presets/move', {'file': first, 'direction': 'down'})
    c.eq(js(r)['ok'], True, 'move')
    c.eq(names(), ['Chorus', 'Clean', 'Lead', 'Metal', 'Crunch'], 'Clean moves down one notch')
    c.eq([json.loads(read(f))['order'] for f in web._preset_files()], [0, 1, 2, 3, 4], 'order renumbered without gaps')
    post('/api/presets/move', {'file': first, 'direction': 'up'})
    c.eq(names()[0], 'Clean', 'and moves back up')
    post('/api/presets/move', {'file': first, 'direction': 'up'})
    c.eq(names()[0], 'Clean', 'already first: nothing changes')

    post('/api/presets/on_button', {'file': first, 'on_button': False})
    c.eq(json.loads(read(first))['on_button'], False, 'preset removed from the button')
    post('/api/presets/on_button', {'file': first, 'on_button': True})

    fresh_state('Chorus')
    c.eq(js(post('/api/presets/rename', {'file': first, 'name': 'Chorus'}))['ok'], False, 'name already taken refused')
    c.eq(js(post('/api/presets/rename', {'file': first, 'name': '   '}))['ok'], False, 'empty name refused')
    fresh_state('Clean')
    c.eq(js(post('/api/presets/rename', {'file': first, 'name': 'Tidy'}))['ok'], True, 'rename')
    c.eq(web.get_state()['preset_name'], 'Tidy', 'the active preset follows its new name')
    post('/api/presets/rename', {'file': first, 'name': 'Clean'})


def t_presets_create_delete(c):
    fresh_state('Clean', [{'uri': 'urn:test', 'instance': 0, 'param_values': {'gain': 1.5}}])
    r = js(post('/api/presets/create', {'name': 'My Sound !'}))
    c.eq(r['ok'], True, 'creation')
    c.eq(r['file'], 'custom_My_Sound.json', 'sanitised file name')
    d = json.loads(read(os.path.join(PRESETS, r['file'])))
    c.eq(d['plugins'][0]['params'], {'gain': 1.5}, 'the current chain is the starting point')
    c.eq(d['order'], 5, 'added at the end')
    c.eq(js(post('/api/presets/create', {'name': 'My Sound !'}))['ok'], False, 'duplicate refused')
    c.eq(js(post('/api/presets/create', {'name': ''}))['ok'], False, 'name required')
    c.eq([p['is_custom'] for p in js(get('/api/presets'))][-1], True, 'the preset is flagged custom')

    post('/api/presets/delete', {'file': '1_clean.json'})
    c.check(os.path.exists(os.path.join(PRESETS, '1_clean.json')), 'a factory preset cannot be deleted')
    post('/api/presets/delete', {'file': r['file']})
    c.check(not os.path.exists(os.path.join(PRESETS, r['file'])), 'a custom preset can be deleted')

    c.eq(js(post('/api/preset/save', {'name': 'Unknown'}))['ok'], False, 'saving an unknown preset fails')
    c.eq(js(post('/api/preset/save', {'name': ''}))['ok'], False, 'name required')
    fresh_state('Lead', [{'uri': 'urn:test2', 'instance': 1, 'params': {'x': 1}}])
    c.eq(js(post('/api/preset/save', {'name': 'Lead', 'vol_min': 30, 'vol_max': 99999}))['ok'], True, 'saving')
    d = json.loads(read(os.path.join(PRESETS, '3_lead.json')))
    c.eq(d['plugins'][0]['uri'], 'urn:test2', 'the current chain is saved')
    c.eq((d['vol_min'], d['vol_max']), (30, 4096), 'volumes clamped')
    c.eq(js(post('/api/preset/save', {'name': 'Lead', 'vol_min': 'abc'}))['ok'], False, 'invalid value refused')
    shutil.copy(os.path.join(SRC, 'usr/local/share/guitarfx/presets/3_lead.json'), os.path.join(PRESETS, '3_lead.json'))


def t_presets_backups(c):
    p = lambda n: os.path.join(PRESETS, n)          # noqa: E731
    c.eq(js(post('/api/presets/restore_backup'))['ok'], False, 'no backup: refused')
    c.eq(js(post('/api/presets/factory_reset'))['ok'], False, 'no factory version: refused')
    c.eq(js(post('/api/presets/save_factory'))['ok'], True, 'saving the factory version')
    c.eq(sorted(os.listdir(p('factory'))), sorted(f for f in os.listdir(PRESETS) if f.endswith('.json')),
         'the factory version holds every preset')
    post('/api/presets/save_backup')
    os.remove(p('2_chorus.json'))
    c.eq(len(names()), 4, 'a preset deleted by hand')
    c.eq(js(post('/api/presets/factory_reset'))['ok'], True, 'return to the factory version')
    c.eq(len(names()), 5, 'five presets again')
    write(p('custom_a.json'), json.dumps({'name': 'A', 'order': 9, 'plugins': []}))
    c.eq(js(post('/api/presets/reset'))['ok'], True, 'deleting the custom presets')
    c.check(not os.path.exists(p('custom_a.json')), 'custom_a.json deleted')
    c.eq(js(post('/api/presets/restore_backup'))['ok'], True, 'restoring the backup')
    c.eq(len(names()), 5, 'presets restored')
    shutil.rmtree(p('backup'))
    shutil.rmtree(p('factory'))


# ----------------------------------------------------------------------------------------------- settings
def t_settings(c):
    c.eq(js(post('/api/settings/defvol', {'percent': 500}))['ok'], True, 'default volume')
    c.eq(js(get('/api/settings/defvol/get'))['value'], 127, 'clamped to 127')
    c.eq(js(post('/api/settings/defvol', {'percent': 'abc'}))['ok'], False, 'invalid value refused')

    post('/api/settings/bt_gain', {'gain': 9})
    c.eq(js(get('/api/settings/bt_gain/get'))['value'], 3.0, 'Bluetooth gain clamped to 3')
    post('/api/settings/bt_sound_vol', {'percent': 50})
    c.eq(js(get('/api/settings/bt_sound_vol/get'))['value'], 50, 'Bluetooth sound volume')

    CALLS['sink'].clear()
    write(web.HEADPHONE_FLAG, '0')
    post('/api/settings/sink', {'percent': 150})
    post('/api/settings/sink_headphone', {'percent': 60})
    c.eq(CALLS['sink'], [150], 'speaker mode: only the speaker level is applied')
    write(web.HEADPHONE_FLAG, '1')
    CALLS['sink'].clear()
    post('/api/settings/sink', {'percent': 160})
    post('/api/settings/sink_headphone', {'percent': 70})
    c.eq(CALLS['sink'], [70], 'headphone mode: only the headphone level is applied')
    c.eq((js(get('/api/settings/sink/get'))['value'], js(get('/api/settings/sink_headphone/get'))['value']),
         (160, 70), 'both levels are saved')

    c.eq(js(get('/api/settings/sleep')), {'ok': True, 'enabled': False, 'minutes': 15}, 'sleep: default values')
    post('/api/settings/sleep', {'enabled': True, 'minutes': 5000})
    c.eq(js(get('/api/settings/sleep')), {'ok': True, 'enabled': True, 'minutes': 600}, 'sleep: minutes clamped')

    write(web.START_SCRIPT, 'pw-metadata -n settings 0 clock.force-quantum 512\n')
    with mock.patch.object(web.subprocess, 'run', mock.Mock(return_value=mock.Mock(returncode=0))) as run:
        c.eq(js(post('/api/settings/quantum', {'value': 256}))['ok'], True, 'quantum')
    c.contains(read(web.START_SCRIPT), 'clock.force-quantum 256', 'the startup script is updated')
    c.eq(run.call_args[0][0][-1], '256', 'and the value is applied immediately')

    write(web.WP_BT_CONF, 'wireplumber.settings = {\n  bluez5.msbc-buffer-delay = 2\n}\n')
    with mock.patch.object(web.subprocess, 'run', mock.Mock()), mock.patch.object(web.time, 'sleep', lambda s: None):
        c.eq(js(post('/api/settings/bt-buffer', {'value': 7}))['ok'], True, 'Bluetooth buffer')
    c.eq(js(get('/api/bt_buffer/get'))['value'], 7, 'Bluetooth buffer read back')

    # Bluetooth connection sounds
    c.eq(get('/bt/connect.wav').status_code, 200, 'connection sound served')
    c.eq(get('/bt/passwd').status_code, 403, 'other name: 403')
    r = client.post('/api/bt/sound', data={'type': 'connect', 'file': (io.BytesIO(b'not a wav at all'), 'x.wav')},
                    content_type='multipart/form-data')
    c.eq(js(r)['ok'], False, 'a file that is not a WAV is refused')
    wav = b'RIFF' + (36).to_bytes(4, 'little') + b'WAVEfmt ' + b'\0' * 24
    r = client.post('/api/bt/sound', data={'type': 'connect', 'file': (io.BytesIO(wav), 'x.wav')},
                    content_type='multipart/form-data')
    c.eq(js(r)['ok'], True, 'a WAV is accepted')
    c.eq(open(SHARE + '/bt_connect.wav', 'rb').read(), wav, 'and replaces the sound')
    r = client.post('/api/bt/sound', data={'type': '../x', 'file': (io.BytesIO(wav), 'x.wav')},
                    content_type='multipart/form-data')
    c.eq(js(r)['ok'], False, 'invalid sound type refused')
    shutil.copy(os.path.join(SRC, 'usr/local/share/guitarfx/bt_connect.wav'), SHARE + '/bt_connect.wav')


def t_plugins_ui(c):
    d = js(get('/api/plugins_ui'))
    c.check(isinstance(d, dict) and len(d) > 50, 'plugins_ui.json served (%d entries)' % len(d))
    saved = read(web.PLUGINS_UI_FILE)
    c.eq(js(post('/api/plugins_ui', {'urn:x': {'label': '\u00e9'}}))['ok'], True, 'saving')
    c.eq(js(get('/api/plugins_ui')), {'urn:x': {'label': '\u00e9'}}, 'read back unchanged (accents kept)')
    write(web.PLUGINS_UI_FILE, saved)

    CALLS['loaded'].clear()
    web.add_plugin = mock.Mock(side_effect=RuntimeError('No free instance'))
    r = js(post('/api/chain/add', {'uri': 'urn:x'}))
    c.eq(r['ok'], False, 'add refused: error returned')
    c.contains(r['error'], 'No free instance', 'with the message')
    web.set_param = mock.Mock()
    c.eq(js(post('/api/chain/param', {'index': 0, 'symbol': 'gain', 'value': 'abc'}))['ok'], False, 'invalid value')
    post('/api/chain/param', {'index': 0, 'symbol': 'gain', 'value': '0.5'})
    web.set_param.assert_called_once_with(0, 'gain', 0.5)
    c.eq(js(post('/api/plugin/bypass', {'index': 'x'}))['ok'], False, 'invalid index')


# ----------------------------------------------------------------------------------------------- wifi
def t_wifi(c):
    if os.path.exists(web.WIFI_FILE):
        os.remove(web.WIFI_FILE)
    c.eq(js(get('/api/wifi/config')), {'ok': True, 'ssid': '', 'has_password': False}, 'no wifi.txt: empty setting')

    c.eq(js(post('/api/wifi/save', {'ssid': ''}))['ok'], False, 'SSID required')
    c.eq(js(post('/api/wifi/save', {'ssid': 'Home'}))['error'], 'Password required',
         'without a file, an SSID without a password is refused')
    c.eq(js(post('/api/wifi/save', {'ssid': 'Home', 'password': 'short'}))['ok'], False, 'password too short')
    c.eq(js(post('/api/wifi/save', {'ssid': 'Home', 'password': 'g' * 64}))['ok'], False, '64 non-hexadecimal characters')
    c.eq(js(post('/api/wifi/save', {'ssid': 'Ho\nme', 'password': 'mypassword12'}))['ok'], False, 'line break refused')
    c.eq(js(post('/api/wifi/save', {'ssid': '\u00e9' * 17, 'password': 'mypassword12'}))['ok'], False, 'SSID longer than 32 bytes')
    c.eq(js(post('/api/wifi/save', {'ssid': 'Home', 'password': 'mypassword12'}))['ok'], True, 'saving')
    c.eq(read(web.WIFI_FILE), 'SSID=Home\nPASSWORD=mypassword12\n', 'wifi.txt written')

    r = get('/api/wifi/config')
    c.eq(js(r), {'ok': True, 'ssid': 'Home', 'has_password': True}, 'the configuration says a password exists')
    c.lacks(r.get_data(as_text=True), 'mypassword12', 'the password is NEVER sent back to the page')

    write(web.WIFI_FILE, '\ufeff# my network\r\nSSID = Home\r\nPASSWORD=mypassword12\r\nHIDDEN=1\r\nAP_PASSWORD=accesspoint1\r\n')
    c.eq(js(get('/api/wifi/config'))['ssid'], 'Home', 'BOM and Windows line endings tolerated')
    c.eq(js(post('/api/wifi/save', {'ssid': 'Home'}))['ok'], True, 'same network, no password: kept')
    txt = read(web.WIFI_FILE)
    c.contains(txt, 'PASSWORD=mypassword12\n', 'the current password is kept')
    c.contains(txt, 'HIDDEN=1', 'HIDDEN kept')
    c.contains(txt, 'AP_PASSWORD=accesspoint1', 'AP_PASSWORD kept')
    c.contains(txt, '# my network', 'comments are kept')
    c.eq(txt.count('SSID=Home'), 1, 'a single SSID')

    r = js(post('/api/wifi/save', {'ssid': 'Other'}))
    c.eq((r['ok'], r['error']), (False, 'Password required'), 'other network without a password: refused')
    c.contains(read(web.WIFI_FILE), 'SSID=Home', 'and wifi.txt did not change')
    c.eq(js(post('/api/wifi/save', {'ssid': 'Other', 'password': ''}))['ok'], True, 'empty password = open network')
    c.eq(js(get('/api/wifi/config')), {'ok': True, 'ssid': 'Other', 'has_password': False}, 'open network')
    c.eq(js(post('/api/wifi/save', {'ssid': 'Hex', 'password': 'ab' * 32}))['ok'], True, '64-digit hexadecimal key accepted')

    with mock.patch.object(web.threading, 'Thread') as th:
        c.eq(js(post('/api/wifi/apply'))['ok'], True, 'apply requested')
        c.eq(th.call_count, 1, 'the WiFi service restart runs in a separate thread')


# ----------------------------------------------------------------------------------------------- terminal
def t_terminal(c):
    web.time.sleep = lambda s: CALLS['sleeps'].append(s)
    if os.path.exists(web.TERMINAL_PW_FILE):
        os.remove(web.TERMINAL_PW_FILE)
    web._term_fails.update(count=0, locked_until=0.0)

    c.eq(js(get('/api/terminal/status')), {'ok': True, 'enabled': False}, 'no file: terminal disabled')
    r = js(post('/api/terminal', {'cmd': 'echo hi', 'pwd': ''}))
    c.eq((r['ok'], r.get('disabled')), (False, True), 'command refused, terminal disabled')
    c.eq(r['output'], 'Terminal disabled', 'clear message')
    r = js(post('/api/terminal', {'cmd': 'echo hi', 'pwd': 'nothing'}))
    c.eq(r['output'], 'Terminal disabled', 'even with a password: disabled')

    write(web.TERMINAL_PW_FILE, 'abc\n')
    c.eq(js(get('/api/terminal/status'))['enabled'], False, 'password shorter than 4 characters: disabled')
    write(web.TERMINAL_PW_FILE, 'abcd\n')
    c.eq(js(get('/api/terminal/status'))['enabled'], True, 'a 4-character password is enough')
    write(web.TERMINAL_PW_FILE, '        \n')
    c.eq(js(get('/api/terminal/status'))['enabled'], False, 'spaces only: disabled')

    write(web.TERMINAL_PW_FILE, 'Pa55word-\u00e91\n')
    c.eq(js(get('/api/terminal/status'))['enabled'], True, 'password set: enabled')
    CALLS['sleeps'].clear()
    r = js(post('/api/terminal', {'cmd': 'echo hi', 'pwd': 'wrong'}))
    c.eq((r['ok'], r['output']), (False, 'Access denied'), 'wrong password')
    c.eq(CALLS['sleeps'], [1], 'each failure is slowed by one second')
    c.eq(js(post('/api/terminal', {'cmd': 'echo hi'}))['output'], 'Access denied', 'password missing')
    c.eq(js(post('/api/terminal', {'cmd': 'echo hi', 'pwd': ['Pa55word-\u00e91']}))['output'], 'Access denied',
         'password that is not a string')
    c.eq(js(post('/api/terminal', {'cmd': 'echo hi', 'pwd': 'pa55word-\u00e91'}))['output'], 'Access denied',
         'case matters')

    r = js(post('/api/terminal', {'cmd': 'echo hi; echo err >&2', 'pwd': 'Pa55word-\u00e91'}))
    c.eq((r['ok'], r['output']), (True, 'hi\nerr\n'), 'right password: the command runs')
    c.eq(js(post('/api/terminal', {'cmd': '', 'pwd': 'Pa55word-\u00e91'})), {'ok': True, 'output': ''}, 'empty command')

    # 5 failures in a row: 60 s pause, even with the right password
    web._term_fails.update(count=0, locked_until=0.0)
    for _ in range(5):
        post('/api/terminal', {'cmd': 'echo hi', 'pwd': 'wrong'})
    r = js(post('/api/terminal', {'cmd': 'echo hi', 'pwd': 'Pa55word-\u00e91'}))
    c.eq((r['ok'], r['output']), (False, 'Too many attempts, try again in a minute'), 'lockout after 5 failures')
    web._term_fails['locked_until'] = 0.0
    c.eq(js(post('/api/terminal', {'cmd': 'echo ok', 'pwd': 'Pa55word-\u00e91'}))['output'], 'ok\n', 'lockout lifted after one minute')
    # a success resets the counter
    for _ in range(4):
        post('/api/terminal', {'cmd': 'x', 'pwd': 'wrong'})
    post('/api/terminal', {'cmd': 'true', 'pwd': 'Pa55word-\u00e91'})
    c.eq(web._term_fails['count'], 0, 'a success resets the counter to zero')

    with mock.patch.object(web.subprocess, 'run', mock.Mock(side_effect=subprocess.TimeoutExpired('x', 15))):
        r = js(post('/api/terminal', {'cmd': 'sleep 99', 'pwd': 'Pa55word-\u00e91'}))
    c.eq((r['ok'], r['output']), (False, 'Timeout (15s)'), 'timeout exceeded')

    # the file is re-read on every request: changing the password takes effect at once
    write(web.TERMINAL_PW_FILE, 'OtherPassword\n')
    c.eq(js(post('/api/terminal', {'cmd': 'true', 'pwd': 'Pa55word-\u00e91'}))['output'], 'Access denied', 'old password refused')
    c.eq(js(post('/api/terminal', {'cmd': 'echo 1', 'pwd': 'OtherPassword'}))['output'], '1\n', 'new password accepted')
    os.remove(web.TERMINAL_PW_FILE)
    c.eq(js(get('/api/terminal/status'))['enabled'], False, 'file removed: disabled at once')


# ----------------------------------------------------------------------------------------------- files
def t_files(c):
    write(HOME + '/Backup_01_01_26_10h00.tar.gz', 'x' * 10)
    write(HOME + '/guitarfx-backup-old.tar.gz', 'y' * 5)
    write(HOME + '/secret.txt', 'top secret')
    write(HOME + '/Log_problem_1.txt', 'log')
    write(HOME + '/Code_RG2W.tar.gz', 'code')
    files = js(get('/api/backups/list'))['files']
    c.eq(sorted(f['name'] for f in files), ['Backup_01_01_26_10h00.tar.gz', 'guitarfx-backup-old.tar.gz'], 'list of backups')
    c.eq([f['name'] for f in js(get('/api/logs/list'))['files']], ['Log_problem_1.txt'], 'list of logs')
    write(HOME + '/Log_probleme_0.txt', 'old')
    c.eq(sorted(f['name'] for f in js(get('/api/logs/list'))['files']), ['Log_problem_1.txt', 'Log_probleme_0.txt'],
         'logs written by earlier versions are still listed')
    os.remove(HOME + '/Log_probleme_0.txt')

    r = get('/backups/Backup_01_01_26_10h00.tar.gz')
    c.eq((r.status_code, r.get_data()), (200, b'x' * 10), 'downloading a backup')
    r.close()
    for url in ('/backups/secret.txt', '/backups/Code_RG2W.tar.gz', '/logs/secret.txt', '/backups/..%2Fsecret.txt',
                '/backups/../secret.txt', '/recordings/secret.txt'):
        c.check(get(url).status_code in (403, 404), 'download refused: ' + url)
    c.eq(get('/logs/Log_problem_1.txt').status_code, 200, 'log downloadable')

    removed = []

    def fake_rm(args, **kw):
        removed.append(args[-1])
        os.remove(args[-1])
        return mock.Mock(returncode=0, stderr=b'')

    with mock.patch.object(web.subprocess, 'run', fake_rm):
        for body in ({'type': 'backup', 'name': '../secret.txt'}, {'type': 'backup', 'name': 'secret.txt'},
                     {'type': 'backup', 'name': 'a/b'}, {'type': 'other', 'name': 'Backup_x.tar.gz'},
                     {'type': 'backup', 'name': 'Backup_absent.tar.gz'}, {'type': 'recording', 'name': 'x.txt'},
                     {'type': 'backup'}, {'type': 'backup', 'name': 5}):
            c.eq(js(post('/api/files/delete', body))['ok'], False, 'deletion refused: %r' % (body,))
        c.eq(removed, [], 'nothing was deleted')
        c.eq(js(post('/api/files/delete', {'type': 'backup', 'name': 'Backup_01_01_26_10h00.tar.gz'}))['ok'], True,
             'deleting a backup')
        c.eq(js(post('/api/files/delete', {'type': 'log', 'name': 'Log_problem_1.txt'}))['ok'], True, 'deleting a log')
    c.check(os.path.exists(HOME + '/secret.txt'), 'the rest of the folder is intact')

    # recordings
    wav = HOME + '/Audio Backup/Rec_test.wav'
    import wave
    with wave.open(wav, 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b'\0\0\0\0' * 8000 * 2)
    rec = js(get('/api/recordings'))['files']
    c.eq((rec[0]['name'], rec[0]['duration']), ('Rec_test.wav', '2s'), 'recording listed with its duration')
    c.eq(get('/recordings/Rec_test.wav').status_code, 200, 'recording downloadable')
    c.eq(get('/recordings/notes.txt').status_code, 403, 'only .wav files are served')
    c.eq(js(get('/api/recorder/status'))['recording'], False, 'no recording in progress')
    write(web.REC_STATE_FILE, '999999\n/x/y.wav\n')
    c.eq(js(get('/api/recorder/status'))['recording'], False, 'stale state ignored')
    c.check(not os.path.exists(web.REC_STATE_FILE), 'and removed')
    c.eq(js(post('/api/recorder/stop'))['recording'], False, 'stop without a recording')

    fake = mock.Mock(returncode=0, stderr=b'')
    with mock.patch.object(web.subprocess, 'run', mock.Mock(return_value=fake)):
        r = js(post('/api/backups/create'))
    c.eq(r['ok'], False, 'backup: failure reported if the file does not exist')


# ----------------------------------------------------------------------------------------------- stats
def t_stats(c):
    d = js(get('/api/stats'))
    c.eq(d['ok'], True, 'statistics')
    c.check(d['preset_changes'] >= 1, 'preset changes are counted')
    c.eq(js(post('/api/stats/reset'))['ok'], True, 'reset')
    d = js(get('/api/stats'))
    c.eq((d['preset_changes'], d['fav_preset']), (0, '--'), 'counters reset')
    c.eq(js(post('/api/stats/save'))['ok'], True, 'saving the statistics')
    c.check(os.path.exists(web.STATS_FILE), 'stats.json written')
    c.eq(js(get('/api/tuner'))['ok'], True, 'tuner: read')


def main():
    c = Checker('web')
    for fn in (t_page_and_state, t_ip, t_presets_list_and_load, t_presets_edit, t_presets_create_delete,
               t_presets_backups, t_settings, t_plugins_ui, t_wifi, t_terminal, t_files, t_stats):
        print('-', fn.__name__)
        c.run(fn)
    shutil.rmtree(TMP, ignore_errors=True)
    c.done()


if __name__ == '__main__':
    main()
