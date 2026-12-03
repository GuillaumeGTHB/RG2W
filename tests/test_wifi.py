#!/usr/bin/env python3
"""Tests of the WiFi supervisor (src/usr/local/bin/guitarfx-wifi.py) against a fake NetworkManager.

`nmcli`, `iw` and `rfkill` are replaced by a small simulator and the clock is virtual: the tests run in
milliseconds and nothing touches the real network.
"""
import importlib.util
import os
import subprocess
import sys
import tempfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)

from harness import Checker       # noqa: E402

spec = importlib.util.spec_from_file_location('guitarfx_wifi', os.path.join(REPO, 'src/usr/local/bin/guitarfx-wifi.py'))
wifi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wifi)

REAL_RUN = wifi.run
LOGS = []
CLOCK = [1000.0]


def esc(text):
    """Escape like `nmcli -t -e yes`."""
    return text.replace('\\', '\\\\').replace(':', '\\:')


class FakeNM:
    """Just enough of NetworkManager: one WiFi device, profiles, visible networks, AP clients."""

    def __init__(self, visible=None, profiles=None, hidden=(), state='disconnected', active='', blocked=False, clients=0):
        self.visible = dict(visible or {})          # SSID -> WPA password (None = open network)
        self.hidden = set(hidden)                   # visible to the radio but not listed by a scan
        self.profiles = dict(profiles or {})        # name -> {'ssid', 'psk', 'mode', 'args'}
        self.state, self.active, self.blocked = state, active, blocked
        self.clients, self.iw_rc = clients, 0
        self.calls = []
        self.unblocked = 0

    def add_known(self, name, ssid, psk):
        self.profiles[name] = {'ssid': ssid, 'psk': psk, 'mode': 'infrastructure', 'args': []}
        self.visible.setdefault(ssid, psk)

    # -- helpers
    def status(self):
        return 'unavailable' if self.blocked else self.state

    def run(self, args, timeout=60):
        self.calls.append(list(args))
        prog = args[0]
        if prog == 'rfkill':
            self.blocked = False
            self.unblocked += 1
            return 0, '', ''
        if prog == 'iw':
            if self.iw_rc:
                return self.iw_rc, '', 'iw: not found'
            return 0, ''.join('Station aa:bb:cc:dd:ee:%02x (on wlan0)\n' % i for i in range(self.clients)), ''
        if prog != 'nmcli':
            return 127, '', 'unknown program'
        a = list(args[1:])
        fields = None
        while a and a[0] in ('--wait', '-t', '-e', '-f'):
            if a[0] == '-f':
                fields = a[1]
            a = a[2:] if a[0] in ('--wait', '-e', '-f') else a[1:]
        if a == ['--version']:
            return 0, 'nmcli tool, version 1.52', ''
        if a[:2] == ['radio', 'wifi']:
            self.blocked = False
            return 0, '', ''
        if a[:2] == ['device', 'status']:
            conn = self.active if self.status() == 'connected' else '--'
            return 0, 'eth0:ethernet:unavailable:--\nwlan0:wifi:%s:%s' % (self.status(), esc(conn)), ''
        if a[:3] == ['device', 'wifi', 'list']:
            return 0, '\n'.join(esc(s) for s in self.visible if s not in self.hidden), ''
        if a[:2] == ['connection', 'show'] and len(a) == 2:
            return 0, '\n'.join('%s:802-11-wireless' % esc(n) for n in self.profiles), ''
        if a[:3] == ['connection', 'show', 'id']:
            p = self.profiles.get(a[3])
            if not p:
                return 10, '', 'Error: %s - no such connection profile.' % a[3]
            return 0, '%s:%s' % (fields, p['ssid']), ''          # multiline mode: value not escaped
        if a[:3] == ['connection', 'delete', 'id']:
            if a[3] in self.profiles:
                del self.profiles[a[3]]
                if self.active == a[3]:
                    self.state, self.active = 'disconnected', ''
                return 0, '', ''
            return 10, '', 'Error: unknown connection'
        if a[:2] == ['connection', 'add']:
            rest = a[2:]
            if rest[:2] == ['save', 'no']:
                rest = rest[2:]
            kv = dict(zip(rest[::2], rest[1::2]))
            name = kv['con-name']
            self.profiles[name] = {'ssid': kv['ssid'], 'psk': kv.get('wifi-sec.psk'),
                                   'mode': kv.get('802-11-wireless.mode', 'infrastructure'), 'args': a, 'kv': kv}
            return 0, 'Connection %s added' % name, ''
        if a[:3] == ['connection', 'up', 'id']:
            p = self.profiles.get(a[3])
            if not p:
                return 10, '', 'Error: unknown connection %s' % a[3]
            if p['mode'] == 'ap' or self._joinable(p):
                self.state, self.active = 'connected', a[3]
                return 0, 'Connection successfully activated', ''
            return 4, '', 'Error: Connection activation failed: (7) Secrets were required, but not provided.'
        if a[:2] == ['device', 'connect']:
            for name, p in self.profiles.items():
                if p['mode'] != 'ap' and self._joinable(p):
                    self.state, self.active = 'connected', name
                    return 0, '', ''
            return 10, '', 'Error: No suitable connection'
        return 2, '', 'unsupported in the fake: %r' % (a,)

    def _joinable(self, p):
        return p['ssid'] in self.visible and self.visible[p['ssid']] == p['psk']

    def added(self):
        return [c for c in self.calls if c[:2] == ['nmcli', 'connection'] and 'add' in c[:4]]


