#!/usr/bin/env python3
"""Install or update RG2W on a Raspberry Pi.

``src/`` is a mirror of the guitar's file system: ``src/usr/local/bin/x`` is
installed as ``/usr/local/bin/x``.  This script copies those files, and with
``--first-install`` also prepares the system (boot configuration, services,
permissions).  Python standard library only.

    sudo python3 tools/deploy.py --dry-run          # show the plan, change nothing
    sudo python3 tools/deploy.py --first-install    # new system
    sudo python3 tools/deploy.py                    # update
    sudo python3 tools/deploy.py --restore /var/backups/rg2w/<date>

Guarantees:
  * a file whose content and mode are already right is not touched;
  * every file that gets replaced is first copied to /var/backups/rg2w/<date>/
    with a manifest, so the whole run can be undone with --restore;
  * your data (presets, plugins_ui.json, Bluetooth sounds) is kept if it
    already exists, unless --force-data is given;
  * sudoers files are checked with ``visudo -c`` before being installed;
  * the WiFi supervisor is never restarted (it could cut your SSH session);
  * the network configuration is never modified.
"""

import argparse
import datetime
import getpass
import hashlib
import json
import os
import pwd
import re
import secrets
import shutil
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

APP_USER = 'rg2w'
APP_UID = 1000

BACKUP_ROOT = 'var/backups/rg2w'

# Files the user changes at run time: installed only when absent.
DATA_PREFIXES = ('usr/local/share/guitarfx/presets/',)
DATA_FILES = (
    'usr/local/share/guitarfx/plugins_ui.json',
    'usr/local/share/guitarfx/bt_connect.wav',
    'usr/local/share/guitarfx/bt_disconnect.wav',
)

# Files installed under these trees belong to the application user, which writes there.
APP_OWNED_PREFIXES = ('usr/local/share/guitarfx', 'home/rg2w')
# Trees whose whole content is re-owned after an install (never the whole home directory).
APP_OWNED_FIX_ROOTS = ('usr/local/share/guitarfx', 'home/rg2w/.config/wireplumber')

SERVICES_TO_ENABLE = ('guitarfx.service', 'guitarfx-wifi.service', 'upower.service')
MAIN_SERVICE = 'guitarfx.service'

BOOT_DIR = 'boot/firmware'
BOOT_CONFIG = BOOT_DIR + '/config.txt'
BOOT_CMDLINE = BOOT_DIR + '/cmdline.txt'
WIFI_FILE = BOOT_DIR + '/wifi.txt'
WIFI_EXAMPLE = os.path.join(REPO, 'examples', 'wifi.txt.example')

# Lines needed in config.txt (global or [all] section).
BOOT_CONFIG_LINES = (
    'dtparam=i2s=on',
    'dtoverlay=wm8960-soundcard',
    'dtparam=i2c_arm=on',
    'dtoverlay=dwc2,dr_mode=host',
)
# Tokens needed on the single line of cmdline.txt (core 3 reserved for audio).
CMDLINE_TOKENS = ('isolcpus=3', 'rcu_nocbs=3')

TERMINAL_PW_FILE = 'etc/guitarfx/terminal_password'
TERMINAL_PW_MIN = 8


# ------------------------------------------------------------------ helpers

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def wanted_mode(rel):
    """Permission bits a file of ``src/`` must have once installed."""
    if rel.startswith('etc/sudoers.d/'):
        return 0o440
    if rel.startswith('usr/local/bin/'):
        return 0o755
    return 0o644


def is_data(rel):
    return rel.startswith(DATA_PREFIXES) or rel in DATA_FILES


def app_owned(rel):
    return rel == 'home/rg2w' or any(rel == p or rel.startswith(p + '/') for p in APP_OWNED_PREFIXES)


def mode_of(path):
    return os.stat(path).st_mode & 0o777


def split_sections(lines):
    """Yield (section_name, [line indexes]) for a config.txt-style file."""
    name, idx = '', []
    out = []
    for i, line in enumerate(lines):
        m = re.match(r'^\s*\[([^\]]*)\]\s*$', line)
        if m:
            out.append((name, idx))
            name, idx = m.group(1).strip().lower(), []
        else:
            idx.append(i)
    out.append((name, idx))
    return out


