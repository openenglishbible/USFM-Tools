#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
#   Reports to help with a translation. They are written in markdown.
#
#   progress      what is done in each book, from the source
#   compare       what differs between two releases, or two editions
#   changes       a draft of the release notes, from what differs
#   consistency   words that are spelt or marked in more than one way
#

import collections
import datetime
import difflib
import getopt
import io
import os
import re
import subprocess
import sys
import tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'transform', 'support'), os.path.join(HERE, '..', 'variant')]
import books
import parseUsfm
import variant

from usfmtc.versification import cached_versification


class ReportError(Exception):
    pass


#
#   READING
#

HEADING = re.compile(r'(mt|mte|ms|s)[0-9]?$')
HIDDEN = re.compile(r'(id|ide|usfm|sts|rem|h[0-9]?|toc[0-9]|mr|sr|r|cl|cp|cd|periph|fr|c|lit)$')


def readFiles(path):
    """ Returns {file name: text} for a directory, or directory@tag for how it was in git """
    if os.path.isdir(path):
        names = [n for n in os.listdir(path) if n.endswith(('.usfm', '.usfm.db')) and not n.startswith('.')]
        files = {}
        for n in names:
            with open(os.path.join(path, n), encoding='utf-8') as f:
                files[n] = f.read()
    else:
        directory, at, tag = path.rpartition('@')
        if not at or not tag or tag.startswith('-'):
            raise ReportError('No such directory: ' + path)
        # The directory might not exist any more
        base = os.path.abspath(directory)
        while not os.path.isdir(base):
            base = os.path.dirname(base)
        git = ['git', '-C', base]
        top = subprocess.run(git + ['rev-parse', '--show-toplevel'], capture_output=True, text=True)
        if top.returncode:
            raise ReportError('Not in a git repository: ' + directory)
        top = top.stdout.strip()
        inside = os.path.relpath(os.path.realpath(directory), os.path.realpath(top))
        tar = subprocess.run(['git', '-C', top, 'archive', '--format=tar', tag, '--', inside], capture_output=True)
        if tar.returncode:
            raise ReportError('Git cannot read %s at %s: %s' % (inside, tag, tar.stderr.decode().strip()))
        files = {}
        with tarfile.open(fileobj=io.BytesIO(tar.stdout)) as t:
            for m in t:
                if m.isfile() and m.name.endswith(('.usfm', '.usfm.db')):
                    files[os.path.basename(m.name)] = t.extractfile(m).read().decode('utf-8')
    if not files:
        raise ReportError('No USFM files in ' + path)
    return files


def bookCode(name, usfm):
    """ From the \\id, or else from the number that the file name starts with """
    if usfm[4:7] in books.silNames and usfm.startswith('\\id '):
        return usfm[4:7]
    number = re.match(r'(\d+)-', name)
    if not number or int(number.group(1)) >= len(books.silNames):
        raise ReportError('Which book is %s? It does not start with an \\id' % name)
    return books.silNames[int(number.group(1))]


def readBooks(path, booklist=None, tags=None):
    """ Returns {book code: USFM}, in order """
    found = {}
    for name, usfm in readFiles(path).items():
        if not usfm.strip():
            continue        # not started
        if booklist and re.sub(r'\.db$', '', name) not in booklist:
            continue
        if name.endswith('.db') and tags:
            usfm = variant.render(usfm, tags).replace("'", '’')
        found[bookCode(name, usfm)] = usfm
    return {code: found[code] for code in books.silNames if code in found}


