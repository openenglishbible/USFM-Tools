# -*- coding: utf-8 -*-
#
#   Checks that a PDF made by the typst, print or largeprint targets has the
#   text of the USFM, by reading the PDF itself with pdftotext.
#
#   A page is running heads, then text, then footnotes, then a page number. The
#   text of all the pages, put together, should be the text of the USFM, and the
#   same for the footnotes. Spaces and hyphens are not compared, as lines end at
#   them, and nor are capitals.
#

import html
import os
import re
import subprocess
import unicodedata

METADATA = {'id', 'ide', 'usfm', 'sts', 'rem', 'h', 'h1', 'h2', 'h3', 'toc1', 'toc2', 'toc3'}
TITLES = re.compile(r'(mt|ms|s)[0-9]?$')
# Where the numbers are to the left of the text, they end before here, in points
MARGIN = 0.7 * 72

QUOTES = str.maketrans('“”‘’', '""\'\'')


def squash(text):
    text = unicodedata.normalize('NFKC', text).lower()
    # Typst makes straight quotation marks curly
    text = text.translate(QUOTES)
    return ''.join(c for c in text if c.isalnum() or unicodedata.category(c)[0] in 'PS' and c not in '-\u2010\u2011')


class Expected:
    """ What one book of the USFM should look like """

    def __init__(self, usfm, margin):
        self.body = []          # text, or a number for where a footnote is
        self.notes = []
        self.numbers = []       # in the margin
        self.name = ''
        self.afterTitle = 0     # where to say which volume it is
        chapter, note = '', None
        titlePage = False
        for m in re.finditer(r'\\(\+?[a-z]+[0-9]?)(\*| ?)([^\\]*)', usfm):
            marker, closing, content = m.group(1).lstrip('+'), m.group(2) == '*', m.group(3)
            if marker == 'h':
                self.name = content.strip()
            if marker in METADATA:
                continue
            if marker == 'periph':
                if titlePage:
                    self.afterTitle = len(self.body)
                titlePage = content.strip() == 'Title Page'
                continue
            if TITLES.match(marker) and content.split('\n')[0].strip() == '~':
                content = content.partition('\n')[2]
            elif marker == 'c':
                chapter = content.strip()
                continue
            elif marker == 'v':
                number, _, content = content.replace('\n', ' ').partition(' ')
                shown = [chapter] * bool(chapter) + [number] * (number != '1')
                chapter = ''
                if margin:
                    self.numbers += shown
                else:
                    self.body += shown
            elif marker == 'f' and not closing:
                note = ''
                self.body.append(None)
                continue
            elif marker == 'f':
                self.notes.append(note)
                note = None
            if note is None:
                self.body.append(content)
            else:
                note += content


def readPages(path):
    """ Returns [[(x, y, right, text)]], for each word on each page """
    pp = subprocess.run(['pdftotext', '-raw', '-bbox', path, '-'], capture_output=True)
    if pp.returncode:
        raise ValueError('pdftotext: ' + pp.stderr.decode().strip())
    word = re.compile(r'<word xMin="([-\d.]+)" yMin="([-\d.]+)" xMax="([-\d.]+)" yMax="[-\d.]+">(.*?)</word>')
    return [[(float(x), float(y), float(right), html.unescape(text)) for x, y, right, text in word.findall(page)]
            for page in pp.stdout.decode('utf-8').split('<page ')[1:]]


def withoutHeads(pages, names):
    """ Takes off the running heads and page numbers """
    names = '|'.join(re.escape(' '.join(n.split())) for n in names)
    heads, maybe, others, feet = [], [], [], []
    for page in pages:
        if page:
            line = ' '.join(w[3] for w in page if abs(w[1] - page[0][1]) < 2)
            m = re.match(r'(%s)( \d+)?(?=\s|$)' % names, line) or re.search(r'(?:^|\s)(%s)( \d+)?$' % names, line)
            (others if not m else heads if m.group(2) else maybe).append(page[0][1])
            feet.append(max(w[1] for w in page))
    # They are always at the same height, above or below everything else. With no
    # chapter number it could be a heading instead, unless it is higher than text goes
    if maybe and min(maybe) < min(others, default=0) - 5:
        heads += maybe
    head = min(heads, default=0)
    foot = max(feet, default=0)
    out = []
    for page in pages:
        body = [w for w in page if w[1] > head + 2]
        last = [w for w in body if abs(w[1] - foot) < 1]
        if len(last) == 1 and last[0][3].isdigit():
            body.remove(last[0])
        out.append(body)
    return out