def ensure_config_lines(text, wanted):
    """Return (new_text, added, warnings) for a Raspberry Pi config.txt.

    A line counts as present only in the global part or in an [all] section;
    a line under [cm5] or [pi5] does not apply to a Zero 2 W.  Missing lines
    are appended at the end of the last [all] section (one is created if
    needed).  Exact duplicates of wanted lines are removed (first one kept).
    """
    lines = text.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    applies = set()
    for name, idx in split_sections(lines):
        if name in ('', 'all'):
            applies.update(idx)

    def active(i):
        s = lines[i].strip()
        return s if s and not s.startswith('#') else ''

    present = [active(i) for i in sorted(applies)]
    added, warnings = [], []
    todo = []
    for want in wanted:
        if want in present:
            continue
        if want.startswith('dtoverlay=dwc2'):
            other = [p for p in present if p.startswith('dtoverlay=dwc2')]
            if other:
                warnings.append('config.txt contient déjà « %s » : « %s » non ajouté' % (other[0], want))
                continue
        todo.append(want)
        added.append(want)

    # remove exact duplicates of wanted lines (keep the first, only where they apply)
    seen, drop = set(), set()
    for i in sorted(applies):
        s = active(i)
        if s in wanted:
            if s in seen:
                drop.add(i)
            seen.add(s)
    if drop:
        warnings.append('config.txt : %d ligne(s) en double supprimée(s)' % len(drop))
        lines = [ln for i, ln in enumerate(lines) if i not in drop]

    if todo:
        # position of the last [all] header
        last_all = None
        for i, ln in enumerate(lines):
            m = re.match(r'^\s*\[([^\]]*)\]\s*$', ln)
            if m and m.group(1).strip().lower() == 'all':
                last_all = i
        if last_all is None:
            # no [all] section: if the file has other sections, add one
            if any(re.match(r'^\s*\[[^\]]*\]\s*$', ln) for ln in lines):
                lines += ['', '[all]'] + todo
            else:
                lines += todo
        else:
            end = len(lines)
            for j in range(last_all + 1, len(lines)):
                if re.match(r'^\s*\[[^\]]*\]\s*$', lines[j]):
                    end = j
                    break
            # insert after the last non-blank line of the section
            pos = end
            while pos > last_all + 1 and not lines[pos - 1].strip():
                pos -= 1
            lines[pos:pos] = todo
    return '\n'.join(lines) + '\n', added, warnings


def ensure_cmdline_tokens(text, wanted):
    """Return (new_text, added, warnings) for the one-line kernel command line."""
    tokens = text.split()
    added, warnings = [], []
    if any(t.startswith('systemd.run=') for t in tokens):
        warnings.append('cmdline.txt contient « systemd.run= » : le démarrage risque de se bloquer, retirez-le')
    kept, seen = [], set()
    for t in tokens:
        if t in wanted and t in seen:
            continue        # exact duplicate of a managed token
        seen.add(t)
        kept.append(t)
    if len(kept) != len(tokens):
        warnings.append('cmdline.txt : jeton(s) en double supprimé(s)')
    for want in wanted:
        key = want.split('=')[0] + '='
        have = [t for t in kept if t.startswith(key)]
        if want in kept:
            continue
        if have:
            warnings.append('cmdline.txt contient déjà « %s » : « %s » non ajouté' % (have[0], want))
            continue
        kept.append(want)
        added.append(want)
    return ' '.join(kept) + '\n', added, warnings


def is_raspberry_pi():
    try:
        with open('/proc/device-tree/model', 'rb') as f:
            return b'Raspberry Pi' in f.read()
    except OSError:
        return False


# ----------------------------------------------------------------- deployer

class DeployError(Exception):
    pass


