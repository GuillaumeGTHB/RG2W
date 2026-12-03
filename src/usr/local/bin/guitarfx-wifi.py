#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RG2W - WiFi supervision (systemd service guitarfx-wifi).

Settings: /boot/firmware/wifi.txt (FAT boot partition, editable from a PC or from the web page)

    SSID=MyNetwork
    PASSWORD=MyPassword           (8 to 63 characters; empty = open network)
    # optional:
    HIDDEN=1                      (hidden network)
    AP_SSID=RG2W                  (name of the fallback access point)
    AP_PASSWORD=rg2w-guitar       (8 to 63 characters)

What the service does:
  1. at startup, connects the Pi to the wifi.txt network (if that network is in range);
  2. failing that, keeps / resumes a network already known to NetworkManager;
  3. failing that, creates the fallback access point (WPA2) so the WiFi can be set from the web page;
  4. then watches: network lost -> new attempt; access point without clients -> retries the network
     (a phone's hotspot may be switched on after the Pi); an access point in use is never shut down.

Principles: no setting is written permanently into NetworkManager (its profile folder is a RAM overlay,
the golden profile stays the safe value); wifi.txt is only read when the service starts (systemctl restart
guitarfx-wifi to apply); the password is never written to the log.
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
PROFILE = 'rg2w-wifi'          # network requested by wifi.txt
AP_PROFILE = 'rg2w-ap'         # fallback access point
DEFAULT_AP_SSID = 'RG2W'
DEFAULT_AP_PASSWORD = 'rg2w-guitar'
AP_ADDRESS = '192.168.4.1/24'

SETTLE_S = 45                  # maximum wait for NetworkManager's auto-connection at startup
CHECK_S = 20                   # monitoring period
LOST_S = 60                    # network lost for this long -> we step in
AP_RETRY_S = 120               # access point without clients: retry the network every 2 minutes
CONNECT_WAIT_S = 30
AP_WAIT_S = 25

_now = time.monotonic          # replaceable by the tests
_sleep = time.sleep
_secrets = []                  # values masked in the log


def log(msg):
    print(msg, flush=True)


# ---------------------------------------------------------------- wifi.txt
KEYS = ('SSID', 'PASSWORD', 'HIDDEN', 'AP_SSID', 'AP_PASSWORD')


def parse_config(raw):
    """Text of wifi.txt -> dict. Tolerates BOM (Notepad), Windows line endings, comments, spaces around keys."""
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
    """Requested network: {'ssid','psk','hidden'} or None (nothing requested / unusable setting)."""
    ssid, pw = cfg['SSID'], cfg['PASSWORD']
    if not ssid:
        return None
    if len(ssid.encode('utf-8')) > 32:
        log('wifi.txt: SSID too long (32 bytes maximum), setting ignored')
        return None
    if pw and not _psk_ok(pw):
        log('wifi.txt: invalid password (8 to 63 characters), setting ignored')
        return None
    return {'ssid': ssid, 'psk': pw, 'hidden': cfg['HIDDEN'].lower() in ('1', 'yes', 'true', 'oui', 'on')}


def ap_from(cfg):
    ssid = cfg['AP_SSID']
    if not ssid or len(ssid.encode('utf-8')) > 32:
        ssid = DEFAULT_AP_SSID
    pw = cfg['AP_PASSWORD']
    if not _psk_ok(pw):
        if pw:
            log('wifi.txt: invalid AP_PASSWORD (8 to 63 characters), default password used')
        pw = DEFAULT_AP_PASSWORD
    return {'ssid': ssid, 'psk': pw}


# ---------------------------------------------------------------- NetworkManager
def mask(text):
    for s in _secrets:
        if s and len(s) >= 4:
            text = text.replace(s, '***')
    return text


def run(args, timeout=60):
    """(code, output, error). LC_ALL=C: nmcli texts are parsed (states, "yes"), they must not be translated."""
    env = dict(os.environ, LC_ALL='C', LANG='C')
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout, env=env)
        return p.returncode, (p.stdout or '').strip(), mask((p.stderr or '').strip())
    except subprocess.TimeoutExpired:
        return 124, '', 'timeout: ' + ' '.join(args[:3])
    except OSError as e:
        return 127, '', str(e)


def split_terse(line):
    """Split an "nmcli -t -e yes" line: separator ':'; '\\:' and '\\\\' are ordinary characters."""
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
    """(state, active profile): connected | connecting | disconnected | unavailable | unmanaged | missing | error."""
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
    """SSID of a profile. "connection show" is in multiline mode: the value is not necessarily escaped."""
    rc, out, _ = nm('-t', '-f', '802-11-wireless.ssid', 'connection', 'show', 'id', name, timeout=20)
    for line in out.splitlines():
        key, sep, value = line.partition(':')
        if sep and key == '802-11-wireless.ssid':
            if re.search(r'\\[:\\]', value):          # escaped value ("\:" or "\\")
                value = re.sub(r'\\([:\\])', r'\1', value)
            return value
    return ''


def client_profiles():
    """WiFi profiles (other than the fallback access point) known to NetworkManager."""
    rc, out, _ = nm('-t', '-e', 'yes', '-f', 'NAME,TYPE', 'connection', 'show', timeout=20)
    names = []
    for line in out.splitlines():
        f = split_terse(line)
        if len(f) >= 2 and f[1] in ('802-11-wireless', 'wifi') and f[0] not in (AP_PROFILE, PROFILE):
            names.append(f[0])
    return names


def scan_ssids():
    """Set of visible SSIDs, or None if scanning is impossible."""
    rc, out, _ = nm('-t', '-e', 'yes', '-f', 'SSID', 'device', 'wifi', 'list', '--rescan', 'yes', 'ifname', IFACE,
                    timeout=45)
    if rc != 0:
        return None
    return {split_terse(line)[0] for line in out.splitlines() if line}


