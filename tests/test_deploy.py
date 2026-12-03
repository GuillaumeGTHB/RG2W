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
    c.eq(added, list(deploy.BOOT_CONFIG_LINES), 'config : les 4 lignes sont ajoutées (dwc2 de [cm5] ne compte pas)')
    c.check(new.rstrip('\n').endswith('dtoverlay=dwc2,dr_mode=host'), 'config : ajout à la fin de la section [all]')
    c.check(new.index('[all]') < new.index('\ndtparam=i2s=on'), 'config : lignes après [all]')
    c.check(new.rindex('dtoverlay=dwc2,dr_mode=host') > new.index('[pi5]'),
            'config : le dwc2 ajouté n\'est pas dans [cm5]')
    new2, added2, warn2 = deploy.ensure_config_lines(new, deploy.BOOT_CONFIG_LINES)
    c.eq((new2, added2, warn2), (new, [], []), 'config : idempotent')

    # duplicates produced by an old installer
    dup = new + '\n'.join(deploy.BOOT_CONFIG_LINES) + '\n'
    new3, added3, warn3 = deploy.ensure_config_lines(dup, deploy.BOOT_CONFIG_LINES)
    c.eq(new3, new, 'config : doublons supprimés')
    c.check(any('double' in w for w in warn3), 'config : doublons signalés')

    # no [all] section but another one
    n4, a4, _ = deploy.ensure_config_lines('dtparam=audio=on\n[pi4]\narm_boost=1\n', deploy.BOOT_CONFIG_LINES)
    c.check('[all]\ndtparam=i2s=on' in n4 and len(a4) == 4, 'config : section [all] créée')
    # no section at all
    n5, a5, _ = deploy.ensure_config_lines('dtparam=audio=on\n', deploy.BOOT_CONFIG_LINES)
    c.eq(n5.split('\n')[1:5], list(deploy.BOOT_CONFIG_LINES), 'config : sans section, ajout à la fin')
    # global part counts
    n6, a6, _ = deploy.ensure_config_lines('dtparam=i2s=on\n[all]\n', deploy.BOOT_CONFIG_LINES)
    c.check('dtparam=i2s=on' not in a6 and len(a6) == 3, 'config : une ligne globale compte comme présente')
    # other dwc2 setting
    n7, a7, w7 = deploy.ensure_config_lines('[all]\ndtoverlay=dwc2,dr_mode=otg\n', deploy.BOOT_CONFIG_LINES)
    c.check('dtoverlay=dwc2,dr_mode=host' not in a7 and any('dwc2' in w for w in w7),
            'config : un autre réglage dwc2 n\'est pas doublé, il est signalé')
    # commented lines do not count; blank lines at end are kept after the block
    n8, a8, _ = deploy.ensure_config_lines('[all]\n#dtparam=i2s=on\n\n\n[pi5]\nx=1\n', deploy.BOOT_CONFIG_LINES)
    c.check('dtparam=i2s=on' in a8, 'config : ligne commentée = absente')
    c.check(n8.index('dtoverlay=dwc2,dr_mode=host') < n8.index('[pi5]'), 'config : ajout avant la section suivante')
    # CRLF-free output, ends with newline
    c.check(n8.endswith('\n') and '\r' not in n8, 'config : fin de ligne propre')


def t_cmdline(c):
    base = 'console=serial0,115200 console=tty1 root=PARTUUID=abc rootwait'
    n, a, w = deploy.ensure_cmdline_tokens(base + '\n', deploy.CMDLINE_TOKENS)
    c.eq(n, base + ' isolcpus=3 rcu_nocbs=3\n', 'cmdline : jetons ajoutés sur une seule ligne')
    c.eq(a, list(deploy.CMDLINE_TOKENS), 'cmdline : jetons signalés')
    n2, a2, w2 = deploy.ensure_cmdline_tokens(n, deploy.CMDLINE_TOKENS)
    c.eq((n2, a2, w2), (n, [], []), 'cmdline : idempotent')
    dup = base + ' isolcpus=3 rcu_nocbs=3 isolcpus=3 rcu_nocbs=3'
    n3, a3, w3 = deploy.ensure_cmdline_tokens(dup, deploy.CMDLINE_TOKENS)
    c.eq(n3, base + ' isolcpus=3 rcu_nocbs=3\n', 'cmdline : doublons supprimés')
    c.check(any('double' in x for x in w3), 'cmdline : doublons signalés')
    n4, a4, w4 = deploy.ensure_cmdline_tokens(base + ' isolcpus=2,3\n', deploy.CMDLINE_TOKENS)
    c.check('isolcpus=3' not in n4.split() and 'isolcpus=2,3' in n4.split() and a4 == ['rcu_nocbs=3'],
            'cmdline : un isolcpus existant est respecté')
    c.check(any('isolcpus' in x for x in w4), 'cmdline : isolcpus différent signalé')
    n5, a5, w5 = deploy.ensure_cmdline_tokens(base + ' systemd.run=/bin/x\n', deploy.CMDLINE_TOKENS)
    c.check(any('systemd.run' in x for x in w5), 'cmdline : systemd.run signalé')
    n6, _, _ = deploy.ensure_cmdline_tokens('a b\r\n', deploy.CMDLINE_TOKENS)
    c.check(n6.count('\n') == 1 and '\r' not in n6, 'cmdline : une seule ligne, sans retour chariot')