def verses(usfm):
    """
    Returns {(chapter, verse, kind): text}, where kind is text, heading or note.
    A heading belongs to the verse after it.
    """
    out = collections.OrderedDict()
    chapter, verse = 0, '0'
    headings = []
    note = False

    def add(kind, text):
        key = (chapter, verse, kind)
        out[key] = out.get(key, '') + text

    def place():
        # Now that we know where they belong
        for h in headings:
            add('heading', h + ' ')
        del headings[:]

    for marker, value in parseUsfm.tokenise(parseUsfm.clean(usfm)):
        if marker == 'c':
            place()
            chapter, verse = int(re.match(r'\s*(\d+)', value).group(1)), '0'
        elif marker == 'v':
            verse = value
            place()
            add('text', '')
        elif HEADING.match(marker):
            if value.strip() != '~':
                headings.append(value)
        elif marker in ('f', 'x'):
            note = True
        elif marker in ('f*', 'x*'):
            note = False
            add('note', ' ')
        elif marker == 'text':
            if value.strip():
                place()
            add('note' if note else 'text', value)
        elif not HIDDEN.match(marker) and marker in parseUsfm.PARAGRAPHS:
            add('text', ' ')
    place()
    return collections.OrderedDict((k, ' '.join(v.split())) for k, v in out.items()
                                   if v.strip() or k[2] == 'text' and k[1] != '0')


def reference(code, chapter, verse):
    return '%s %d:%s' % (books.bookNames[books.silNames.index(code) - 1] if code != 'FRT' else 'Front matter',
                         chapter, verse)


def table(headings, rows):
    rows = [[str(c).replace('|', '\\|') for c in r] for r in rows]
    return ['| ' + ' | '.join(r) + ' |' for r in [headings, ['---'] * len(headings)] + rows] + ['']


#
#   PROGRESS
#

BLOCKS = {'ORIGINAL BASE TEXT', 'TAGS', 'STATUS', 'NOTES'}


def remarks(usfm):
    """ Returns {block: [lines]} for the \\rem lines at the start of a book """
    blocks, current = {}, None
    for line in re.split(r'\\c ', usfm)[0].split('\n'):
        if line.startswith('\\rem '):
            line = line[5:].strip()
            if line in BLOCKS:
                current = blocks.setdefault(line, [])
            elif current is not None:
                current.append(line)
    return blocks


def progress(source, booklist=None, tags=None):
    counts = cached_versification('eng')
    rows, problems = [], []
    done = total = 0
    released = {}
    for name, usfm in readFiles(source).items():
        if usfm.strip():
            code = bookCode(name, usfm)
            released[code] = booklist is None or re.sub(r'\.db$', '', name) in booklist
            if not usfm.startswith('\\id '):
                problems.append(name + ' does not start with an \\id')
    texts = readBooks(source, None, tags)
    for code in books.silNames[1:]:
        if code not in bible():
            continue
        name = books.bookNames[books.silNames.index(code) - 1]
        expected = counts[code][-1]
        total += expected
        if code not in texts:
            rows.append([name, '', '0 of %d' % expected, '', ''])
            continue
        present, empty = set(), 0
        try:
            found = verses(texts[code])
            for (chapter, verse, kind), text in found.items():
                if kind == 'text' and verse != '0':
                    # A verse might only have a note to say why it is left out
                    if not text and (chapter, verse, 'note') not in found:
                        empty += 1
                        continue
                    numbers = [int(n) for n in re.findall(r'\d+', verse)] or [0]
                    present.update((chapter, n) for n in range(numbers[0], numbers[-1] + 1))
        except parseUsfm.ParseError as e:
            problems.append('%s cannot be read: %s, line %d' % (name, e, e.lineNumber))
        limit = counts[code]
        present = {(c, v) for c, v in present if 0 < c < len(limit) and 0 < v <= limit[c] - limit[c - 1]}
        done += len(present)
        missing = [(c, str(v)) for c in range(1, len(limit)) for v in range(1, limit[c] - limit[c - 1] + 1)
                   if (c, v) not in present]
        if 0 < len(missing) <= 30:
            problems.append('%s does not have %s' % (name, ranges(missing)))
        blocks = remarks(texts[code])
        status = blocks.get('STATUS', [])
        flags = [s for s in status if s not in ('IN RELEASE', 'DEVELOPMENT ONLY')]
        rows.append([name, 'yes' if booklist and released[code] else '',
                     '%d of %d' % (len(present), expected) if len(present) < expected else 'all %d' % expected,
                     '; '.join(blocks.get('ORIGINAL BASE TEXT', [])), '; '.join(flags) or '(no status)'])
        if booklist:
            if released[code] and 'IN RELEASE' not in status:
                problems.append(name + ' is in the release, but its status does not say IN RELEASE')
            if not released[code] and 'IN RELEASE' in status:
                problems.append(name + ' says IN RELEASE, but is not in the release')
        if len(present) == expected and any(re.match('partial', s, re.I) for s in status):
            problems.append(name + ' says it is partial, but has every verse')
        if len(present) < expected and 'Complete' in status:
            problems.append('%s says it is complete, but has %d of %d verses' % (name, len(present), expected))
        if empty:
            problems.append('%s has verse numbers with no text: %d' % (name, empty))
    out = ['# Progress', '', '%d of %d verses, %.1f%% of the Bible.' % (done, total, 100 * done / total), '']
    out += table(['Book', 'In release', 'Verses', 'Base text', 'Status'], rows)
    if problems:
        out += ['## To look at', ''] + ['* ' + p for p in problems] + ['']
    return out


