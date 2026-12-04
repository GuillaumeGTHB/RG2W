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
import struct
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
    c.eq(len(shipped), 5, 'five factory presets')
    c.check(len(examples) >= 1, 'there are sample presets')
    ui = load(os.path.join(SHARE, 'plugins_ui.json'))
    names, orders = set(), set()
    for path in shipped + examples:
        d = load(path)
        n = rel(path)
        c.check(isinstance(d.get('name'), str) and d['name'].strip(), '%s: name' % n)
        c.check(isinstance(d.get('plugins'), list), '%s: list of plugins' % n)
        color = d.get('led_color_hex') or d.get('led_color')
        c.check(color in COLOR_NAMES or re.fullmatch(r'#[0-9a-fA-F]{6}', str(color)), '%s: valid LED colour (%r)' % (n, color))
        c.check(isinstance(d.get('vol_min', 25), int) and isinstance(d.get('vol_max', 127), int)
                and 0 <= d.get('vol_min', 25) < d.get('vol_max', 127) <= 127, '%s: volume bounds' % n)
        if path in shipped:
            c.check(d['name'] not in names, '%s: unique name' % n)
            names.add(d['name'])
            c.check(d.get('order') not in orders and isinstance(d.get('order'), int), '%s: unique order' % n)
            orders.add(d.get('order'))
            c.check(not os.path.basename(path).startswith('custom_'), '%s: factory presets are not "custom_"' % n)
        else:
            c.check(os.path.basename(path).startswith('custom_'), '%s: examples are "custom_"' % n)
        for p in d.get('plugins', []):
            c.check(isinstance(p.get('uri'), str) and p['uri'], '%s: every plugin has a URI' % n)
            c.check(p.get('uri') in ui, '%s: %s is described in plugins_ui.json' % (n, p.get('uri')))
    c.check(isinstance(ui, dict) and len(ui) > 50, 'plugins_ui.json: %d plugins described' % len(ui))
    for uri, desc in ui.items():
        if not isinstance(desc, dict):
            c.check(False, 'plugins_ui.json: %s is not an object' % uri)
            break
    for path in files('src/usr/local/share/guitarfx/web/lang/*.txt'):
        c.check(open(path, encoding='utf-8').read().count(' = ') > 100, '%s: translations' % rel(path))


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
        c.check(ok, '%s: Python syntax' % rel(path))
    for path in files('src/usr/local/bin/*.sh'):
        r = subprocess.run(['bash', '-n', path], capture_output=True, text=True)
        c.check(r.returncode == 0, '%s: shell syntax (%s)' % (rel(path), r.stderr.strip()))
        c.check(open(path).readline().startswith('#!'), '%s: starts with #!' % rel(path))
    for path in files('src/usr/local/bin/*.py'):
        c.check(open(path, encoding='utf-8').readline().startswith('#!') or os.path.basename(path).startswith('guitarfx_'),
                '%s: starts with #! (program) or is a module' % rel(path))
    for path in files('src/**/*'):
        if os.path.isfile(path):
            data = open(path, 'rb').read()
            c.check(b'\r\n' not in data or path.endswith(('.wav',)), '%s: Unix line endings' % rel(path))
            c.check(b'/home/guillaume' not in data, '%s: no old user name left' % rel(path))


def t_systemd_and_sudoers(c):
    for path in files('src/etc/systemd/system/*.service', 'extras/nm-overlay/etc/systemd/system/*.service'):
        text = open(path).read()
        n = rel(path)
        c.check('[Service]' in text and '[Unit]' in text, '%s: Unit and Service sections' % n)
        for m in re.finditer(r'^ExecStart\w*=-?(/\S+)', text, re.M):
            exe = m.group(1)
            if exe.startswith('/usr/local/'):
                c.check(os.path.exists(os.path.join(SRC, exe.lstrip('/'))), '%s: %s exists in src/' % (n, exe))
        if os.path.basename(path) == 'guitarfx.service':
            c.check('User=rg2w' in text, '%s: runs as rg2w' % n)
        if os.path.basename(path) == 'guitarfx-wifi.service':
            c.check('User=' not in text, '%s: runs as root (nmcli, rfkill): intended, documented in 07-security.md' % n)
    for path in files('src/etc/sudoers.d/*'):
        text = open(path).read()
        users = {line.split()[0] for line in text.splitlines() if line.strip() and not line.startswith('#')}
        c.eq(users, {'rg2w'}, '%s: sudo rights reserved to rg2w' % rel(path))
        c.check('NOPASSWD: ALL' not in text and not re.search(r'NOPASSWD:\s*ALL', text), '%s: never "ALL"' % rel(path))