def t_modes(c):
    c.eq(deploy.wanted_mode('etc/sudoers.d/guitarfx-cpu'), 0o440, 'mode sudoers')
    c.eq(deploy.wanted_mode('usr/local/bin/guitarfx-web.py'), 0o755, 'mode programme')
    c.eq(deploy.wanted_mode('etc/systemd/system/guitarfx.service'), 0o644, 'mode service')
    c.check(deploy.is_data('usr/local/share/guitarfx/presets/1_clean.json'), 'preset = donnée')
    c.check(deploy.is_data('usr/local/share/guitarfx/plugins_ui.json'), 'plugins_ui.json = donnée')
    c.check(not deploy.is_data('usr/local/share/guitarfx/web/index.html'), 'index.html n\'est pas une donnée')
    c.check(deploy.app_owned('usr/local/share/guitarfx/web') and not deploy.app_owned('usr/local/bin/x'),
            'propriétaire applicatif')


# ------------------------------------------------------------- CLI tests

def t_dry_run(c):
    root, src = new_root('r_dry'), make_src()
    before = snapshot(root)
    fresh_log()
    code, out, err = run_deploy(root, src, '--dry-run', '--first-install')
    c.eq(code, 0, 'dry-run : code 0 (%s)' % err)
    c.contains(out, 'à installer', 'dry-run : annonce les fichiers')
    c.contains(out, 'Simulation : rien n\'a été modifié', 'dry-run : le dit')
    c.eq(snapshot(root), before, 'dry-run : aucun fichier créé')
    c.eq(backups(root), [], 'dry-run : pas de sauvegarde')
    c.check(not any(ln.startswith(('systemctl enable', 'setcap', 'loginctl')) for ln in log_lines()),
            'dry-run : aucune commande système modifiante')


def t_fresh_install(c):
    root, src = new_root('r_fresh'), make_src()
    fresh_log()
    code, out, err = run_deploy(root, src, active='inactive')
    c.eq(code, 0, 'install : code 0 (%s)' % err)
    for rel in ('usr/local/bin/guitarfx-web.py', 'etc/systemd/system/guitarfx.service',
                'usr/local/share/guitarfx/presets/1_clean.json', 'home/rg2w/.config/wireplumber/wireplumber.conf.d/60.conf'):
        c.check(os.path.isfile(os.path.join(root, rel)), 'install : %s présent' % rel)
    c.eq(read(os.path.join(root, 'usr/local/bin/guitarfx-web.py')), '# web v1\n', 'install : contenu copié')
    mode = lambda rel: stat.S_IMODE(os.stat(os.path.join(root, rel)).st_mode)  # noqa: E731
    c.eq(mode('usr/local/bin/guitarfx-web.py'), 0o755, 'install : programme exécutable')
    c.eq(mode('etc/sudoers.d/guitarfx-test'), 0o440, 'install : sudoers en 0440')
    c.eq(mode('etc/systemd/system/guitarfx.service'), 0o644, 'install : service en 0644')
    c.check(not any(f.endswith('.rg2w-new') for _, _, fs in os.walk(root) for f in fs), 'install : pas de fichier temporaire')
    c.check(any('visudo -c -f' in ln for ln in log_lines()), 'install : sudoers vérifié par visudo')
    c.check(not any(ln.startswith('systemctl restart') for ln in log_lines()), 'install : rien à redémarrer sur un système neuf')
    b = backups(root)
    c.eq(len(b), 1, 'install : un dossier de sauvegarde')
    import json
    m = json.load(open(os.path.join(root, 'var/backups/rg2w', b[0], 'manifest.json')))
    c.check(all(not e['existed'] for e in m['entries']), 'install : manifeste, tout est « nouveau »')
    c.check(len(m['entries']) == 9 and all('sha_after' in e for e in m['entries']), 'install : manifeste complet')


