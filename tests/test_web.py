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
    r = get('/')
    c.eq(r.status_code, 200, 'GET / sert la page')
    c.contains(r.get_data(as_text=True), '<html', 'la page est du HTML')
    r.close()
    c.eq(get('/favicon.svg').status_code, 200, 'favicon')
    c.eq(get('/favicon.svg').mimetype, 'image/svg+xml', 'type du favicon')

    if os.path.exists(guitarfx_chain.STATE_FILE):
        os.remove(guitarfx_chain.STATE_FILE)
    guitarfx_chain._state = None
    d = js(get('/api/state'))
    c.eq(d['chain'], [], 'état initial : chaîne vide')
    c.eq(d['preset_name'], 'Custom', 'état initial : preset Custom')
    c.eq(d['vol_min'], web.DEFAULT_VOL_MIN, 'bornes de volume par défaut')
    c.eq(d['hw_vol'], 103, 'volume matériel par défaut')

    fresh_state('Lead')
    d = js(get('/api/state'))
    c.eq(d['preset_color'], web.CSS_LED['blue'], 'couleur du preset Lead (bleu)')
    c.eq(d['is_custom'], False, 'Lead est un preset d\'usine')
    write(SHARE + '/current_volume.txt', '77\n')
    c.eq(js(get('/api/state'))['hw_vol'], 77, 'volume matériel lu dans current_volume.txt')

    langs = js(get('/api/langs'))
    c.eq([x['name'] for x in langs['langs']], ['Français'], 'une langue : Français')
    r = get('/lang/Français.txt')
    c.eq(r.status_code, 200, 'fichier de langue servi')
    c.contains(r.get_data(as_text=True), ' = ', 'format « anglais = français »')
    r.close()
    c.eq(get('/lang/inexistant.txt').status_code, 404, 'langue inconnue : 404')

    d = js(get('/api/procedure'))
    c.check(d['ok'] and 'ETAPE 1' in d['content'], 'la procédure intégrée est servie')
    c.check('git clone https://github.com/GuillaumeGTHB/RG2W.git' in d['content'], 'la procédure cite le dépôt')


def t_ip(c):
    out = ('2: eth0    inet 192.168.1.5/24 brd 192.168.1.255 scope global eth0\n'
           '3: wlan0    inet 192.168.1.23/24 brd 192.168.1.255 scope global dynamic wlan0\n'
           '4: lo    inet 127.0.0.1/8 scope global lo\n')
    fake = mock.Mock(return_value=mock.Mock(stdout=out, returncode=0))
    with mock.patch.object(web.subprocess, 'run', fake):
        d = js(get('/api/ip'))
    c.eq(d['ip'], '192.168.1.23', 'le WiFi passe avant l\'Ethernet')
    c.eq([x['ip'] for x in d['ips']], ['192.168.1.23', '192.168.1.5'], 'liste triée, sans 127.x')
    with mock.patch.object(web.subprocess, 'run', mock.Mock(side_effect=OSError('no ip'))), \
            mock.patch.object(web.socket, 'socket', mock.Mock(side_effect=OSError('no net'))):
        d = js(get('/api/ip'))
    c.eq(d['ip'], None, 'aucune adresse : ip null')


# ----------------------------------------------------------------------------------------------- presets
def t_presets_list_and_load(c):
    lst = js(get('/api/presets'))
    c.eq([p['name'] for p in lst], ['Clean', 'Chorus', 'Lead', 'Metal', 'Crunch'], 'cinq presets d\'usine, dans l\'ordre')
    c.check(all(not p['is_custom'] for p in lst), 'aucun preset personnalisé')
    c.check(all(p['on_button'] for p in lst), 'tous sur le bouton par défaut')

    CALLS['loaded'].clear()
    n0 = CALLS['notify']
    f = lst[2]['file']
    c.eq(js(post('/api/presets/load', {'file': f}))['ok'], True, 'chargement d\'un preset')
    c.eq(CALLS['loaded'], [os.path.realpath(f)], 'le preset est chargé dans la chaîne')
    c.eq(CALLS['notify'], n0 + 1, 'la guitare est prévenue (SIGUSR1)')
    c.eq(js(get('/api/stats'))['fav_preset'], 'Lead', 'le chargement est compté dans les statistiques')

    CALLS['loaded'].clear()
    c.eq(js(post('/api/presets/load', {'file': '4_metal.json', 'origin': 'gpio'}))['ok'], True, 'origine gpio acceptée')
    c.eq(CALLS['loaded'], [], 'origine gpio : rien n\'est rechargé')
    post('/api/presets/load', {'file': '4_metal.json', 'origin': 'auto'})
    c.eq(len(CALLS['loaded']), 1, 'autre origine : chargé')

    for bad in ('/etc/passwd', '../plugins_ui.json', '../current_chain.json', 'nope.json', '', None, 12, '3_lead.json/../../x.json'):
        r = js(post('/api/presets/load', {'file': bad}))
        c.eq(r.get('ok'), False, 'chemin refusé : %r' % (bad,))
    c.eq(js(post('/api/presets/load', {'file': '1_clean.json.bak'}))['ok'], False, 'seuls les .json existants sont chargés')