def comparePdf(paths, usfm, margin):
    """
    paths: the PDF, or its volumes. usfm: [(book, text)] in order. margin: verse
    numbers are in the margin. Returns what is wrong, or None.
    """
    books = [(code, Expected(text, margin)) for code, text in usfm]
    front = [b for code, b in books if code == 'FRT']
    rest = [b for code, b in books if code != 'FRT']
    names = [b.name for b in front + rest if b.name]
    for number, path in enumerate(paths):
        # The books in this volume are however many it takes to get to the end
        volume = 'Volume %d of %d' % (number + 1, len(paths)) if len(paths) > 1 else ''
        problem, used = compareVolume(readPages(path), front, rest, names, margin, volume, number + 1 == len(paths))
        if problem:
            return '%s: %s' % (os.path.basename(path), problem)
        rest = rest[used:]
    return None


def compareVolume(pages, front, rest, names, margin, volume, last):
    text, notes, numbers = '', '', []
    ends = []           # (length of the text at the end of each book, and of the notes and numbers)
    count = 0
    contents = None
    for book in front + rest:
        remaining = iter(book.notes)
        pieces = list(book.body)
        if book in front and volume:
            pieces.insert(book.afterTitle, volume)
        for piece in pieces:
            if piece is None:
                count += 1
                text += str(count)
                notes += str(count) + squash(next(remaining))
            else:
                text += squash(piece)
        numbers += book.numbers
        ends.append((len(text), len(notes), len(numbers)))
        if book in front:
            contents = len(text)

    at = noteAt = 0
    found = []
    listing = False     # in the table of contents
    for i, page in enumerate(withoutHeads(pages, names)):
        if margin:
            found += [n for w in page if w[2] < MARGIN for n in w[3].replace(',', ' ').split()]
            page = [w for w in page if w[2] >= MARGIN]
        got = squash(' '.join(w[3] for w in page))
        if not got:
            continue
        if at == contents:
            # The page numbers in it depend on the layout, and a volume only lists its own books
            entries = re.sub(r'\d', '', got)
            title = re.match(r'(tableof)?contents', entries)
            if title or listing:
                listing = True
                entries = entries[title.end():] if title else entries
                everything = re.sub(r'\d', '', squash(''.join(names)))
                first = squash(names[0])
                if entries in everything or entries.startswith(first) and entries[len(first):] in everything:
                    continue
        # Text and then notes, so the page is the text up to where it first differs, or a little before
        same = len(os.path.commonprefix([got, text[at:at + len(got)]]))
        split = next((n for n in range(same, -1, -1) if notes.startswith(got[n:], noteAt)), None)
        if split is None:
            start = max(0, same - 30)
            return ('page %d differs. First difference:\n      USFM: %s\n      file: %s'
                    % (i + 1, text[at + start:at + same + 30], got[start:same + 30]), 0)
        at += split
        noteAt += len(got) - split
    end = next((n for n, e in enumerate(ends) if e[0] == at), None)
    if end is None or last and end != len(ends) - 1:
        return 'it stops before: ' + text[at:at + 40], 0
    if ends[end][1] != noteAt:
        return 'footnotes are missing, from: ' + notes[noteAt:noteAt + 40], 0
    if margin and found != numbers[:ends[end][2]]:
        n = next((n for n, (a, b) in enumerate(zip(found, numbers)) if a != b), min(len(found), len(numbers)))
        return ('chapter or verse number %d in the margin is %s, but should be %s'
                % (n + 1, ' '.join(found[n:n + 4]), ' '.join(numbers[n:n + 4])), 0)
    return None, end + 1 - len(front)
