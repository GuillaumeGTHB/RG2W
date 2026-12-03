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
    cfg = wifi.parse_config('\ufeff# comment\r\nssid = My Home \r\nPASSWORD= with spaces  \r\nHIDDEN= 1 \r\n'
                            'AP_SSID=Guitar\r\nAP_PASSWORD=accesspoint1\r\nOTHER=1\r\n')
    c.eq(cfg['SSID'], 'My Home', 'SSID: surrounding spaces removed, key is case-insensitive')
    c.eq(cfg['PASSWORD'], ' with spaces  ', 'PASSWORD: spaces kept (they can be part of the password)')
    c.eq((cfg['HIDDEN'], cfg['AP_SSID'], cfg['AP_PASSWORD']), ('1', 'Guitar', 'accesspoint1'), 'other keys')
    c.check('OTHER' not in cfg, 'unknown keys ignored')
    c.eq(wifi.parse_config(b'\xef\xbb\xbfSSID=Bytes\nPASSWORD=\n')['SSID'], 'Bytes', 'bytes with a UTF-8 BOM')
    c.eq(wifi.parse_config('')['SSID'], '', 'empty file')
    c.eq(wifi.parse_config('# SSID=Commented\n')['SSID'], '', 'commented line ignored')
    c.eq(wifi.parse_config('SSID=A=B\nPASSWORD=x=y=z\n')['PASSWORD'], 'x=y=z', 'the first "=" separates key and value')

    with tempfile.TemporaryDirectory() as d:
        c.eq(wifi.read_config(os.path.join(d, 'absent'))['SSID'], '', 'missing file: empty setting')
        p = os.path.join(d, 'wifi.txt')
        with open(p, 'w', encoding='utf-8') as f:
            f.write('SSID=File\nPASSWORD=mypassword1\n')
        c.eq(wifi.read_config(p)['SSID'], 'File', 'reading a file')

    install(FakeNM())
    cfg = wifi.parse_config
    c.eq(wifi.target_from(cfg('')), None, 'nothing requested')
    c.eq(wifi.target_from(cfg('SSID=Open\n')), {'ssid': 'Open', 'psk': '', 'hidden': False}, 'open network')
    c.eq(wifi.target_from(cfg('SSID=R\nPASSWORD=mypassword1\nHIDDEN=oui\n'))['hidden'], True, 'hidden network (oui)')
    c.eq(wifi.target_from(cfg('SSID=R\nPASSWORD=mypassword1\nHIDDEN=0\n'))['hidden'], False, 'HIDDEN=0')
    c.eq(wifi.target_from(cfg('SSID=R\nPASSWORD=short\n')), None, 'password too short: setting ignored')
    c.contains(logs(), 'invalid password', 'and reported in the log')
    c.eq(wifi.target_from(cfg('SSID=' + '\u00e9' * 17 + '\nPASSWORD=mypassword1\n')), None, 'SSID longer than 32 bytes ignored')
    c.eq(wifi.target_from(cfg('SSID=R\nPASSWORD=' + 'ab' * 32 + '\n'))['psk'], 'ab' * 32, '64-digit hexadecimal key')
    c.eq(wifi.ap_from(cfg('')), {'ssid': 'RG2W', 'psk': 'rg2w-guitar'}, 'access point: default values')
    c.eq(wifi.ap_from(cfg('AP_SSID=G\nAP_PASSWORD=accesspoint1\n')), {'ssid': 'G', 'psk': 'accesspoint1'}, 'custom access point')
    c.eq(wifi.ap_from(cfg('AP_PASSWORD=short\n'))['psk'], 'rg2w-guitar', 'invalid access point password: default')

    c.eq(wifi.split_terse(r'a\:b:c\\d:'), ['a:b', 'c\\d', ''], 'splitting nmcli lines (escapes)')
    c.eq(wifi.split_terse(''), [''], 'empty line')