def t_presets_edit(c):
    first = os.path.join(PRESETS, '1_clean.json')
    post('/api/presets/color', {'file': first, 'color': 'red'})
    c.eq(json.loads(read(first))['led_color'], 'red', 'couleur modifiée')
    post('/api/presets/color', {'file': first, 'color': 'custom', 'hex': '#123456'})
    c.eq(json.loads(read(first))['led_color_hex'], '#123456', 'couleur personnalisée')
    post('/api/presets/color', {'file': first, 'color': 'cyan'})
    c.check('led_color_hex' not in json.loads(read(first)), 'une couleur nommée supprime l\'ancienne couleur personnalisée')

    r = post('/api/presets/move', {'file': first, 'direction': 'down'})
    c.eq(js(r)['ok'], True, 'déplacement')
    c.eq(names(), ['Chorus', 'Clean', 'Lead', 'Metal', 'Crunch'], 'Clean descend d\'un cran')
    c.eq([json.loads(read(f))['order'] for f in web._preset_files()], [0, 1, 2, 3, 4], 'ordre renuméroté sans trou')
    post('/api/presets/move', {'file': first, 'direction': 'up'})
    c.eq(names()[0], 'Clean', 'et remonte')
    post('/api/presets/move', {'file': first, 'direction': 'up'})
    c.eq(names()[0], 'Clean', 'déjà premier : rien ne change')

    post('/api/presets/on_button', {'file': first, 'on_button': False})
    c.eq(json.loads(read(first))['on_button'], False, 'preset retiré du bouton')
    post('/api/presets/on_button', {'file': first, 'on_button': True})

    fresh_state('Chorus')
    c.eq(js(post('/api/presets/rename', {'file': first, 'name': 'Chorus'}))['ok'], False, 'nom déjà pris refusé')
    c.eq(js(post('/api/presets/rename', {'file': first, 'name': '   '}))['ok'], False, 'nom vide refusé')
    fresh_state('Clean')
    c.eq(js(post('/api/presets/rename', {'file': first, 'name': 'Propre'}))['ok'], True, 'renommage')
    c.eq(web.get_state()['preset_name'], 'Propre', 'le preset actif suit son nouveau nom')
    post('/api/presets/rename', {'file': first, 'name': 'Clean'})


def t_presets_create_delete(c):
    fresh_state('Clean', [{'uri': 'urn:test', 'instance': 0, 'param_values': {'gain': 1.5}}])
    r = js(post('/api/presets/create', {'name': 'Mon Son !'}))
    c.eq(r['ok'], True, 'création')
    c.eq(r['file'], 'custom_Mon_Son.json', 'nom de fichier assaini')
    d = json.loads(read(os.path.join(PRESETS, r['file'])))
    c.eq(d['plugins'][0]['params'], {'gain': 1.5}, 'la chaîne actuelle sert de base')
    c.eq(d['order'], 5, 'ajouté à la fin')
    c.eq(js(post('/api/presets/create', {'name': 'Mon Son !'}))['ok'], False, 'doublon refusé')
    c.eq(js(post('/api/presets/create', {'name': ''}))['ok'], False, 'nom obligatoire')
    c.eq([p['is_custom'] for p in js(get('/api/presets'))][-1], True, 'le preset est marqué personnalisé')

    post('/api/presets/delete', {'file': '1_clean.json'})
    c.check(os.path.exists(os.path.join(PRESETS, '1_clean.json')), 'un preset d\'usine ne se supprime pas')
    post('/api/presets/delete', {'file': r['file']})
    c.check(not os.path.exists(os.path.join(PRESETS, r['file'])), 'un preset personnalisé se supprime')

    c.eq(js(post('/api/preset/save', {'name': 'Inconnu'}))['ok'], False, 'enregistrer un preset inconnu échoue')
    c.eq(js(post('/api/preset/save', {'name': ''}))['ok'], False, 'nom obligatoire')
    fresh_state('Lead', [{'uri': 'urn:test2', 'instance': 1, 'params': {'x': 1}}])
    c.eq(js(post('/api/preset/save', {'name': 'Lead', 'vol_min': 30, 'vol_max': 99999}))['ok'], True, 'enregistrement')
    d = json.loads(read(os.path.join(PRESETS, '3_lead.json')))
    c.eq(d['plugins'][0]['uri'], 'urn:test2', 'la chaîne actuelle est enregistrée')
    c.eq((d['vol_min'], d['vol_max']), (30, 4096), 'volumes bornés')
    c.eq(js(post('/api/preset/save', {'name': 'Lead', 'vol_min': 'abc'}))['ok'], False, 'valeur invalide refusée')
    shutil.copy(os.path.join(SRC, 'usr/local/share/guitarfx/presets/3_lead.json'), os.path.join(PRESETS, '3_lead.json'))