def bible():
    """ The 66 books """
    return books.silNames[books.silNames.index('GEN'):books.silNames.index('REV') + 1]


#
#   COMPARE
#

QUOTES = str.maketrans('“”‘’', '""""')


def ranges(places):
    """ [(1, '1'), (1, '2'), (2, '5')] is '1:1-2, 2:5' """
    out = []
    for chapter, verse in places:
        if out and out[-1][0] == chapter and out[-1][2].isdigit() and verse.isdigit() \
                and int(out[-1][2]) + 1 == int(verse):
            out[-1][2] = verse
        else:
            out.append([chapter, verse, verse])
    return ', '.join('%d:%s' % (c, a if a == b else a + '-' + b) for c, a, b in out)


def differences(old, new, editions=False, booklist=None, tags=None):
    """
    Returns a dictionary for each book that differs, and {(from, to): times} for the words in the text.
    editions: ignore which kind of quotation marks are used
    """
    a, b = readBooks(old, booklist, tags), readBooks(new, booklist, tags)
    found = []
    changes = collections.Counter()
    for code in books.silNames:
        if code not in a and code not in b:
            continue
        name = 'Front matter' if code == 'FRT' else books.bookNames[books.silNames.index(code) - 1]
        if code not in b or code not in a:
            count = len([k for k in verses(a.get(code) or b[code]) if k[2] == 'text' and k[1] != '0'])
            found.append({'name': name, 'whole': 'new book' if code in b else 'book removed', 'verses': count})
            continue
        was, now = verses(a[code]), verses(b[code])
        real = lambda keys: [k[:2] for k in keys if k[2] == 'text' and k[1] != '0']
        added = real(k for k in now if k not in was)
        removed = real(k for k in was if k not in now)
        lines = []
        kinds = collections.Counter()
        keys = list(now) + [k for k in was if k not in now]
        keys.sort(key=lambda k: (k[0], int((re.findall(r'\d+', k[1]) or [0])[0])))
        for key in keys:
            if key[2] == 'text' and key[1] != '0' and key[:2] in added + removed:
                continue
            x, y = was.get(key, '').split(), now.get(key, '').split()
            same = [w.translate(QUOTES) for w in x], [w.translate(QUOTES) for w in y]
            if x == y or editions and same[0] == same[1]:
                continue
            shown = []
            for op, i, j, k, l in difflib.SequenceMatcher(None, *(same if editions else (x, y)),
                                                          autojunk=False).get_opcodes():
                before, after = ' '.join(x[i:j]), ' '.join(y[k:l])
                if op == 'equal':
                    gap = y[k:l]
                    shown.append(after if len(gap) < 9 else
                                 ' '.join((gap[:3] if k else []) + ['…'] + (gap[-3:] if l < len(y) else [])))
                else:
                    shown.append(' '.join(['~~%s~~' % before] * bool(before) + ['**%s**' % after] * bool(after)))
                    if key[2] == 'text':
                        strip = '.,;:!?“”‘’()'
                        changes[(before.strip(strip), after.strip(strip))] += 1
            kinds[key[2]] += 1
            lines.append('* %s%s %s' % ('%d:%s' % key[:2], '' if key[2] == 'text' else ' (%s)' % key[2],
                                        ' '.join(shown)))
        if lines or added or removed:
            found.append({'name': name, 'whole': '', 'verses': len(real(now)), 'added': added, 'removed': removed,
                          'kinds': kinds, 'lines': lines})
    return found, changes