def t_run_masks_secrets(c):
    install(FakeNM())
    wifi.run = REAL_RUN                  # here the real function is tested (subprocess is simulated)
    wifi._secrets[:] = ['secret-password']
    done = mock.Mock(returncode=4, stdout='', stderr='Error: bad key secret-password for network')
    with mock.patch.object(wifi.subprocess, 'run', mock.Mock(return_value=done)):
        rc, out, err = wifi.run(['nmcli', 'x'])
    c.eq(rc, 4, 'return code passed on')
    c.lacks(err, 'secret-password', 'the password is masked in the errors')
    c.contains(err, '***', 'replaced by ***')
    with mock.patch.object(wifi.subprocess, 'run', mock.Mock(side_effect=subprocess.TimeoutExpired('nmcli', 1))):
        c.eq(wifi.run(['nmcli', 'x'])[0], 124, 'timeout: code 124')
    with mock.patch.object(wifi.subprocess, 'run', mock.Mock(side_effect=OSError('absent'))):
        c.eq(wifi.run(['nmcli', 'x'])[0], 127, 'program missing: code 127')
    with mock.patch.object(wifi.subprocess, 'run', mock.Mock(return_value=done)) as r:
        wifi.run(['nmcli', 'x'])
    c.eq(r.call_args[1]['env']['LC_ALL'], 'C', 'nmcli is run in English (its text is parsed)')


# ----------------------------------------------------------------------------------------------- boot scenarios
def t_boot_target_ok(c):
    nm, sup = sup_for('SSID=Home\nPASSWORD=secretpass1\n', visible={'Home': 'secretpass1'})
    sup.start()
    c.eq((nm.state, nm.active), ('connected', 'rg2w-wifi'), 'connected to the wifi.txt network')
    c.check('rg2w-ap' not in nm.profiles, 'no access point')
    add = nm.added()
    c.eq(len(add), 1, 'a single profile created')
    c.eq(add[0][3:5], ['save', 'no'], 'profile created with "save no": never written to disk')
    c.lacks(logs(), 'secretpass1', 'the password is not in the log')
    c.contains(logs(), 'Connected: Home', 'log: connected')
    n = len(nm.calls)
    sup.tick()
    c.eq(len(nm.calls) - n, 1, 'monitoring: a single request when everything is fine')


def t_boot_wrong_password_falls_back(c):
    nm, sup = sup_for('SSID=Home\nPASSWORD=wrongpass1\n', visible={'Home': 'rightpass1'})
    nm.add_known('OtherNet', 'OtherNet', 'gpass12345')
    sup.start()
    c.eq(nm.active, 'OtherNet', 'password refused: back to the already known network')
    c.check('rg2w-wifi' not in nm.profiles, 'the failed profile is deleted')
    c.check('rg2w-ap' not in nm.profiles, 'no access point as long as a network works')
    c.contains(logs(), 'failed', 'the failure is logged')
    c.lacks(logs(), 'wrongpass1', 'without the password')


def t_boot_no_network_starts_ap(c):
    nm, sup = sup_for('SSID=Missing\nPASSWORD=mypassword1\nAP_SSID=MyGuitar\nAP_PASSWORD=accesspoint1\n')
    sup.start()
    c.eq(nm.active, 'rg2w-ap', 'nothing in range: fallback access point')
    ap = nm.profiles['rg2w-ap']
    c.eq((ap['ssid'], ap['psk'], ap['mode']), ('MyGuitar', 'accesspoint1', 'ap'), 'access point name, password and mode')
    kv = ap['kv']
    c.eq(kv['wifi-sec.key-mgmt'], 'wpa-psk', 'protected access point (WPA2)')
    c.eq(kv['ipv4.addresses'], '192.168.4.1/24', 'address 192.168.4.1')
    c.eq(kv['connection.autoconnect'], 'no', 'never auto-connected')
    c.contains(logs(), 'fallback access point "MyGuitar" active', 'log')
    c.lacks(logs(), 'accesspoint1', 'access point password absent from the log')
    c.check(wifi._now() >= 1000, 'virtual time used')

    nm, sup = sup_for('')
    sup.start()
    c.eq(nm.profiles['rg2w-ap']['psk'], 'rg2w-guitar', 'default access point: default password')
    c.eq(nm.profiles['rg2w-ap']['ssid'], 'RG2W', 'default name RG2W')