def t_presets_backups(c):
    p = lambda n: os.path.join(PRESETS, n)          # noqa: E731
    c.eq(js(post('/api/presets/restore_backup'))['ok'], False, 'pas de sauvegarde : refus')
    c.eq(js(post('/api/presets/factory_reset'))['ok'], False, 'pas de version d\'usine : refus')
    c.eq(js(post('/api/presets/save_factory'))['ok'], True, 'sauvegarde de la version d\'usine')
    c.eq(sorted(os.listdir(p('factory'))), sorted(f for f in os.listdir(PRESETS) if f.endswith('.json')),
         'la version d\'usine contient tous les presets')
    post('/api/presets/save_backup')
    os.remove(p('2_chorus.json'))
    c.eq(len(names()), 4, 'un preset supprimé à la main')
    c.eq(js(post('/api/presets/factory_reset'))['ok'], True, 'retour à la version d\'usine')
    c.eq(len(names()), 5, 'cinq presets de nouveau')
    write(p('custom_a.json'), json.dumps({'name': 'A', 'order': 9, 'plugins': []}))
    c.eq(js(post('/api/presets/reset'))['ok'], True, 'suppression des presets personnalisés')
    c.check(not os.path.exists(p('custom_a.json')), 'custom_a.json supprimé')
    c.eq(js(post('/api/presets/restore_backup'))['ok'], True, 'restauration de la sauvegarde')
    c.eq(len(names()), 5, 'presets restaurés')
    shutil.rmtree(p('backup'))
    shutil.rmtree(p('factory'))