def install(nm):
    wifi.run = nm.run
    wifi._now = lambda: CLOCK[0]

    def sleep(s):
        CLOCK[0] += s
    wifi._sleep = sleep
    wifi.log = LOGS.append
    LOGS.clear()
    wifi._secrets[:] = []


def sup_for(text, **kw):
    nm = FakeNM(**kw)
    install(nm)
    return nm, wifi.Supervisor(wifi.parse_config(text))


def logs():
    return '\n'.join(LOGS)


# ----------------------------------------------------------------------------------------------- pure functions
def t_config(c):
    cfg = wifi.parse_config('﻿# commentaire\r\nssid = Ma Maison \r\nPASSWORD= avec espaces  \r\nHIDDEN= 1 \r\n'
                            'AP_SSID=Guitare\r\nAP_PASSWORD=pointdacces1\r\nAUTRE=1\r\n')
    c.eq(cfg['SSID'], 'Ma Maison', 'SSID : espaces autour retirés, clé insensible à la casse')
    c.eq(cfg['PASSWORD'], ' avec espaces  ', 'PASSWORD : espaces conservés (ils peuvent faire partie du mot de passe)')
    c.eq((cfg['HIDDEN'], cfg['AP_SSID'], cfg['AP_PASSWORD']), ('1', 'Guitare', 'pointdacces1'), 'autres clés')
    c.check('AUTRE' not in cfg, 'clés inconnues ignorées')
    c.eq(wifi.parse_config(b'\xef\xbb\xbfSSID=Octets\nPASSWORD=\n')['SSID'], 'Octets', 'octets avec BOM UTF-8')
    c.eq(wifi.parse_config('')['SSID'], '', 'fichier vide')
    c.eq(wifi.parse_config('# SSID=Commente\n')['SSID'], '', 'ligne commentée ignorée')
    c.eq(wifi.parse_config('SSID=A=B\nPASSWORD=x=y=z\n')['PASSWORD'], 'x=y=z', 'le premier « = » sépare clé et valeur')

    with tempfile.TemporaryDirectory() as d:
        c.eq(wifi.read_config(os.path.join(d, 'absent'))['SSID'], '', 'fichier absent : réglage vide')
        p = os.path.join(d, 'wifi.txt')
        with open(p, 'w', encoding='utf-8') as f:
            f.write('SSID=Fichier\nPASSWORD=unmotdepasse\n')
        c.eq(wifi.read_config(p)['SSID'], 'Fichier', 'lecture d\'un fichier')

    install(FakeNM())
    cfg = wifi.parse_config
    c.eq(wifi.target_from(cfg('')), None, 'rien demandé')
    c.eq(wifi.target_from(cfg('SSID=Ouvert\n')), {'ssid': 'Ouvert', 'psk': '', 'hidden': False}, 'réseau ouvert')
    c.eq(wifi.target_from(cfg('SSID=R\nPASSWORD=unmotdepasse\nHIDDEN=oui\n'))['hidden'], True, 'réseau caché (oui)')
    c.eq(wifi.target_from(cfg('SSID=R\nPASSWORD=unmotdepasse\nHIDDEN=0\n'))['hidden'], False, 'HIDDEN=0')
    c.eq(wifi.target_from(cfg('SSID=R\nPASSWORD=court\n')), None, 'mot de passe trop court : réglage ignoré')
    c.contains(logs(), 'mot de passe invalide', 'et signalé dans le journal')
    c.eq(wifi.target_from(cfg('SSID=' + 'é' * 17 + '\nPASSWORD=unmotdepasse\n')), None, 'SSID de plus de 32 octets ignoré')
    c.eq(wifi.target_from(cfg('SSID=R\nPASSWORD=' + 'ab' * 32 + '\n'))['psk'], 'ab' * 32, 'clé hexadécimale de 64 chiffres')
    c.eq(wifi.ap_from(cfg('')), {'ssid': 'RG2W', 'psk': 'rg2w-guitar'}, 'point d\'accès : valeurs par défaut')
    c.eq(wifi.ap_from(cfg('AP_SSID=G\nAP_PASSWORD=pointdacces1\n')), {'ssid': 'G', 'psk': 'pointdacces1'}, 'point d\'accès personnalisé')
    c.eq(wifi.ap_from(cfg('AP_PASSWORD=court\n'))['psk'], 'rg2w-guitar', 'mot de passe du point d\'accès invalide : défaut')

    c.eq(wifi.split_terse(r'a\:b:c\\d:'), ['a:b', 'c\\d', ''], 'découpage des lignes nmcli (échappements)')
    c.eq(wifi.split_terse(''), [''], 'ligne vide')


