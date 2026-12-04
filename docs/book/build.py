#!/usr/bin/env python3
"""Build the single-PDF edition of the RG2W guide from the Markdown files of the repository.

    python3 docs/book/build.py --out RG2W-Guide.pdf --version 1.0.0 --readme-out README.pdf --zip-box

The book is made of the guides in ``docs/`` (one chapter each), the README (split into a first chapter and the
credits) and the two README files of ``examples/`` and ``extras/`` (appendices). The Markdown files stay the only
source: nothing in the book is written twice.

What the script does
  1. reads the chapters, gives every heading a unique identifier, and rewrites every link so that it points inside
     the book (with the page number), to a file of the release zip, or to the repository on GitHub;
  2. prints the whole book with Chromium (cover, contents, part pages, chapters);
  3. reads where every heading landed, fills in the page numbers (contents, cross-references) and prints again until
     the numbers no longer move;
  4. adds the bookmarks, the metadata and the relative links to the files of the zip.

It needs ``markdown-it-py``, ``playwright`` (with its Chromium) and ``pypdf``. It installs nothing and sends nothing.
"""
import argparse
import datetime
import html
import posixpath
import re
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from markdown_it import MarkdownIt

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]

NAMED = '#nameddest='           # fragment that opens a named destination of another PDF
RELLINK = 'http://rellink/'     # placeholder host, turned into a relative link after printing
TREE_IN_ZIP = ('src/', 'tools/', 'examples/', 'extras/')
FILE_IN_ZIP = {'docs/images/schema-cablage.jpg': 'wiring-diagram.jpg', 'docs/images/logo.png': 'rg2w-logo.png',
               'LICENSE': 'LICENSE'}
GUIDE_PDF = 'RG2W-Guide.pdf'
FENCE = re.compile(r'^\s*(```|~~~)')


# ---------------------------------------------------------------------------------------------- the plan of the book
@dataclass
class Piece:
    """A Markdown file (or part of one, or a text) that goes into a chapter."""
    path: str | None = None
    text: str | None = None
    drop: tuple = ()                 # level-2 sections to leave out
    keep: tuple | None = None        # only these level-2 sections (and nothing before the first)
    drop_h1: bool = True
    strip_heading: bool = False      # remove the heading line of the first kept section


@dataclass
class Chapter:
    id: str
    title: str
    tagline: str
    pieces: list
    label: str = ''
    part: 'Part | None' = None
    body: str = ''
    heads: list = field(default_factory=list)       # (level, id, text)

    @property
    def no(self):
        """The number or letter shown beside the title ('' for the introduction and the front chapter)."""
        word = self.label.split()[-1]
        return word if len(word) <= 2 else ''


@dataclass
class Part:
    id: str
    numeral: str
    title: str
    text: str
    chapters: list


WIDE_DIAGRAM = '''<div class="wide-page">

## Wiring diagram, full page

![RG2W wiring diagram](docs/images/schema-cablage.jpg)

*The same diagram, on a page of its own, for printing or for a closer look. Zoom in: the text is readable.*

</div>
'''


