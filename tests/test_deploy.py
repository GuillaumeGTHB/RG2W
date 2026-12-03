#!/usr/bin/env python3
"""Tests of tools/deploy.py on a fake root file system (nothing real is touched)."""
import os
import shutil
import stat
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, 'tools'))

import deploy                     # noqa: E402
from harness import Checker       # noqa: E402

DEPLOY = os.path.join(REPO, 'tools', 'deploy.py')
TMP = tempfile.mkdtemp(prefix='rg2w_deploy_')

FAKE_SH = {
    'systemctl': 'echo "systemctl $*" >> "$RG2W_FAKE_LOG"\n'
                 'if [ "$1" = is-active ]; then echo "${RG2W_FAKE_ACTIVE:-active}"; fi\nexit 0\n',
    'visudo': 'echo "visudo $*" >> "$RG2W_FAKE_LOG"\n'
              'if grep -q BAD "$3"; then echo "bad sudoers" >&2; exit 1; fi\nexit 0\n',
    'setcap': 'echo "setcap $*" >> "$RG2W_FAKE_LOG"\nexit 0\n',
    'loginctl': 'echo "loginctl $*" >> "$RG2W_FAKE_LOG"\nexit 0\n',
}


def write(path, text, mode=None, binary=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb' if binary else 'w') as f:
        f.write(text)
    if mode is not None:
        os.chmod(path, mode)


def read(path):
    with open(path) as f:
        return f.read()


def make_fakebin():
    d = os.path.join(TMP, 'fakebin')
    os.makedirs(d)
    for name, body in FAKE_SH.items():
        write(os.path.join(d, name), '#!/bin/sh\n' + body, 0o755)
    return d


FAKEBIN = make_fakebin()
LOG = os.path.join(TMP, 'commands.log')


def fresh_log():
    write(LOG, '')


def log_lines():
    return [ln for ln in read(LOG).split('\n') if ln]


def make_src(name='src'):
    """A small fake src/ tree."""
    s = os.path.join(TMP, name)
    shutil.rmtree(s, ignore_errors=True)
    write(os.path.join(s, 'usr/local/bin/guitarfx-web.py'), '# web v1\n')
    write(os.path.join(s, 'usr/local/bin/guitarfx-wifi.py'), '# wifi v1\n')
    write(os.path.join(s, 'usr/local/share/guitarfx/plugins_ui.json'), '{"v": 1}\n')
    write(os.path.join(s, 'usr/local/share/guitarfx/presets/1_clean.json'), '{"name": "Clean", "v": 1}\n')
    write(os.path.join(s, 'usr/local/share/guitarfx/web/index.html'), '<html>v1</html>\n')
    write(os.path.join(s, 'etc/systemd/system/guitarfx.service'), '[Unit]\nDescription=a\n')
    write(os.path.join(s, 'etc/systemd/system/guitarfx-wifi.service'), '[Unit]\nDescription=w\n')
    write(os.path.join(s, 'etc/sudoers.d/guitarfx-test'), 'rg2w ALL=(ALL) NOPASSWD: /sbin/shutdown\n')
    write(os.path.join(s, 'home/rg2w/.config/wireplumber/wireplumber.conf.d/60.conf'), 'a = 1\n')
    return s


def new_root(name):
    r = os.path.join(TMP, name)
    shutil.rmtree(r, ignore_errors=True)
    os.makedirs(r)
    return r


def run_deploy(root, src, *args, active='active'):
    env = dict(os.environ)
    env['PATH'] = FAKEBIN + os.pathsep + env['PATH']
    env['RG2W_DEPLOY_RUN_COMMANDS'] = '1'
    env['RG2W_FAKE_LOG'] = LOG
    env['RG2W_FAKE_ACTIVE'] = active
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    r = subprocess.run([sys.executable, DEPLOY, '--root', root, '--src', src] + list(args),
                       capture_output=True, text=True, env=env, timeout=120)
    return r.returncode, r.stdout, r.stderr


def snapshot(root):
    out = {}
    for dp, _dn, fn in os.walk(root):
        for f in fn:
            p = os.path.join(dp, f)
            st = os.stat(p)
            out[os.path.relpath(p, root)] = (st.st_mtime_ns, st.st_mode & 0o777)
    return out


def backups(root):
    d = os.path.join(root, 'var/backups/rg2w')
    return sorted(os.listdir(d)) if os.path.isdir(d) else []


PI_CONFIG = """# For more options and information see
#dtparam=i2c_arm=on
#dtparam=i2s=on
dtparam=audio=on
camera_auto_detect=1

[cm4]
otg_mode=1

[cm5]
dtoverlay=dwc2,dr_mode=host

[pi5]
dtoverlay=nospi10

[all]
"""


# ------------------------------------------------------------- unit tests

def t_config(c):
    new, added, warn = deploy.ensure_config_lines(PI_CONFIG, deploy.BOOT_CONFIG_LINES)
    c.eq(added, list(deploy.BOOT_CONFIG_LINES), 'config: the 4 lines are added (dwc2 under [cm5] does not count)')
    c.check(new.rstrip('\n').endswith('dtoverlay=dwc2,dr_mode=host'), 'config: added at the end of the [all] section')
    c.check(new.index('[all]') < new.index('\ndtparam=i2s=on'), 'config: lines after [all]')
    c.check(new.rindex('dtoverlay=dwc2,dr_mode=host') > new.index('[pi5]'),
            'config: the added dwc2 is not under [cm5]')
    new2, added2, warn2 = deploy.ensure_config_lines(new, deploy.BOOT_CONFIG_LINES)
    c.eq((new2, added2, warn2), (new, [], []), 'config: idempotent')

    # duplicates produced by an old installer
    dup = new + '\n'.join(deploy.BOOT_CONFIG_LINES) + '\n'
    new3, added3, warn3 = deploy.ensure_config_lines(dup, deploy.BOOT_CONFIG_LINES)
    c.eq(new3, new, 'config: duplicates removed')
    c.check(any('duplicate' in w for w in warn3), 'config: duplicates reported')

    # no [all] section but another one
    n4, a4, _ = deploy.ensure_config_lines('dtparam=audio=on\n[pi4]\narm_boost=1\n', deploy.BOOT_CONFIG_LINES)
    c.check('[all]\ndtparam=i2s=on' in n4 and len(a4) == 4, 'config: [all] section created')
    # no section at all
    n5, a5, _ = deploy.ensure_config_lines('dtparam=audio=on\n', deploy.BOOT_CONFIG_LINES)
    c.eq(n5.split('\n')[1:5], list(deploy.BOOT_CONFIG_LINES), 'config: without a section, appended at the end')
    # global part counts
    n6, a6, _ = deploy.ensure_config_lines('dtparam=i2s=on\n[all]\n', deploy.BOOT_CONFIG_LINES)
    c.check('dtparam=i2s=on' not in a6 and len(a6) == 3, 'config: a global line counts as present')
    # other dwc2 setting
    n7, a7, w7 = deploy.ensure_config_lines('[all]\ndtoverlay=dwc2,dr_mode=otg\n', deploy.BOOT_CONFIG_LINES)
    c.check('dtoverlay=dwc2,dr_mode=host' not in a7 and any('dwc2' in w for w in w7),
            'config: another dwc2 setting is not doubled, it is reported')
    # commented lines do not count; blank lines at end are kept after the block
    n8, a8, _ = deploy.ensure_config_lines('[all]\n#dtparam=i2s=on\n\n\n[pi5]\nx=1\n', deploy.BOOT_CONFIG_LINES)
    c.check('dtparam=i2s=on' in a8, 'config: commented line = absent')
    c.check(n8.index('dtoverlay=dwc2,dr_mode=host') < n8.index('[pi5]'), 'config: added before the next section')
    # CRLF-free output, ends with newline
    c.check(n8.endswith('\n') and '\r' not in n8, 'config: clean line ending')


def t_cmdline(c):
    base = 'console=serial0,115200 console=tty1 root=PARTUUID=abc rootwait'
    n, a, w = deploy.ensure_cmdline_tokens(base + '\n', deploy.CMDLINE_TOKENS)
    c.eq(n, base + ' isolcpus=3 rcu_nocbs=3\n', 'cmdline: tokens added on a single line')
    c.eq(a, list(deploy.CMDLINE_TOKENS), 'cmdline: tokens reported')
    n2, a2, w2 = deploy.ensure_cmdline_tokens(n, deploy.CMDLINE_TOKENS)
    c.eq((n2, a2, w2), (n, [], []), 'cmdline: idempotent')
    dup = base + ' isolcpus=3 rcu_nocbs=3 isolcpus=3 rcu_nocbs=3'
    n3, a3, w3 = deploy.ensure_cmdline_tokens(dup, deploy.CMDLINE_TOKENS)
    c.eq(n3, base + ' isolcpus=3 rcu_nocbs=3\n', 'cmdline: duplicates removed')
    c.check(any('duplicate' in x for x in w3), 'cmdline: duplicates reported')
    n4, a4, w4 = deploy.ensure_cmdline_tokens(base + ' isolcpus=2,3\n', deploy.CMDLINE_TOKENS)
    c.check('isolcpus=3' not in n4.split() and 'isolcpus=2,3' in n4.split() and a4 == ['rcu_nocbs=3'],
            'cmdline: an existing isolcpus is respected')
    c.check(any('isolcpus' in x for x in w4), 'cmdline: a different isolcpus is reported')
    n5, a5, w5 = deploy.ensure_cmdline_tokens(base + ' systemd.run=/bin/x\n', deploy.CMDLINE_TOKENS)
    c.check(any('systemd.run' in x for x in w5), 'cmdline: systemd.run reported')
    n6, _, _ = deploy.ensure_cmdline_tokens('a b\r\n', deploy.CMDLINE_TOKENS)
    c.check(n6.count('\n') == 1 and '\r' not in n6, 'cmdline: a single line, no carriage return')


def t_modes(c):
    c.eq(deploy.wanted_mode('etc/sudoers.d/guitarfx-cpu'), 0o440, 'sudoers mode')
    c.eq(deploy.wanted_mode('usr/local/bin/guitarfx-web.py'), 0o755, 'program mode')
    c.eq(deploy.wanted_mode('etc/systemd/system/guitarfx.service'), 0o644, 'service mode')
    c.check(deploy.is_data('usr/local/share/guitarfx/presets/1_clean.json'), 'preset = data')
    c.check(deploy.is_data('usr/local/share/guitarfx/plugins_ui.json'), 'plugins_ui.json = data')
    c.check(not deploy.is_data('usr/local/share/guitarfx/web/index.html'), 'index.html is not data')
    c.check(deploy.app_owned('usr/local/share/guitarfx/web') and not deploy.app_owned('usr/local/bin/x'),
            'application ownership')


# ------------------------------------------------------------- CLI tests

def t_dry_run(c):
    root, src = new_root('r_dry'), make_src()
    before = snapshot(root)
    fresh_log()
    code, out, err = run_deploy(root, src, '--dry-run', '--first-install')
    c.eq(code, 0, 'dry-run: code 0 (%s)' % err)
    c.contains(out, 'to install', 'dry-run: announces the files')
    c.contains(out, 'Dry run: nothing was modified', 'dry-run: says so')
    c.eq(snapshot(root), before, 'dry-run: no file created')
    c.eq(backups(root), [], 'dry-run: no backup')
    c.check(not any(ln.startswith(('systemctl enable', 'setcap', 'loginctl')) for ln in log_lines()),
            'dry-run: no system command that changes anything')


def t_fresh_install(c):
    root, src = new_root('r_fresh'), make_src()
    fresh_log()
    code, out, err = run_deploy(root, src, active='inactive')
    c.eq(code, 0, 'install: code 0 (%s)' % err)
    for rel in ('usr/local/bin/guitarfx-web.py', 'etc/systemd/system/guitarfx.service',
                'usr/local/share/guitarfx/presets/1_clean.json', 'home/rg2w/.config/wireplumber/wireplumber.conf.d/60.conf'):
        c.check(os.path.isfile(os.path.join(root, rel)), 'install: %s present' % rel)
    c.eq(read(os.path.join(root, 'usr/local/bin/guitarfx-web.py')), '# web v1\n', 'install: content copied')
    mode = lambda rel: stat.S_IMODE(os.stat(os.path.join(root, rel)).st_mode)  # noqa: E731
    c.eq(mode('usr/local/bin/guitarfx-web.py'), 0o755, 'install: program executable')
    c.eq(mode('etc/sudoers.d/guitarfx-test'), 0o440, 'install: sudoers 0440')
    c.eq(mode('etc/systemd/system/guitarfx.service'), 0o644, 'install: service 0644')
    c.check(not any(f.endswith('.rg2w-new') for _, _, fs in os.walk(root) for f in fs), 'install: no temporary file')
    c.check(any('visudo -c -f' in ln for ln in log_lines()), 'install: sudoers checked by visudo')
    c.check(not any(ln.startswith('systemctl restart') for ln in log_lines()), 'install: nothing to restart on a new system')
    b = backups(root)
    c.eq(len(b), 1, 'install: one backup folder')
    import json
    m = json.load(open(os.path.join(root, 'var/backups/rg2w', b[0], 'manifest.json')))
    c.check(all(not e['existed'] for e in m['entries']), 'install: manifest, everything is "new"')
    c.check(len(m['entries']) == 9 and all('sha_after' in e for e in m['entries']), 'install: complete manifest')


def t_idempotent(c):
    root, src = new_root('r_idem'), make_src()
    run_deploy(root, src)
    snap = snapshot(root)
    fresh_log()
    code, out, err = run_deploy(root, src)
    c.eq(code, 0, 'idempotence: code 0')
    c.contains(out, '9 identical', 'idempotence: everything identical')
    c.eq(snapshot(root), snap, 'idempotence: no file touched, no new backup')
    c.eq(len(backups(root)), 1, 'idempotence: no new backup folder')
    c.check(not any(ln.startswith('systemctl') for ln in log_lines()), 'idempotence: no system command')


def t_update_and_restore(c):
    root, src = new_root('r_upd'), make_src()
    run_deploy(root, src)
    # update: web changes, a brand-new file, a unit file
    write(os.path.join(src, 'usr/local/bin/guitarfx-web.py'), '# web v2\n')
    write(os.path.join(src, 'usr/local/bin/new-tool.sh'), '#!/bin/sh\n')
    write(os.path.join(src, 'etc/systemd/system/guitarfx.service'), '[Unit]\nDescription=b\n')
    fresh_log()
    code, out, err = run_deploy(root, src)
    c.eq(code, 0, 'update: code 0 (%s)' % err)
    c.contains(out, '1 to install, 2 to update', 'update: plan announced')
    c.eq(read(os.path.join(root, 'usr/local/bin/guitarfx-web.py')), '# web v2\n', 'update: new content')
    b = backups(root)
    c.eq(len(b), 2, 'update: second backup folder')
    last = os.path.join(root, 'var/backups/rg2w', b[-1])
    c.eq(read(os.path.join(last, 'files/usr/local/bin/guitarfx-web.py')), '# web v1\n', 'update: old version backed up')
    log = log_lines()
    c.check('systemctl daemon-reload' in log, 'update: daemon-reload after a service file')
    c.eq(log.count('systemctl restart guitarfx.service'), 1, 'update: guitarfx restarted once')
    c.check(not any('guitarfx-wifi' in ln and 'restart' in ln for ln in log), 'update: the WiFi is never restarted')
    # restore
    code, out, err = run_deploy(root, src, '--restore', last)
    c.eq(code, 0, 'restore: code 0 (%s)' % err)
    c.eq(read(os.path.join(root, 'usr/local/bin/guitarfx-web.py')), '# web v1\n', 'restore: old content put back')
    c.check(not os.path.exists(os.path.join(root, 'usr/local/bin/new-tool.sh')), 'restore: file created by the update removed')
    c.eq(read(os.path.join(root, 'etc/systemd/system/guitarfx.service')), '[Unit]\nDescription=a\n', 'restore: service put back')
    # restore must not delete a created file the user changed afterwards
    run_deploy(root, src)
    b2 = backups(root)[-1]
    write(os.path.join(root, 'usr/local/bin/new-tool.sh'), '#!/bin/sh\n# edited by hand\n')
    code, out, err = run_deploy(root, src, '--restore', os.path.join(root, 'var/backups/rg2w', b2))
    c.check(os.path.exists(os.path.join(root, 'usr/local/bin/new-tool.sh')) and 'kept' in out,
            'restore: a file modified since is not removed')
    # restore dry-run changes nothing
    snap = snapshot(root)
    run_deploy(root, src, '--dry-run', '--restore', last)
    c.eq(snapshot(root), snap, 'restore as a dry run: nothing changes')
    code, out, err = run_deploy(root, src, '--restore', os.path.join(TMP, 'nope'))
    c.check(code == 1 and 'manifest' in err, 'restore: invalid folder refused')


def t_no_restart(c):
    root, src = new_root('r_norestart'), make_src()
    run_deploy(root, src)
    write(os.path.join(src, 'usr/local/bin/guitarfx-web.py'), '# web v2\n')
    fresh_log()
    code, out, err = run_deploy(root, src, '--no-restart')
    c.check(not any('restart' in ln for ln in log_lines()) and 'whenever you like' in out.lower(), '--no-restart respected')
    write(os.path.join(src, 'usr/local/bin/guitarfx-web.py'), '# web v3\n')
    fresh_log()
    run_deploy(root, src, active='inactive')
    c.check(not any('restart' in ln for ln in log_lines()), 'inactive service: no restart')
    # wifi file only: no restart of anything, and the user is told
    write(os.path.join(src, 'usr/local/bin/guitarfx-wifi.py'), '# wifi v2\n')
    fresh_log()
    code, out, err = run_deploy(root, src)
    c.check(not any('restart' in ln for ln in log_lines()), 'WiFi file modified alone: no restart')
    c.contains(out, 'restart guitarfx-wifi', 'WiFi modified: the manual command is given')


def t_data_kept(c):
    root, src = new_root('r_data'), make_src()
    run_deploy(root, src)
    mine = os.path.join(root, 'usr/local/share/guitarfx/presets/1_clean.json')
    write(mine, '{"name": "My clean", "v": 99}\n')
    write(os.path.join(root, 'usr/local/share/guitarfx/plugins_ui.json'), '{"mine": true}\n')
    write(os.path.join(src, 'usr/local/share/guitarfx/presets/1_clean.json'), '{"name": "Clean", "v": 2}\n')
    write(os.path.join(src, 'usr/local/share/guitarfx/plugins_ui.json'), '{"v": 2}\n')
    code, out, err = run_deploy(root, src)
    c.eq(read(mine), '{"name": "My clean", "v": 99}\n', 'data: personal preset kept')
    c.eq(read(os.path.join(root, 'usr/local/share/guitarfx/plugins_ui.json')), '{"mine": true}\n', 'data: plugins_ui.json kept')
    c.contains(out, '2 kept', 'data: announced')
    code, out, err = run_deploy(root, src, '--force-data')
    c.eq(read(mine), '{"name": "Clean", "v": 2}\n', '--force-data overwrites')
    b = os.path.join(root, 'var/backups/rg2w', backups(root)[-1], 'files/usr/local/share/guitarfx/presets/1_clean.json')
    c.eq(read(b), '{"name": "My clean", "v": 99}\n', '--force-data: the old version is backed up')
    # a data file that does not exist yet is installed
    write(os.path.join(src, 'usr/local/share/guitarfx/presets/2_chorus.json'), '{"name": "Chorus"}\n')
    run_deploy(root, src)
    c.check(os.path.isfile(os.path.join(root, 'usr/local/share/guitarfx/presets/2_chorus.json')), 'data: a new preset is installed')


def t_bad_sudoers(c):
    root, src = new_root('r_sudo'), make_src()
    write(os.path.join(src, 'etc/sudoers.d/guitarfx-bad'), 'BAD LINE\n')
    code, out, err = run_deploy(root, src)
    c.eq(code, 1, 'invalid sudoers: failure')
    c.contains(err, 'sudoers', 'invalid sudoers: message')
    c.check(not os.path.exists(os.path.join(root, 'usr')) and not os.path.exists(os.path.join(root, 'etc')),
            'invalid sudoers: nothing was copied')
    # a sudoers file that is unchanged is not re-checked nor refused
    os.remove(os.path.join(src, 'etc/sudoers.d/guitarfx-bad'))
    code, out, err = run_deploy(root, src)
    c.eq(code, 0, 'sudoers fixed: installation')


def t_mode_drift(c):
    root, src = new_root('r_mode'), make_src()
    run_deploy(root, src)
    p = os.path.join(root, 'usr/local/bin/guitarfx-web.py')
    os.chmod(p, 0o600)
    code, out, err = run_deploy(root, src)
    c.contains(out, 'permissions to fix', 'permissions: drift announced')
    c.eq(stat.S_IMODE(os.stat(p).st_mode), 0o755, 'permissions: fixed')
    c.eq(read(p), '# web v1\n', 'permissions: content intact')


def prepare_boot(root):
    write(os.path.join(root, 'boot/firmware/config.txt'), PI_CONFIG)
    write(os.path.join(root, 'boot/firmware/cmdline.txt'),
          'console=serial0,115200 console=tty1 root=PARTUUID=abc rootwait ds=nocloud;i=x\n')


def t_first_install(c):
    root, src = new_root('r_first'), make_src()
    prepare_boot(root)
    fresh_log()
    code, out, err = run_deploy(root, src, '--first-install')
    c.eq(code, 0, 'first install: code 0 (%s)' % err)
    cfg = read(os.path.join(root, 'boot/firmware/config.txt'))
    for line in deploy.BOOT_CONFIG_LINES:
        c.check(line in cfg.split('\n'), 'config.txt : %s' % line)
    cmd = read(os.path.join(root, 'boot/firmware/cmdline.txt'))
    c.check(cmd.count('\n') == 1 and 'isolcpus=3' in cmd.split() and 'rcu_nocbs=3' in cmd.split() and 'ds=nocloud;i=x' in cmd,
            'cmdline.txt: one line, tokens added, the rest intact')
    wifi = read(os.path.join(root, 'boot/firmware/wifi.txt'))
    pw = [ln.split('=', 1)[1] for ln in wifi.split('\n') if ln.startswith('AP_PASSWORD=')]
    c.check(len(pw) == 1 and len(pw[0]) >= 12 and pw[0] != 'rg2w-guitar', 'wifi.txt: random access point password')
    c.contains(out, pw[0] if pw else '?', 'wifi.txt: password shown to the user')
    log = log_lines()
    py = os.path.realpath(shutil.which('python3'))
    c.check(any(ln == 'setcap cap_net_bind_service=+ep ' + py for ln in log), 'setcap on python3')
    c.check('loginctl enable-linger rg2w' in log, 'enable-linger')
    for unit in ('guitarfx.service', 'guitarfx-wifi.service', 'upower.service'):
        c.check('systemctl enable ' + unit in log, 'enable ' + unit)
    c.check(not any(ln.startswith('systemctl restart') or ln.startswith('systemctl start') for ln in log),
            'first install: no service started')
    c.contains(out, 'sudo reboot', 'first install: asks for a reboot')
    # backups of edited boot files exist and the whole thing can be undone
    b = backups(root)
    last = os.path.join(root, 'var/backups/rg2w', b[-1])
    c.check(os.path.isfile(os.path.join(last, 'files/boot/firmware/config.txt')), 'config.txt backed up')
    code, out2, err2 = run_deploy(root, src, '--restore', last)
    c.eq(code, 0, 'first install: restore')
    c.eq(read(os.path.join(root, 'boot/firmware/config.txt')), PI_CONFIG, 'restore: original config.txt')
    c.check(not os.path.exists(os.path.join(root, 'boot/firmware/wifi.txt')), 'restore: wifi.txt created by the script removed')
    # second run: nothing changes any more
    run_deploy(root, src, '--first-install')
    snap = snapshot(root)
    n = len(backups(root))
    code, out, err = run_deploy(root, src, '--first-install')
    c.eq(snapshot(root), snap, 'first install replayed: no file modified')
    c.eq(len(backups(root)), n, 'first install replayed: no new backup')


def t_existing_wifi_kept(c):
    root, src = new_root('r_wifi'), make_src()
    prepare_boot(root)
    write(os.path.join(root, 'boot/firmware/wifi.txt'), 'SSID=Home\nPASSWORD=secret123\n')
    run_deploy(root, src, '--first-install')
    c.eq(read(os.path.join(root, 'boot/firmware/wifi.txt')), 'SSID=Home\nPASSWORD=secret123\n', 'existing wifi.txt intact')
    # missing boot files: no crash, the user is told
    root2 = new_root('r_noboot')
    code, out, err = run_deploy(root2, src, '--first-install')
    c.eq(code, 0, 'without boot files: no failure')
    c.contains(out, 'config.txt missing', 'without boot files: reported')


def t_terminal_password(c):
    root, src = new_root('r_term'), make_src()
    p = os.path.join(root, 'etc/guitarfx/terminal_password')
    code, out, err = run_deploy(root, src, '--random-terminal-password')
    c.eq(code, 0, 'terminal: random password (%s)' % err)
    c.check(os.path.isfile(p) and stat.S_IMODE(os.stat(p).st_mode) == 0o600, 'terminal: file is 0600')
    pw = read(p).strip()
    c.check(len(pw) >= 16, 'terminal: password long enough')
    c.contains(out, pw, 'terminal: shown once')
    # a second one differs
    run_deploy(root, src, '--random-terminal-password')
    c.check(read(p).strip() != pw, 'terminal: each draw is different')
    code, out, err = run_deploy(root, src, '--disable-terminal')
    c.check(code == 0 and not os.path.exists(p), 'terminal: disabled = file removed')
    code, out, err = run_deploy(root, src, '--disable-terminal')
    c.eq(code, 0, 'terminal: disabling twice is not a problem')
    code, out, err = run_deploy(root, src, '--random-terminal-password', '--disable-terminal')
    c.eq(code, 2, 'terminal: incompatible options refused')
    # dry-run does not write
    run_deploy(root, src, '--dry-run', '--random-terminal-password')
    c.check(not os.path.exists(p), 'terminal: dry run writes nothing')
    # set (interactive) with a fake getpass
    import getpass as gp
    answers = iter(['abc', 'abc'])
    orig = gp.getpass
    gp.getpass = lambda prompt='': next(answers)
    try:
        args = deploy.parse_args(['--root', root, '--src', src, '--set-terminal-password'])
        d = deploy.Deployer(args)
        raised = False
        try:
            d.terminal_password()
        except deploy.DeployError:
            raised = True
        c.check(raised, 'terminal: password too short refused')
        answers = iter(['abcd', 'abcd'])
        gp.getpass = lambda prompt='': next(answers)
        d.terminal_password()
        c.eq(read(p), 'abcd\n', 'terminal: a 4-character password is accepted')
        answers = iter(['a good password', 'a good password'])
        gp.getpass = lambda prompt='': next(answers)
        d = deploy.Deployer(args)
        d.terminal_password()
        c.eq(read(p), 'a good password\n', 'terminal: chosen password saved')
        answers = iter(['first password', 'other password'])
        gp.getpass = lambda prompt='': next(answers)
        d = deploy.Deployer(args)
        raised = False
        try:
            d.terminal_password()
        except deploy.DeployError:
            raised = True
        c.check(raised and read(p) == 'a good password\n', 'terminal: different confirmation refused, old password kept')
    finally:
        gp.getpass = orig


def t_refusals(c):
    empty = os.path.join(TMP, 'empty_src')
    os.makedirs(empty, exist_ok=True)
    if deploy.is_raspberry_pi():
        return          # on a real Pi: never run a refusal test against /
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    r = subprocess.run([sys.executable, DEPLOY, '--src', empty], capture_output=True, text=True, env=env, timeout=60)
    c.check(r.returncode == 1 and 'Raspberry Pi' in r.stderr, 'refusal: system that is not a Raspberry Pi')
    r = subprocess.run([sys.executable, DEPLOY, '--src', os.path.join(TMP, 'absent'), '--dry-run'],
                       capture_output=True, text=True, env=env, timeout=60)
    c.check(r.returncode == 1 and 'src' in r.stderr, 'refusal: missing src folder')
    code, out, err = run_deploy(new_root('r_x'), make_src(), '--restore', '/')
    c.eq(code, 1, 'refusal: --restore / without a manifest')


def t_real_tree(c):
    """The real src/ of the repository installs cleanly, completely, and twice."""
    src = os.path.join(REPO, 'src')
    if not os.path.isdir(src):
        return
    root = new_root('r_real')
    prepare_boot(root)
    code, out, err = run_deploy(root, src, '--first-install', '--src', src)
    c.eq(code, 0, 'real repository: installation (%s)' % err)
    files = []
    for dp, _dn, fn in os.walk(src):
        files += [os.path.relpath(os.path.join(dp, f), src) for f in fn if f != '.gitkeep']
    missing = [f for f in files if not os.path.isfile(os.path.join(root, f))]
    c.eq(missing, [], 'real repository: every file of src/ is installed')
    bad_mode = [f for f in files if stat.S_IMODE(os.stat(os.path.join(root, f)).st_mode) != deploy.wanted_mode(f)]
    c.eq(bad_mode, [], 'real repository: correct permissions')
    snap = snapshot(root)
    code, out, err = run_deploy(root, src, '--first-install', '--src', src)
    c.eq(snapshot(root), snap, 'real repository: second pass has no effect')
    for f in files:
        if f.endswith('.py') and f.startswith('usr/local/bin/'):
            r = subprocess.run([sys.executable, '-c', 'import ast,sys; ast.parse(open(sys.argv[1]).read())', os.path.join(root, f)])
            c.eq(r.returncode, 0, 'real repository: %s is valid Python' % f)
    for f in files:
        if f.endswith('.sh'):
            r = subprocess.run(['bash', '-n', os.path.join(root, f)], capture_output=True)
            c.eq(r.returncode, 0, 'real repository: %s: bash syntax' % f)


def main():
    c = Checker('deployment')
    try:
        for fn in (t_config, t_cmdline, t_modes, t_dry_run, t_fresh_install, t_idempotent,
                   t_update_and_restore, t_no_restart, t_data_kept, t_bad_sudoers, t_mode_drift,
                   t_first_install, t_existing_wifi_kept, t_terminal_password, t_refusals, t_real_tree):
            c.run(fn)
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    c.done()


if __name__ == '__main__':
    main()
