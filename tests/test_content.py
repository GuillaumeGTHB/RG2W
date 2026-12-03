#!/usr/bin/env python3
"""Static checks of the repository content: presets, scripts, systemd units, translations, documentation links,
and a scan for personal data that must never be published.

To also scan for your own secrets (an old WiFi password, a family name...), put one regular expression per line in
tests/forbidden.local.txt: that file is ignored by git, so the secrets are never published by the scan itself."""
import glob
import json
import os
import py_compile
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SRC = os.path.join(REPO, 'src')
SHARE = os.path.join(SRC, 'usr/local/share/guitarfx')
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, 'tools'))

from harness import Checker       # noqa: E402

COLOR_NAMES = {'cyan', 'blue', 'violet', 'red', 'green', 'white', 'yellow', 'orange'}


def files(*patterns):
    out = []
    for p in patterns:
        out += glob.glob(os.path.join(REPO, p), recursive=True)
    return sorted(out)


def rel(path):
    return os.path.relpath(path, REPO)


def load(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


# ----------------------------------------------------------------------------------------------- JSON
def t_presets(c):
    shipped = files('src/usr/local/share/guitarfx/presets/*.json')
    examples = files('examples/presets/*.json')
    c.eq(len(shipped), 5, 'cinq presets d\'usine')
    c.check(len(examples) >= 1, 'des presets d\'exemple')
    ui = load(os.path.join(SHARE, 'plugins_ui.json'))
    names, orders = set(), set()
    for path in shipped + examples:
        d = load(path)
        n = rel(path)
        c.check(isinstance(d.get('name'), str) and d['name'].strip(), '%s : nom' % n)
        c.check(isinstance(d.get('plugins'), list), '%s : liste de plugins' % n)
        color = d.get('led_color_hex') or d.get('led_color')
        c.check(color in COLOR_NAMES or re.fullmatch(r'#[0-9a-fA-F]{6}', str(color)), '%s : couleur de LED valide (%r)' % (n, color))
        c.check(isinstance(d.get('vol_min', 25), int) and isinstance(d.get('vol_max', 127), int)
                and 0 <= d.get('vol_min', 25) < d.get('vol_max', 127) <= 127, '%s : bornes de volume' % n)
        if path in shipped:
            c.check(d['name'] not in names, '%s : nom unique' % n)
            names.add(d['name'])
            c.check(d.get('order') not in orders and isinstance(d.get('order'), int), '%s : ordre unique' % n)
            orders.add(d.get('order'))
            c.check(not os.path.basename(path).startswith('custom_'), '%s : les presets d\'usine ne sont pas « custom_ »' % n)
        else:
            c.check(os.path.basename(path).startswith('custom_'), '%s : les exemples sont « custom_ »' % n)
        for p in d.get('plugins', []):
            c.check(isinstance(p.get('uri'), str) and p['uri'], '%s : chaque plugin a une URI' % n)
            c.check(p.get('uri') in ui, '%s : %s est décrit dans plugins_ui.json' % (n, p.get('uri')))
    c.check(isinstance(ui, dict) and len(ui) > 50, 'plugins_ui.json : %d plugins décrits' % len(ui))
    for uri, desc in ui.items():
        if not isinstance(desc, dict):
            c.check(False, 'plugins_ui.json : %s n\'est pas un objet' % uri)
            break
    for path in files('src/usr/local/share/guitarfx/web/lang/*.txt'):
        c.check(open(path, encoding='utf-8').read().count(' = ') > 100, '%s : traductions' % rel(path))


# ----------------------------------------------------------------------------------------------- code
def t_code(c):
    for path in files('src/usr/local/bin/*.py', 'tools/*.py', 'tests/*.py'):
        with tempfile.TemporaryDirectory() as d:
            try:
                py_compile.compile(path, cfile=os.path.join(d, 'x.pyc'), doraise=True)
                ok = True
            except py_compile.PyCompileError as e:
                ok = False
                print(e)
        c.check(ok, '%s : syntaxe Python' % rel(path))
    for path in files('src/usr/local/bin/*.sh'):
        r = subprocess.run(['bash', '-n', path], capture_output=True, text=True)
        c.check(r.returncode == 0, '%s : syntaxe shell (%s)' % (rel(path), r.stderr.strip()))
        c.check(open(path).readline().startswith('#!'), '%s : commence par #!' % rel(path))
    for path in files('src/usr/local/bin/*.py'):
        c.check(open(path, encoding='utf-8').readline().startswith('#!') or os.path.basename(path).startswith('guitarfx_'),
                '%s : commence par #! (programme) ou est un module' % rel(path))
    for path in files('src/**/*'):
        if os.path.isfile(path):
            data = open(path, 'rb').read()
            c.check(b'\r\n' not in data or path.endswith(('.wav',)), '%s : fins de ligne Unix' % rel(path))
            c.check(b'/home/guillaume' not in data, '%s : plus d\'ancien nom d\'utilisateur' % rel(path))


def t_systemd_and_sudoers(c):
    for path in files('src/etc/systemd/system/*.service', 'extras/nm-overlay/etc/systemd/system/*.service'):
        text = open(path).read()
        n = rel(path)
        c.check('[Service]' in text and '[Unit]' in text, '%s : sections Unit et Service' % n)
        for m in re.finditer(r'^ExecStart\w*=-?(/\S+)', text, re.M):
            exe = m.group(1)
            if exe.startswith('/usr/local/'):
                c.check(os.path.exists(os.path.join(SRC, exe.lstrip('/'))), '%s : %s existe dans src/' % (n, exe))
        if os.path.basename(path) == 'guitarfx.service':
            c.check('User=rg2w' in text, '%s : lancé en tant que rg2w' % n)
        if os.path.basename(path) == 'guitarfx-wifi.service':
            c.check('User=' not in text, '%s : tourne en root (nmcli, rfkill) : volontaire, documenté dans securite.md' % n)
    for path in files('src/etc/sudoers.d/*'):
        text = open(path).read()
        users = {line.split()[0] for line in text.splitlines() if line.strip() and not line.startswith('#')}
        c.eq(users, {'rg2w'}, '%s : droits sudo réservés à rg2w' % rel(path))
        c.check('NOPASSWD: ALL' not in text and not re.search(r'NOPASSWD:\s*ALL', text), '%s : jamais « ALL »' % rel(path))


def t_i18n(c):
    import i18n_audit
    table, used, missing, unused, problems = i18n_audit.audit(SRC)
    c.eq(missing, [], 'toutes les phrases de la page sont traduites')
    c.eq(unused, [], 'aucune traduction inutilisée')
    c.eq(problems, [], 'fichier de traduction bien formé')


# ----------------------------------------------------------------------------------------------- documentation
def t_docs(c):
    md = files('*.md', 'docs/*.md', 'examples/*.md', 'extras/**/*.md')
    c.check(len(md) >= 8, '%d fichiers Markdown' % len(md))
    link = re.compile(r'(?<!\!)\[[^\]]*\]\(([^)\s]+)\)|\!\[[^\]]*\]\(([^)\s]+)\)')
    for path in md:
        text = open(path, encoding='utf-8').read()
        c.lacks(text, '@TESTS@', '%s : pas de marqueur à remplacer' % rel(path))
        c.lacks(text, 'TODO', '%s : pas de TODO' % rel(path))
        for m in link.finditer(text):
            target = (m.group(1) or m.group(2)).split('#')[0]
            if not target or re.match(r'[a-z]+:', target):
                continue
            c.check(os.path.exists(os.path.normpath(os.path.join(os.path.dirname(path), target))),
                    '%s : le lien « %s » existe' % (rel(path), target))
    readme = open(os.path.join(REPO, 'README.md'), encoding='utf-8').read()
    c.contains(readme, 'docs/images/schema-cablage.jpg', 'le README montre le schéma de câblage')
    c.check(os.path.getsize(os.path.join(REPO, 'docs/images/schema-cablage.jpg')) > 100000, 'le schéma est bien dans le dépôt')
    c.contains(open(os.path.join(REPO, 'LICENSE')).read(), 'MIT License', 'licence MIT')


# ----------------------------------------------------------------------------------------------- personal data
FORBIDDEN = [
    (r'(?i)guillaume(?!gthb)', 'prénom (hors nom du dépôt GitHub)'),
    (r'(?i)\bubuntu\b', 'nom d\'utilisateur de la machine de développement'),
    (r'/home/claude|scratchpad|/tmp/claude|/mnt/user-data', 'chemin de la machine de développement'),
    (r'ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|gho_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}', 'jeton d\'accès'),
    (r'(?i)\b([0-9a-f]{2}:){5}[0-9a-f]{2}\b', 'adresse MAC'),
    (r'\b[\w.+-]+@[\w-]+\.(?!local\b|service\b)[a-z]{2,}\b', 'adresse e-mail'),
    (r'(?i)BEGIN (RSA |OPENSSH |EC )?PRIVATE KEY', 'clé privée'),
    (r'\b(?:192\.168\.(?!4\.1\b)\d+\.\d+|10\.(?!255\.255\.255\b)\d+\.\d+\.\d+)\b', 'adresse IP privée réelle'),
    (r'(?i)\bpsk\s*=\s*(?!\s*$)(?!<)(?!MonMotDePasse)', 'mot de passe WiFi en clair dans un profil'),
]
LOCAL_PATTERNS = os.path.join(HERE, 'forbidden.local.txt')    # never committed (.gitignore): your own secrets, one regex per line
ALLOWED_LINES = (
    'https://github.com/GuillaumeGTHB/RG2W',
)


def t_no_personal_data(c):
    targets = files('README.md', 'LICENSE', 'ruff.toml', '.gitignore', 'src/**/*', 'docs/*.md', 'examples/**/*',
                    'extras/**/*', 'tools/*.py')
    patterns = list(FORBIDDEN)
    if os.path.exists(LOCAL_PATTERNS):
        with open(LOCAL_PATTERNS, encoding='utf-8') as f:
            patterns += [(line.strip(), 'motif de tests/forbidden.local.txt') for line in f
                         if line.strip() and not line.startswith('#')]
    scanned = 0
    for path in targets:
        if not os.path.isfile(path) or path.endswith(('.jpg', '.wav')):
            continue
        try:
            text = open(path, encoding='utf-8').read()
        except UnicodeDecodeError:
            c.check(False, '%s : fichier binaire inattendu' % rel(path))
            continue
        scanned += 1
        for allowed in ALLOWED_LINES:
            text = text.replace(allowed, '')
        for pattern, what in patterns:
            m = re.search(pattern, text)
            c.check(not m, '%s : %s trouvé (%r)' % (rel(path), what, m.group(0) if m else ''))
    c.check(scanned > 40, '%d fichiers analysés' % scanned)
    for path in files('examples/wifi.txt.example'):
        text = open(path).read()
        c.check(re.search(r'^PASSWORD=\s*$', text, re.M) and re.search(r'^SSID=\s*$', text, re.M),
                'wifi.txt.example : SSID et mot de passe vides')
    c.eq([p for p in files('src/boot/**/*', 'src/etc/NetworkManager/system-connections*/**/*') if os.path.isfile(p)], [],
         'aucun fichier de /boot ni de profil NetworkManager dans src/')
    c.eq([rel(p) for p in files('**/*.tar.gz', '**/*.nmconnection', '**/wifi.txt', '**/terminal_password',
                                '**/__pycache__', '**/*.pyc')], [], 'aucune sauvegarde, profil WiFi ni cache dans le dépôt')


def main():
    c = Checker('content')
    for fn in (t_presets, t_code, t_systemd_and_sudoers, t_i18n, t_docs, t_no_personal_data):
        print('-', fn.__name__)
        c.run(fn)
    c.done()


if __name__ == '__main__':
    main()