def t_idempotent(c):
    root, src = new_root('r_idem'), make_src()
    run_deploy(root, src)
    snap = snapshot(root)
    fresh_log()
    code, out, err = run_deploy(root, src)
    c.eq(code, 0, 'idempotence : code 0')
    c.contains(out, '9 identiques', 'idempotence : tout identique')
    c.eq(snapshot(root), snap, 'idempotence : aucun fichier touché, aucune nouvelle sauvegarde')
    c.eq(len(backups(root)), 1, 'idempotence : pas de nouveau dossier de sauvegarde')
    c.check(not any(ln.startswith('systemctl') for ln in log_lines()), 'idempotence : aucune commande système')


def t_update_and_restore(c):
    root, src = new_root('r_upd'), make_src()
    run_deploy(root, src)
    # update: web changes, a brand-new file, a unit file
    write(os.path.join(src, 'usr/local/bin/guitarfx-web.py'), '# web v2\n')
    write(os.path.join(src, 'usr/local/bin/new-tool.sh'), '#!/bin/sh\n')
    write(os.path.join(src, 'etc/systemd/system/guitarfx.service'), '[Unit]\nDescription=b\n')
    fresh_log()
    code, out, err = run_deploy(root, src)
    c.eq(code, 0, 'mise à jour : code 0 (%s)' % err)
    c.contains(out, '1 à installer, 2 à mettre à jour', 'mise à jour : plan annoncé')
    c.eq(read(os.path.join(root, 'usr/local/bin/guitarfx-web.py')), '# web v2\n', 'mise à jour : nouveau contenu')
    b = backups(root)
    c.eq(len(b), 2, 'mise à jour : deuxième dossier de sauvegarde')
    last = os.path.join(root, 'var/backups/rg2w', b[-1])
    c.eq(read(os.path.join(last, 'files/usr/local/bin/guitarfx-web.py')), '# web v1\n', 'mise à jour : ancienne version sauvegardée')
    log = log_lines()
    c.check('systemctl daemon-reload' in log, 'mise à jour : daemon-reload après un fichier de service')
    c.eq(log.count('systemctl restart guitarfx.service'), 1, 'mise à jour : guitarfx redémarré une fois')
    c.check(not any('guitarfx-wifi' in ln and 'restart' in ln for ln in log), 'mise à jour : jamais de redémarrage du WiFi')
    # restore
    code, out, err = run_deploy(root, src, '--restore', last)
    c.eq(code, 0, 'restauration : code 0 (%s)' % err)
    c.eq(read(os.path.join(root, 'usr/local/bin/guitarfx-web.py')), '# web v1\n', 'restauration : ancien contenu remis')
    c.check(not os.path.exists(os.path.join(root, 'usr/local/bin/new-tool.sh')), 'restauration : fichier créé par la mise à jour supprimé')
    c.eq(read(os.path.join(root, 'etc/systemd/system/guitarfx.service')), '[Unit]\nDescription=a\n', 'restauration : service remis')
    # restore must not delete a created file the user changed afterwards
    run_deploy(root, src)
    b2 = backups(root)[-1]
    write(os.path.join(root, 'usr/local/bin/new-tool.sh'), '#!/bin/sh\n# edited by hand\n')
    code, out, err = run_deploy(root, src, '--restore', os.path.join(root, 'var/backups/rg2w', b2))
    c.check(os.path.exists(os.path.join(root, 'usr/local/bin/new-tool.sh')) and 'conservé' in out,
            'restauration : un fichier modifié depuis n\'est pas supprimé')
    # restore dry-run changes nothing
    snap = snapshot(root)
    run_deploy(root, src, '--dry-run', '--restore', last)
    c.eq(snapshot(root), snap, 'restauration en simulation : rien ne change')
    code, out, err = run_deploy(root, src, '--restore', os.path.join(TMP, 'nope'))
    c.check(code == 1 and 'manifest' in err, 'restauration : dossier invalide refusé')