# ----------------------------------------------------------------------------------------------- settings
def t_settings(c):
    c.eq(js(post('/api/settings/defvol', {'percent': 500}))['ok'], True, 'volume par défaut')
    c.eq(js(get('/api/settings/defvol/get'))['value'], 127, 'borné à 127')
    c.eq(js(post('/api/settings/defvol', {'percent': 'abc'}))['ok'], False, 'valeur invalide refusée')

    post('/api/settings/bt_gain', {'gain': 9})
    c.eq(js(get('/api/settings/bt_gain/get'))['value'], 3.0, 'gain Bluetooth borné à 3')
    post('/api/settings/bt_sound_vol', {'percent': 50})
    c.eq(js(get('/api/settings/bt_sound_vol/get'))['value'], 50, 'volume des sons Bluetooth')

    CALLS['sink'].clear()
    write(web.HEADPHONE_FLAG, '0')
    post('/api/settings/sink', {'percent': 150})
    post('/api/settings/sink_headphone', {'percent': 60})
    c.eq(CALLS['sink'], [150], 'mode haut-parleurs : seul le niveau haut-parleurs est appliqué')
    write(web.HEADPHONE_FLAG, '1')
    CALLS['sink'].clear()
    post('/api/settings/sink', {'percent': 160})
    post('/api/settings/sink_headphone', {'percent': 70})
    c.eq(CALLS['sink'], [70], 'mode casque : seul le niveau casque est appliqué')
    c.eq((js(get('/api/settings/sink/get'))['value'], js(get('/api/settings/sink_headphone/get'))['value']),
         (160, 70), 'les deux niveaux sont enregistrés')

    c.eq(js(get('/api/settings/sleep')), {'ok': True, 'enabled': False, 'minutes': 15}, 'veille : valeurs par défaut')
    post('/api/settings/sleep', {'enabled': True, 'minutes': 5000})
    c.eq(js(get('/api/settings/sleep')), {'ok': True, 'enabled': True, 'minutes': 600}, 'veille : minutes bornées')

    write(web.START_SCRIPT, 'pw-metadata -n settings 0 clock.force-quantum 512\n')
    with mock.patch.object(web.subprocess, 'run', mock.Mock(return_value=mock.Mock(returncode=0))) as run:
        c.eq(js(post('/api/settings/quantum', {'value': 256}))['ok'], True, 'quantum')
    c.contains(read(web.START_SCRIPT), 'clock.force-quantum 256', 'le script de démarrage est mis à jour')
    c.eq(run.call_args[0][0][-1], '256', 'et la valeur est appliquée tout de suite')

    write(web.WP_BT_CONF, 'wireplumber.settings = {\n  bluez5.msbc-buffer-delay = 2\n}\n')
    with mock.patch.object(web.subprocess, 'run', mock.Mock()), mock.patch.object(web.time, 'sleep', lambda s: None):
        c.eq(js(post('/api/settings/bt-buffer', {'value': 7}))['ok'], True, 'tampon Bluetooth')
    c.eq(js(get('/api/bt_buffer/get'))['value'], 7, 'tampon Bluetooth relu')

    # sons de connexion Bluetooth
    c.eq(get('/bt/connect.wav').status_code, 200, 'son de connexion servi')
    c.eq(get('/bt/passwd').status_code, 403, 'autre nom : 403')
    r = client.post('/api/bt/sound', data={'type': 'connect', 'file': (io.BytesIO(b'not a wav at all'), 'x.wav')},
                    content_type='multipart/form-data')
    c.eq(js(r)['ok'], False, 'un fichier qui n\'est pas un WAV est refusé')
    wav = b'RIFF' + (36).to_bytes(4, 'little') + b'WAVEfmt ' + b'\0' * 24
    r = client.post('/api/bt/sound', data={'type': 'connect', 'file': (io.BytesIO(wav), 'x.wav')},
                    content_type='multipart/form-data')
    c.eq(js(r)['ok'], True, 'un WAV est accepté')
    c.eq(open(SHARE + '/bt_connect.wav', 'rb').read(), wav, 'et remplace le son')
    r = client.post('/api/bt/sound', data={'type': '../x', 'file': (io.BytesIO(wav), 'x.wav')},
                    content_type='multipart/form-data')
    c.eq(js(r)['ok'], False, 'type de son invalide refusé')
    shutil.copy(os.path.join(SRC, 'usr/local/share/guitarfx/bt_connect.wav'), SHARE + '/bt_connect.wav')


def t_plugins_ui(c):
    d = js(get('/api/plugins_ui'))
    c.check(isinstance(d, dict) and len(d) > 50, 'plugins_ui.json servi (%d entrées)' % len(d))
    saved = read(web.PLUGINS_UI_FILE)
    c.eq(js(post('/api/plugins_ui', {'urn:x': {'label': 'é'}}))['ok'], True, 'enregistrement')
    c.eq(js(get('/api/plugins_ui')), {'urn:x': {'label': 'é'}}, 'relu tel quel (accents conservés)')
    write(web.PLUGINS_UI_FILE, saved)

    CALLS['loaded'].clear()
    web.add_plugin = mock.Mock(side_effect=RuntimeError('No free instance'))
    r = js(post('/api/chain/add', {'uri': 'urn:x'}))
    c.eq(r['ok'], False, 'ajout refusé : erreur renvoyée')
    c.contains(r['error'], 'No free instance', 'avec le message')
    web.set_param = mock.Mock()
    c.eq(js(post('/api/chain/param', {'index': 0, 'symbol': 'gain', 'value': 'abc'}))['ok'], False, 'valeur invalide')
    post('/api/chain/param', {'index': 0, 'symbol': 'gain', 'value': '0.5'})
    web.set_param.assert_called_once_with(0, 'gain', 0.5)
    c.eq(js(post('/api/plugin/bypass', {'index': 'x'}))['ok'], False, 'index invalide')


