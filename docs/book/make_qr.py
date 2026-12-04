#!/usr/bin/env python3
"""Write the QR code of the back cover of the PDF guide: docs/images/qr-repo.svg (the address of the repository).

The book is built from the SVG file, so building the book does not need this script. It needs OpenCV only to write the
file again (pip install opencv-python-headless numpy) and checks that the code reads back as the address before writing it.

    python3 docs/book/make_qr.py [ADDRESS]
"""
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / 'docs/images/qr-repo.svg'
QUIET = 4                                       # modules of white around a code, as the standard asks


def default_url():
    m = re.search(r'git clone (https://github\.com/[^\s]+?)(?:\.git)?\s', (REPO / 'README.md').read_text(encoding='utf-8'))     # as build.py
    return m.group(1)


def matrix(url):
    """The modules of the code (True = dark), without the white border."""
    import cv2
    import numpy as np
    params = cv2.QRCodeEncoder_Params()
    params.correction_level = cv2.QRCodeEncoder_CORRECT_LEVEL_M
    img = cv2.QRCodeEncoder.create(params).encode(url)          # one pixel per module, with a white border of its own
    dark = np.argwhere(img == 0)
    (y0, x0), (y1, x1) = dark.min(axis=0), dark.max(axis=0)       # the finder patterns touch the corners: crop to the modules
    rows = [[bool(v == 0) for v in row[x0:x1 + 1]] for row in img[y0:y1 + 1]]
    return rows


def svg(rows):
    n = len(rows)
    rects = []
    for y, row in enumerate(rows):                              # one rectangle per run of dark modules in a row
        x = 0
        while x < n:
            if row[x]:
                start = x
                while x < n and row[x]:
                    x += 1
                rects.append('<rect x="%d" y="%d" width="%d" height="1"/>' % (start, y, x - start))
            else:
                x += 1
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" shape-rendering="crispEdges" fill="#0d1117">%s</svg>\n'
            % (n, n, ''.join(rects)))


def parse(svg_text):
    """The modules of a code written by svg()."""
    n = int(re.search(r'viewBox="0 0 (\d+) \d+"', svg_text).group(1))
    rows = [[False] * n for _ in range(n)]
    for x, y, w in re.findall(r'<rect x="(\d+)" y="(\d+)" width="(\d+)" height="1"/>', svg_text):
        for k in range(int(w)):
            rows[int(y)][int(x) + k] = True
    return rows


def decode(rows, scale=12):
    """Read the code back, as a phone would: draw it with its white border, and decode it."""
    import cv2
    import numpy as np
    n = len(rows) + 2 * QUIET
    img = np.full((n, n), 255, np.uint8)
    for y, row in enumerate(rows):
        for x, dark in enumerate(row):
            if dark:
                img[y + QUIET, x + QUIET] = 0
    img = cv2.resize(img, (n * scale, n * scale), interpolation=cv2.INTER_NEAREST)
    text, _, _ = cv2.QRCodeDetector().detectAndDecode(img)
    return text


def main():
    url = sys.argv[1] if len(sys.argv) > 1 else default_url()
    rows = matrix(url)
    got = decode(rows)
    if got != url:
        sys.exit('the code reads back as %r, not %r' % (got, url))
    OUT.write_text(svg(rows), encoding='utf-8')
    print('%s: %d x %d modules, reads back as %s' % (OUT.relative_to(REPO), len(rows), len(rows), got))


if __name__ == '__main__':
    main()