def t_boot_variants(c):
    # NetworkManager has already connected to the right network: nothing is created
    nm, sup = sup_for('SSID=Home\nPASSWORD=secretpass1\n', visible={'Home': 'secretpass1'}, state='connected', active='Home-nm')
    nm.profiles['Home-nm'] = {'ssid': 'Home', 'psk': 'secretpass1', 'mode': 'infrastructure', 'args': []}
    sup.start()
    c.eq(nm.added(), [], 'already connected to the requested network: no profile created')
    c.eq(nm.active, 'Home-nm', 'connection kept')

    # connected elsewhere while wifi.txt asks for another visible network: switch
    nm, sup = sup_for('SSID=Home\nPASSWORD=secretpass1\n', visible={'Home': 'secretpass1'}, state='connected', active='OtherNet')
    nm.add_known('OtherNet', 'OtherNet', 'gpass12345')
    sup.start()
    c.eq(nm.active, 'rg2w-wifi', 'wifi.txt wins over another known network')

    # no setting: keep the known network
    nm, sup = sup_for('', visible={'OtherNet': 'gpass12345'}, state='connected', active='OtherNet')
    nm.add_known('OtherNet', 'OtherNet', 'gpass12345')
    sup.start()
    c.eq((nm.active, nm.added()), ('OtherNet', []), 'without wifi.txt: known network kept')

    # open network
    nm, sup = sup_for('SSID=Cafe\n', visible={'Cafe': None})
    sup.start()
    c.eq(nm.active, 'rg2w-wifi', 'open network joined')
    c.check('wifi-sec.psk' not in nm.profiles['rg2w-wifi']['kv'], 'no password in the profile')

    # hidden network: not in the scan, but reachable
    nm, sup = sup_for('SSID=Hidden\nPASSWORD=secretpass1\nHIDDEN=1\n', visible={'Hidden': 'secretpass1'}, hidden={'Hidden'})
    sup.start()
    c.eq(nm.active, 'rg2w-wifi', 'hidden network joined without being listed')
    c.eq(nm.profiles['rg2w-wifi']['kv']['802-11-wireless.hidden'], 'yes', 'profile marked hidden')
    nm, sup = sup_for('SSID=Hidden\nPASSWORD=secretpass1\n', visible={'Hidden': 'secretpass1'}, hidden={'Hidden'})
    sup.start()
    c.eq(nm.active, 'rg2w-ap', 'hidden network not declared: access point')

    # SSID with a colon (nmcli escaping)
    nm, sup = sup_for('SSID=My:Network\nPASSWORD=secretpass1\n', visible={'My:Network': 'secretpass1'})
    sup.start()
    c.eq(nm.active, 'rg2w-wifi', 'SSID containing ":" joined')
    n = len(nm.calls)
    sup.acquire()
    c.eq(len(nm.added()), 1, 'already connected to "My:Network": profile_ssid compares the names correctly (%d calls)' % (len(nm.calls) - n))

    # interface blocked (rfkill) at startup
    nm, sup = sup_for('SSID=Home\nPASSWORD=secretpass1\n', visible={'Home': 'secretpass1'}, blocked=True)
    sup.start()
    c.check(nm.unblocked >= 1, 'rfkill unblock called')
    c.eq(nm.active, 'rg2w-wifi', 'connected after the unblock')

    # service restarted while the access point is active
    nm, sup = sup_for('SSID=Home\nPASSWORD=secretpass1\n', visible={'Home': 'secretpass1'}, state='connected', active='rg2w-ap')
    nm.profiles['rg2w-ap'] = {'ssid': 'RG2W', 'psk': 'x', 'mode': 'ap', 'args': []}
    sup.start()
    c.contains(logs(), 'Leaving the access point', 'the existing access point is left')
    c.eq(nm.active, 'rg2w-wifi', 'and the requested network is joined')

    # interface missing
    nm, sup = sup_for('SSID=Home\nPASSWORD=secretpass1\n')
    nm.run_orig = nm.run
    wifi.run = lambda args, timeout=60: (0, 'eth0:ethernet:unavailable:--', '') if 'status' in args else nm.run(args, timeout)
    sup.start()
    c.eq(nm.added(), [], 'no wlan0 interface: nothing is created')
    c.contains(logs(), 'Interface wlan0 unavailable', 'and it is said')