def compare(old, new, editions=False, booklist=None, tags=None):
    found, changes = differences(old, new, editions, booklist, tags)
    rows, detail = [], []
    for book in found:
        if book['whole']:
            isNew = book['whole'] == 'new book'
            rows.append([book['name'], book['verses'] if isNew else '', '' if isNew else book['verses'], '',
                         book['whole']])
        else:
            added, removed, lines = book['added'], book['removed'], book['lines']
            others = book['kinds']['heading'] + book['kinds']['note']
            rows.append([book['name'], len(added) or '', len(removed) or '', book['kinds']['text'] or '',
                         '%d headings or notes' % others if others else ''])
            detail += ['## ' + book['name'], '']
            detail += ['Added: ' + ranges(added), ''] * bool(added) + ['Removed: ' + ranges(removed), ''] * bool(removed)
            detail += lines + [''] * bool(lines)
    out = ['# Comparison', '', 'From `%s`' % old, '', 'To `%s`' % new, '']
    if not rows:
        return out + ['No differences.', '']
    out += table(['Book', 'Verses added', 'Verses removed', 'Verses changed', 'Also'], rows)
    common = [(x, y, n) for (x, y), n in changes.most_common() if n > 1 and x != y]
    if common:
        out += ['## Changes made more than once', '']
        out += table(['From', 'To', 'Times'], [[x or '(nothing)', y or '(nothing)', n] for x, y, n in common])
    return out + detail


#
#   CHANGES
#

def listed(items):
    return items[0] if len(items) == 1 else ', '.join(items[:-1]) + ' and ' + items[-1]


def draft(old, new, release=None, booklist=None, tags=None, today=None):
    """ A start for the release notes. What the changes were for has to be added by someone who knows """
    found, changes = differences(old, new, False, booklist, tags)
    found = [b for b in found if b['name'] != 'Front matter']
    title = 'Summary of changes in development'
    if release:
        title = 'Summary of changes to the %s Release (%s)' % (release, (today or datetime.date.today()).strftime('%B %Y'))
    out = [title, '-' * len(title), '']
    for whole, text in ('new book', 'Added'), ('book removed', 'Removed'):
        names = [b['name'] for b in found if b['whole'] == whole]
        if names:
            out.append('- %s %s.' % (text, listed(names)))
    same = [b for b in found if not b['whole']]
    for key, text in ('added', 'Added verses:'), ('removed', 'Removed verses:'):
        names = [b['name'] + ' ' + ranges(b[key]) for b in same if b[key]]
        if names:
            out.append('- %s %s.' % (text, '; '.join(names)))
    much = [b for b in same if b['kinds']['text'] >= 0.1 * b['verses']]
    little = [b['name'] for b in same if b not in much and b['kinds']['text']]
    if much:
        out.append('- Revised %s.' % listed(['%s (%d of %d verses)' % (b['name'], b['kinds']['text'], b['verses'])
                                             for b in much]))
    if little:
        out.append('- Small improvements in %s.' % listed(little))
    for kind, text in ('heading', 'section headings'), ('note', 'footnotes'):
        names = [b['name'] for b in same if b['kinds'][kind]]
        if names:
            out.append('- New or changed %s in %s.' % (text, listed(names)))
    words = ['“%s” to “%s” (%d times)' % (x, y, n) for (x, y), n in changes.most_common()
             if n >= 5 and x and y and x.lower() != y.lower()]
    if words:
        out.append('- Changed %s.' % listed(words))
    if len(out) == 3:
        out.append('- No changes to the text.')
    return out + ['']