def t_i18n(c):
    import i18n_audit
    table, used, missing, unused, problems = i18n_audit.audit(SRC)
    c.eq(missing, [], 'every text of the page is translated')
    c.eq(unused, [], 'no unused translation')
    c.eq(problems, [], 'translation file well formed')


# ----------------------------------------------------------------------------------------------- documentation
def t_docs(c):
    md = files('*.md', 'docs/*.md', 'examples/*.md', 'extras/**/*.md', 'tools/*.md', 'tests/*.md')
    c.check(len(md) >= 8, '%d Markdown files' % len(md))
    link = re.compile(r'(?<!\!)\[[^\]]*\]\(([^)\s]+)\)|\!\[[^\]]*\]\(([^)\s]+)\)')
    for path in md:
        text = open(path, encoding='utf-8').read()
        c.lacks(text, '@TESTS@', '%s: no marker left to replace' % rel(path))
        c.lacks(text, 'TODO', '%s: no TODO' % rel(path))
        for m in link.finditer(text):
            target = (m.group(1) or m.group(2)).split('#')[0]
            if not target or re.match(r'[a-z]+:', target):
                continue
            c.check(os.path.exists(os.path.normpath(os.path.join(os.path.dirname(path), target))),
                    '%s: the link "%s" exists' % (rel(path), target))
    # the guides are numbered in reading order, without a gap, and both entry points (README, docs/README) list every one
    guides = sorted(os.path.basename(p) for p in files('docs/[0-9][0-9]-*.md'))
    c.eq([g[:2] for g in guides], ['%02d' % n for n in range(1, len(guides) + 1)], 'the guides are numbered 01, 02, ... without a gap')
    c.eq(sorted(os.path.basename(p) for p in files('docs/*.md') if not re.match(r'\d\d-', os.path.basename(p))), ['README.md'],
         'docs/ holds numbered guides and one README, nothing else')
    for entry in ('README.md', 'docs/README.md'):
        entry_text = open(os.path.join(REPO, entry), encoding='utf-8').read()
        for g in guides:
            c.check(g in entry_text, '%s links the guide %s' % (entry, g))
    for folder in ('docs', 'tools', 'tests', 'examples'):
        c.check(os.path.exists(os.path.join(REPO, folder, 'README.md')), '%s/ has a README (GitHub shows it under the file list)' % folder)
    c.check(not os.path.exists(os.path.join(REPO, 'src', 'README.md')), 'src/ has no README (deploy.py would install it on the guitar)')
    slugs = {}                                       # file -> anchors that exist in it (GitHub's rule for heading ids)
    for path in md:
        heads = re.findall(r'(?m)^#{1,6}\s+(.+?)\s*$', open(path, encoding='utf-8').read())
        slugs[os.path.normpath(path)] = {re.sub(r'\s', '-', re.sub(r'[^\w\s-]', '', h.replace('`', '').replace('*', '').lower())) for h in heads}
    for path in md:
        text = open(path, encoding='utf-8').read()
        for m in re.finditer(r'(?<!\!)\[[^\]]*\]\(([^)\s#]*)#([^)\s]+)\)', text):
            target = os.path.normpath(os.path.join(os.path.dirname(path), m.group(1))) if m.group(1) else os.path.normpath(path)
            if target in slugs:
                c.check(m.group(2) in slugs[target], '%s: the anchor "%s#%s" exists' % (rel(path), m.group(1), m.group(2)))
    # HTML <img> tags (the screenshots of the web page): the image exists, has a text alternative and a width
    for path in md:
        for tag in re.findall(r'<img\b[^>]*>', open(path, encoding='utf-8').read()):
            src = re.search(r'src="([^"]+)"', tag)
            c.check(bool(src) and os.path.exists(os.path.normpath(os.path.join(os.path.dirname(path), src.group(1)))),
                    '%s: the image %s exists' % (rel(path), src.group(1) if src else tag[:40]))
            c.check(bool(re.search(r'alt="[^"]{5,}"', tag)) and bool(re.search(r'(?:width|height)="\d+%?"', tag)),
                    '%s: the image %s has an alt text and a size' % (rel(path), src.group(1) if src else tag[:40]))
    guide = open(os.path.join(REPO, 'docs/03-web-page.md'), encoding='utf-8').read()
    shots = sorted(os.listdir(os.path.join(REPO, 'docs/images/web')))
    c.check(len(shots) >= 100 and all(n.endswith('.png') for n in shots), '%d screenshots of the web page' % len(shots))
    for n in shots:
        c.check(guide.count('src="images/web/' + n + '"') == 1, 'the web guide shows %s exactly once' % n)
    for href in re.findall(r'<a href="([^"]+)"><img', guide):          # a click on a whole-page image opens it full size
        c.check(os.path.exists(os.path.join(REPO, 'docs', href)), 'the full-size link %s exists' % href)
    # the seven tabs, each as a whole page on a phone (16:9 portrait, 1080 x 1920) and on a computer (1920 x 1200)
    for tab in ('effects', 'presets', 'recordings', 'tuner', 'settings', 'terminal', 'stats'):
        for kind, size in (('phone', (1080, 1920)), ('pc', (1920, 1200))):
            f = os.path.join(REPO, 'docs/images/web/pg-%s-%s.png' % (tab, kind))
            c.check(os.path.exists(f), 'whole-page screenshot of the %s tab (%s) exists' % (tab, kind))
            if os.path.exists(f):
                with open(f, 'rb') as fh:
                    head = fh.read(24)
                c.check(struct.unpack('>II', head[16:24]) == size, 'the %s tab (%s) is %d x %d pixels' % (tab, kind, size[0], size[1]))
    c.check(guide.count('<img ') == len(shots), 'the web guide has one image per screenshot (%d)' % len(shots))
    for n in re.findall(r'<img src="images/web/([^"]+)"', guide):
        c.check(n in shots, 'the web guide only uses published screenshots (%s)' % n)
    for chapter in re.split(r'(?m)^## ', guide):                  # every tab starts with the whole page, nothing framed
        m = re.match(r'([2-9])\. ', chapter)
        if m:
            c.check('images/web/pg-' in chapter.split('\n### ')[0], 'section %s of the web guide starts with a whole page' % m.group(1))
    c.contains(open(os.path.join(REPO, 'README.md'), encoding='utf-8').read(), 'docs/images/web/pg-00-overview.png',
               'the README shows the seven tabs of the page')
    c.contains(open(os.path.join(REPO, 'README.md'), encoding='utf-8').read(), 'docs/03-web-page.md', 'the README links the web guide')
    readme = open(os.path.join(REPO, 'README.md'), encoding='utf-8').read()
    c.contains(readme, 'docs/images/schema-cablage.jpg', 'the README shows the wiring diagram')
    # README layout: every section folds (markdown only renders inside <details> after a blank line), the logo is shown
    c.check(readme.count('<details') == readme.count('</details>') >= 9, 'the README has balanced collapsible blocks (%d)' % readme.count('<details'))
    for title in ('Start here', 'Wiring diagram', 'What it does', 'The web page',
                  'Project status \u2014 please read before you start',
                  'Quick install', 'Repository layout', 'Tests', 'Author, licence and credits'):
        c.contains(readme, '<summary><h2>%s</h2></summary>' % title, 'the README section "%s" is a collapsible block' % title)
    c.check(not re.search(r'</summary>\n[^\n]', readme), 'a blank line follows every <summary> (needed to render the markdown inside)')
    intro = re.sub(r'<!--.*?-->', '', readme.split('<details', 1)[0], flags=re.S)       # what a visitor reads before any drawer
    c.check(len(re.findall(r'[A-Za-z]{3,}', intro)) >= 80, 'the README opens with a visible introduction (%d words)' % len(re.findall(r'[A-Za-z]{3,}', intro)))
    c.check(not re.search(r'(?m)^## ', readme), 'the README sections are all inside collapsible blocks')
    c.check('<div' not in readme and '</div>' not in readme, 'the README has no stray <div> markup')
    for name, size in (('logo.png', (512, 512)), ('social-preview.png', (1280, 640))):
        with open(os.path.join(REPO, 'docs/images', name), 'rb') as fh:
            head = fh.read(24)
        c.check(struct.unpack('>II', head[16:24]) == size, '%s is %d x %d pixels' % (name, size[0], size[1]))
    c.check(os.path.getsize(os.path.join(REPO, 'docs/images/social-preview.png')) < 1000000, 'the social preview is under 1 MB (GitHub limit)')
    c.check(os.path.getsize(os.path.join(REPO, 'docs/images/schema-cablage.jpg')) > 100000, 'the diagram is in the repository')
    check_media(c, readme)
    check_credits(c, readme)
    check_print_layout(c, readme)
    check_release_text(c, readme)
    licence = open(os.path.join(REPO, 'LICENSE'), encoding='utf-8').read()
    c.contains(licence, 'MIT License', 'MIT licence')
    c.contains(licence, 'Copyright (c) 2026 ' + AUTHOR, 'the licence names the author as the copyright holder')
    c.contains(readme, AUTHOR, 'the README names the author')