def t_no_restart(c):
    root, src = new_root('r_norestart'), make_src()
    run_deploy(root, src)
    write(os.path.join(src, 'usr/local/bin/guitarfx-web.py'), '# web v2\n')
    fresh_log()
    code, out, err = run_deploy(root, src, '--no-restart')
    c.check(not any('restart' in ln for ln in log_lines()) and 'redémarrez' in out.lower(), '--no-restart respecté')
    write(os.path.join(src, 'usr/local/bin/guitarfx-web.py'), '# web v3\n')
    fresh_log()
    run_deploy(root, src, active='inactive')
    c.check(not any('restart' in ln for ln in log_lines()), 'service inactif : pas de redémarrage')
    # wifi file only: no restart of anything, and the user is told
    write(os.path.join(src, 'usr/local/bin/guitarfx-wifi.py'), '# wifi v2\n')
    fresh_log()
    code, out, err = run_deploy(root, src)
    c.check(not any('restart' in ln for ln in log_lines()), 'WiFi modifié seul : aucun redémarrage')
    c.contains(out, 'restart guitarfx-wifi', 'WiFi modifié : la commande manuelle est indiquée')


def t_data_kept(c):
    root, src = new_root('r_data'), make_src()
    run_deploy(root, src)
    mine = os.path.join(root, 'usr/local/share/guitarfx/presets/1_clean.json')
    write(mine, '{"name": "Mon clean", "v": 99}\n')
    write(os.path.join(root, 'usr/local/share/guitarfx/plugins_ui.json'), '{"mine": true}\n')
    write(os.path.join(src, 'usr/local/share/guitarfx/presets/1_clean.json'), '{"name": "Clean", "v": 2}\n')
    write(os.path.join(src, 'usr/local/share/guitarfx/plugins_ui.json'), '{"v": 2}\n')
    code, out, err = run_deploy(root, src)
    c.eq(read(mine), '{"name": "Mon clean", "v": 99}\n', 'données : preset personnel conservé')
    c.eq(read(os.path.join(root, 'usr/local/share/guitarfx/plugins_ui.json')), '{"mine": true}\n', 'données : plugins_ui.json conservé')
    c.contains(out, '2 conservés', 'données : annoncé')
    code, out, err = run_deploy(root, src, '--force-data')
    c.eq(read(mine), '{"name": "Clean", "v": 2}\n', '--force-data écrase')
    b = os.path.join(root, 'var/backups/rg2w', backups(root)[-1], 'files/usr/local/share/guitarfx/presets/1_clean.json')
    c.eq(read(b), '{"name": "Mon clean", "v": 99}\n', '--force-data : l\'ancienne version est sauvegardée')
    # a data file that does not exist yet is installed
    write(os.path.join(src, 'usr/local/share/guitarfx/presets/2_chorus.json'), '{"name": "Chorus"}\n')
    run_deploy(root, src)
    c.check(os.path.isfile(os.path.join(root, 'usr/local/share/guitarfx/presets/2_chorus.json')), 'données : un nouveau preset est installé')


def t_bad_sudoers(c):
    root, src = new_root('r_sudo'), make_src()
    write(os.path.join(src, 'etc/sudoers.d/guitarfx-bad'), 'BAD LINE\n')
    code, out, err = run_deploy(root, src)
    c.eq(code, 1, 'sudoers invalide : échec')
    c.contains(err, 'sudoers', 'sudoers invalide : message')
    c.check(not os.path.exists(os.path.join(root, 'usr')) and not os.path.exists(os.path.join(root, 'etc')),
            'sudoers invalide : rien n\'a été copié')
    # a sudoers file that is unchanged is not re-checked nor refused
    os.remove(os.path.join(src, 'etc/sudoers.d/guitarfx-bad'))
    code, out, err = run_deploy(root, src)
    c.eq(code, 0, 'sudoers corrigé : installation')


def t_mode_drift(c):
    root, src = new_root('r_mode'), make_src()
    run_deploy(root, src)
    p = os.path.join(root, 'usr/local/bin/guitarfx-web.py')
    os.chmod(p, 0o600)
    code, out, err = run_deploy(root, src)
    c.contains(out, 'droits à corriger', 'droits : dérive annoncée')
    c.eq(stat.S_IMODE(os.stat(p).st_mode), 0o755, 'droits : corrigés')
    c.eq(read(p), '# web v1\n', 'droits : contenu intact')


def prepare_boot(root):
    write(os.path.join(root, 'boot/firmware/config.txt'), PI_CONFIG)
    write(os.path.join(root, 'boot/firmware/cmdline.txt'),
          'console=serial0,115200 console=tty1 root=PARTUUID=abc rootwait ds=nocloud;i=x\n')