#
#   CONSISTENCY
#

WORD = re.compile(r"[^\W\d_]+(?:[-’'][^\W\d_]+)*")
OPTIONS = re.compile(r'\[([^\]\[]*:[^\]\[]*)\]')

# The same word in two spellings
SPELLINGS = [('ization', 'isation'), ('izing', 'ising'), ('ized', 'ised'), ('izes', 'ises'), ('ize', 'ise'),
             ('or', 'our'), ('ors', 'ours'), ('ored', 'oured'), ('oring', 'ouring'), ('orable', 'ourable'),
             ('eled', 'elled'), ('eling', 'elling'), ('eler', 'eller'), ('elers', 'ellers'),
             ('ense', 'ence'), ('enses', 'ences'), ('ward', 'wards'), ('gment', 'gement'), ('gments', 'gements')]


def places(found, limit=8):
    return ', '.join(found[:limit]) + (' and %d more' % (len(found) - limit) if len(found) > limit else '')


class Ignored(object):
    """
    What has been looked at and is right. Each line of the file has a word, for everywhere, or
        word: Luke 1:11, Genesis 3, Jude
    for a word in some places. Anything after a # is ignored.
    """

    def __init__(self, path=None):
        self.lines = []         # [word, places or None, line, whether it was needed]
        if not path:
            return
        with open(path, encoding='utf-8') as f:
            for number, line in enumerate(f, 1):
                line = line.partition('#')[0].strip()
                if not line:
                    continue
                word, colon, rest = line.partition(':')
                where = [' '.join(p.split()) for p in rest.split(',') if p.strip()]
                for p in where:
                    if re.sub(r' \d+(:\d+(-\d+)?)?$', '', p) not in books.bookNames:
                        raise ReportError('%s, line %d: which book is %s?' % (path, number, p))
                if colon and not where:
                    raise ReportError('%s, line %d: no places after the colon' % (path, number))
                self.lines.append([word.strip().lower().replace("'", '’'), where or None, line, False])

    def keep(self, found, *words):
        """ The places that are left for any of these words """
        for line in self.lines:
            if line[0] in words:
                left = [] if line[1] is None else \
                    [f for f in found if not any(f == p or f.startswith((p + ':', p + ' ')) for p in line[1])]
                line[3] = line[3] or len(left) < len(found)
                found = left
        return found

    def unused(self):
        return [line[2] for line in self.lines if not line[3]]


# These do not start names, so a capital is from the start of a line or a quotation, or is a mistake
SMALL_WORDS = set("""a an the and but or nor for so yet if as at by from in into of on out over to up upon with without
    he she it we they you i me him her us them his its my our their your this that these those who whom whose which what
    when where while why how though although because since until unless than then there here be is are was were do does did
    has have had will would shall should may might can could let not no neither either now also get put
    """.split()) - {'i', 'on', 'put'}


def inName(text, start, end):
    """ Is this word next to another that has a capital, as in Dead Sea or Field of Blood? """
    link = r"(?:(?:of|the|and|by)\s+){0,2}"
    before = re.search(r"([^\W\d_][\w’'-]*)\s+" + link + '$', text[:start])
    after = re.match(r"(?:’s?)?\s+" + link + r"([^\W\d_][\w’'-]*)", text[end:])
    first = before and not re.search(r'[\w,;]\s+[“‘(]*$', text[:before.start(1)])     # starts a sentence
    return bool(before and before.group(1)[0].isupper() and before.group(1) != 'I'
                and not (first and before.group(1).lower() in SMALL_WORDS)
                or after and after.group(1)[0].isupper() and after.group(1) != 'I')