# ------------------------------------------------------------------------------------- photos and videos
JPEG_PLAIN = {0xE0, 0xDB, 0xC0, 0xC1, 0xC2, 0xC4, 0xDD, 0xDA}      # JFIF header, tables, picture: nothing that identifies anyone


def jpeg_segments(data):
    """The marker of every segment of a JPEG file, up to the image data (to find hidden metadata)."""
    out, pos = [], 2
    while pos + 4 <= len(data) and data[pos] == 0xFF:
        marker = data[pos + 1]
        out.append(marker)
        if marker == 0xDA:                                   # start of scan: the picture itself follows
            break
        pos += 2 + struct.unpack('>H', data[pos + 2:pos + 4])[0]
    return out


def mp4_boxes(data):
    out, pos = [], 0
    while pos + 8 <= len(data):
        size, kind = struct.unpack('>I4s', data[pos:pos + 8])
        if size == 1:
            size = struct.unpack('>Q', data[pos + 8:pos + 16])[0]
        out.append(kind.decode('latin-1'))
        pos += max(size, 8)
    return out


def check_credits(c, readme):
    """The credits name the author, the six months of the project and Claude, who worked on it, with the numbers of the
    conversation (the PDF takes this section as appendix C)."""
    credits = readme[readme.index('<summary><h2>Author, licence and credits</h2></summary>'):]
    credits = credits[:credits.index('</details>')]
    c.check('**Guillaume HAOUY**' in credits and 'from May to December 2026' in credits, 'the credits name the author and the six months of the project')
    c.check('### Built with Claude' in credits and 'Anthropic' in credits, 'the credits credit Claude, the AI assistant of Anthropic')
    c.check('**17,590 messages** (8,784 from the author and 8,806 from Claude)' in credits, 'the credits give the messages: the total, then each side')
    c.check(8784 + 8806 == 17590, 'the two sides add up to the total')
    c.check('Claude Sonnet 4.5' in credits and 'Claude Sonnet 5.5' in credits, 'the credits say from which model to which')
    c.check('a week' in credits and 'one day' in credits, 'the credits say what a day with the later model is worth')
    c.check('### Claude in numbers' in credits, 'the credits have their numbers')
    table = credits[credits.index('### Claude in numbers'):]
    for need in ('| **Period** | 31 May to 4 December 2026: 187 days, 82 of them with work |',
                 '| **Messages** | 17,590 (8,784 from the author, 8,806 from Claude) |', '176 sessions', '3,111 calls',
                 '| **Files sent by the author** | 390 ', '| **The last two days**',
                 '| **Approximate cost** | about 135 euros: 22 euros a month for the 187 days of the project |'):
        c.check(need in table, 'the numbers say: %s' % need.strip('| ')[:50])
    c.check(round(187 / 30.4 * 22) == 135, 'the cost is 22 euros a month over the 187 days')
    c.check(not re.search(r'(?i)busiest|record day|per month|each month', table), 'no breakdown by month and no record day')
    c.check(open(os.path.join(REPO, 'LICENSE'), encoding='utf-8').read().count('Guillaume HAOUY') == 1, 'the copyright line of the licence stays the author\'s')
    build = open(os.path.join(REPO, 'docs/book/build.py'), encoding='utf-8').read()
    c.check('with <b>Claude</b> (Anthropic)' in build, 'the covers of the PDF credit Claude next to the author')