def t_run_masks_secrets(c):
    install(FakeNM())
    wifi.run = REAL_RUN                  # ici on teste la vraie fonction (subprocess est simulé)
    wifi._secrets[:] = ['motdepasse-secret']
    done = mock.Mock(returncode=4, stdout='', stderr='Error: bad key motdepasse-secret for network')
    with mock.patch.object(wifi.subprocess, 'run', mock.Mock(return_value=done)):
        rc, out, err = wifi.run(['nmcli', 'x'])
    c.eq(rc, 4, 'code de retour transmis')
    c.lacks(err, 'motdepasse-secret', 'le mot de passe est masqué dans les erreurs')
    c.contains(err, '***', 'remplacé par ***')
    with mock.patch.object(wifi.subprocess, 'run', mock.Mock(side_effect=subprocess.TimeoutExpired('nmcli', 1))):
        c.eq(wifi.run(['nmcli', 'x'])[0], 124, 'délai dépassé : code 124')
    with mock.patch.object(wifi.subprocess, 'run', mock.Mock(side_effect=OSError('absent'))):
        c.eq(wifi.run(['nmcli', 'x'])[0], 127, 'programme absent : code 127')
    with mock.patch.object(wifi.subprocess, 'run', mock.Mock(return_value=done)) as r:
        wifi.run(['nmcli', 'x'])
    c.eq(r.call_args[1]['env']['LC_ALL'], 'C', 'nmcli est lancé en anglais (on analyse son texte)')


# ----------------------------------------------------------------------------------------------- boot scenarios
def t_boot_target_ok(c):
    nm, sup = sup_for('SSID=Maison\nPASSWORD=secretpass1\n', visible={'Maison': 'secretpass1'})
    sup.start()
    c.eq((nm.state, nm.active), ('connected', 'rg2w-wifi'), 'connecté au réseau de wifi.txt')
    c.check('rg2w-ap' not in nm.profiles, 'pas de point d\'accès')
    add = nm.added()
    c.eq(len(add), 1, 'un seul profil créé')
    c.eq(add[0][3:5], ['save', 'no'], 'profil créé « save no » : jamais écrit sur disque')
    c.lacks(logs(), 'secretpass1', 'le mot de passe n\'est pas dans le journal')
    c.contains(logs(), 'Connecté : Maison', 'journal : connecté')
    n = len(nm.calls)
    sup.tick()
    c.eq(len(nm.calls) - n, 1, 'surveillance : une seule requête quand tout va bien')