def t_first_install(c):
    root, src = new_root('r_first'), make_src()
    prepare_boot(root)
    fresh_log()
    code, out, err = run_deploy(root, src, '--first-install')
    c.eq(code, 0, 'première installation : code 0 (%s)' % err)
    cfg = read(os.path.join(root, 'boot/firmware/config.txt'))
    for line in deploy.BOOT_CONFIG_LINES:
        c.check(line in cfg.split('\n'), 'config.txt : %s' % line)
    cmd = read(os.path.join(root, 'boot/firmware/cmdline.txt'))
    c.check(cmd.count('\n') == 1 and 'isolcpus=3' in cmd.split() and 'rcu_nocbs=3' in cmd.split() and 'ds=nocloud;i=x' in cmd,
            'cmdline.txt : une ligne, jetons ajoutés, reste intact')
    wifi = read(os.path.join(root, 'boot/firmware/wifi.txt'))
    pw = [ln.split('=', 1)[1] for ln in wifi.split('\n') if ln.startswith('AP_PASSWORD=')]
    c.check(len(pw) == 1 and len(pw[0]) >= 12 and pw[0] != 'rg2w-guitar', 'wifi.txt : mot de passe de point d\'accès aléatoire')
    c.contains(out, pw[0] if pw else '?', 'wifi.txt : mot de passe indiqué à l\'utilisateur')
    log = log_lines()
    py = os.path.realpath(shutil.which('python3'))
    c.check(any(ln == 'setcap cap_net_bind_service=+ep ' + py for ln in log), 'setcap sur python3')
    c.check('loginctl enable-linger rg2w' in log, 'enable-linger')
    for unit in ('guitarfx.service', 'guitarfx-wifi.service', 'upower.service'):
        c.check('systemctl enable ' + unit in log, 'enable ' + unit)
    c.check(not any(ln.startswith('systemctl restart') or ln.startswith('systemctl start') for ln in log),
            'première installation : aucun démarrage de service')
    c.contains(out, 'sudo reboot', 'première installation : invite à redémarrer')
    # backups of edited boot files exist and the whole thing can be undone
    b = backups(root)
    last = os.path.join(root, 'var/backups/rg2w', b[-1])
    c.check(os.path.isfile(os.path.join(last, 'files/boot/firmware/config.txt')), 'config.txt sauvegardé')
    code, out2, err2 = run_deploy(root, src, '--restore', last)
    c.eq(code, 0, 'première installation : restauration')
    c.eq(read(os.path.join(root, 'boot/firmware/config.txt')), PI_CONFIG, 'restauration : config.txt d\'origine')
    c.check(not os.path.exists(os.path.join(root, 'boot/firmware/wifi.txt')), 'restauration : wifi.txt créé par le script supprimé')
    # second run: nothing changes any more
    run_deploy(root, src, '--first-install')
    snap = snapshot(root)
    n = len(backups(root))
    code, out, err = run_deploy(root, src, '--first-install')
    c.eq(snapshot(root), snap, 'première installation rejouée : aucun fichier modifié')
    c.eq(len(backups(root)), n, 'première installation rejouée : pas de nouvelle sauvegarde')


def t_existing_wifi_kept(c):
    root, src = new_root('r_wifi'), make_src()
    prepare_boot(root)
    write(os.path.join(root, 'boot/firmware/wifi.txt'), 'SSID=Maison\nPASSWORD=secret123\n')
    run_deploy(root, src, '--first-install')
    c.eq(read(os.path.join(root, 'boot/firmware/wifi.txt')), 'SSID=Maison\nPASSWORD=secret123\n', 'wifi.txt existant intact')
    # missing boot files: no crash, the user is told
    root2 = new_root('r_noboot')
    code, out, err = run_deploy(root2, src, '--first-install')
    c.eq(code, 0, 'sans fichiers de démarrage : pas d\'échec')
    c.contains(out, 'config.txt absent', 'sans fichiers de démarrage : signalé')