def check_release_text(c, readme):
    """The README sends the reader to the PDF of the release directly: the zip is not needed to read the guide."""
    start = readme[readme.index('<summary><h2>Start here</h2></summary>'):]
    start = start[:start.index('**Prefer to read it here?**')]
    url = 'https://github.com/GuillaumeGTHB/RG2W-The-Open-Source-Guitar/releases/latest/download/RG2W-Guide.pdf'
    c.check(url in start, 'the README links straight to RG2W-Guide.pdf of the latest release')
    c.check('do **not** have to download or unzip the zip' in start, 'the README says that the zip is not needed to read the guide')
    c.check('unzip it and open' not in start, 'the README no longer sends the reader through the zip')
    guides = open(os.path.join(REPO, 'docs/README.md'), encoding='utf-8').read()
    c.check('attached to each\nrelease on GitHub as a file of its own (`RG2W-Guide.pdf`)' in guides, 'the guides say that the PDF is attached to the release')


def check_print_layout(c, readme):
    """The printed book: page 1 the cover, page 2 blank, the first page of the book on page 3, the page before the last blank,
    the last page the back cover, an even number of pages; the QR code of the back cover reads as the address of the repository."""
    build = open(os.path.join(REPO, 'docs/book/build.py'), encoding='utf-8').read()
    c.check('body = [self.cover(), BLANK, self.toc(), self.chapter_html(self.front)]' in build, 'the book starts with the cover and a blank page')
    c.check('body += [BLANK] * (spare + 1) + [self.back_cover()]' in build, 'the book ends with a blank page and the back cover')
    c.check('want = spare ^ (total & 1)' in build, 'the builder adds a blank page when the number of pages is odd')
    qr_path = os.path.join(REPO, 'docs/images/qr-repo.svg')
    c.check(os.path.isfile(qr_path), 'the QR code of the back cover is in the repository')
    sys.path.insert(0, os.path.join(REPO, 'docs/book'))
    try:
        import make_qr
        rows = make_qr.parse(open(qr_path, encoding='utf-8').read())
        c.check(len(rows) >= 21 and all(len(r) == len(rows) for r in rows), 'the QR code is a square of modules (%d)' % len(rows))
        url = make_qr.default_url()
        c.check(url.startswith('https://github.com/') and url in readme, 'the address of the repository is the one of the README')
        try:
            import cv2      # noqa: F401  (optional: only to read the code back)
        except ImportError:
            print('  (OpenCV is not installed: the QR code is not read back)')
        else:
            c.check(make_qr.decode(rows) == url, 'the QR code reads back as %s' % url)
    finally:
        sys.path.remove(os.path.join(REPO, 'docs/book'))