# ----------------------------------------------------------------------------------------------- wifi
def t_wifi(c):
    if os.path.exists(web.WIFI_FILE):
        os.remove(web.WIFI_FILE)
    c.eq(js(get('/api/wifi/config')), {'ok': True, 'ssid': '', 'has_password': False}, 'pas de wifi.txt : réglage vide')

    c.eq(js(post('/api/wifi/save', {'ssid': ''}))['ok'], False, 'SSID obligatoire')
    c.eq(js(post('/api/wifi/save', {'ssid': 'Maison'}))['error'], 'Password required',
         'sans fichier, un SSID sans mot de passe est refusé')
    c.eq(js(post('/api/wifi/save', {'ssid': 'Maison', 'password': 'court'}))['ok'], False, 'mot de passe trop court')
    c.eq(js(post('/api/wifi/save', {'ssid': 'Maison', 'password': 'g' * 64}))['ok'], False, '64 caractères non hexadécimaux')
    c.eq(js(post('/api/wifi/save', {'ssid': 'Mai\nson', 'password': 'unmotdepasse'}))['ok'], False, 'saut de ligne refusé')
    c.eq(js(post('/api/wifi/save', {'ssid': 'é' * 17, 'password': 'unmotdepasse'}))['ok'], False, 'SSID de plus de 32 octets')
    c.eq(js(post('/api/wifi/save', {'ssid': 'Maison', 'password': 'unmotdepasse'}))['ok'], True, 'enregistrement')
    c.eq(read(web.WIFI_FILE), 'SSID=Maison\nPASSWORD=unmotdepasse\n', 'wifi.txt écrit')

    r = get('/api/wifi/config')
    c.eq(js(r), {'ok': True, 'ssid': 'Maison', 'has_password': True}, 'la configuration indique qu\'un mot de passe existe')
    c.lacks(r.get_data(as_text=True), 'unmotdepasse', 'le mot de passe n\'est JAMAIS renvoyé à la page')

    write(web.WIFI_FILE, '﻿# mon réseau\r\nSSID = Maison\r\nPASSWORD=unmotdepasse\r\nHIDDEN=1\r\nAP_PASSWORD=pointdacces1\r\n')
    c.eq(js(get('/api/wifi/config'))['ssid'], 'Maison', 'BOM et fins de ligne Windows tolérés')
    c.eq(js(post('/api/wifi/save', {'ssid': 'Maison'}))['ok'], True, 'même réseau, sans mot de passe : conservé')
    txt = read(web.WIFI_FILE)
    c.contains(txt, 'PASSWORD=unmotdepasse\n', 'le mot de passe actuel est conservé')
    c.contains(txt, 'HIDDEN=1', 'HIDDEN conservé')
    c.contains(txt, 'AP_PASSWORD=pointdacces1', 'AP_PASSWORD conservé')
    c.contains(txt, '# mon réseau', 'les commentaires sont conservés')
    c.eq(txt.count('SSID=Maison'), 1, 'un seul SSID')

    r = js(post('/api/wifi/save', {'ssid': 'Autre'}))
    c.eq((r['ok'], r['error']), (False, 'Password required'), 'autre réseau sans mot de passe : refusé')
    c.contains(read(web.WIFI_FILE), 'SSID=Maison', 'et wifi.txt n\'a pas changé')
    c.eq(js(post('/api/wifi/save', {'ssid': 'Autre', 'password': ''}))['ok'], True, 'mot de passe vide = réseau ouvert')
    c.eq(js(get('/api/wifi/config')), {'ok': True, 'ssid': 'Autre', 'has_password': False}, 'réseau ouvert')
    c.eq(js(post('/api/wifi/save', {'ssid': 'Hex', 'password': 'ab' * 32}))['ok'], True, 'clé de 64 chiffres hexadécimaux acceptée')

    with mock.patch.object(web.threading, 'Thread') as th:
        c.eq(js(post('/api/wifi/apply'))['ok'], True, 'application demandée')
        c.eq(th.call_count, 1, 'le redémarrage du service WiFi part dans un fil séparé')