def ap_clients():
    """Number of devices connected to the access point, or None if it cannot be known."""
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
        self.quiet = False             # periodic retry from the access point: no repeated messages

    def say(self, status, msg):
        """One message per state change (the log must not fill up every 20 s)."""
        if status != self.last_status:
            log(msg)
            self.last_status = status

    def info(self, msg):
        if not self.quiet:
            log(msg)

    # --- elementary steps
    def settle(self):
        """Let NetworkManager finish its auto-connection (the Pi Zero 2W boots slowly)."""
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
                    return                # NetworkManager is no longer trying anything
            else:
                idle_since = None
            _sleep(3)

    def wait_idle(self, limit=25):
        """If NetworkManager is in the middle of connecting, give it time to finish."""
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
            return True                   # scan impossible: try anyway
        return self.target['ssid'] in ssids

    def try_target(self):
        t = self.target
        self.info('Connecting to the wifi.txt network: ' + t['ssid'])
        delete_profile(PROFILE)
        # 'save no': profile in memory only (never written to disk, neither in /etc/netplan nor elsewhere)
        args = ['connection', 'add', 'save', 'no', 'type', 'wifi', 'ifname', IFACE, 'con-name', PROFILE, 'ssid', t['ssid'],
                'connection.autoconnect', 'yes', 'connection.autoconnect-priority', '10']
        if t['hidden']:
            args += ['802-11-wireless.hidden', 'yes']
        if t['psk']:
            args += ['wifi-sec.key-mgmt', 'wpa-psk', 'wifi-sec.psk', t['psk']]
        rc, _, err = nm(*args)
        if rc != 0:
            self.info('  profile not created: ' + (err or 'unknown error'))
            return False
        rc, _, err = nm('--wait', str(CONNECT_WAIT_S), 'connection', 'up', 'id', PROFILE, 'ifname', IFACE,
                        timeout=CONNECT_WAIT_S + 20)
        state, conn = device_state()
        if rc == 0 and state == 'connected' and conn == PROFILE:
            self.info('  connected')
            return True
        self.info('  failed: ' + (err.splitlines()[0] if err else 'network unreachable or password refused'))
        delete_profile(PROFILE)           # a failed profile must not get in the way of the other networks
        return False

    def connect_any(self):
        """Let NetworkManager choose among the already known networks (golden profile, etc.)."""
        if not client_profiles():
            return False
        delete_profile(AP_PROFILE)        # "device connect" also considers non-auto profiles: we must not fall back to the access point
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
            self.say('ap', 'No network: fallback access point "%s" active (address %s)'
                     % (a['ssid'], AP_ADDRESS.split('/')[0]))
            return True
        self.say('ap-fail', 'Fallback access point impossible: ' + (err.splitlines()[0] if err else 'unknown error'))
        return False

    # --- logic
    def acquire(self):
        """Obtain a connection: wifi.txt network, otherwise a known network, otherwise the access point."""
        state, conn = self.wait_idle()
        if state in ('missing', 'error', 'unmanaged'):
            self.say('nodev', 'Interface %s unavailable (%s)' % (IFACE, state))
            return
        if state == 'unavailable':
            unblock()
            return
        if state == 'connected' and conn and conn != AP_PROFILE:
            if not self.target or profile_ssid(conn) == self.target['ssid']:
                self.say('client:' + conn, 'Connected: %s' % conn)
                return
            self.info('Connected to "%s", wifi.txt asks for "%s"' % (conn, self.target['ssid']))
        if self.target:
            if self.target_reachable():
                if self.try_target():
                    self.say('client:' + PROFILE, 'Connected: ' + self.target['ssid'])
                    return
            else:
                self.info('Network "%s" out of range' % self.target['ssid'])
        state, conn = device_state()
        if state == 'connected' and conn and conn != AP_PROFILE:
            self.say('client:' + conn, 'Connected: %s (already known network)' % conn)
            return
        if self.connect_any():
            state, conn = device_state()
            self.say('client:' + conn, 'Connected: %s (already known network)' % conn)
            return
        self.start_ap()

    def leave_ap_for_retry(self):
        n = ap_clients()
        if n is None:
            if not self.warned_no_iw:
                log('Command "iw" unavailable: the access point will not be left until the Pi is rebooted')
                self.warned_no_iw = True
            return
        if n > 0:
            return                        # someone is using the access point: leave it alone
        if not self.target and not client_profiles():
            return                        # no network to join
        delete_profile(AP_PROFILE)
        self.quiet = True
        try:
            self.acquire()                # the log only receives state changes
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
                self.say('client:' + conn, 'Connected: %s' % conn)
        elif state == 'connecting':
            pass
        else:
            if self.lost_since is None:
                self.lost_since = _now()
            elif _now() - self.lost_since >= LOST_S:
                log('No WiFi for %d s: new attempt' % (_now() - self.lost_since))
                self.lost_since = None
                self.last_status = None
                self.acquire()

    def start(self):
        log('guitarfx-wifi: %s; fallback access point "%s"' % (
            ('requested network "%s"' % self.target['ssid']) if self.target else 'no network requested in wifi.txt',
            self.ap['ssid']))
        unblock()
        state, conn = device_state()
        if conn == AP_PROFILE:            # service restarted while the access point was active: start from scratch
            log('Leaving the access point (service restart)')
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
            except Exception:             # an error must never stop the monitoring
                traceback.print_exc()
                sys.stdout.flush()
                sys.stderr.flush()


def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    rc, _, err = run(['nmcli', '--version'], 10)
    if rc != 0:
        log('nmcli not found (%s): service inactive' % err)
        while True:
            _sleep(3600)
    try:
        Supervisor(read_config()).loop()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