def consistency(source, booklist=None, tags=None, pair=('us', 'cth'), ignore=None):
    ignored = Ignored(ignore)
    marked = collections.Counter()              # (us, cth) in lower case: times
    plain = collections.defaultdict(list)       # word in lower case: where it is not marked
    for code, usfm in readBooks(source, booklist).items():
        if code == 'FRT':
            continue
        for m in OPTIONS.finditer(usfm):
            options = {}
            for option in m.group(1).split('|'):
                names, _, text = option.partition(':')
                for n in names.split(','):
                    options[n.strip()] = text
            if pair[0] in options and pair[1] in options:
                x, y = [WORD.findall(options[p].lower()) for p in pair]
                if len(x) == len(y):
                    marked.update((p, q) for p, q in zip(x, y) if p != q)
        # What is left when the marked words are gone
        usfm = OPTIONS.sub(lambda m: ' ' if re.search(r'[\[|,](%s)[,:]' % '|'.join(pair), m.group(0))
                           else variant.render(m.group(0), tags), usfm)
        for (chapter, verse, kind), text in verses(usfm).items():
            for w in WORD.findall(text):
                plain[w.lower()].append(reference(code, chapter, verse))
    rows = []
    for (x, y), n in marked.most_common():
        for word, edition, other in ((x, pair[1], y), (y, pair[0], x)):
            left = ignored.keep(plain.get(word, []), word)
            if left:
                rows.append([word, '%s has %s' % (edition, other), n, len(left), places(left)])
    rows.sort(key=lambda r: (r[3] > r[2], r[0]))
    out = ['# Consistency', '']
    if rows:
        out += ['## Marked for %s and %s in some places but not others' % pair, '',
                'Some will be right: a word can be the same in both editions in one sense and not in another.', '']
        out += table(['Word', 'Where marked', 'Times marked', 'Times not marked', 'Where not marked'], rows)

    # The rest is about a single edition
    words = collections.defaultdict(list)       # in lower case
    where = collections.defaultdict(list)       # as written, but not at the start of a sentence
    context = {}                                # (as written, place): the words around it
    for code, usfm in readBooks(source, booklist, tags).items():
        if code == 'FRT':
            continue
        for (chapter, verse, kind), text in verses(usfm).items():
            if kind != 'heading':
                for m in WORD.finditer(text):
                    place = reference(code, chapter, verse)
                    words[m.group(0).lower()].append(place)
                    if re.search(r'[\w,;] $', text[:m.start()]):
                        w = m.group(0)
                        if w[0].isupper() and inName(text, m.start(), m.end()):
                            continue
                        where[w].append(place)
                        context.setdefault((w, place), '%s**%s**%s' % (
                            re.search(r'(\S+\s+){0,3}\S*$', text[:m.start()]).group(0), w,
                            re.match(r'\S*(\s+\S+){0,3}', text[m.end():]).group(0)))

    rows = []
    for w in sorted(words):
        for a, b in SPELLINGS:
            if w.endswith(a) and w[:-len(a)] + b in words and len(w) > len(a) + 2 and w != 'steward':
                rows.append((w, w[:-len(a)] + b))
        if '-' in w and w.replace('-', '') in words:
            rows.append((w, w.replace('-', '')))
    rows = [[x, len(words[x]), y, len(words[y]), ignored.keep(min(words[x], words[y], key=len), x, y)] for x, y in rows]
    rows = [r[:4] + [places(r[4])] for r in rows if r[4]]
    if rows:
        out += ['## Spelt two ways in the same edition', '']
        out += table(['Spelling', 'Times', 'Spelling', 'Times', 'Where the rarer one is'], rows)

    lower, upper, small = [], [], []
    for w in sorted(words):
        x, y = where.get(w, []), where.get(w.capitalize(), [])
        few, many = sorted((x, y), key=len)
        if len(many) < 10 or len(few) * 20 > len(many):
            continue
        few = ignored.keep(few, w)
        if few:
            rare = w if y is many else w.capitalize()
            shown = ['%s: %s' % (p, context[(rare, p)]) for p in list(dict.fromkeys(few))[:4]]
            more = len(set(few)) - len(shown)
            row = [rare, len(few), len(many), '; '.join(shown) + (' and %d more' % more if more else '')]
            (lower if y is many else small if w in SMALL_WORDS else upper).append(row)
    for rows, heading, about in (
            (lower, 'Without a capital, but usually with one', ''),
            (upper, 'With a capital, but usually without one', 'Those next to another capital, like Dead Sea, are left out.'),
            (small, 'A capital in the middle of a sentence',
             'From the start of a line of poetry or a quotation, or because a full stop is missing.')):
        if rows:
            out += ['## ' + heading, ''] + [about, ''] * bool(about)
            out += table(['Word', 'Times', 'Times the usual way', 'Where'], rows)
    if ignored.unused():
        out += ['## No longer needed in the list of what to ignore', ''] + ['* ' + u for u in ignored.unused()] + ['']
    if len(out) == 2:
        out += ['Nothing found.', '']
    return out