def check_media(c, readme):
    """The photos and the videos of the README: published without any hidden data, small, playable by every browser."""
    photos_dir, videos_dir = os.path.join(REPO, 'docs/images/photos'), os.path.join(REPO, 'docs/videos')
    photos = sorted(os.listdir(photos_dir))
    pages = [readme] + [open(f, encoding='utf-8').read() for f in sorted(glob.glob(os.path.join(REPO, 'docs/[0-9]*.md')))]
    c.check(len(photos) >= 3 and all(n.endswith('.jpg') for n in photos), '%d photos of the guitar (JPEG)' % len(photos))
    for n in photos:
        data = open(os.path.join(photos_dir, n), 'rb').read()
        c.check(data[:2] == b'\xff\xd8', 'photo %s is a JPEG file' % n)
        # nothing but the JFIF header before the picture: no Exif (GPS position, date, phone model), no XMP, no profile, no comment
        c.check(set(jpeg_segments(data)) - JPEG_PLAIN == set(),
                'photo %s carries no metadata (no GPS position, no date, no camera model)' % n)
        c.check(b'Exif' not in data[:4096] and b'xmp' not in data[:4096].lower(), 'photo %s has no Exif or XMP block' % n)
        c.check(len(data) < 1000000, 'photo %s is under 1 MB (%d bytes)' % (n, len(data)))
        c.check(any(('images/photos/' + n) in text for text in pages), 'a page of the repository shows the photo %s' % n)
    files = sorted(os.listdir(videos_dir))
    videos = [n for n in files if n.endswith('.mp4')]
    c.check(len(videos) == 5, 'five videos of the guitar being played (%d)' % len(videos))
    c.check(files == videos, 'docs/videos holds the five videos and nothing else (the README plays the copies hosted by GitHub)')
    for n in videos:
        data = open(os.path.join(videos_dir, n), 'rb').read()
        boxes = mp4_boxes(data)
        c.check(boxes[:2] == ['ftyp', 'moov'] and 'mdat' in boxes, 'video %s starts playing before it is fully downloaded (moov before mdat)' % n)
        c.check(b'avc1' in data and b'hvc1' not in data and b'hev1' not in data, 'video %s is H.264 (plays in every browser, HEVC does not)' % n)
        c.check(b'\xa9xyz' not in data and b'com.android' not in data and b'location' not in data.lower()[:4096],
                'video %s carries no GPS position and no phone data' % n)
        i = data.find(b'mvhd')
        c.check(i > 0 and struct.unpack('>II', data[i + 8:i + 16]) == (0, 0), 'video %s carries no creation date' % n)
        c.check(len(data) < 10000000, 'video %s is under 10 MB (%d bytes), the GitHub limit for an attached video' % (n, len(data)))
    block = readme[readme.index('<!-- videos:start -->'):readme.index('<!-- videos:end -->')]
    players = re.findall(r'<video\b[^>]*>', block)
    urls = [re.search(r'src="([^"]*)"', t).group(1) for t in players]
    # GitHub keeps a <video> only when it points to its own servers: a file of the repository, or any other address, would be removed
    c.check(len(players) == 5 and all(re.fullmatch(r'https://github\.com/user-attachments/assets/[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}', u) for u in urls),
            'the README has five players, each one pointing to a video hosted by GitHub (user-attachments)')
    c.check(len(set(urls)) == 5, 'the five players show five different videos')
    c.check(all(' controls' in t and re.search(r'width="\d+"', t) for t in players), 'each player has its controls and a width')
    c.check('docs/videos/' not in block and '.webp' not in block, 'the player block does not depend on a file of the repository')
    # one line of five players; under each one only the name of its preset (the videos were uploaded in this order)
    labels = ['Clean', 'Chorus', 'Chorus', 'Disto', 'Disto']
    cells = re.findall(r'<td align="center" valign="bottom" width="20%">(.*?)</td>', block, re.S)
    c.check(block.count('<tr>') == 1 and len(cells) == 5, 'the five players are on one line')
    c.check(sorted(n + '.mp4' for n in ('clean-her', 'chorus-toxicity', 'chorus-when-the-smoke-is-going-down',
                                        'disto-nothing-else-matters', 'disto-altitudes')) == videos, 'the five video files are the expected ones')
    for label, cell in zip(labels, cells):
        c.check(re.sub(r'<video.*?</video>', '', cell, flags=re.S).replace('<br>', '').strip() == '<b>%s</b>' % label,
                'the caption under a player is just the name of its preset (%s)' % label)
    c.check('<table' in block and block.count('</table>') == 1 and len(re.sub(r'<[^>]+>', '', block.replace('<video', '<v')).split()) == 5,
            'no other text in the video block than the five preset names')
    c.check(readme.count('<!-- videos:start -->') == 1 == readme.count('<!-- videos:end -->'),
            'the video block of the README is marked (the PDF edition replaces it by a sentence)')
    c.check(readme.index('<!-- videos:start -->') < readme.index('<details'), 'the videos are in the introduction, above the drawers')
    c.check(readme.index('docs/images/photos/rg2w-front.jpg') < readme.index('<!-- videos:start -->'), 'the photos come first, then the videos')