def t_boot_wrong_password_falls_back(c):
    nm, sup = sup_for('SSID=Maison\nPASSWORD=mauvaispass1\n', visible={'Maison': 'bonpassword1'})
    nm.add_known('Guillaume', 'Guillaume', 'gpass12345')
    sup.start()
    c.eq(nm.active, 'Guillaume', 'mot de passe refusé : retour au réseau déjà connu')
    c.check('rg2w-wifi' not in nm.profiles, 'le profil en échec est supprimé')
    c.check('rg2w-ap' not in nm.profiles, 'pas de point d\'accès tant qu\'un réseau marche')
    c.contains(logs(), 'échec', 'l\'échec est journalisé')
    c.lacks(logs(), 'mauvaispass1', 'sans le mot de passe')


def t_boot_no_network_starts_ap(c):
    nm, sup = sup_for('SSID=Absent\nPASSWORD=unmotdepasse\nAP_SSID=MaGuitare\nAP_PASSWORD=pointdacces1\n')
    sup.start()
    c.eq(nm.active, 'rg2w-ap', 'rien à portée : point d\'accès de secours')
    ap = nm.profiles['rg2w-ap']
    c.eq((ap['ssid'], ap['psk'], ap['mode']), ('MaGuitare', 'pointdacces1', 'ap'), 'nom, mot de passe et mode du point d\'accès')
    kv = ap['kv']
    c.eq(kv['wifi-sec.key-mgmt'], 'wpa-psk', 'point d\'accès protégé (WPA2)')
    c.eq(kv['ipv4.addresses'], '192.168.4.1/24', 'adresse 192.168.4.1')
    c.eq(kv['connection.autoconnect'], 'no', 'jamais en connexion automatique')
    c.contains(logs(), 'point d\'accès de secours « MaGuitare » actif', 'journal')
    c.lacks(logs(), 'pointdacces1', 'mot de passe du point d\'accès absent du journal')
    c.check(wifi._now() >= 1000, 'temps virtuel utilisé')

    nm, sup = sup_for('')
    sup.start()
    c.eq(nm.profiles['rg2w-ap']['psk'], 'rg2w-guitar', 'point d\'accès par défaut : mot de passe par défaut')
    c.eq(nm.profiles['rg2w-ap']['ssid'], 'RG2W', 'nom par défaut RG2W')