# ----------------------------------------------------------------------------------------------- monitoring
def t_tick_lost_and_recover(c):
    nm, sup = sup_for('SSID=Home\nPASSWORD=secretpass1\n', visible={'Home': 'secretpass1'})
    sup.start()
    nm.state, nm.active = 'disconnected', ''            # the network disappears
    sup.tick()
    c.check(sup.lost_since is not None, 'loss detected')
    c.eq(nm.state, 'disconnected', 'no immediate intervention (micro-outage)')
    CLOCK[0] += wifi.LOST_S
    sup.tick()
    c.eq((nm.state, nm.active), ('connected', 'rg2w-wifi'), 'after %d s: new attempt succeeds' % wifi.LOST_S)
    c.contains(logs(), 'new attempt', 'logged')
    nm.state = 'connecting'
    sup.tick()
    c.eq(nm.state, 'connecting', 'connection in progress: left alone')


def t_tick_access_point(c):
    nm, sup = sup_for('SSID=Home\nPASSWORD=secretpass1\n')
    sup.start()
    c.eq(nm.active, 'rg2w-ap', 'start: access point')
    nm.visible['Home'] = 'secretpass1'                # the network comes back (hotspot switched on after the Pi)

    sup.tick()
    c.eq(nm.active, 'rg2w-ap', 'before the delay: the access point stays')
    nm.clients = 1
    CLOCK[0] += wifi.AP_RETRY_S + 1
    sup.tick()
    c.eq(nm.active, 'rg2w-ap', 'a device is connected: the access point is never shut down')
    c.check('rg2w-ap' in nm.profiles, 'and its profile still exists')

    nm.clients = 0
    CLOCK[0] += wifi.AP_RETRY_S + 1
    LOGS.clear()
    sup.tick()
    c.eq(nm.active, 'rg2w-wifi', 'nobody left: the Pi joins the network that came back')
    c.check('rg2w-ap' not in nm.profiles, 'access point deleted')
    c.eq(sup.quiet, False, 'quiet mode reset')

    # network still absent: the access point is resumed without noise in the log
    nm, sup = sup_for('SSID=Home\nPASSWORD=secretpass1\n')
    sup.start()
    LOGS.clear()
    for _ in range(3):
        CLOCK[0] += wifi.AP_RETRY_S + 1
        sup.tick()
    c.eq(nm.active, 'rg2w-ap', 'the access point comes back while the network is still absent')
    c.eq(len(LOGS), 0, 'without filling the log (%d lines)' % len(LOGS))

    # no network to join: the access point is left alone
    nm, sup = sup_for('')
    sup.start()
    CLOCK[0] += wifi.AP_RETRY_S + 1
    n = len(nm.added())
    sup.tick()
    c.eq(len(nm.added()), n, 'no network configured or known: access point kept as it is')

    # "iw" missing: a single warning
    nm, sup = sup_for('SSID=Home\nPASSWORD=secretpass1\n')
    sup.start()
    nm.iw_rc = 127
    for _ in range(3):
        CLOCK[0] += wifi.AP_RETRY_S + 1
        sup.tick()
    c.eq(logs().count('Command "iw" unavailable'), 1, '"iw" warning only once')
    c.eq(nm.active, 'rg2w-ap', 'and the access point stays in place')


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
    c.eq(calls['tick'], 4, 'monitoring continues despite errors (startup and monitoring)')

    install(FakeNM())
    wifi.run = lambda args, timeout=60: (127, '', 'not found')
    wifi._sleep = lambda s: (_ for _ in ()).throw(SystemExit)
    with mock.patch.object(wifi.signal, 'signal'):
        try:
            wifi.main()
        except SystemExit:
            pass
    c.contains(logs(), 'nmcli not found', 'without nmcli: clear message, the service stays inactive')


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