# ----------------------------------------------------------------------------------------------- personal data
FORBIDDEN = [
    (r'(?i)guillaume(?!gthb)', 'first name (other than the GitHub repository name)'),
    (r'(?i)\bubuntu\b', 'user name of the development machine'),
    (r'/home/claude|scratchpad|/tmp/claude|/mnt/user-data', 'path of the development machine'),
    (r'ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|gho_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}', 'access token'),
    (r'(?i)\b([0-9a-f]{2}:){5}[0-9a-f]{2}\b', 'MAC address'),
    (r'\b[\w.+-]+@[\w-]+\.(?!local\b|service\b)[a-z]{2,}\b', 'e-mail address'),
    (r'(?i)BEGIN (RSA |OPENSSH |EC )?PRIVATE KEY', 'private key'),
    (r'\b(?:192\.168\.(?!4\.1\b)\d+\.\d+|10\.(?!255\.255\.255\b)\d+\.\d+\.\d+)\b', 'real private IP address'),
    (r'(?i)\bpsk\s*=\s*(?!\s*$)(?!<)(?!MyPassword)', 'WiFi password in clear text in a profile'),
]
LOCAL_PATTERNS = os.path.join(HERE, 'forbidden.local.txt')    # never committed (.gitignore): your own secrets, one regex per line
ALLOWED_LINES = (
    'https://github.com/GuillaumeGTHB/RG2W-The-Open-Source-Guitar',
)
AUTHOR = 'Guillaume HAOUY'
AUTHOR_FILES = ('LICENSE', 'README.md')      # the author's name is public in these two files, and nowhere else