def t_boot_variants(c):
    # NetworkManager s'est déjà connecté au bon réseau : on ne crée rien
    nm, sup = sup_for('SSID=Maison\nPASSWORD=secretpass1\n', visible={'Maison': 'secretpass1'}, state='connected', active='Maison-nm')
    nm.profiles['Maison-nm'] = {'ssid': 'Maison', 'psk': 'secretpass1', 'mode': 'infrastructure', 'args': []}
    sup.start()
    c.eq(nm.added(), [], 'déjà connecté au réseau demandé : aucun profil créé')
    c.eq(nm.active, 'Maison-nm', 'connexion conservée')

    # connecté ailleurs alors que wifi.txt demande un autre réseau visible : on bascule
    nm, sup = sup_for('SSID=Maison\nPASSWORD=secretpass1\n', visible={'Maison': 'secretpass1'}, state='connected', active='Guillaume')
    nm.add_known('Guillaume', 'Guillaume', 'gpass12345')
    sup.start()
    c.eq(nm.active, 'rg2w-wifi', 'wifi.txt l\'emporte sur un autre réseau connu')

    # aucun réglage : on garde le réseau connu
    nm, sup = sup_for('', visible={'Guillaume': 'gpass12345'}, state='connected', active='Guillaume')
    nm.add_known('Guillaume', 'Guillaume', 'gpass12345')
    sup.start()
    c.eq((nm.active, nm.added()), ('Guillaume', []), 'sans wifi.txt : réseau connu conservé')

    # réseau ouvert
    nm, sup = sup_for('SSID=Cafe\n', visible={'Cafe': None})
    sup.start()
    c.eq(nm.active, 'rg2w-wifi', 'réseau ouvert rejoint')
    c.check('wifi-sec.psk' not in nm.profiles['rg2w-wifi']['kv'], 'sans mot de passe dans le profil')

    # réseau caché : pas dans le scan, mais joignable
    nm, sup = sup_for('SSID=Cache\nPASSWORD=secretpass1\nHIDDEN=1\n', visible={'Cache': 'secretpass1'}, hidden={'Cache'})
    sup.start()
    c.eq(nm.active, 'rg2w-wifi', 'réseau caché rejoint sans être listé')
    c.eq(nm.profiles['rg2w-wifi']['kv']['802-11-wireless.hidden'], 'yes', 'profil marqué caché')
    nm, sup = sup_for('SSID=Cache\nPASSWORD=secretpass1\n', visible={'Cache': 'secretpass1'}, hidden={'Cache'})
    sup.start()
    c.eq(nm.active, 'rg2w-ap', 'réseau caché non déclaré : point d\'accès')

    # SSID avec deux-points (échappement de nmcli)
    nm, sup = sup_for('SSID=Mon:Reseau\nPASSWORD=secretpass1\n', visible={'Mon:Reseau': 'secretpass1'})
    sup.start()
    c.eq(nm.active, 'rg2w-wifi', 'SSID contenant « : » rejoint')
    n = len(nm.calls)
    sup.acquire()
    c.eq(len(nm.added()), 1, 'déjà connecté à « Mon:Reseau » : profil_ssid compare bien les noms (%d appels)' % (len(nm.calls) - n))

    # interface bloquée (rfkill) au démarrage
    nm, sup = sup_for('SSID=Maison\nPASSWORD=secretpass1\n', visible={'Maison': 'secretpass1'}, blocked=True)
    sup.start()
    c.check(nm.unblocked >= 1, 'rfkill unblock appelé')
    c.eq(nm.active, 'rg2w-wifi', 'connecté après le déblocage')

    # redémarrage du service pendant que le point d'accès est actif
    nm, sup = sup_for('SSID=Maison\nPASSWORD=secretpass1\n', visible={'Maison': 'secretpass1'}, state='connected', active='rg2w-ap')
    nm.profiles['rg2w-ap'] = {'ssid': 'RG2W', 'psk': 'x', 'mode': 'ap', 'args': []}
    sup.start()
    c.contains(logs(), 'Sortie du point d\'accès', 'le point d\'accès existant est quitté')
    c.eq(nm.active, 'rg2w-wifi', 'et le réseau demandé est rejoint')

    # interface absente
    nm, sup = sup_for('SSID=Maison\nPASSWORD=secretpass1\n')
    nm.run_orig = nm.run
    wifi.run = lambda args, timeout=60: (0, 'eth0:ethernet:unavailable:--', '') if 'status' in args else nm.run(args, timeout)
    sup.start()
    c.eq(nm.added(), [], 'pas d\'interface wlan0 : rien n\'est créé')
    c.contains(logs(), 'indisponible', 'et c\'est dit')


# ----------------------------------------------------------------------------------------------- supervision
def t_tick_lost_and_recover(c):
    nm, sup = sup_for('SSID=Maison\nPASSWORD=secretpass1\n', visible={'Maison': 'secretpass1'})
    sup.start()
    nm.state, nm.active = 'disconnected', ''            # le réseau disparaît
    sup.tick()
    c.check(sup.lost_since is not None, 'perte détectée')
    c.eq(nm.state, 'disconnected', 'pas d\'intervention immédiate (micro-coupure)')
    CLOCK[0] += wifi.LOST_S
    sup.tick()
    c.eq((nm.state, nm.active), ('connected', 'rg2w-wifi'), 'au bout de %d s : nouvelle tentative réussie' % wifi.LOST_S)
    c.contains(logs(), 'nouvelle tentative', 'journalisé')
    nm.state = 'connecting'
    sup.tick()
    c.eq(nm.state, 'connecting', 'connexion en cours : on n\'y touche pas')