def plan(licence_text):
    def ch(cid, title, tagline, *pieces):
        return Chapter(cid, title, tagline, list(pieces))

    readme = 'README.md'
    parts = [
        Part('part-1', '1', 'Meet the guitar',
             'What the guitar is, what it does, how to play it and how to shape its sound. '
             'Start here, whether or not you plan to build one.',
             [ch('glance', 'RG2W at a glance', 'What the project is, what it does and what state it is in.',
                 Piece(readme, drop=('Start here', 'Wiring diagram', 'Repository layout', 'Tests', 'Author, licence and credits'))),
              ch('tour', 'A tour of the guitar', 'Switch on, play, change the sound: the whole guitar in one sitting.',
                 Piece('docs/01-tour.md')),
              ch('sound', 'Sound: presets, plugins and tunings',
                 'How the sound is built, what the presets and the plugins are, and how to build your own.',
                 Piece('docs/02-sound.md')),
              ch('web', 'The web page, tab by tab', 'Every tab and every button, with a screenshot for each step.',
                 Piece('docs/03-web-page.md'))]),
        Part('part-2', '2', 'Build the guitar',
             'The parts and the wiring, the installation of the software, the network and its security. '
             'Follow these chapters in order.',
             [ch('hardware', 'Hardware and wiring', 'Parts, wiring diagram, pinout and the first power-up.',
                 Piece('docs/04-hardware.md'), Piece(text=WIDE_DIAGRAM, drop_h1=False)),
              ch('install', 'Installation', 'From a blank SD card to a working guitar, step by step.',
                 Piece('docs/05-installation.md')),
              ch('wifi', 'WiFi', 'How the guitar joins your network, or creates its own.', Piece('docs/06-wifi.md')),
              ch('security', 'Security: what is protected, what is not',
                 'What the guitar protects, what it does not, and what to check before sharing anything.',
                 Piece('docs/07-security.md'))]),
        Part('part-3', '3', 'Live with the guitar',
             'Change the sound and the settings, keep the guitar healthy, and fix what goes wrong.',
             [ch('custom', 'Customising and extending',
                 'Edit presets, add plugins, change a pin, the battery pack or the language.',
                 Piece('docs/08-customising.md')),
              ch('maint', 'Maintenance: updates, backups, logs and tests',
                 'Keep the guitar healthy: update it, back it up, read its logs.', Piece('docs/09-maintenance.md')),
              ch('trouble', 'Troubleshooting', 'Symptoms, causes and fixes.', Piece('docs/10-troubleshooting.md'))]),
        Part('part-4', '4', 'Inside the guitar',
             'For those who want to read, check or change the code: how the programs fit together, '
             'and every route of the web server.',
             [ch('how', 'How it works', 'The programs, the start-up and the audio chain.', Piece('docs/11-how-it-works.md')),
              ch('api', 'The HTTP API', 'Every route of the web server.', Piece('docs/12-api.md'))]),
        Part('part-5', '5', 'Reference', 'Quick answers, every command, the words of the project and the role of each file.',
             [ch('faq', 'Frequently asked questions', 'Short answers to the usual questions.', Piece('docs/13-faq.md')),
              ch('cheat', 'Command cheat sheet', 'Every command of the guide, in one place.', Piece('docs/14-cheatsheet.md')),
              ch('gloss', 'Glossary', 'The words of the project.', Piece('docs/15-glossary.md')),
              ch('files', 'The files of the project', 'What each file is for, and where it ends up.',
                 Piece('docs/16-files.md', drop=('docs/: the guides',)))]),
        Part('part-a', 'A', 'Appendices', 'The sample files, an optional protection of the WiFi profiles, and the licence.',
             [ch('examples', 'Examples: sample presets and WiFi file', 'Files to copy and adapt.',
                 Piece('examples/README.md')),
              ch('overlay', 'Protecting the WiFi profile (optional)',
                 'Keep a known-good copy of the network profile, so that a power cut cannot lock you out.',
                 Piece('extras/nm-overlay/README.md')),
              ch('credits', 'Author, licence and credits', 'Who made it, what it may be used for, and what it relies on.',
                 Piece(readme, keep=('Author, licence and credits',), strip_heading=True),
                 Piece(text='## The licence\n\n```\n%s\n```\n' % licence_text.strip(), drop_h1=False))])]
    front = Chapter('howto', 'How to use this guide', 'Where to start, in which order to read, and how the pages are written.',
                    [Piece('docs/README.md', drop=('The PDF edition', 'The guides, in reading order'))], label='Start here')
    n, letter = 0, ord('A')
    for part in parts:
        for c in part.chapters:
            c.part = part
            if part.id == 'part-a':
                c.label = 'Appendix %s' % chr(letter)
                letter += 1
            elif c.id == 'glance':
                c.label = 'Introduction'           # the README: chapter N below is the file docs/NN-*.md
            else:
                n += 1
                c.label = 'Chapter %d' % n
    return front, parts


ZIP_ROWS = [
    ('README.pdf', 'README.pdf', 'the short presentation of the project, with links into this guide'),
    ('screenshots-phone/', None, 'the seven tabs of the web page, phone format (1080 &times; 1920)'),
    ('screenshots-pc/', None, 'the same seven tabs, computer format (1920 &times; 1200)'),
    ('wiring-diagram.jpg', 'wiring-diagram.jpg', 'the wiring diagram, full size'),
    ('sounds/', None, 'the two Bluetooth sounds the guitar plays (<code>bt_connect.wav</code>, <code>bt_disconnect.wav</code>)'),
    ('src/', None, 'the files that run on the guitar: a mirror of the Pi&rsquo;s file system, copied by <code>tools/deploy.py</code>'),
    ('tools/', None, '<code>deploy.py</code> (installs and updates everything) and a translation checker'),
    ('examples/', None, 'a WiFi file to copy and six sample presets'),
    ('extras/', None, 'optional: protection of the WiFi profiles against power cuts'),
    ('LICENSE', 'LICENSE', 'the MIT licence'),
    ('rg2w-logo.png', 'rg2w-logo.png', 'the project logo'),
]


def zip_table(first_row):
    rows = [first_row] + ZIP_ROWS
    out = ['<table class="zipbox"><thead><tr><th>Item</th><th>What it is</th></tr></thead><tbody>']
    for name, link, what in rows:
        cell = '<code>%s</code>' % name
        if link:
            cell = '<a href="%s%s">%s</a>' % (RELLINK, link, cell)
        out.append('<tr><td>%s</td><td>%s</td></tr>' % (cell, what))
    return ''.join(out) + '</tbody></table>'


# ---------------------------------------------------------------------------------------------- compact steps
STEP = re.compile(r'(<h3 id="[^"]*">.*?</h3>\n)(.*?)(?=<h[23] |<hr|<div class="wide-page"|\Z)', re.S)


