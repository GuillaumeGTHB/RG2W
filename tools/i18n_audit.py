#!/usr/bin/env python3
"""Check the French translation file of the web page.

The page is written in English; ``lang/Français.txt`` holds one line per text:

    English text = Texte français

This script reports:
  * texts used by the page (or by the server, for error messages shown on the
    page) that have no translation;
  * translations that nothing uses any more;
  * duplicate keys, malformed lines, empty translations;
  * ``{name}`` placeholders that differ between the English and French text.

    python3 tools/i18n_audit.py [--root DIR]      # exit code 1 if anything is reported
"""
import argparse
import html
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHARE = 'usr/local/share/guitarfx'
PAGE = SHARE + '/web/index.html'
LANG = SHARE + '/web/lang/Français.txt'
SERVER = 'usr/local/bin/guitarfx-web.py'

JS_STRING = r"""(['"])((?:\\.|(?!\1)[^\\\n])*)\1"""
RE_T_CALL = re.compile(r'(?<![\w.$])t\(\s*' + JS_STRING)
RE_ATTR = re.compile(r'data-i18n(?:-placeholder)?="([^"]*)"')
RE_FAIL = re.compile(r'_fail\(\s*' + JS_STRING)          # Python: same quoting rules are good enough
RE_OUTPUT = re.compile(r"'output':\s*" + JS_STRING)
ESCAPES = {'n': '\n', 't': '\t', "'": "'", '"': '"', '\\': '\\'}


def unescape(s):
    return re.sub(r'\\(u[0-9a-fA-F]{4}|.)',
                  lambda m: chr(int(m.group(1)[1:], 16)) if m.group(1).startswith('u') and len(m.group(1)) == 5
                  else ESCAPES.get(m.group(1), m.group(1)), s)


def placeholders(text):
    return sorted(re.findall(r'\{(\w+)\}', text))


def read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


def parse_translations(text):
    """Return (dict key->value, problems)."""
    table, problems = {}, []
    for n, line in enumerate(text.split('\n'), 1):
        if not line.strip() or line.startswith('#'):
            continue
        eq = line.find(' = ')
        if eq == -1:
            problems.append('ligne %d : pas de « = » (la page l\'ignore) : %s' % (n, line[:60]))
            continue
        key, val = line[:eq].strip(), line[eq + 3:].strip()
        if not key or not val:
            problems.append('ligne %d : clé ou traduction vide : %s' % (n, line[:60]))
            continue
        if key in table:
            problems.append('ligne %d : clé en double : %s' % (n, key[:60]))
        table[key] = val
        if placeholders(key) != placeholders(val):
            problems.append('ligne %d : {variables} différentes entre l\'anglais et le français : %s' % (n, key[:60]))
        if key != line[:eq] or val != line[eq + 3:]:
            problems.append('ligne %d : espaces en trop autour du texte : %s' % (n, key[:60]))
    return table, problems


def used_keys(page, server):
    keys = set()
    for m in RE_ATTR.finditer(page):
        keys.add(html.unescape(m.group(1)))
    for m in RE_T_CALL.finditer(page):
        keys.add(unescape(m.group(2)))
    for rx in (RE_FAIL, RE_OUTPUT):
        for m in rx.finditer(server):
            keys.add(unescape(m.group(2)))
    return {k for k in keys if k.strip()}


def looks_translatable(key):
    """Skip keys that cannot need a translation (symbols, units, pure numbers)."""
    return bool(re.search(r'[A-Za-z]{2,}', key))


def mentioned(key, haystack):
    """True if the key appears as text somewhere in the page or the server code."""
    variants = {key, key.replace("'", "\\'"), key.replace('"', '\\"'), html.escape(key), html.escape(key, quote=False)}
    return any(v in haystack for v in variants)


def audit(root):
    page = read(os.path.join(root, PAGE))
    server = read(os.path.join(root, SERVER))
    table, problems = parse_translations(read(os.path.join(root, LANG)))
    used = used_keys(page, server)
    missing = sorted(k for k in used if k not in table and looks_translatable(k))
    haystack = page + '\n' + server
    unused = sorted(k for k in table if k not in used and not mentioned(k, haystack))
    return table, used, missing, unused, problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--root', default=os.path.join(REPO, 'src'),
                    help='racine de l\'arbre à contrôler (par défaut : src/ du dépôt)')
    args = ap.parse_args(argv)
    table, used, missing, unused, problems = audit(args.root)
    print('%d traductions, %d textes utilisés par la page ou le serveur' % (len(table), len(used)))
    for k in missing:
        print('MANQUANTE : %s' % k)
    for k in unused:
        print('INUTILISÉE : %s' % k)
    for p in problems:
        print('PROBLÈME : %s' % p)
    n = len(missing) + len(unused) + len(problems)
    print('=> %s' % ('rien à signaler' if not n else '%d point(s) à corriger' % n))
    return 1 if n else 0


if __name__ == '__main__':
    sys.exit(main())