def t_tick_access_point(c):
    nm, sup = sup_for('SSID=Maison\nPASSWORD=secretpass1\n')
    sup.start()
    c.eq(nm.active, 'rg2w-ap', 'départ : point d\'accès')
    nm.visible['Maison'] = 'secretpass1'                # le réseau revient (partage de connexion allumé après le Pi)

    sup.tick()
    c.eq(nm.active, 'rg2w-ap', 'avant le délai : le point d\'accès reste')
    nm.clients = 1
    CLOCK[0] += wifi.AP_RETRY_S + 1
    sup.tick()
    c.eq(nm.active, 'rg2w-ap', 'un appareil est connecté : le point d\'accès n\'est jamais coupé')
    c.check('rg2w-ap' in nm.profiles, 'et son profil existe toujours')

    nm.clients = 0
    CLOCK[0] += wifi.AP_RETRY_S + 1
    LOGS.clear()
    sup.tick()
    c.eq(nm.active, 'rg2w-wifi', 'plus personne : le Pi rejoint le réseau revenu')
    c.check('rg2w-ap' not in nm.profiles, 'point d\'accès supprimé')
    c.eq(sup.quiet, False, 'mode silencieux remis à zéro')

    # réseau toujours absent : le point d'accès est repris sans bruit dans le journal
    nm, sup = sup_for('SSID=Maison\nPASSWORD=secretpass1\n')
    sup.start()
    LOGS.clear()
    for _ in range(3):
        CLOCK[0] += wifi.AP_RETRY_S + 1
        sup.tick()
    c.eq(nm.active, 'rg2w-ap', 'le point d\'accès revient quand le réseau est toujours absent')
    c.eq(len(LOGS), 0, 'sans remplir le journal (%d lignes)' % len(LOGS))

    # aucun réseau à rejoindre : on ne touche pas au point d'accès
    nm, sup = sup_for('')
    sup.start()
    CLOCK[0] += wifi.AP_RETRY_S + 1
    n = len(nm.added())
    sup.tick()
    c.eq(len(nm.added()), n, 'sans réseau configuré ni connu : point d\'accès conservé tel quel')

    # « iw » absent : un seul avertissement
    nm, sup = sup_for('SSID=Maison\nPASSWORD=secretpass1\n')
    sup.start()
    nm.iw_rc = 127
    for _ in range(3):
        CLOCK[0] += wifi.AP_RETRY_S + 1
        sup.tick()
    c.eq(logs().count('« iw » indisponible'), 1, 'avertissement « iw » une seule fois')
    c.eq(nm.active, 'rg2w-ap', 'et le point d\'accès reste en place')


def t_loop_and_main(c):
    nm, sup = sup_for('')
    calls = {'tick': 0, 'sleep': 0}

    def tick():
        calls['tick'] += 1
        raise RuntimeError('boom')

    def sleep(s):
        calls['sleep'] += 1
        if calls['sleep'] > 4:
            raise KeyboardInterrupt
    sup.start = lambda: (_ for _ in ()).throw(RuntimeError('start failed'))
    sup.tick = tick
    wifi._sleep = sleep
    with mock.patch.object(wifi.traceback, 'print_exc'):
        try:
            sup.loop()
        except KeyboardInterrupt:
            pass
    c.eq(calls['tick'], 4, 'la surveillance continue malgré les erreurs (démarrage et surveillance)')

    install(FakeNM())
    wifi.run = lambda args, timeout=60: (127, '', 'not found')
    wifi._sleep = lambda s: (_ for _ in ()).throw(SystemExit)
    with mock.patch.object(wifi.signal, 'signal'):
        try:
            wifi.main()
        except SystemExit:
            pass
    c.contains(logs(), 'nmcli introuvable', 'sans nmcli : message clair, le service reste inactif')


def main():
    c = Checker('wifi')
    for fn in (t_config, t_run_masks_secrets, t_boot_target_ok, t_boot_wrong_password_falls_back,
               t_boot_no_network_starts_ap, t_boot_variants, t_tick_lost_and_recover, t_tick_access_point,
               t_loop_and_main):
        print('-', fn.__name__)
        c.run(fn)
    c.done()


if __name__ == '__main__':
    main()