def group_steps(body):
    """The step-by-step chapter: each '### N.M' block that has a screenshot (and no table or code) becomes a card, and
    consecutive cards flow in two columns, so that a one-line screenshot does not take a page of its own."""
    out, run, pos = [], [], 0

    def flush():
        if run:
            out.append('<div class="steps">%s</div>' % ''.join(run))
            run.clear()

    for m in STEP.finditer(body):
        between = body[pos:m.start()]
        if between.strip():
            flush()
            out.append(between)
        if '<img' in m.group(0) and not re.search(r'<table|<pre', m.group(0)):
            run.append('<div class="step">%s</div>' % m.group(0))
        else:
            flush()
            out.append(m.group(0))
        pos = m.end()
    flush()
    out.append(body[pos:])
    return ''.join(out)


# ---------------------------------------------------------------------------------------------- text helpers
def slug(heading):
    """GitHub's rule for the identifier of a heading, so that the links written for GitHub keep working."""
    text = heading.replace('`', '').replace('*', '').lower()
    return re.sub(r'\s', '-', re.sub(r'[^\w\s-]', '', text))


def plain(text):
    return re.sub(r'[`*]', '', text).strip()


def esc(text):
    return html.escape(text, quote=False)


def flatten_details(text):
    """<details><summary><h2>T</h2></summary> ... </details>  ->  '## T' ... ; other <details> blocks are kept."""
    lines, out, stack, fenced, i = text.split('\n'), [], [], False, 0
    while i < len(lines):
        line = lines[i]
        if FENCE.match(line):
            fenced = not fenced
        if not fenced and re.match(r'^<details(?: open)?>\s*$', line):
            m = re.match(r'^<summary><h2>(.*)</h2></summary>\s*$', lines[i + 1]) if i + 1 < len(lines) else None
            if m:
                out.append('## ' + m.group(1))
                stack.append(True)
                i += 2
                continue
            stack.append(False)
        elif not fenced and line.strip() == '</details>':
            if stack and stack.pop():
                i += 1
                continue
        out.append(line)
        i += 1
    return '\n'.join(out)


def split_sections(text):
    """-> (what comes before the first level-2 heading, [(title, block)]); code fences are respected."""
    pre, secs, fenced = [], [], False
    for line in text.split('\n'):
        if FENCE.match(line):
            fenced = not fenced
        if not fenced and line.startswith('## '):
            secs.append([plain(line[3:]), [line]])
        elif secs:
            secs[-1][1].append(line)
        else:
            pre.append(line)
    return '\n'.join(pre), [(t, '\n'.join(b)) for t, b in secs]


BLANK = '<section class="blank"></section>'


def wave_svg():
    """A decorative audio waveform for the front cover: three lines, full width, fading out at both ends."""
    import math
    width, height, n = 210.0, 22.0, 520
    lines = []
    for color, phase, amp, op in (('#00b4e0', 0.0, 1.0, 0.95), ('#ff6b35', 1.7, 0.75, 0.85), ('#ffffff', 3.1, 0.5, 0.35)):
        pts = []
        for i in range(n + 1):
            x = i / n
            env = math.sin(math.pi * x) ** 1.4
            y = env * amp * (0.62 * math.sin(2 * math.pi * 7 * x + phase) + 0.28 * math.sin(2 * math.pi * 19 * x + 2 * phase)
                             + 0.10 * math.sin(2 * math.pi * 47 * x + phase))
            pts.append('%.2f,%.2f' % (x * width, height / 2 + y * height / 2 * 0.92))
        lines.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="0.32" stroke-linejoin="round" opacity="%s"/>'
                     % (' '.join(pts), color, op))
    return ('<svg class="wave" viewBox="0 0 %d %d" preserveAspectRatio="none" aria-hidden="true">%s</svg>'
            % (width, height, ''.join(lines)))


VIDEOS = re.compile(r'<!-- videos:start -->.*?<!-- videos:end -->', re.S)


def prepare_text(piece, repo_url=''):
    text = piece.text if piece.text is not None else (REPO / piece.path).read_text(encoding='utf-8')
    where = '[the project page on GitHub](%s)' % repo_url if repo_url else 'the project page on GitHub'     # a PDF cannot play a video
    text = VIDEOS.sub(lambda m: '*Five short videos of the guitar being played are on %s.*' % where, text)
    text = flatten_details(text)
    if piece.drop_h1:
        lines, fenced = text.split('\n'), False
        for i, line in enumerate(lines):
            if FENCE.match(line):
                fenced = not fenced
            if not fenced and line.startswith('# '):
                del lines[i]
                break
        text = '\n'.join(lines)
    pre, secs = split_sections(text)
    if piece.keep is not None:
        pre, secs = '', [s for s in secs if s[0] in piece.keep]
    secs = [s for s in secs if s[0] not in piece.drop]
    if piece.strip_heading and secs:
        secs[0] = (secs[0][0], secs[0][1].split('\n', 1)[1])
    return pre.strip('\n') + '\n\n' + '\n\n'.join(b.strip('\n') for _, b in secs) + '\n'