def t_no_personal_data(c):
    targets = files('README.md', 'LICENSE', 'ruff.toml', '.gitignore', 'src/**/*', 'docs/*.md', 'examples/**/*',
                    'extras/**/*', 'tools/*.py', 'tools/*.md', 'tests/*.md')
    patterns = list(FORBIDDEN)
    if os.path.exists(LOCAL_PATTERNS):
        with open(LOCAL_PATTERNS, encoding='utf-8') as f:
            patterns += [(line.strip(), 'pattern from tests/forbidden.local.txt') for line in f
                         if line.strip() and not line.startswith('#')]
    scanned = 0
    for path in targets:
        if not os.path.isfile(path) or path.endswith(('.jpg', '.wav')):
            continue
        try:
            text = open(path, encoding='utf-8').read()
        except UnicodeDecodeError:
            c.check(False, '%s: unexpected binary file' % rel(path))
            continue
        scanned += 1
        for allowed in ALLOWED_LINES:
            text = text.replace(allowed, '')
        if rel(path) in AUTHOR_FILES:
            text = text.replace(AUTHOR, '')
        for pattern, what in patterns:
            m = re.search(pattern, text)
            c.check(not m, '%s: %s found (%r)' % (rel(path), what, m.group(0) if m else ''))
    c.check(scanned > 40, '%d files scanned' % scanned)
    for path in files('examples/wifi.txt.example'):
        text = open(path).read()
        c.check(re.search(r'^PASSWORD=\s*$', text, re.M) and re.search(r'^SSID=\s*$', text, re.M),
                'wifi.txt.example: empty SSID and password')
    c.eq([p for p in files('src/boot/**/*', 'src/etc/NetworkManager/system-connections*/**/*') if os.path.isfile(p)], [],
         'no /boot file or NetworkManager profile in src/')
    c.eq([rel(p) for p in files('**/*.tar.gz', '**/*.nmconnection', '**/wifi.txt', '**/terminal_password',
                                '**/__pycache__', '**/*.pyc')], [], 'no backup, WiFi profile or cache in the repository')


# ----------------------------------------------------------------------------------------------- language
FRENCH = re.compile('[\u00e0\u00e2\u00e7\u00e9\u00e8\u00ea\u00eb\u00ee\u00ef\u00f4\u00f9\u00fb\u00fc\u0153\u00c0\u00c9\u00c8\u00ca\u00c7\u00ab\u00bb]'
                    r'|\b(pour|avec|dans|quand|sinon|chaque|aucun|aucune|toujours|jamais|fichiers?|mot de passe)\b')
NOT_ENGLISH_OK = ('src/usr/local/share/guitarfx/web/lang/',)        # the translation files themselves


def t_english_only(c):
    """The repository is written in English: no French left outside the translation files."""
    checked = 0
    for root, dirs, names in os.walk(REPO):
        dirs[:] = [d for d in dirs if d != '.git']
        for name in names:
            path = os.path.join(root, name)
            r = rel(path)
            if r == rel(__file__) or r.startswith(NOT_ENGLISH_OK) or name.endswith(('.jpg', '.wav', '.pyc')):
                continue
            try:
                lines_ = open(path, encoding='utf-8').read().split('\n')
            except UnicodeDecodeError:
                continue
            checked += 1
            hits = [(n, ln) for n, ln in enumerate(lines_, 1) if FRENCH.search(ln) and 'Fran\u00e7ais' not in ln]
            c.check(not hits, '%s: French text left (line %d: %s)' % (r, hits[0][0], hits[0][1].strip()[:80]) if hits else r)
    c.check(checked > 60, '%d files checked' % checked)


def main():
    c = Checker('content')
    for fn in (t_presets, t_code, t_systemd_and_sudoers, t_i18n, t_docs, t_no_personal_data, t_english_only):
        print('-', fn.__name__)
        c.run(fn)
    c.done()


if __name__ == '__main__':
    main()