# ----------------------------------------------------------------------------------------------- terminal
def t_terminal(c):
    web.time.sleep = lambda s: CALLS['sleeps'].append(s)
    if os.path.exists(web.TERMINAL_PW_FILE):
        os.remove(web.TERMINAL_PW_FILE)
    web._term_fails.update(count=0, locked_until=0.0)

    c.eq(js(get('/api/terminal/status')), {'ok': True, 'enabled': False}, 'sans fichier : terminal désactivé')
    r = js(post('/api/terminal', {'cmd': 'echo hi', 'pwd': ''}))
    c.eq((r['ok'], r.get('disabled')), (False, True), 'commande refusée, terminal désactivé')
    c.eq(r['output'], 'Terminal disabled', 'message clair')
    r = js(post('/api/terminal', {'cmd': 'echo hi', 'pwd': 'rien'}))
    c.eq(r['output'], 'Terminal disabled', 'même avec un mot de passe : désactivé')

    write(web.TERMINAL_PW_FILE, 'court\n')
    c.eq(js(get('/api/terminal/status'))['enabled'], False, 'mot de passe de moins de 8 caractères : désactivé')
    write(web.TERMINAL_PW_FILE, '        \n')
    c.eq(js(get('/api/terminal/status'))['enabled'], False, 'espaces seuls : désactivé')

    write(web.TERMINAL_PW_FILE, 'MotDePasse-é1\n')
    c.eq(js(get('/api/terminal/status'))['enabled'], True, 'mot de passe défini : activé')
    CALLS['sleeps'].clear()
    r = js(post('/api/terminal', {'cmd': 'echo hi', 'pwd': 'faux'}))
    c.eq((r['ok'], r['output']), (False, 'Access denied'), 'mauvais mot de passe')
    c.eq(CALLS['sleeps'], [1], 'chaque échec est ralenti d\'une seconde')
    c.eq(js(post('/api/terminal', {'cmd': 'echo hi'}))['output'], 'Access denied', 'mot de passe absent')
    c.eq(js(post('/api/terminal', {'cmd': 'echo hi', 'pwd': ['MotDePasse-é1']}))['output'], 'Access denied',
         'mot de passe qui n\'est pas un texte')
    c.eq(js(post('/api/terminal', {'cmd': 'echo hi', 'pwd': 'motdepasse-é1'}))['output'], 'Access denied',
         'la casse compte')

    r = js(post('/api/terminal', {'cmd': 'echo hi; echo err >&2', 'pwd': 'MotDePasse-é1'}))
    c.eq((r['ok'], r['output']), (True, 'hi\nerr\n'), 'bon mot de passe : la commande s\'exécute')
    c.eq(js(post('/api/terminal', {'cmd': '', 'pwd': 'MotDePasse-é1'})), {'ok': True, 'output': ''}, 'commande vide')

    # 5 échecs de suite : pause de 60 s, même avec le bon mot de passe
    web._term_fails.update(count=0, locked_until=0.0)
    for _ in range(5):
        post('/api/terminal', {'cmd': 'echo hi', 'pwd': 'faux'})
    r = js(post('/api/terminal', {'cmd': 'echo hi', 'pwd': 'MotDePasse-é1'}))
    c.eq((r['ok'], r['output']), (False, 'Too many attempts, try again in a minute'), 'blocage après 5 échecs')
    web._term_fails['locked_until'] = 0.0
    c.eq(js(post('/api/terminal', {'cmd': 'echo ok', 'pwd': 'MotDePasse-é1'}))['output'], 'ok\n', 'blocage levé après une minute')
    # un succès remet le compteur à zéro
    for _ in range(4):
        post('/api/terminal', {'cmd': 'x', 'pwd': 'faux'})
    post('/api/terminal', {'cmd': 'true', 'pwd': 'MotDePasse-é1'})
    c.eq(web._term_fails['count'], 0, 'un succès remet le compteur à zéro')

    with mock.patch.object(web.subprocess, 'run', mock.Mock(side_effect=subprocess.TimeoutExpired('x', 15))):
        r = js(post('/api/terminal', {'cmd': 'sleep 99', 'pwd': 'MotDePasse-é1'}))
    c.eq((r['ok'], r['output']), (False, 'Timeout (15s)'), 'délai dépassé')

    # le fichier est relu à chaque requête : changer le mot de passe est immédiat
    write(web.TERMINAL_PW_FILE, 'AutreMotDePasse\n')
    c.eq(js(post('/api/terminal', {'cmd': 'true', 'pwd': 'MotDePasse-é1'}))['output'], 'Access denied', 'ancien mot de passe refusé')
    c.eq(js(post('/api/terminal', {'cmd': 'echo 1', 'pwd': 'AutreMotDePasse'}))['output'], '1\n', 'nouveau mot de passe accepté')
    os.remove(web.TERMINAL_PW_FILE)
    c.eq(js(get('/api/terminal/status'))['enabled'], False, 'fichier supprimé : désactivé aussitôt')