# ---------------------------------------------------------------------------------------------- the book
class Book:
    def __init__(self, opts):
        self.o = opts
        self.md = MarkdownIt('commonmark', {'html': True}).enable('table')
        licence = (REPO / 'LICENSE').read_text(encoding='utf-8')
        readme = (REPO / 'README.md').read_text(encoding='utf-8')
        m = re.search(r'Created by \*\*([^*]+)\*\*', readme)
        self.author = m.group(1) if m else ''
        m = re.search(r'git clone (https://github\.com/[^\s]+?)(?:\.git)?\s', readme)
        self.repo_url = (opts.repo_url or (m.group(1) if m else '')).rstrip('/')
        self.front, self.parts = plan(licence)
        self.chapters = [self.front] + [c for p in self.parts for c in p.chapters]
        for c in self.chapters:
            for piece in c.pieces:
                m = re.match(r'docs/(\d\d)-', piece.path or '')
                if m and str(int(m.group(1))) != c.no:
                    raise SystemExit('%s is chapter %s of the book: rename the file or reorder plan()' % (piece.path, c.no))
        self.reg = {}           # (source file, GitHub slug) -> identifier in the book
        self.top = {}           # source file -> identifier of the chapter that holds it
        self.title = {}         # identifier -> plain title
        self.chapter_of = {}    # identifier -> identifier of its chapter
        self.warnings = []

    # -- step 1: identifiers
    def prepare(self):
        self.parsed = {}
        for ch in self.chapters:
            self.title[ch.id] = ch.title
            self.chapter_of[ch.id] = ch.id
            for k, piece in enumerate(ch.pieces):
                src = piece.path or 'virtual:%s:%d' % (ch.id, k)
                if piece.path and piece.path not in self.top and piece.keep is None:
                    self.top[piece.path] = ch.id
                tokens = self.md.parse(prepare_text(piece, self.repo_url))
                self.parsed[(ch.id, k)] = tokens
                seen = {}
                for i, t in enumerate(tokens):
                    if t.type != 'heading_open':
                        continue
                    raw = tokens[i + 1].content
                    s = slug(raw)
                    n = seen.get(s, 0)
                    seen[s] = n + 1
                    sl = s if n == 0 else '%s-%d' % (s, n)
                    hid = '%s--%s' % (ch.id, sl)
                    t.attrSet('id', hid)
                    text = html.unescape(re.sub(r'<[^>]+>', '', self.md.renderInline(raw)))
                    ch.heads.append((int(t.tag[1]), hid, text))
                    self.title[hid] = text
                    self.chapter_of[hid] = ch.id
                    if piece.path:
                        self.reg[(src, sl)] = hid
        for p in ('README.md',):                      # the README is cited as a whole: it is the first chapter
            self.top.setdefault(p, 'glance')

    # -- step 2: links
    def gh(self, path, frag=''):
        kind = 'tree' if path.endswith('/') or (REPO / path).is_dir() else 'blob'
        return '%s/%s/main/%s%s' % (self.repo_url, kind, path, ('#' + frag) if frag else '')

    def resolve(self, src, url):
        if re.match(r'(https?:|mailto:)', url):
            return 'ext', url
        path, _, frag = url.partition('#')
        tgt = posixpath.normpath(posixpath.join(posixpath.dirname(src), path)) if path else src
        if tgt in self.top:
            hid = self.reg.get((tgt, frag)) if frag else self.top[tgt]
            if hid:
                return 'int', hid
            self.warnings.append('%s: the section "%s" of %s is not in the book' % (src, frag, tgt))
        elif tgt in FILE_IN_ZIP:
            return 'zip', FILE_IN_ZIP[tgt]
        elif tgt.startswith(TREE_IN_ZIP) and not tgt.endswith('/') and (REPO / tgt).exists():
            return 'zip', tgt
        return 'gh', self.gh(tgt, frag)

    def rewrite(self, text, src, mode):
        """mode 'book': links inside the book, with page numbers; mode 'readme': links into the guide PDF."""
        src_dir = posixpath.dirname(src)

        def conv(m):
            url, inner = m.group(1), m.group(3)
            if '<img' in inner:                      # a picture that links to itself: the picture is enough on paper
                return inner
            kind, val = self.resolve(src, url)
            code = re.fullmatch(r'<code>([^<]*)</code>', inner)
            if kind == 'int':
                label = inner
                chap = self.chapters_by_id[self.chapter_of[val]]
                if (code and (code.group(1).endswith('.md') or code.group(1) == 'README')) or inner == 'README':
                    label = esc(chap.title) + ((' &rsaquo; ' + esc(self.title[val])) if val != chap.id else '')
                if mode == 'readme':
                    return '<a href="%s%s%s%s">%s</a>' % (RELLINK, GUIDE_PDF, NAMED, val, label)
                return '<a class="xref" href="#%s">%s<span class="pg"> (p.&nbsp;@@PG:%s@@)</span></a>' % (val, label, val)
            if kind == 'zip':
                label = inner
                if code and code.group(1).endswith(posixpath.basename(val)) and (
                        val in FILE_IN_ZIP.values() or '/' in code.group(1)):
                    label = '<code>%s</code>' % val
                return '<a href="%s%s">%s</a>' % (RELLINK, val, label)
            return '<a href="%s">%s</a>' % (val, inner)

        text = re.sub(r'<a href="([^"]*)"([^>]*)>(.*?)</a>', conv, text, flags=re.S)
        text = re.sub(r'src="(?!https?:|data:|file:)([^"]+)"',
                      lambda m: 'src="%s"' % (REPO / posixpath.normpath(posixpath.join(src_dir, m.group(1)))).as_uri(), text)
        text = re.sub(r'<details>\s*<summary>(.*?)</summary>', r'<div class="fold"><p class="fold-title">\1</p>', text,
                      flags=re.S)
        text = text.replace('</details>', '</div>')
        text = re.sub(r'(<p><strong>[^<]*\?</strong>)\n', r'\1<br>\n', text)          # a question, then its answer on a new line
        text = re.sub(r'(?<!<pre>)<code>([^<]{22,})</code>',                          # long paths may break after a slash
                      lambda m: '<code>%s</code>' % m.group(1).replace('/', '/<wbr>'), text)
        text = re.sub(r'<blockquote>\s*<p><strong>(Warning|Never)', r'<blockquote class="warn"><p><strong>\1', text)
        text = re.sub(r'<blockquote>(?!\s*<p><strong>(?:Warning|Never))', '<blockquote class="note">', text)
        text = re.sub(r'<table>(\s*<thead>\s*<tr>(?:\s*<th[^>]*></th>)+\s*</tr>\s*</thead>)', r'<table class="facts">\1', text)   # no header: a list of facts
        return text

    def render(self):
        self.chapters_by_id = {c.id: c for c in self.chapters}
        for ch in self.chapters:
            parts = []
            for k, piece in enumerate(ch.pieces):
                src = piece.path or 'virtual:%s:%d' % (ch.id, k)
                tokens = self.parsed[(ch.id, k)]
                parts.append(self.rewrite(self.md.renderer.render(tokens, self.md.options, {}), src, 'book'))
            ch.body = ''.join(parts).replace('<div class="wide-page">', '<div class="wide-page" style="page:wide-%s">' % ch.id)
            if ch.id == 'web':
                ch.body = group_steps(ch.body)
            for m in re.finditer(r'<code>([a-z0-9-]+)\.md</code>', ch.body):
                self.warnings.append('%s: a bare mention of %s.md (make it a link)' % (ch.id, m.group(1)))

    # -- step 3: the document
    def hidden_targets(self):
        ids = ['toc'] + [p.id for p in self.parts]
        for ch in self.chapters:
            ids.append(ch.id)
            ids += [h[1] for h in ch.heads]
        return '<div class="hidden-targets">%s</div>' % ''.join('<a href="#%s">.</a>' % i for i in ids)

    def cover(self):
        d = self.o.date
        chips = ''.join('<li>%s</li>' % c for c in ('Live effects &amp; amps', 'Presets', 'Tuner', 'Recorder', 'Battery gauge',
                                                     'Bluetooth', 'Its own WiFi', 'Web page on your phone'))
        return ('<section class="cover"><img class="photo" src="%s" alt=""><img class="logo" src="%s" alt="">'
                '<div class="bar"></div><h1>RG2W</h1><p class="sub">The Open-Source Guitar</p>'
                '<p class="desc">A smart electric guitar built on a Raspberry Pi Zero 2 W: live effects, presets, tuner, '
                'recorder and battery, all controlled from a web page on your phone.</p>'
                '<p class="what"><b>The complete guide.</b> How to play it, how to build it, how to install it, how to '
                'change it, how to look after it, and how it works inside. Nothing else is needed to make the same guitar.</p>'
                '<ul class="chips">%s</ul>%s'
                '<div class="foot"><span class="who"><b>%s</b>, with <b>Claude</b> (Anthropic)</span> &middot; Version %s &middot; %s<br>'
                'Code under the MIT licence &middot; %s</div></section>'
                % ((REPO / 'docs/images/photos/rg2w-front.jpg').as_uri(), (REPO / 'docs/images/logo.png').as_uri(), chips,
                   wave_svg(), esc(self.author), esc(self.o.version), esc(d), esc(self.repo_url.replace('https://', ''))))

    def back_cover(self):
        """The fourth cover: what the guitar is, three pictures, and the QR code of the repository."""
        photos = ''.join('<img src="%s" alt="">' % (REPO / 'docs/images/photos' / (n + '.jpg')).as_uri()
                         for n in ('rg2w-inside', 'rg2w-side', 'rg2w-build'))
        return ('<section class="cover back"><img class="logo-s" src="%s" alt="">'
                '<p class="brand">RG2W<span>The Open-Source Guitar</span></p><div class="bar"></div>'
                '<h2>Switch it on. Play.<br><em>Shape the sound from your phone.</em></h2>'
                '<p class="lead">RG2W looks like an ordinary electric guitar. In its body, a Raspberry Pi Zero 2 W runs a chain of '
                'effects and amplifier simulations that you edit live, from a web page served by the guitar itself: no computer, '
                'no pedalboard. This guide shows how to play it, build it, install it, change it, look after it, and how it '
                'works inside.</p>'
                '<ul class="points">'
                '<li><b>Live effects and amplifiers</b>: LV2 plugins (Guitarix, Calf, ToobAmp, Zam), edited while you play.</li>'
                '<li><b>Presets, tuner and recorder</b>, from the web page or from the guitar itself: a button, an encoder and '
                'push-pull pots.</li>'
                '<li><b>Battery gauge, Bluetooth and WiFi</b>: your phone can play along, and the guitar makes its own network '
                'when none is around.</li></ul>'
                '<div class="pics">%s</div>'
                '<p class="cap">The electronics in the back of the body, the lower edge with its USB-C socket, and the prototype '
                'during the build.</p>'
                '<div class="qrbox"><div class="qr"><img src="%s" alt="QR code of the project page"></div>'
                '<div class="qrtext"><b>Free and open source</b><br>The code, the wiring diagram, the tests and this guide are '
                'on GitHub, under the MIT licence.<br><span>%s</span></div></div>'
                '<div class="foot"><span class="who"><b>%s</b>, with <b>Claude</b> (Anthropic)</span> &middot; Version %s &middot; %s<br>'
                'Designed, built and tested on the real guitar, from May to December 2026</div></section>'
                % ((REPO / 'docs/images/logo.png').as_uri(), photos, (REPO / 'docs/images/qr-repo.svg').as_uri(),
                   esc(self.repo_url.replace('https://', '')), esc(self.author), esc(self.o.version), esc(self.o.date)))

    def toc(self):
        def row(cls, target, number, label):
            no = '<span class="no">%s</span>' % number if number else ''
            return ('<p class="row %s"><a href="#%s">%s<span class="lbl">%s</span><span class="dots"></span>'
                    '<span class="pn">@@PG:%s@@</span></a></p>' % (cls, target, no, esc(label), target))
        rows = [row('ch-row', self.front.id, '', self.front.title)]
        for part in self.parts:
            rows.append(row('part-row', part.id, '', ('Part %s \u00b7 %s' % (part.numeral, part.title))
                            if part.id != 'part-a' else 'Appendices'))
            for ch in part.chapters:
                rows.append(row('ch-row', ch.id, ch.no, ch.title))
        return '<section class="toc" id="toc"><h1>Contents</h1>%s</section>' % ''.join(rows)

    @staticmethod
    def chapter_html(ch, first_of_part=False):
        kicker = esc(ch.label)
        if ch.part is not None:
            where = 'Part %s \u00b7 %s' % (ch.part.numeral, ch.part.title) if ch.part.id != 'part-a' else 'Appendices'
            kicker = '%s &nbsp;&middot;&nbsp; %s' % (esc(where), esc(ch.label))
        anchor = '<span id="%s"></span>' % ch.part.id if first_of_part and ch.part is not None else ''
        return ('<section class="chapter" style="page:ch-%s"><div class="opener">%s<div class="kicker">%s</div><h1 id="%s">%s</h1>'
                '<p class="tagline">%s</p></div>%s</section>' % (ch.id, anchor, kicker, ch.id, esc(ch.title), esc(ch.tagline), ch.body))

    def page_css(self):
        """Running header (title of the chapter), footer (part and page number): one named page per chapter."""
        def q(text):
            return '"%s"' % text.replace('\\', '\\\\').replace('"', '\\"')
        brand = q('RG2W \u00b7 The Open-Source Guitar')
        out = []
        for ch in self.chapters:
            part = ''
            if ch.part is not None:
                part = 'Part %s \u00b7 %s' % (ch.part.numeral, ch.part.title) if ch.part.id != 'part-a' else 'Appendices'
            out.append('@page ch-%s { @top-left { content: %s } @top-right { content: %s } @bottom-left { content: %s } '
                       '@bottom-right { content: counter(page) } }' % (ch.id, brand, q(ch.title), q(part)))
            if 'class="wide-page"' in ch.body:
                out.append('@page wide-%s { size: A4 landscape; margin: 22mm 20mm 20mm; @top-left { content: %s } '
                           '@top-right { content: %s } @bottom-left { content: %s } @bottom-right { content: counter(page) } }'
                           % (ch.id, brand, q(ch.title), q(part)))
            out.append('@page ch-%s:first { @top-left { content: none; border-bottom: 0 } '
                       '@top-right { content: none; border-bottom: 0 } }' % ch.id)
        out.append('@page toc { @top-left { content: %s } @top-right { content: "Contents" } @bottom-right { content: counter(page) } }'
                   % brand)
        return '\n'.join(out)

    def document(self, pages, spare=0):
        """Printed layout: page 1 the cover, page 2 blank, page 3 the first page of the book; the page before the last
        blank, the last the back cover. `spare` (0 or 1) is one more blank page, so that the number of pages is even."""
        body = [self.cover(), BLANK, self.toc(), self.chapter_html(self.front)]
        for part in self.parts:
            body += [self.chapter_html(c, k == 0) for k, c in enumerate(part.chapters)]
        body += [BLANK] * (spare + 1) + [self.back_cover()]
        css = (HERE / 'book.css').read_text(encoding='utf-8')
        doc = ('<!doctype html><html lang="en"><meta charset="utf-8"><title>RG2W - The Open-Source Guitar: the complete guide'
               '</title><style>%s\n%s</style><body>%s%s</body></html>' % (css, self.page_css(), ''.join(body), self.hidden_targets()))
        return re.sub(r'@@PG:([^@]+)@@', lambda m: str(pages.get(m.group(1), '000')), doc)

    # -- the README as a PDF of its own
    def readme_document(self):
        piece = Piece('README.md', drop_h1=False)
        text = prepare_text(piece, self.repo_url)
        body = self.rewrite(self.md.render(text), 'README.md', 'readme')
        body = re.sub(r'<p><strong>Prefer (?:a book|to read it here)\?</strong>.*?</p>\s*', '', body, flags=re.S)   # the zip is downloaded, and has no docs/
        zip_first = ('%s' % GUIDE_PDF, GUIDE_PDF, 'the complete guide: use, build, install, customise, maintain, understand')
        box = ('<blockquote class="note"><p><strong>What is in this zip.</strong> Everything needed to rebuild the project is here; '
               'nothing else has to be downloaded except what the Pi itself fetches during the installation. This README is the '
               'short presentation; <strong>the guide is the book</strong>.</p></blockquote>' + zip_table(zip_first))
        body = body.replace('</blockquote>', '</blockquote>' + box, 1)
        css = (HERE / 'book.css').read_text(encoding='utf-8')
        css += "@page{margin:16mm 20mm 20mm} img[src*='pg-00-overview']{max-width:60%} h1{font-size:21pt;margin:0 0 10pt;padding-bottom:8pt;border-bottom:3pt solid var(--navy)}"
        return ('<!doctype html><html lang="en"><meta charset="utf-8"><title>RG2W - README</title><style>%s</style><body>%s</body></html>'
                % (css, body))