class Deployer:
    def __init__(self, args):
        self.args = args
        self.root = os.path.abspath(args.root) if args.root else '/'
        self.fake_root = self.root != '/'
        self.src = os.path.abspath(args.src) if args.src else os.path.join(REPO, 'src')
        self.dry = args.dry_run
        self.stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
        base = os.path.join(self.root, BACKUP_ROOT, self.stamp)
        self.backup_dir, n = base, 1
        while os.path.exists(self.backup_dir):      # two runs within one second
            self.backup_dir, n = '%s-%d' % (base, n), n + 1
        self.entries = []           # manifest entries
        self.notes = []             # things to tell the user at the end
        self.changed_rels = []      # installed files
        self.uid = self.gid = None  # application user
        self.errors = 0

    # -- output
    def say(self, msg=''):
        print(msg)

    def note(self, msg):
        self.notes.append(msg)

    def path(self, rel):
        return os.path.join(self.root, rel)

    # -- running system commands (skipped on a fake root unless tests ask)
    def can_run_commands(self):
        return (not self.fake_root) or os.environ.get('RG2W_DEPLOY_RUN_COMMANDS') == '1'

    def run(self, cmd, check=False, readonly=False):
        """Run a system command; None when skipped (dry run, fake root) or when it cannot start."""
        if (self.dry and not readonly) or not self.can_run_commands():
            return None
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        except (OSError, subprocess.TimeoutExpired) as e:
            if check:
                raise DeployError('%s : %s' % (' '.join(cmd), e)) from e
            return None
        if check and r.returncode != 0:
            raise DeployError('%s : %s' % (' '.join(cmd), (r.stderr or r.stdout).strip()))
        return r

    # -- preflight
    def preflight(self):
        a = self.args
        if not os.path.isdir(self.src):
            raise DeployError('dossier src/ introuvable : %s' % self.src)
        if not self.fake_root:
            if not self.dry and os.geteuid() != 0:
                raise DeployError("à lancer avec sudo : sudo python3 tools/deploy.py ...")
            if not self.dry and not is_raspberry_pi() and not a.not_a_pi:
                raise DeployError("ce système ne se déclare pas comme un Raspberry Pi. Ce script modifie /usr, /etc "
                                  "et /boot : refusé. (--not-a-pi pour forcer, à vos risques)")
            try:
                pw = pwd.getpwnam(APP_USER)
            except KeyError:
                pw = None
            if pw is None:
                if a.first_install or not self.dry:
                    raise DeployError("l'utilisateur « %s » n'existe pas : créez-le dans Raspberry Pi Imager "
                                      "(le code et les services l'attendent)" % APP_USER)
            else:
                self.uid, self.gid = pw.pw_uid, pw.pw_gid
                if a.first_install and pw.pw_uid != APP_UID:
                    raise DeployError("l'utilisateur %s doit avoir l'identifiant %d (il a %d) : /run/user/%d est écrit "
                                      "dans les services" % (APP_USER, APP_UID, pw.pw_uid, APP_UID))
        else:
            # fake root (tests): own files as the current user, no chown
            self.uid = self.gid = None

    # -- listing
    def source_files(self):
        out = []
        for dirpath, dirnames, filenames in os.walk(self.src):
            dirnames.sort()
            for fn in sorted(filenames):
                full = os.path.join(dirpath, fn)
                if os.path.islink(full) or fn == '.gitkeep':
                    continue
                out.append(os.path.relpath(full, self.src).replace(os.sep, '/'))
        return out

    def plan_files(self):
        """Return list of dicts {rel, status} (status: new/update/mode/same/kept/refused)."""
        plan = []
        for rel in self.source_files():
            s, d = os.path.join(self.src, rel), self.path(rel)
            want = wanted_mode(rel)
            item = {'rel': rel, 'src': s, 'dst': d, 'mode': want}
            if not os.path.lexists(d):
                item['status'] = 'new'
            elif os.path.isdir(d) or os.path.islink(d):
                raise DeployError('%s existe mais n\'est pas un fichier ordinaire' % d)
            elif sha256_file(s) == sha256_file(d):
                item['status'] = 'same' if mode_of(d) == want else 'mode'
            elif is_data(rel) and not self.args.force_data:
                item['status'] = 'kept'
            else:
                item['status'] = 'update'
            plan.append(item)
        return plan

    def check_sudoers(self, plan):
        """Refuse everything if a sudoers file to install is invalid (visudo -c)."""
        if not self.can_run_commands():
            return
        bad = []
        for it in plan:
            if it['rel'].startswith('etc/sudoers.d/') and it['status'] in ('new', 'update'):
                r = self.run(['visudo', '-c', '-f', it['src']], readonly=True)
                if r is None or r.returncode != 0:
                    bad.append(it['rel'])
        if bad:
            raise DeployError("fichier sudoers refusé par visudo (rien n'a été copié) : " + ', '.join(bad))

    # -- backups
    def ensure_backup_dir(self):
        if not self.dry:
            os.makedirs(os.path.join(self.backup_dir, 'files'), exist_ok=True)

    def backup_file(self, rel):
        """Copy the current version of rel into the backup folder (if it exists)."""
        d = self.path(rel)
        existed = os.path.isfile(d)
        entry = {'path': rel, 'existed': existed}
        if existed:
            st = os.stat(d)
            entry.update(mode=st.st_mode & 0o777, uid=st.st_uid, gid=st.st_gid, sha_before=sha256_file(d))
            if not self.dry:
                dest = os.path.join(self.backup_dir, 'files', rel)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                shutil.copy2(d, dest)
        self.entries.append(entry)
        return entry

    def write_manifest(self):
        if self.dry or not self.entries:
            return
        m = {'created': self.stamp, 'root': self.root, 'entries': self.entries}
        p = os.path.join(self.backup_dir, 'manifest.json')
        tmp = p + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(m, f, indent=1)
        os.replace(tmp, p)

    # -- writing files
    def chown_app(self, path):
        if self.uid is not None and os.geteuid() == 0:
            os.chown(path, self.uid, self.gid)

    def chown_root(self, path):
        if os.geteuid() == 0:
            os.chown(path, 0, 0)

    def install_bytes(self, rel, data, mode, owner=None, entry=None):
        """Atomically write ``data`` to rel with mode (owner: 'app', 'root' or None)."""
        d = self.path(rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        tmp = os.path.join(os.path.dirname(d), '.' + os.path.basename(d) + '.rg2w-new')
        with open(tmp, 'wb') as f:
            f.write(data)
        try:
            os.chmod(tmp, mode)
        except OSError:
            pass            # FAT (boot partition) has no modes
        try:
            if owner == 'app':
                self.chown_app(tmp)
            elif owner == 'root':
                self.chown_root(tmp)
        except OSError:
            pass
        os.replace(tmp, d)
        if entry is not None:
            entry['sha_after'] = hashlib.sha256(data).hexdigest()

    def make_dirs_owned(self, rel_file):
        """Create parent dirs of rel_file; dirs under an app-owned tree belong to the user."""
        d = os.path.dirname(self.path(rel_file))
        rel_dir = os.path.relpath(d, self.root).replace(os.sep, '/')
        parts = rel_dir.split('/')
        cur = self.root
        for i, part in enumerate(parts):
            cur = os.path.join(cur, part)
            sub = '/'.join(parts[:i + 1])
            if not os.path.isdir(cur):
                os.mkdir(cur, 0o755)
                if app_owned(sub):
                    try:
                        self.chown_app(cur)
                    except OSError:
                        pass

    def copy_files(self, plan):
        todo = [it for it in plan if it['status'] in ('new', 'update', 'mode')]
        if self.dry or not todo:
            return
        self.ensure_backup_dir()
        # back up everything first, write the manifest, then change anything
        entries = {}
        for it in todo:
            entries[it['rel']] = self.backup_file(it['rel'])
        self.write_manifest()
        for it in todo:
            rel = it['rel']
            with open(it['src'], 'rb') as f:
                data = f.read()
            self.make_dirs_owned(rel)
            owner = 'app' if app_owned(rel) else ('root' if not self.fake_root else None)
            self.install_bytes(rel, data, it['mode'], owner, entries[rel])
            self.changed_rels.append(rel)
        self.write_manifest()

    def fix_app_ownership(self):
        """The application user must own what it writes (presets, state, ...)."""
        if self.dry or self.uid is None or os.geteuid() != 0:
            return
        for prefix in APP_OWNED_FIX_ROOTS:
            top = self.path(prefix)
            if not os.path.isdir(top):
                continue
            for dirpath, dirnames, filenames in os.walk(top):
                for name in dirnames + filenames:
                    p = os.path.join(dirpath, name)
                    if os.path.islink(p):
                        continue
                    st = os.stat(p)
                    if st.st_uid != self.uid or st.st_gid != self.gid:
                        os.chown(p, self.uid, self.gid)
            os.chown(top, self.uid, self.gid)

    # -- first install
    def edit_text_file(self, rel, transform, label):
        """Apply transform(text)->(new_text, info) to rel, with a backup. Returns info or None."""
        p = self.path(rel)
        if not os.path.isfile(p):
            self.note('%s absent : %s non modifié' % (rel, label))
            return None
        with open(p, 'r', encoding='utf-8', errors='surrogateescape') as f:
            old = f.read()
        new, info = transform(old)
        if new == old:
            return None
        if not self.dry:
            self.ensure_backup_dir()
            entry = self.backup_file(rel)
            self.write_manifest()
            self.install_bytes(rel, new.encode('utf-8', errors='surrogateescape'),
                               mode_of(p) if os.path.exists(p) else 0o644, entry=entry)
            self.write_manifest()
        return info

    def boot_config(self):
        added_all = []

        def tf_config(text):
            new, added, warnings = ensure_config_lines(text, BOOT_CONFIG_LINES)
            for w in warnings:
                self.note(w)
            added_all.extend(added)
            return new, added

        info = self.edit_text_file(BOOT_CONFIG, tf_config, 'config.txt')
        if info:
            self.say('  config.txt : ajout de %s' % ', '.join(info))
        elif os.path.isfile(self.path(BOOT_CONFIG)):
            self.say('  config.txt : déjà en ordre')

        def tf_cmdline(text):
            new, added, warnings = ensure_cmdline_tokens(text, CMDLINE_TOKENS)
            for w in warnings:
                self.note(w)
            return new, added

        info = self.edit_text_file(BOOT_CMDLINE, tf_cmdline, 'cmdline.txt')
        if info:
            self.say('  cmdline.txt : ajout de %s' % ' '.join(info))
        elif os.path.isfile(self.path(BOOT_CMDLINE)):
            self.say('  cmdline.txt : déjà en ordre')

    def wifi_file(self):
        p = self.path(WIFI_FILE)
        if os.path.exists(p):
            self.say('  wifi.txt : existe déjà, non modifié')
            return
        if not os.path.isfile(WIFI_EXAMPLE):
            self.note('examples/wifi.txt.example introuvable : wifi.txt non créé')
            return
        with open(WIFI_EXAMPLE, 'r', encoding='utf-8') as f:
            text = f.read().rstrip('\n') + '\n'
        pw = secrets.token_urlsafe(9)          # 12 characters
        text += '\n# Added by tools/deploy.py: password of the rescue access point.\nAP_PASSWORD=%s\n' % pw
        if not self.dry:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            entry = {'path': WIFI_FILE, 'existed': False}
            self.entries.append(entry)
            self.ensure_backup_dir()
            self.write_manifest()
            self.install_bytes(WIFI_FILE, text.encode('utf-8'), 0o644, entry=entry)
            self.write_manifest()
        self.say('  wifi.txt créé (mot de passe du point d\'accès de secours : %s)' % pw)
        self.note('Renseignez votre réseau dans /boot/firmware/wifi.txt (SSID et PASSWORD) ou depuis la page : '
                  'Réglages → Network. Mot de passe du point d\'accès « RG2W » : %s' % pw)

    def system_setup(self):
        self.say('Préparation du système :')
        self.boot_config()
        self.wifi_file()
        # Python must be allowed to listen on port 80.
        py = os.path.realpath(shutil.which('python3') or '/usr/bin/python3')
        if self.dry:
            self.say('  setcap cap_net_bind_service sur %s, enable-linger %s, activation des services' % (py, APP_USER))
            return
        r = self.run(['setcap', 'cap_net_bind_service=+ep', py])
        if r is None:
            self.say('  (setcap, enable-linger et systemctl enable non exécutés)')
            return
        if r.returncode != 0:
            self.note('setcap a échoué (%s) : installez libcap2-bin, puis relancez --first-install. '
                      'Sans lui la page web ne peut pas utiliser le port 80.' % (r.stderr.strip() or 'inconnu'))
        else:
            self.say('  port 80 autorisé pour %s' % py)
            self.note('Après une mise à jour de python3, relancez « sudo python3 tools/deploy.py --first-install » : '
                      'elle retire cette autorisation.')
        r = self.run(['loginctl', 'enable-linger', APP_USER])
        if r is not None and r.returncode != 0:
            self.note('loginctl enable-linger a échoué : %s' % (r.stderr.strip() or 'inconnu'))
        elif r is not None:
            self.say('  session persistante activée pour %s (PipeWire démarre sans connexion)' % APP_USER)
        self.run(['systemctl', 'daemon-reload'])
        for unit in SERVICES_TO_ENABLE:
            r = self.run(['systemctl', 'enable', unit])
            if r is not None and r.returncode != 0:
                self.note('systemctl enable %s a échoué : %s' % (unit, r.stderr.strip() or 'inconnu'))
            elif r is not None:
                self.say('  service activé : %s' % unit)

    # -- terminal password
    def terminal_password(self):
        a = self.args
        if not (a.random_terminal_password or a.set_terminal_password or a.disable_terminal):
            return
        p = self.path(TERMINAL_PW_FILE)
        if a.disable_terminal:
            if self.dry:
                self.say('Terminal web : serait désactivé')
                return
            if os.path.exists(p):
                self.ensure_backup_dir()
                self.backup_file(TERMINAL_PW_FILE)
                self.write_manifest()
                os.remove(p)
            self.say('Terminal web : désactivé (plus aucun mot de passe)')
            return
        if a.random_terminal_password:
            pw = secrets.token_urlsafe(12)
        else:
            pw = getpass.getpass('Nouveau mot de passe du terminal web (au moins %d caractères) : ' % TERMINAL_PW_MIN)
            if getpass.getpass('Confirmez : ') != pw:
                raise DeployError('les deux mots de passe sont différents')
        pw = pw.strip()
        if len(pw) < TERMINAL_PW_MIN:
            raise DeployError('mot de passe trop court (au moins %d caractères)' % TERMINAL_PW_MIN)
        if self.dry:
            self.say('Terminal web : un mot de passe serait défini')
            return
        self.ensure_backup_dir()
        entry = self.backup_file(TERMINAL_PW_FILE)
        self.write_manifest()
        os.makedirs(os.path.dirname(p), exist_ok=True)
        self.install_bytes(TERMINAL_PW_FILE, (pw + '\n').encode(), 0o600, owner='app', entry=entry)
        self.write_manifest()
        self.say('Terminal web activé.')
        if a.random_terminal_password:
            self.say('  mot de passe (affiché une seule fois, notez-le) : %s' % pw)
        self.note('Le terminal web donne un accès complet à la guitare : voir docs/securite.md.')

    # -- services
    def services(self):
        if self.dry or not self.can_run_commands():
            return
        units_changed = any(r.startswith('etc/systemd/system/') for r in self.changed_rels)
        if units_changed and not self.args.first_install:
            self.run(['systemctl', 'daemon-reload'])
        wifi_changed = [r for r in self.changed_rels if 'guitarfx-wifi' in r]
        app_changed = [r for r in self.changed_rels if r not in wifi_changed and r.startswith(
            ('usr/local/bin/', 'usr/local/share/guitarfx/web/', 'etc/systemd/system/guitarfx.service'))]
        if wifi_changed:
            self.note('Le service WiFi n\'est pas redémarré par ce script (il pourrait couper votre connexion SSH). '
                      'Il prendra la nouvelle version au prochain démarrage, ou : sudo systemctl restart guitarfx-wifi')
        if self.args.first_install:
            self.note('Redémarrez la guitare (sudo reboot) pour que tout démarre proprement.')
            return
        if not app_changed or self.args.no_restart:
            if app_changed:
                self.note('Fichiers mis à jour : redémarrez avec « sudo systemctl restart guitarfx » quand vous voulez.')
            return
        r = self.run(['systemctl', 'is-active', MAIN_SERVICE])
        if r is not None and r.stdout.strip() == 'active':
            r = self.run(['systemctl', 'restart', MAIN_SERVICE])
            if r is not None and r.returncode == 0:
                self.say('Service %s redémarré.' % MAIN_SERVICE)
            else:
                self.note('Le redémarrage de %s a échoué : voir journalctl -u guitarfx' % MAIN_SERVICE)
        else:
            self.note('%s n\'est pas actif : rien redémarré.' % MAIN_SERVICE)

    # -- restore
    def restore(self, folder):
        man = os.path.join(folder, 'manifest.json')
        if not os.path.isfile(man):
            raise DeployError('pas de manifest.json dans %s' % folder)
        with open(man) as f:
            m = json.load(f)
        root = m.get('root', '/')
        if os.path.abspath(root) != self.root:
            raise DeployError('cette sauvegarde concerne la racine %s, pas %s' % (root, self.root))
        restored = removed = skipped = 0
        for e in reversed(m['entries']):
            rel = e['path']
            d = self.path(rel)
            if e.get('existed'):
                srcf = os.path.join(folder, 'files', rel)
                if not os.path.isfile(srcf):
                    self.say('  ! copie manquante pour %s' % rel)
                    self.errors += 1
                    continue
                if self.dry:
                    self.say('  restaurerait %s' % rel)
                    restored += 1
                    continue
                with open(srcf, 'rb') as f:
                    data = f.read()
                os.makedirs(os.path.dirname(d), exist_ok=True)
                self.install_bytes(rel, data, e.get('mode', 0o644))
                try:
                    if os.geteuid() == 0 and 'uid' in e:
                        os.chown(d, e['uid'], e['gid'])
                except OSError:
                    pass
                restored += 1
            else:
                if not os.path.isfile(d):
                    continue
                if e.get('sha_after') and sha256_file(d) != e['sha_after']:
                    self.say('  ! %s a été modifié depuis : conservé' % rel)
                    skipped += 1
                    continue
                if not self.dry:
                    os.remove(d)
                removed += 1
        self.say('Restauration%s : %d fichier(s) remis, %d supprimé(s) (créés par l\'installation), %d conservé(s).'
                 % (' (simulation)' if self.dry else '', restored, removed, skipped))
        if not self.dry and self.can_run_commands():
            self.run(['systemctl', 'daemon-reload'])
        self.say('Redémarrez le service si besoin : sudo systemctl restart guitarfx')

    # -- main sequence
    def run_all(self):
        a = self.args
        if a.restore:
            self.preflight_light()
            self.restore(a.restore)
            return
        self.preflight()
        plan = self.plan_files()
        counts = {}
        for it in plan:
            counts[it['status']] = counts.get(it['status'], 0) + 1
        self.say('Dépôt : %s' % REPO)
        self.say('Cible : %s%s' % (self.root, '  (simulation)' if self.dry else ''))
        label = {'new': 'à installer', 'update': 'à mettre à jour', 'mode': 'droits à corriger',
                 'same': 'identiques', 'kept': 'conservés (vos données)'}
        self.say('Fichiers : ' + ', '.join('%d %s' % (counts[k], label[k]) for k in label if counts.get(k)))
        for it in plan:
            if it['status'] in ('new', 'update', 'mode', 'kept'):
                mark = {'new': '+', 'update': '~', 'mode': 'm', 'kept': '='}[it['status']]
                self.say('  %s %s%s' % (mark, it['rel'], '   (données : --force-data pour écraser)' if it['status'] == 'kept' else ''))
        self.check_sudoers(plan)
        self.copy_files(plan)
        if not self.dry:
            self.fix_app_ownership()
        if a.first_install:
            self.system_setup()
        self.terminal_password()
        self.services()
        if not self.dry and self.entries:
            self.say('Sauvegarde des fichiers remplacés : %s' % self.backup_dir)
            self.say('Pour tout annuler : sudo python3 tools/deploy.py --restore %s' % self.backup_dir)
        if self.dry:
            self.say('\nSimulation : rien n\'a été modifié.')
        for n in self.notes:
            self.say('\n! ' + n)

    def preflight_light(self):
        if not self.fake_root and not self.dry and os.geteuid() != 0:
            raise DeployError('à lancer avec sudo')


def parse_args(argv):
    p = argparse.ArgumentParser(
        description="Installe ou met à jour RG2W sur un Raspberry Pi (voir docs/installation.md).")
    p.add_argument('--dry-run', action='store_true', help='montre ce qui serait fait, ne change rien')
    p.add_argument('--first-install', action='store_true',
                   help='en plus : réglages du système (boot, services, port 80, point d\'accès WiFi)')
    p.add_argument('--force-data', action='store_true',
                   help='écrase aussi vos données (presets, plugins_ui.json, sons Bluetooth)')
    p.add_argument('--no-restart', action='store_true', help='ne redémarre pas le service guitarfx')
    p.add_argument('--restore', metavar='DOSSIER', help='annule une installation à partir de son dossier de sauvegarde')
    g = p.add_mutually_exclusive_group()
    g.add_argument('--random-terminal-password', action='store_true',
                   help='active le terminal web avec un mot de passe aléatoire (affiché une fois)')
    g.add_argument('--set-terminal-password', action='store_true',
                   help='active le terminal web avec un mot de passe que vous tapez')
    g.add_argument('--disable-terminal', action='store_true', help='désactive le terminal web')
    p.add_argument('--not-a-pi', action='store_true', help='autorise un système qui n\'est pas un Raspberry Pi')
    p.add_argument('--root', metavar='DIR', help='installe dans DIR au lieu de / (pour les tests)')
    p.add_argument('--src', metavar='DIR', help='dossier source (par défaut : src/ du dépôt)')
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    d = Deployer(args)
    try:
        d.run_all()
    except DeployError as e:
        print('Erreur : %s' % e, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print('Interrompu.', file=sys.stderr)
        return 1
    return 1 if d.errors else 0


if __name__ == '__main__':
    sys.exit(main())
