#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
#   Reports to help with a translation. They are written in markdown.
#
#   progress      what is done in each book, from the source
#   compare       what differs between two releases, or two editions
#   consistency   words that are spelt or marked in more than one way
#

import collections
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


def compare(old, new, editions=False, booklist=None, tags=None):
    """ editions: ignore which kind of quotation marks are used """
    a, b = readBooks(old, booklist, tags), readBooks(new, booklist, tags)
    rows, detail = [], []
    changes = collections.Counter()
    for code in books.silNames:
        if code not in a and code not in b:
            continue
        name = 'Front matter' if code == 'FRT' else books.bookNames[books.silNames.index(code) - 1]
        if code not in b or code not in a:
            count = len([k for k in verses(a.get(code) or b[code]) if k[2] == 'text' and k[1] != '0'])
            rows.append([name, count if code in b else '', count if code in a else '', '',
                         'new book' if code in b else 'book removed'])
            continue
        was, now = verses(a[code]), verses(b[code])
        real = lambda keys: [k[:2] for k in keys if k[2] == 'text' and k[1] != '0']
        added = real(k for k in now if k not in was)
        removed = real(k for k in was if k not in now)
        lines = []
        texts = others = 0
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
            if key[2] == 'text':
                texts += 1
            else:
                others += 1
            lines.append('* %s%s %s' % ('%d:%s' % key[:2], '' if key[2] == 'text' else ' (%s)' % key[2],
                                        ' '.join(shown)))
        if lines or added or removed:
            rows.append([name, len(added) or '', len(removed) or '', texts or '',
                         '%d headings or notes' % others if others else ''])
            detail += ['## ' + name, '']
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


def consistency(source, booklist=None, tags=None, pair=('us', 'cth')):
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
            if plain.get(word):
                rows.append([word, '%s has %s' % (edition, other), n, len(plain[word]), places(plain[word])])
    rows.sort(key=lambda r: (r[3] > r[2], r[0]))
    out = ['# Consistency', '']
    if rows:
        out += ['## Marked for %s and %s in some places but not others' % pair, '',
                'Some will be right: a word can be the same in both editions in one sense and not in another.', '']
        out += table(['Word', 'Where marked', 'Times marked', 'Times not marked', 'Where not marked'], rows)

    # The rest is about a single edition
    words = collections.defaultdict(list)       # in lower case
    where = collections.defaultdict(list)       # as written, but not at the start of a sentence
    for code, usfm in readBooks(source, booklist, tags).items():
        if code == 'FRT':
            continue
        for (chapter, verse, kind), text in verses(usfm).items():
            if kind != 'heading':
                for m in WORD.finditer(text):
                    place = reference(code, chapter, verse)
                    words[m.group(0).lower()].append(place)
                    if re.search(r'[\w,;] $', text[:m.start()]):
                        where[m.group(0)].append(place)

    rows = []
    for w in sorted(words):
        for a, b in SPELLINGS:
            if w.endswith(a) and w[:-len(a)] + b in words and len(w) > len(a) + 2:
                rows.append((w, w[:-len(a)] + b))
        if '-' in w and w.replace('-', '') in words:
            rows.append((w, w.replace('-', '')))
    if rows:
        out += ['## Spelt two ways in the same edition', '']
        out += table(['Spelling', 'Times', 'Spelling', 'Times', 'Where the rarer one is'],
                     [[x, len(words[x]), y, len(words[y]), places(min(words[x], words[y], key=len))]
                      for x, y in rows])

    rows = []
    for w in sorted(words):
        x, y = where.get(w, []), where.get(w.capitalize(), [])
        few, many = sorted((x, y), key=len)
        if few and len(many) >= 10 and len(few) * 20 <= len(many):
            rows.append([w.capitalize() if y is many else w, len(many), w if y is many else w.capitalize(), len(few),
                         places(few)])
    if rows:
        out += ['## Usually with a capital, or usually without', '']
        out += table(['Usually', 'Times', 'But also', 'Times', 'Where'], rows)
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
        report consistency -s source [-b booklist]

        Directories hold .usfm or .usfm.db files. For how one was in an earlier release,
        add the git tag: /path/to/usfm@2025.6

        -h or --help for these options
        -s or --source for directory of source files
        -b or --booklist to limit books to the list in this file. For progress, these are the books in the release
        -t or --tags for hyphen separated list of tags to use for .usfm.db files (us-nrsv-neut-gehenna-ioudaioi)
        -o or --output for a file to write to
        --from and --to for what to compare
        --editions to ignore differences in quotation marks
    """)


def main(argv):
    if not argv or argv[0] in ('-h', '--help'):
        usage()
        return 0 if argv else 2
    try:
        opts, rest = getopt.getopt(argv[1:], 'hs:b:t:o:', ['help', 'source=', 'booklist=', 'tags=', 'output=',
                                                          'from=', 'to=', 'editions'])
    except getopt.GetoptError as e:
        print(e)
        usage()
        return 2
    options = {{'-h': 'help', '-s': 'source', '-b': 'booklist', '-t': 'tags', '-o': 'output'}.get(k, k[2:]): v
               for k, v in opts}
    needed = {'progress': ['source'], 'consistency': ['source'], 'compare': ['from', 'to']}.get(argv[0])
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
            out = consistency(options['source'], booklist, tags)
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