# ---------------------------------------------------------------------------------------------- printing
def check_page(pg, label):
    """Report broken pictures and anything wider than the page; wrap code blocks that do not fit."""
    broken = pg.evaluate("[...document.images].filter(i => !i.complete || i.naturalWidth === 0).map(i => i.src)")
    wrapped = pg.evaluate("""() => [...document.querySelectorAll('pre')].filter(p => p.scrollWidth > p.clientWidth + 1)
        .map(p => { p.classList.add('wrap'); return p.textContent.slice(0, 50); })""")
    wide = pg.evaluate("""() => { const w = (document.querySelector('section.chapter') || document.body).getBoundingClientRect(); const out = [];
        for (const e of document.querySelectorAll('table, img')) {
          if (e.closest('.cover, .part, .hidden-targets')) continue;
          const r = e.getBoundingClientRect(); if (r.right > w.right + 2) out.push(e.tagName + ' ' + (e.alt || e.textContent).slice(0, 40)); }
        return out; }""")
    print('  %s: broken pictures %d, code blocks wrapped %d, things wider than the page %d' % (label, len(broken), len(wrapped), len(wide)))
    for item in broken + wide:
        print('    !', item)


def print_html(browser, html_text, work, name, **kwargs):
    page_file = work / ('%s.html' % name)
    page_file.write_text(html_text, encoding='utf-8')
    pdf = work / ('%s.pdf' % name)
    pg = browser.new_page(viewport={'width': 642, 'height': 1000})      # 642 px = the width of the text area (170 mm)
    pg.emulate_media(media='print')
    pg.goto(page_file.as_uri())
    pg.evaluate('document.fonts.ready.then(() => true)')
    if name.startswith(('book', 'readme')):
        check_page(pg, name)
    pg.pdf(path=str(pdf), print_background=True, **kwargs)
    pg.close()
    return pdf