#
#   SCRIPT
#

def usage():
    print("""
        USFM-Tools Report
        -----------------

        report progress    -s source [-b booklist]
        report compare     --from=directory --to=directory [--editions]
        report changes     --from=directory --to=directory [--release=2026.12]
        report consistency -s source [-b booklist] [--ignore=file]

        Directories hold .usfm or .usfm.db files. For how one was in an earlier release,
        add the git tag: /path/to/usfm@2025.6

        -h or --help for these options
        -s or --source for directory of source files
        -b or --booklist to limit books to the list in this file. For progress, these are the books in the release
        -t or --tags for hyphen separated list of tags to use for .usfm.db files (us-nrsv-neut-gehenna-ioudaioi)
        -o or --output for a file to write to
        --from and --to for what to compare
        --editions to ignore differences in quotation marks
        --release for the name of the release in the title
        --ignore for a file of what has been checked and is right. Each line is a word,
          or a word and places: altar: Luke 1:11, Genesis 3, Jude
    """)


def main(argv):
    if not argv or argv[0] in ('-h', '--help'):
        usage()
        return 0 if argv else 2
    try:
        opts, rest = getopt.getopt(argv[1:], 'hs:b:t:o:', ['help', 'source=', 'booklist=', 'tags=', 'output=',
                                                          'from=', 'to=', 'editions', 'release=', 'ignore='])
    except getopt.GetoptError as e:
        print(e)
        usage()
        return 2
    options = {{'-h': 'help', '-s': 'source', '-b': 'booklist', '-t': 'tags', '-o': 'output'}.get(k, k[2:]): v
               for k, v in opts}
    needed = {'progress': ['source'], 'consistency': ['source'], 'compare': ['from', 'to'],
              'changes': ['from', 'to']}.get(argv[0])
    if 'help' in options or rest or needed is None or [n for n in needed if not options.get(n)]:
        usage()
        return 0 if 'help' in options else 2
    try:
        booklist = None
        if options.get('booklist') and options['booklist'] != 'all':
            with open(options['booklist'], encoding='utf-8') as f:
                booklist = [line.strip() for line in f if line.strip()]
        tags = options.get('tags', 'us-nrsv-neut-gehenna-ioudaioi').split('-')
        if argv[0] == 'progress':
            out = progress(options['source'], booklist, tags)
        elif argv[0] == 'consistency':
            out = consistency(options['source'], booklist, tags, ignore=options.get('ignore'))
        elif argv[0] == 'changes':
            out = draft(options['from'], options['to'], options.get('release'), booklist, tags)
        else:
            out = compare(options['from'], options['to'], 'editions' in options, booklist, tags)
        if options.get('output'):
            with open(options['output'], 'w', encoding='utf-8') as f:
                f.write('\n'.join(out))
        else:
            print('\n'.join(out))
    except parseUsfm.ParseError as e:
        print('ERROR: %s, line %d: %s' % (e, e.lineNumber, e.line), file=sys.stderr)
        return 1
    except (ReportError, OSError) as e:
        print('ERROR: %s' % e, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
