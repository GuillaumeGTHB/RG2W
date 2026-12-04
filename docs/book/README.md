# Building the PDF guide

The guide of the release (`RG2W-Guide.pdf`, attached to the release on its own and also inside the zip) is **built from the Markdown files of this repository**. Nothing in it is written
twice: to change the book, change the Markdown and build it again.

## Build it

You need Python 3.10 or later with three packages, and the Chromium browser that Playwright uses:

```bash
pip install markdown-it-py playwright pypdf
playwright install chromium
python3 docs/book/build.py --out RG2W-Guide.pdf --version 1.0.0
```

The build takes about 15 seconds. Options:

| Option | Meaning |
|---|---|
| `--out FILE` | the guide to write (default `RG2W-Guide.pdf`) |
| `--readme-out FILE` | also write the README as a PDF whose links point into the guide |
| `--version X` | the version printed on the cover (default `1.0.0`) |
| `--date TEXT` | the date printed on the cover (default: the current month) |
| `--repo-url URL` | the address of the repository, for the links to files that are not in the zip (default: the one in the README) |
| `--zip-box` | add the list of the files of the release zip to the first chapter |
| `--workdir DIR` | keep the intermediate HTML and PDF files in this folder |

## What is in the book

| Part of the book | Source |
|---|---|
| front cover (the photo of the guitar), contents (one page: the parts and the chapters), chapter openers, back cover | made by `build.py` (the chapter titles and one-line summaries are in its `plan()` function); the part is written above the title of its chapters, there is no page of its own |
| *How to use this guide* | [`docs/README.md`](../README.md) |
| the *Introduction*, *RG2W at a glance* | the top of [`README.md`](../../README.md) (without *Start here*, the wiring diagram, the repository layout and the tests, which the book covers elsewhere) |
| chapters 1 to 16 | the files of `docs/`: chapter *N* is the file `docs/NN-….md` (the builder stops if they disagree) |
| appendices A and B | [`examples/README.md`](../../examples/README.md) and [`extras/nm-overlay/README.md`](../../extras/nm-overlay/README.md) |
| appendix C | the last section of the README, and the text of `LICENSE` |

The order of the chapters, their titles and their parts are the `plan()` function of `build.py`. A new file of `docs/` appears in
the book only when it is added there.

## The printed book

The PDF is made to be printed and bound, so its pages follow the rules of a printer:

- page 1 is the **front cover**, page 2 is **totally blank** (the inside of the cover), and the contents start on page 3;
- the last page is the **back cover**, and the page before it is **totally blank**;
- the number of pages is even (the builder adds a blank page before the back cover when it is odd);
- the margins are 20 mm on the sides and at the bottom, 22 mm at the top; the covers go to the edge of the sheet (no bleed: ask the
  printer whether it needs 3 mm more);
- the number printed at the foot of a page is the number of the page in the file (the covers and the blank pages count).

The QR code of the back cover is the address of the repository. It is the file `docs/images/qr-repo.svg`, and the build only needs
that file. To write it again (for another address, say), run `python3 docs/book/make_qr.py [ADDRESS]` (it needs OpenCV:
`pip install opencv-python-headless numpy`, and it checks that the code reads back before writing it).

## How it works

1. **Links.** Every heading gets a unique identifier (the GitHub rule, prefixed with the chapter). Every link of the Markdown is
   rewritten: a link to another guide becomes a link inside the book with its page number, a link to a file of the zip becomes a
   relative link, any other link points to the repository on GitHub. A file name written as a link text (`` [`06-wifi.md`](06-wifi.md) ``)
   is replaced by the title of the chapter.
2. **Printing.** Chromium prints the whole book in one go. The running header (chapter title), the footer (part, page number), the
   cover are CSS page rules (`docs/book/book.css`, one named page per chapter). In the chapter on the web page, every step with a
   screenshot is a card, and the cards flow in two columns (`group_steps()` in `build.py`), so that a small screenshot does not
   take a page of its own.
3. **Page numbers.** The first printing tells where every heading landed; the contents and the cross-references are then filled in and
   the book is printed again, until the numbers no longer move (usually two printings).
4. **Finishing.** `pypdf` adds the bookmarks (parts, chapters, sections), the title and author of the document, and turns the
   links to the files of the zip into relative links.

## Checks

`python3 docs/book/build.py` prints a warning for a link to a section that is not in the book and for a file name written in code
that should be a link, and stops if a heading has no destination in the PDF. It also reports pictures that did not load and code
blocks that were too wide for the page (they are wrapped).