def destinations(pdf):
    from pypdf import PdfReader
    r = PdfReader(str(pdf))
    return {str(n).lstrip('/'): r.get_destination_page_number(d) + 1 for n, d in r.named_destinations.items()}, len(r.pages)


def assemble(book, base_pdf, pages, out):
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import BooleanObject, DictionaryObject, NameObject, TextStringObject
    w = PdfWriter(clone_from=PdfReader(str(base_pdf)))
    # bookmarks
    idx = lambda key: pages[key] - 1                                                    # noqa: E731
    w.add_outline_item('Cover', 0)
    w.add_outline_item('Contents', idx('toc'))
    _headings(w, book.front, {1: w.add_outline_item(book.front.title, idx(book.front.id), is_open=False)}, idx)
    for part in book.parts:
        item = w.add_outline_item(('Part %s: %s' % (part.numeral, part.title)) if part.id != 'part-a' else 'Appendices',
                                  idx(part.id), bold=True, is_open=True)
        for ch in part.chapters:
            stack = {1: w.add_outline_item(('%s. %s' % (ch.label, ch.title)) if ch.no else ch.title, idx(ch.id), parent=item,
                                           is_open=False)}
            _headings(w, ch, stack, idx)
    w.add_outline_item('Back cover', len(w.pages) - 1)
    # relative links to the files of the zip (they must work wherever the zip is extracted)
    count = 0
    for page in w.pages:
        for a in page.get('/Annots') or []:
            act = a.get_object().get('/A')
            if act is not None and '/URI' in act.get_object():
                uri = str(act.get_object()['/URI'])
                if uri.startswith(RELLINK):
                    act.get_object()[NameObject('/URI')] = TextStringObject(uri[len(RELLINK):])
                    count += 1
    w.add_metadata({'/Title': 'RG2W - The Open-Source Guitar: the complete guide', '/Author': book.author,
                    '/Subject': 'Version %s' % book.o.version,
                    '/Keywords': 'RG2W, guitar, Raspberry Pi Zero 2 W, LV2, PipeWire, mod-host, open source'})
    w.page_mode = '/UseOutlines'
    w._root_object[NameObject('/ViewerPreferences')] = DictionaryObject({NameObject('/DisplayDocTitle'): BooleanObject(True)})
    w.compress_identical_objects(remove_duplicates=True, remove_unreferenced=True)
    with open(out, 'wb') as f:
        w.write(f)
    return count


