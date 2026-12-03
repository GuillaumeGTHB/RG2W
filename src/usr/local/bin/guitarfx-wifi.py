#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RG2W - supervision du WiFi (service systemd guitarfx-wifi).

Réglages : /boot/firmware/wifi.txt (partition boot FAT, modifiable depuis un PC ou depuis la page web)

    SSID=MonReseau
    PASSWORD=MonMotDePasse        (8 à 63 caractères ; vide = réseau ouvert)
    # facultatif :
    HIDDEN=1                      (réseau caché)
    AP_SSID=RG2W                  (nom du point d'accès de secours)
    AP_PASSWORD=rg2w-guitar       (8 à 63 caractères)

Ce que fait le service :
  1. au démarrage, connecte le Pi au réseau de wifi.txt (si ce réseau est à portée) ;
  2. à défaut, garde / reprend un réseau déjà connu de NetworkManager ;
  3. à défaut, crée le point d'accès de secours (WPA2) pour pouvoir régler le WiFi depuis la page web ;
  4. ensuite, surveille : réseau perdu -> nouvelle tentative ; point d'accès sans client -> retente le réseau
     (le partage de connexion d'un téléphone peut être allumé après le Pi) ; un point d'accès utilisé n'est jamais coupé.

Principes : aucun réglage n'est écrit durablement dans NetworkManager (son dossier de profils est un overlay en RAM,
le profil golden reste la valeur sûre) ; wifi.txt est lu au démarrage du service seulement (systemctl restart
guitarfx-wifi pour appliquer) ; le mot de passe n'est jamais écrit dans le journal.
"""
import os
import re
import signal
import subprocess
import sys
import time
import traceback

WIFI_FILE = '/boot/firmware/wifi.txt'
IFACE = 'wlan0'
PROFILE = 'rg2w-wifi'          # réseau demandé par wifi.txt
AP_PROFILE = 'rg2w-ap'         # point d'accès de secours
DEFAULT_AP_SSID = 'RG2W'
DEFAULT_AP_PASSWORD = 'rg2w-guitar'
AP_ADDRESS = '192.168.4.1/24'

SETTLE_S = 45                  # attente maximale de l'auto-connexion de NetworkManager au démarrage
CHECK_S = 20                   # période de surveillance
LOST_S = 60                    # réseau perdu depuis ce temps -> on intervient
AP_RETRY_S = 120               # point d'accès sans client : on retente le réseau toutes les 2 minutes
CONNECT_WAIT_S = 30
AP_WAIT_S = 25

_now = time.monotonic          # remplaçables par les tests
_sleep = time.sleep
_secrets = []                  # valeurs masquées dans le journal


def log(msg):
    print(msg, flush=True)


# ---------------------------------------------------------------- wifi.txt
KEYS = ('SSID', 'PASSWORD', 'HIDDEN', 'AP_SSID', 'AP_PASSWORD')


def parse_config(raw):
    """Texte de wifi.txt -> dict. Tolère BOM (Bloc-notes), fins de ligne Windows, commentaires, espaces autour des clés."""
    text = raw.decode('utf-8-sig', errors='replace') if isinstance(raw, bytes) else raw.lstrip('﻿')
    cfg = {k: '' for k in KEYS}
    for line in re.split(r'\r\n|\n|\r', text):
        s = line.lstrip()
        if not s or s.startswith('#') or '=' not in s:
            continue
        key, value = s.split('=', 1)
        key = key.strip().upper()
        if key in cfg:
            cfg[key] = value.strip() if key in ('SSID', 'AP_SSID', 'HIDDEN') else value
    return cfg


def read_config(path=None):
    try:
        with open(path or WIFI_FILE, 'rb') as f:
            return parse_config(f.read())
    except OSError:
        return {k: '' for k in KEYS}


def _psk_ok(pw):
    return 8 <= len(pw) <= 63 or re.fullmatch(r'[0-9a-fA-F]{64}', pw) is not None


def target_from(cfg):
    """Réseau demandé : {'ssid','psk','hidden'} ou None (rien demandé / réglage inutilisable)."""
    ssid, pw = cfg['SSID'], cfg['PASSWORD']
    if not ssid:
        return None
    if len(ssid.encode('utf-8')) > 32:
        log('wifi.txt : SSID trop long (32 octets maximum), réglage ignoré')
        return None
    if pw and not _psk_ok(pw):
        log('wifi.txt : mot de passe invalide (8 à 63 caractères), réglage ignoré')
        return None
    return {'ssid': ssid, 'psk': pw, 'hidden': cfg['HIDDEN'].lower() in ('1', 'yes', 'true', 'oui', 'on')}


def ap_from(cfg):
    ssid = cfg['AP_SSID']
    if not ssid or len(ssid.encode('utf-8')) > 32:
        ssid = DEFAULT_AP_SSID
    pw = cfg['AP_PASSWORD']
    if not _psk_ok(pw):
        if pw:
            log('wifi.txt : AP_PASSWORD invalide (8 à 63 caractères), mot de passe par défaut utilisé')
        pw = DEFAULT_AP_PASSWORD
    return {'ssid': ssid, 'psk': pw}


# ---------------------------------------------------------------- NetworkManager
def mask(text):
    for s in _secrets:
        if s and len(s) >= 4:
            text = text.replace(s, '***')
    return text


def run(args, timeout=60):
    """(code, sortie, erreur). LC_ALL=C : on analyse des textes de nmcli (états, « yes »), ils ne doivent pas être traduits."""
    env = dict(os.environ, LC_ALL='C', LANG='C')
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout, env=env)
        return p.returncode, (p.stdout or '').strip(), mask((p.stderr or '').strip())
    except subprocess.TimeoutExpired:
        return 124, '', 'délai dépassé : ' + ' '.join(args[:3])
    except OSError as e:
        return 127, '', str(e)


def split_terse(line):
    """Découpe une ligne « nmcli -t -e yes » : séparateur ':' ; '\\:' et '\\\\' sont des caractères ordinaires."""
    out, cur, esc = [], '', False
    for ch in line:
        if esc:
            cur += ch
            esc = False
        elif ch == '\\':
            esc = True
        elif ch == ':':
            out.append(cur)
            cur = ''
        else:
            cur += ch
    out.append(cur)
    return out


def nm(*args, timeout=60):
    return run(['nmcli'] + list(args), timeout)


def device_state():
    """(état, profil actif) : connected | connecting | disconnected | unavailable | unmanaged | missing | error."""
    rc, out, _ = nm('-t', '-e', 'yes', '-f', 'DEVICE,TYPE,STATE,CONNECTION', 'device', 'status', timeout=20)
    if rc != 0:
        return 'error', ''
    for line in out.splitlines():
        f = split_terse(line)
        if len(f) >= 4 and f[0] == IFACE:
            state = f[2]
            for prefix in ('connecting', 'connected', 'deactivating'):
                if state.startswith(prefix):
                    state = prefix
            return state, ('' if f[3] == '--' else f[3])
    return 'missing', ''


def profile_ssid(name):
    """SSID d'un profil. « connection show » est en mode multiligne : la valeur n'est pas forcément échappée."""
    rc, out, _ = nm('-t', '-f', '802-11-wireless.ssid', 'connection', 'show', 'id', name, timeout=20)
    for line in out.splitlines():
        key, sep, value = line.partition(':')
        if sep and key == '802-11-wireless.ssid':
            if re.search(r'\\[:\\]', value):          # valeur échappée (« \: » ou « \\ »)
                value = re.sub(r'\\([:\\])', r'\1', value)
            return value
    return ''


def client_profiles():
    """Profils WiFi (hors point d'accès de secours) connus de NetworkManager."""
    rc, out, _ = nm('-t', '-e', 'yes', '-f', 'NAME,TYPE', 'connection', 'show', timeout=20)
    names = []
    for line in out.splitlines():
        f = split_terse(line)
        if len(f) >= 2 and f[1] in ('802-11-wireless', 'wifi') and f[0] not in (AP_PROFILE, PROFILE):
            names.append(f[0])
    return names


def scan_ssids():
    """Ensemble des SSID visibles, ou None si le scan est impossible."""
    rc, out, _ = nm('-t', '-e', 'yes', '-f', 'SSID', 'device', 'wifi', 'list', '--rescan', 'yes', 'ifname', IFACE,
                    timeout=45)
    if rc != 0:
        return None
    return {split_terse(line)[0] for line in out.splitlines() if line}


def ap_clients():
    """Nombre d'appareils connectés au point d'accès, ou None si on ne peut pas le savoir."""
    rc, out, _ = run(['iw', 'dev', IFACE, 'station', 'dump'], 15)
    if rc != 0:
        return None
    return sum(1 for line in out.splitlines() if line.startswith('Station '))


def unblock():
    run(['rfkill', 'unblock', 'wifi'], 10)
    nm('radio', 'wifi', 'on', timeout=15)


def delete_profile(name):
    nm('connection', 'delete', 'id', name, timeout=20)


# ---------------------------------------------------------------- superviseur
class Supervisor:
    def __init__(self, cfg):
        self.target = target_from(cfg)
        self.ap = ap_from(cfg)
        _secrets[:] = [self.ap['psk']] + ([self.target['psk']] if self.target else [])
        self.lost_since = None
        self.next_ap_retry = 0
        self.warned_no_iw = False
        self.last_status = None
        self.quiet = False             # nouvelle tentative périodique depuis le point d'accès : pas de messages répétés

    def say(self, status, msg):
        """Un message par changement d'état (le journal ne doit pas se remplir toutes les 20 s)."""
        if status != self.last_status:
            log(msg)
            self.last_status = status

    def info(self, msg):
        if not self.quiet:
            log(msg)

    # --- étapes élémentaires
    def settle(self):
        """Laisse NetworkManager finir son auto-connexion (le Pi Zero 2W démarre lentement)."""
        deadline = _now() + SETTLE_S
        idle_since = None
        while _now() < deadline:
            state, _ = device_state()
            if state == 'connected':
                return
            if state in ('unavailable', 'missing', 'error'):
                unblock()
                idle_since = None
            elif state == 'disconnected':
                idle_since = idle_since if idle_since is not None else _now()
                if _now() - idle_since >= 20:
                    return                # NetworkManager n'essaie plus rien
            else:
                idle_since = None
            _sleep(3)

    def wait_idle(self, limit=25):
        """Si NetworkManager est en train de se connecter, lui laisse le temps de finir."""
        deadline = _now() + limit
        state, conn = device_state()
        while state == 'connecting' and _now() < deadline:
            _sleep(2)
            state, conn = device_state()
        return state, conn

    def target_reachable(self):
        if self.target['hidden']:
            return True
        ssids = scan_ssids()
        if ssids is None:
            return True                   # scan impossible : on tente quand même
        return self.target['ssid'] in ssids

    def try_target(self):
        t = self.target
        self.info('Connexion au réseau de wifi.txt : ' + t['ssid'])
        delete_profile(PROFILE)
        # 'save no' : profil en mémoire seulement (jamais écrit sur disque, ni dans /etc/netplan ni ailleurs)
        args = ['connection', 'add', 'save', 'no', 'type', 'wifi', 'ifname', IFACE, 'con-name', PROFILE, 'ssid', t['ssid'],
                'connection.autoconnect', 'yes', 'connection.autoconnect-priority', '10']
        if t['hidden']:
            args += ['802-11-wireless.hidden', 'yes']
        if t['psk']:
            args += ['wifi-sec.key-mgmt', 'wpa-psk', 'wifi-sec.psk', t['psk']]
        rc, _, err = nm(*args)
        if rc != 0:
            self.info('  profil non créé : ' + (err or 'erreur inconnue'))
            return False
        rc, _, err = nm('--wait', str(CONNECT_WAIT_S), 'connection', 'up', 'id', PROFILE, 'ifname', IFACE,
                        timeout=CONNECT_WAIT_S + 20)
        state, conn = device_state()
        if rc == 0 and state == 'connected' and conn == PROFILE:
            self.info('  connecté')
            return True
        self.info('  échec : ' + (err.splitlines()[0] if err else 'réseau injoignable ou mot de passe refusé'))
        delete_profile(PROFILE)           # un profil en échec ne doit pas gêner les autres réseaux
        return False

    def connect_any(self):
        """Laisse NetworkManager choisir parmi les réseaux déjà connus (profil golden, etc.)."""
        if not client_profiles():
            return False
        delete_profile(AP_PROFILE)        # « device connect » considère aussi les profils non auto : pas question de retomber sur le point d'accès
        nm('--wait', str(CONNECT_WAIT_S), 'device', 'connect', IFACE, timeout=CONNECT_WAIT_S + 20)
        state, conn = device_state()
        return state == 'connected' and conn != AP_PROFILE

    def start_ap(self):
        delete_profile(AP_PROFILE)
        a = self.ap
        rc, _, err = nm('connection', 'add', 'save', 'no', 'type', 'wifi', 'ifname', IFACE, 'con-name', AP_PROFILE, 'ssid', a['ssid'],
                        'connection.autoconnect', 'no',
                        '802-11-wireless.mode', 'ap', '802-11-wireless.band', 'bg', '802-11-wireless.channel', '6',
                        'wifi-sec.key-mgmt', 'wpa-psk', 'wifi-sec.proto', 'rsn', 'wifi-sec.pairwise', 'ccmp',
                        'wifi-sec.group', 'ccmp', 'wifi-sec.psk', a['psk'],
                        'ipv4.method', 'shared', 'ipv4.addresses', AP_ADDRESS, 'ipv6.method', 'ignore')
        if rc == 0:
            rc, _, err = nm('--wait', str(AP_WAIT_S), 'connection', 'up', 'id', AP_PROFILE, 'ifname', IFACE,
                            timeout=AP_WAIT_S + 20)
        self.next_ap_retry = _now() + AP_RETRY_S
        if rc == 0:
            self.say('ap', "Pas de réseau : point d'accès de secours « %s » actif (adresse %s)"
                     % (a['ssid'], AP_ADDRESS.split('/')[0]))
            return True
        self.say('ap-fail', "Point d'accès de secours impossible : " + (err.splitlines()[0] if err else 'erreur inconnue'))
        return False

    # --- logique
    def acquire(self):
        """Obtient une connexion : réseau de wifi.txt, sinon réseau connu, sinon point d'accès."""
        state, conn = self.wait_idle()
        if state in ('missing', 'error', 'unmanaged'):
            self.say('nodev', 'Interface %s indisponible (%s)' % (IFACE, state))
            return
        if state == 'unavailable':
            unblock()
            return
        if state == 'connected' and conn and conn != AP_PROFILE:
            if not self.target or profile_ssid(conn) == self.target['ssid']:
                self.say('client:' + conn, 'Connecté : %s' % conn)
                return
            self.info('Connecté à « %s », wifi.txt demande « %s »' % (conn, self.target['ssid']))
        if self.target:
            if self.target_reachable():
                if self.try_target():
                    self.say('client:' + PROFILE, 'Connecté : ' + self.target['ssid'])
                    return
            else:
                self.info('Réseau « %s » hors de portée' % self.target['ssid'])
        state, conn = device_state()
        if state == 'connected' and conn and conn != AP_PROFILE:
            self.say('client:' + conn, 'Connecté : %s (réseau déjà connu)' % conn)
            return
        if self.connect_any():
            state, conn = device_state()
            self.say('client:' + conn, 'Connecté : %s (réseau déjà connu)' % conn)
            return
        self.start_ap()

    def leave_ap_for_retry(self):
        n = ap_clients()
        if n is None:
            if not self.warned_no_iw:
                log("Commande « iw » indisponible : le point d'accès ne sera pas quitté tant que le Pi n'est pas redémarré")
                self.warned_no_iw = True
            return
        if n > 0:
            return                        # quelqu'un utilise le point d'accès : on n'y touche pas
        if not self.target and not client_profiles():
            return                        # aucun réseau à rejoindre
        delete_profile(AP_PROFILE)
        self.quiet = True
        try:
            self.acquire()                # le journal ne reçoit que les changements d'état
        finally:
            self.quiet = False

    def tick(self):
        state, conn = device_state()
        if state == 'connected':
            self.lost_since = None
            if conn == AP_PROFILE:
                if _now() >= self.next_ap_retry:
                    self.next_ap_retry = _now() + AP_RETRY_S
                    self.leave_ap_for_retry()
            else:
                self.say('client:' + conn, 'Connecté : %s' % conn)
        elif state == 'connecting':
            pass
        else:
            if self.lost_since is None:
                self.lost_since = _now()
            elif _now() - self.lost_since >= LOST_S:
                log('Pas de WiFi depuis %d s : nouvelle tentative' % (_now() - self.lost_since))
                self.lost_since = None
                self.last_status = None
                self.acquire()

    def start(self):
        log('guitarfx-wifi : %s ; point d\'accès de secours « %s »' % (
            ('réseau demandé « %s »' % self.target['ssid']) if self.target else 'aucun réseau demandé dans wifi.txt',
            self.ap['ssid']))
        unblock()
        state, conn = device_state()
        if conn == AP_PROFILE:            # redémarrage du service pendant que le point d'accès était actif : on repart de zéro
            log("Sortie du point d'accès (redémarrage du service)")
            delete_profile(AP_PROFILE)
        self.settle()
        self.acquire()

    def loop(self):
        try:
            self.start()
        except Exception:
            traceback.print_exc()
        while True:
            _sleep(CHECK_S)
            try:
                self.tick()
            except Exception:             # une erreur ne doit jamais arrêter la surveillance
                traceback.print_exc()
                sys.stdout.flush()
                sys.stderr.flush()


def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    rc, _, err = run(['nmcli', '--version'], 10)
    if rc != 0:
        log('nmcli introuvable (%s) : service inactif' % err)
        while True:
            _sleep(3600)
    try:
        Supervisor(read_config()).loop()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