def t_terminal_password(c):
    root, src = new_root('r_term'), make_src()
    p = os.path.join(root, 'etc/guitarfx/terminal_password')
    code, out, err = run_deploy(root, src, '--random-terminal-password')
    c.eq(code, 0, 'terminal : mot de passe aléatoire (%s)' % err)
    c.check(os.path.isfile(p) and stat.S_IMODE(os.stat(p).st_mode) == 0o600, 'terminal : fichier en 0600')
    pw = read(p).strip()
    c.check(len(pw) >= 16, 'terminal : mot de passe assez long')
    c.contains(out, pw, 'terminal : affiché une fois')
    # a second one differs
    run_deploy(root, src, '--random-terminal-password')
    c.check(read(p).strip() != pw, 'terminal : chaque tirage est différent')
    code, out, err = run_deploy(root, src, '--disable-terminal')
    c.check(code == 0 and not os.path.exists(p), 'terminal : désactivé = fichier supprimé')
    code, out, err = run_deploy(root, src, '--disable-terminal')
    c.eq(code, 0, 'terminal : désactiver deux fois ne pose pas de problème')
    code, out, err = run_deploy(root, src, '--random-terminal-password', '--disable-terminal')
    c.eq(code, 2, 'terminal : options incompatibles refusées')
    # dry-run does not write
    run_deploy(root, src, '--dry-run', '--random-terminal-password')
    c.check(not os.path.exists(p), 'terminal : simulation sans écriture')
    # set (interactive) with a fake getpass
    import getpass as gp
    answers = iter(['court', 'court'])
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
        c.check(raised, 'terminal : mot de passe trop court refusé')
        answers = iter(['un bon mot de passe', 'un bon mot de passe'])
        gp.getpass = lambda prompt='': next(answers)
        d = deploy.Deployer(args)
        d.terminal_password()
        c.eq(read(p), 'un bon mot de passe\n', 'terminal : mot de passe choisi enregistré')
        answers = iter(['premier mot de passe', 'autre mot de passe'])
        gp.getpass = lambda prompt='': next(answers)
        d = deploy.Deployer(args)
        raised = False
        try:
            d.terminal_password()
        except deploy.DeployError:
            raised = True
        c.check(raised and read(p) == 'un bon mot de passe\n', 'terminal : confirmation différente refusée, ancien mot de passe gardé')
    finally:
        gp.getpass = orig


def t_refusals(c):
    empty = os.path.join(TMP, 'empty_src')
    os.makedirs(empty, exist_ok=True)
    if deploy.is_raspberry_pi():
        return          # on a real Pi: never run a refusal test against /
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    r = subprocess.run([sys.executable, DEPLOY, '--src', empty], capture_output=True, text=True, env=env, timeout=60)
    c.check(r.returncode == 1 and 'Raspberry Pi' in r.stderr, 'refus : système qui n\'est pas un Raspberry Pi')
    r = subprocess.run([sys.executable, DEPLOY, '--src', os.path.join(TMP, 'absent'), '--dry-run'],
                       capture_output=True, text=True, env=env, timeout=60)
    c.check(r.returncode == 1 and 'src' in r.stderr, 'refus : dossier src absent')
    code, out, err = run_deploy(new_root('r_x'), make_src(), '--restore', '/')
    c.eq(code, 1, 'refus : --restore / sans manifeste')


def t_real_tree(c):
    """The real src/ of the repository installs cleanly, completely, and twice."""
    src = os.path.join(REPO, 'src')
    if not os.path.isdir(src):
        return
    root = new_root('r_real')
    prepare_boot(root)
    code, out, err = run_deploy(root, src, '--first-install', '--src', src)
    c.eq(code, 0, 'dépôt réel : installation (%s)' % err)
    files = []
    for dp, _dn, fn in os.walk(src):
        files += [os.path.relpath(os.path.join(dp, f), src) for f in fn if f != '.gitkeep']
    missing = [f for f in files if not os.path.isfile(os.path.join(root, f))]
    c.eq(missing, [], 'dépôt réel : tous les fichiers de src/ sont installés')
    bad_mode = [f for f in files if stat.S_IMODE(os.stat(os.path.join(root, f)).st_mode) != deploy.wanted_mode(f)]
    c.eq(bad_mode, [], 'dépôt réel : droits corrects')
    snap = snapshot(root)
    code, out, err = run_deploy(root, src, '--first-install', '--src', src)
    c.eq(snapshot(root), snap, 'dépôt réel : seconde passe sans effet')
    for f in files:
        if f.endswith('.py') and f.startswith('usr/local/bin/'):
            r = subprocess.run([sys.executable, '-c', 'import ast,sys; ast.parse(open(sys.argv[1]).read())', os.path.join(root, f)])
            c.eq(r.returncode, 0, 'dépôt réel : %s est du Python valide' % f)
    for f in files:
        if f.endswith('.sh'):
            r = subprocess.run(['bash', '-n', os.path.join(root, f)], capture_output=True)
            c.eq(r.returncode, 0, 'dépôt réel : %s : syntaxe bash' % f)


def main():
    c = Checker('déploiement')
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