def _headings(w, ch, stack, idx):
    for lvl, hid, text in ch.heads:
        if lvl > 3:
            continue
        parent = stack[max(k for k in stack if k < lvl)]
        stack[lvl] = w.add_outline_item(text, idx(hid), parent=parent, is_open=False)
        for k in [k for k in stack if k > lvl]:
            del stack[k]


def relink_only(pdf_in, pdf_out):
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import NameObject, TextStringObject
    w = PdfWriter(clone_from=PdfReader(str(pdf_in)))
    n = 0
    for page in w.pages:
        for a in page.get('/Annots') or []:
            act = a.get_object().get('/A')
            if act is not None and '/URI' in act.get_object():
                uri = str(act.get_object()['/URI'])
                if uri.startswith(RELLINK):
                    act.get_object()[NameObject('/URI')] = TextStringObject(uri[len(RELLINK):])
                    n += 1
    w.add_metadata({'/Title': 'RG2W - README'})
    with open(pdf_out, 'wb') as f:
        w.write(f)
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--out', default='RG2W-Guide.pdf', help='the guide (default: %(default)s)')
    ap.add_argument('--readme-out', help='also write the README as a PDF whose links point into the guide')
    ap.add_argument('--version', default='1.0.0')
    ap.add_argument('--date', default=datetime.date.today().strftime('%B %Y'))
    ap.add_argument('--repo-url', help='address of the repository (default: the one in the README)')
    ap.add_argument('--zip-box', action='store_true', help='add the list of the files of the release zip to the first chapter')
    ap.add_argument('--passes', type=int, default=6, help='maximum number of printing passes')
    ap.add_argument('--workdir', help='keep the intermediate files in this folder')
    o = ap.parse_args()

    book = Book(o)
    if o.zip_box:
        extra = ('\n\n## What is in the release zip\n\nThe release zip holds everything needed to rebuild the project; nothing else '
                 'has to be downloaded except what the Pi itself fetches during the installation. On GitHub this guide is a '
                 'set of Markdown files in `docs/`; in the zip it is this single PDF, which is also attached to the release as a file '
                 'of its own.\n\n'
                 + zip_table((GUIDE_PDF, None, 'this guide')) + '\n')
        book.front.pieces.append(Piece(text=extra, drop_h1=False))
    book.prepare()
    book.render()
    for w in sorted(set(book.warnings)):
        print('warning:', w)

    from playwright.sync_api import sync_playwright
    work = Path(o.workdir).resolve() if o.workdir else Path(tempfile.mkdtemp(prefix='rg2w-book-'))
    work.mkdir(parents=True, exist_ok=True)
    pages, pdf, total, spare = {}, None, 0, 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for n in range(1, o.passes + 1):
            pdf = print_html(browser, book.document(pages, spare), work, 'book', prefer_css_page_size=True)
            found, total = destinations(pdf)
            new = {k: found[k] for k in found if k in book.title or k in ('toc',) or k.startswith('part-')}
            want = spare ^ (total & 1)              # an odd number of pages: one more blank page before the back cover
            stable = new == pages and want == spare
            print('pass %d: %d pages, %d targets%s' % (n, total, len(new), ' (stable)' if stable else ''))
            if stable:
                break
            pages, spare = new, want
        else:
            sys.exit('the page numbers did not settle after %d passes' % o.passes)
        wanted = {c.id for c in book.chapters} | {p.id for p in book.parts} | {h[1] for c in book.chapters for h in c.heads} | {'toc'}
        lost = sorted(wanted - set(pages))
        if lost:
            sys.exit('no destination in the PDF for: %s' % ', '.join(lost[:10]))
        links = assemble(book, pdf, pages, o.out)
        print('%s: %d pages, %d relative links' % (o.out, total, links))
        if o.readme_out:
            rd = print_html(browser, book.readme_document(), work, 'readme', prefer_css_page_size=True, display_header_footer=True,
                            header_template='<span></span>',
                            footer_template='<div style="font:8px Inter,Helvetica,sans-serif;color:#7d8590;width:100%;text-align:center">'
                                            'RG2W &middot; README &middot; page <span class="pageNumber"></span> / '
                                            '<span class="totalPages"></span></div>')
            print('%s: %d relative links' % (o.readme_out, relink_only(rd, o.readme_out)))
        browser.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