# ----------------------------------------------------------------------------------------------- files
def t_files(c):
    write(HOME + '/Backup_01_01_26_10h00.tar.gz', 'x' * 10)
    write(HOME + '/guitarfx-backup-old.tar.gz', 'y' * 5)
    write(HOME + '/secret.txt', 'top secret')
    write(HOME + '/Log_probleme_1.txt', 'log')
    write(HOME + '/Code_RG2W.tar.gz', 'code')
    files = js(get('/api/backups/list'))['files']
    c.eq(sorted(f['name'] for f in files), ['Backup_01_01_26_10h00.tar.gz', 'guitarfx-backup-old.tar.gz'], 'liste des sauvegardes')
    c.eq([f['name'] for f in js(get('/api/logs/list'))['files']], ['Log_probleme_1.txt'], 'liste des journaux')

    r = get('/backups/Backup_01_01_26_10h00.tar.gz')
    c.eq((r.status_code, r.get_data()), (200, b'x' * 10), 'téléchargement d\'une sauvegarde')
    r.close()
    for url in ('/backups/secret.txt', '/backups/Code_RG2W.tar.gz', '/logs/secret.txt', '/backups/..%2Fsecret.txt',
                '/backups/../secret.txt', '/recordings/secret.txt'):
        c.check(get(url).status_code in (403, 404), 'téléchargement refusé : ' + url)
    c.eq(get('/logs/Log_probleme_1.txt').status_code, 200, 'journal téléchargeable')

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
            c.eq(js(post('/api/files/delete', body))['ok'], False, 'suppression refusée : %r' % (body,))
        c.eq(removed, [], 'rien n\'a été supprimé')
        c.eq(js(post('/api/files/delete', {'type': 'backup', 'name': 'Backup_01_01_26_10h00.tar.gz'}))['ok'], True,
             'suppression d\'une sauvegarde')
        c.eq(js(post('/api/files/delete', {'type': 'log', 'name': 'Log_probleme_1.txt'}))['ok'], True, 'suppression d\'un journal')
    c.check(os.path.exists(HOME + '/secret.txt'), 'le reste du dossier est intact')

    # enregistrements
    wav = HOME + '/Audio Backup/Rec_test.wav'
    import wave
    with wave.open(wav, 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b'\0\0\0\0' * 8000 * 2)
    rec = js(get('/api/recordings'))['files']
    c.eq((rec[0]['name'], rec[0]['duration']), ('Rec_test.wav', '2s'), 'enregistrement listé avec sa durée')
    c.eq(get('/recordings/Rec_test.wav').status_code, 200, 'enregistrement téléchargeable')
    c.eq(get('/recordings/notes.txt').status_code, 403, 'seuls les .wav sont servis')
    c.eq(js(get('/api/recorder/status'))['recording'], False, 'pas d\'enregistrement en cours')
    write(web.REC_STATE_FILE, '999999\n/x/y.wav\n')
    c.eq(js(get('/api/recorder/status'))['recording'], False, 'état périmé ignoré')
    c.check(not os.path.exists(web.REC_STATE_FILE), 'et supprimé')
    c.eq(js(post('/api/recorder/stop'))['recording'], False, 'arrêt sans enregistrement')

    fake = mock.Mock(returncode=0, stderr=b'')
    with mock.patch.object(web.subprocess, 'run', mock.Mock(return_value=fake)):
        r = js(post('/api/backups/create'))
    c.eq(r['ok'], False, 'sauvegarde : échec signalé si le fichier n\'existe pas')


# ----------------------------------------------------------------------------------------------- stats
def t_stats(c):
    d = js(get('/api/stats'))
    c.eq(d['ok'], True, 'statistiques')
    c.check(d['preset_changes'] >= 1, 'les changements de preset sont comptés')
    c.eq(js(post('/api/stats/reset'))['ok'], True, 'remise à zéro')
    d = js(get('/api/stats'))
    c.eq((d['preset_changes'], d['fav_preset']), (0, '--'), 'compteurs remis à zéro')
    c.eq(js(post('/api/stats/save'))['ok'], True, 'sauvegarde des statistiques')
    c.check(os.path.exists(web.STATS_FILE), 'stats.json écrit')
    c.eq(js(get('/api/tuner'))['ok'], True, 'accordeur : lecture')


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
