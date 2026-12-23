#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
#   Checks USFM files. Errors are faults that lose text, lose its place or
#   break the output, and make the command fail. Suggestions are matters of
#   style, and do not.
#

import getopt
import os
import re
import sys

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'transform', 'support'))
import books

import usfmtc
from usfmtc.versification import cached_versification

# A new paragraph or line of poetry, which text can follow
PARAGRAPHS = {'p', 'm', 'pmo', 'pmc', 'pmr', 'mi', 'cls', 'pc', 'pr', 'nb', 'd', 'tr', 'ip', 'ipi', 'im', 'imi', 'iex', 'ie', 'lh', 'lf', 'qd'}
PARAGRAPHS |= {m + n for m in ('pi', 'li', 'ph', 'q', 'qm', 'io', 'ili', 'iq') for n in ('', '1', '2', '3', '4')}
# Whole lines, which end the paragraph before them
LINES = {'iot', 'imte', 'sr', 'r', 'mr', 'sp', 'cl', 'cp', 'cd', 'qr', 'qc', 'qa', 'lit', 'periph'}
LINES |= {m + n for m in ('mt', 'mte', 'ms', 's', 'is', 'imt') for n in ('', '1', '2', '3')}
# Not part of the text
METADATA = {'usfm', 'id', 'ide', 'sts', 'rem', 'h', 'h1', 'h2', 'h3', 'toc1', 'toc2', 'toc3'}
BREAKS = {'b', 'pb', 'ib'}
NOTES = {'f', 'fe', 'x'}
# Parts of a note, which do not need to be closed
NOTE_PARTS = {'fr', 'ft', 'fk', 'fq', 'fqa', 'fl', 'fp', 'fv', 'fm', 'fdc', 'xo', 'xt', 'xk', 'xq', 'xot', 'xnt', 'xdc'}
STYLES = {'add', 'bk', 'dc', 'k', 'nd', 'ord', 'pn', 'qt', 'sig', 'sls', 'tl', 'wj', 'em', 'bd', 'it', 'bdit',
          'no', 'sc', 'qs', 'qac', 'rq', 'ca', 'va', 'vp', 'ior', 'fig', 'ndx', 'pro', 'w', 'wg', 'wh'}
TABLE_CELLS = {m + n for m in ('th', 'thr', 'tc', 'tcr') for n in '12345'}

MARKER = re.compile(r'\\(\+?[a-z]+[0-9]?\*?)')

MAX_REFERENCES = 8

UNWANTED = {
    'Unwanted': ['kid', 'lad'],
    'Archaic': ['ere', 'thou', 'thee', 'thine'],
    'Old fashioned': ['befallen', 'lest', 'shall', 'mantle', 'builded', 'she-goat', 'she-donkey', 'she-goats',
                      'she-donkeys', 'jest', 'jesting', 'loin', 'loins', 'awoke', 'fulness'],
    'Inappropriate': ['ass', 'whore', 'harlot', 'crippled', 'cripple', 'lame'],
    'Divine name': ['Jehovah'],
}

# Should be reverence, revere
# Space is needed after 'fear of God ' because of Romans
FEAR_OF_GOD = ['god-fearing', 'fear God', 'fear of God ', r'fear the \nd Lord\nd*', r'fear of the \nd Lord\nd*']


# The end of a sentence, and then a word that does not have a capital
SMALL_LETTER = re.compile(r'([.?!])([”’)\]]*)\s+[“‘(\[]*([^\W\d_][\w’-]*)')
# These can go on after a question or exclamation: Is this not so? says the Lord
GOES_ON = {'say', 'says', 'said', 'saying', 'ask', 'asks', 'asked', 'answered', 'replied', 'cried', 'cries', 'declares',
           'declared', 'exclaimed', 'or', 'and'}


class Book(object):
    """ One file, with what was found in it """

    def __init__(self, filename, usfm):
        self.filename = filename
        self.usfm = usfm
        self.errors = []            # (position, message)
        self.suggestions = []
        self.places = [(0, '', '')] # (position, chapter, verse), in order

    def error(self, position, message):
        self.errors.append((position, message))

    def suggest(self, position, message):
        self.suggestions.append((position, message))

    def suggestAll(self, pattern, message):
        for m in re.finditer(pattern, self.usfm, re.M):
            self.suggest(m.start(), message)

    def text(self):
        """ The words of the verses, without headings and notes. Returns them, and the position of each letter """
        out, positions = [], []
        shown, note = False, None
        markers = list(MARKER.finditer(self.usfm))
        for i, m in enumerate(markers):
            name = m.group(1)
            start, end = m.end(), markers[i + 1].start() if i + 1 < len(markers) else len(self.usfm)
            if note:
                if name != note + '*':
                    continue
                note = None
            elif name in NOTES:
                note = name
                continue
            elif name in PARAGRAPHS or name in BREAKS:
                shown = True
            elif name in METADATA or name in LINES or name == 'c':
                shown = False
            elif name == 'v':
                shown = True
                start += re.match(r'\s*\S*', self.usfm[start:end]).end()
            elif not name.endswith('*'):
                start += self.usfm[start:start + 1] == ' '
            if name in PARAGRAPHS or name in BREAKS or name == 'v':
                out.append(' ')
                positions.append(m.start())
            if shown:
                out.append(self.usfm[start:end])
                positions += range(start, end)
        return ''.join(out), positions

    def reference(self, position):
        chapter = verse = ''
        for p, c, v in self.places:
            if p > position:
                break
            chapter, verse = c, v
        line = 'line %d' % (self.usfm[:position].count('\n') + 1)
        if not chapter:
            return line
        return chapter + (':' + verse if verse else '') + ' (' + line + ')'


class Checker(object):

    def check(self, path, oeb=False):
        """ Prints what is found, and returns the number of errors """
        print('Checking ' + path)
        errors = suggestions = files = 0
        for name in sorted(os.listdir(path)):
            if name.startswith('.') or not name.endswith('.usfm'):
                continue
            files += 1
            try:
                with open(os.path.join(path, name), encoding='utf-8') as f:
                    book = Book(name, f.read())
            except (OSError, UnicodeDecodeError) as e:
                print(name + '\n  ERROR could not be read: ' + str(e))
                errors += 1
                continue
            self.checkStructure(book)
            self.checkVerseCounts(book)
            self.checkParser(book)
            self.checkStyle(book)
            self.checkCapitals(book)
            if oeb:
                self.checkWords(book)
            self.report(book)
            errors += len(book.errors)
            suggestions += len(book.suggestions)
        if files == 0:
            print('  ERROR no .usfm files found')
            errors += 1
        print('%d files: %d errors, %d suggestions' % (files, errors, suggestions))
        return errors

    def report(self, book):
        if not book.errors and not book.suggestions:
            return
        print(book.filename)
        for position, message in sorted(book.errors):
            print('  ERROR ' + book.reference(position) + ': ' + message)
        grouped = {}
        for position, message in sorted(book.suggestions):
            references = grouped.setdefault(message, [])
            if book.reference(position) not in references:
                references.append(book.reference(position))
        for message, references in grouped.items():
            more = len(references) - MAX_REFERENCES
            print('  ' + message + ': ' + ', '.join(references[:MAX_REFERENCES])
                  + (' and %d more' % more if more > 0 else ''))

    #
    #   Errors
    #

    def checkStructure(self, book):
        u = book.usfm
        m = re.match(r'\ufeff?\\id (\S+)', u)
        code = m.group(1) if m else ''
        if code not in books.bookKeys:
            book.error(0, 'does not start with \\id and a book code')
        if u.find('\\\\') != -1:
            for m in re.finditer(r'\\\\', u):
                book.error(m.start(), 'doubled backslash')

        chapter = verse = 0
        chapters = set()
        verses = set()      # in this chapter
        inParagraph = reported = False
        styles = []     # open character styles and notes: (marker, position)

        def closeStyles():
            for name, position in styles:
                book.error(position, '\\%s is not closed before the next paragraph, verse or heading' % name)
            styles.clear()

        def needParagraph(position):
            # Once for each gap, not for every verse in it
            nonlocal reported, remark
            if remark and inParagraph:
                book.error(position, 'text after \\%s is part of it, so it needs \\p, \\m or \\q before it' % remark)
                remark = None
            elif not inParagraph and not reported:
                book.error(position, 'text with no \\p, \\q or other paragraph marker')
                reported = True

        remark = None
        markers = list(MARKER.finditer(u))
        if markers and u[:markers[0].start()].strip('\ufeff \n'):
            book.error(0, 'text before the first marker')
        for i, m in enumerate(markers):
            name = m.group(1)
            position = m.start()
            text = u[m.end():markers[i + 1].start() if i + 1 < len(markers) else len(u)]
            closing = name.endswith('*')
            base = name.strip('+*')

            if name in ('c', 'v') or name in PARAGRAPHS or name in LINES or name in BREAKS or name in METADATA:
                closeStyles()

            if name == 'c' or name in PARAGRAPHS or name in LINES or name in BREAKS:
                remark = None
            if name == 'c':
                inParagraph = inParagraph and not reported
                value = text.split()[0] if text.split() else ''
                if not value.isdigit():
                    book.error(position, '\\c without a chapter number')
                    continue
                book.places.append((position, value, ''))
                if int(value) in chapters:
                    book.error(position, 'chapter %s is repeated' % value)
                elif int(value) != chapter + 1:
                    book.error(position, 'chapter %s follows chapter %d' % (value, chapter) if chapter
                               else 'starts at chapter %s' % value)
                chapters.add(int(value))
                chapter, verse = int(value), 0
                verses = set()
                rest = text.strip()[len(value):].strip()
                if rest:
                    book.error(position, 'text on the \\c line')
            elif name == 'v':
                value = text.split()[0] if text.split() else ''
                n = re.fullmatch(r'(\d+)[a-z]?(?:-(\d+)[a-z]?)?', value)
                if not n:
                    book.error(position, '\\v without a verse number')
                    continue
                book.places.append((position, str(chapter), value))
                if chapter == 0:
                    book.error(position, 'verse before the first \\c')
                first, last = int(n.group(1)), int(n.group(2) or n.group(1))
                partial = re.search('[b-z]', value) and first == verse     # eg 23b after 23a
                if value in verses:
                    book.error(position, 'verse %s is repeated' % value)
                elif first != verse + 1 and not partial:
                    book.error(position, 'verse %s follows verse %d' % (value, verse) if verse
                               else 'chapter starts at verse %s' % value)
                verses.add(value)
                verse = last
                needParagraph(position)
            elif name in PARAGRAPHS:
                inParagraph, reported = True, False
            elif name in LINES:
                inParagraph = reported = False
                line, _, rest = text.partition('\n')
                if not line.strip():
                    book.error(position, '\\%s with no text' % name)
                if rest.strip():
                    needParagraph(m.end() + len(line) + 1)
            elif name in BREAKS:
                inParagraph = reported = False
                if text.strip():
                    book.error(position, '\\%s cannot have text' % name)
            elif name in METADATA:
                # A new line does not end it
                remark = name
                line, _, rest = text.partition('\n')
                if rest.strip():
                    needParagraph(m.end() + len(line) + 1)
            elif name in TABLE_CELLS or base in NOTE_PARTS:
                pass
            elif base in STYLES or base in NOTES:
                if not closing:
                    needParagraph(position)
                    styles.append((name, position))
                elif not styles or name[:-1] not in [s[0] for s in styles]:
                    book.error(position, '\\%s with nothing to close' % name)
                else:
                    while styles[-1][0] != name[:-1]:
                        inner = styles.pop()
                        book.error(inner[1], '\\%s is not closed before \\%s' % (inner[0], name))
                    styles.pop()
                    if text.strip():
                        needParagraph(position)
            else:
                book.error(position, 'unknown marker \\' + name)
        closeStyles()

        if code in books.silNames[1:]:
            expected = books.Books().bookForNumber(books.bookKeys[code]).chapters
            if chapter == 0:
                book.error(0, 'no chapters')
            elif max(chapters) < expected:
                book.error(len(u), 'ends at chapter %d of %d' % (max(chapters), expected))
            elif max(chapters) > expected:
                book.error(len(u), 'has %d chapters, but should have %d' % (max(chapters), expected))

        for m in re.finditer(r'\\v (\S+)\s+(?=\\(?:v|c|s|ms|b)[0-9]?\s)', u):
            book.error(m.start(), 'verse %s has no text' % m.group(1))
        for m in re.finditer(r'\\f \+ (?!\\fr )', u):
            book.error(m.start(), 'footnote without a \\fr reference')
        for m in re.finditer(r'^\\v \d+\n\\(p|q)', u, re.M):
            book.error(m.start(), 'put \\%s before the verse, not after it' % m.group(1))

    def checkVerseCounts(self, book):
        # Against the usual English numbering
        code = book.usfm[4:7]
        if code not in books.silNames[1:]:
            return
        totals = cached_versification('eng')[code]      # verses up to the end of each chapter
        last = {}
        for position, chapter, verse in book.places:
            if verse:
                number = int(re.findall(r'\d+', verse)[-1])
                last[int(chapter)] = max((number, position), last.get(int(chapter), (0, 0)))
        for chapter, (number, position) in last.items():
            if 0 < chapter < len(totals):
                expected = totals[chapter] - totals[chapter - 1]
                if number != expected:
                    book.error(position, 'chapter %d ends at verse %d, but should end at %d'
                               % (chapter, number, expected))

    def checkParser(self, book):
        # A second opinion, from the USFM Technical Committee's own parser
        starts = [0] + [m.end() for m in re.finditer('\n', book.usfm)]
        known = {book.usfm.count('\n', 0, position) for position, message in book.errors}
        try:
            found = usfmtc.USX.fromUsfm(book.usfm).errors or []
        except Exception as e:
            book.error(0, 'usfmtc could not read this: %s: %s' % (type(e).__name__, e))
            return
        for error in found:
            line = error[1].l if len(error) > 1 and hasattr(error[1], 'l') else 0     # counts from 0
            if line not in known:
                book.error(starts[min(max(line, 0), len(starts) - 1)], 'usfmtc: ' + ' '.join(str(error[0]).split()))

    #
    #   Suggestions
    #

    def checkStyle(self, book):
        s = book.suggestAll
        for c in ':.,\'"‘’“”':
            s(re.escape(c + c), 'Doubled ' + c)
        s(r' $', 'Space at the end of a line')
        for c in '.,;':
            s(' ' + re.escape(c), 'Space before ' + c)
        s(r'[.,;:](?![ \n\\”’)0-9]|$)', 'No space after punctuation')
        s(r'—', 'm-dash, should be an n-dash with spaces')
        s(r' -|-$', 'Hyphen, should be an n-dash with spaces')
        s(r'(?<!\s)–', 'n-dash without a space before it')
        # Fine if there is a marker directly after
        s(r'–(?![\\\s])', 'n-dash without a space after it')
        s(r"'", 'Straight apostrophe')
        s(r'\\[pq]\n+\\c ', 'Paragraph marker just before a chapter, should be after it')
        # Section headings belong at the start of a chapter, not the end of the one before
        s(r'^\\s[0-9]? [^\n]*\n+\\c ', 'Heading just before a chapter, should be after it')
        s(r'\\m\s+(?=\\(?:p|m|b|c|s|q|ms|d|pi|nb)[0-9]?\s)', '\\m with no text')
        s(r'\\wj (?:(?!\\wj\*)[\s\S])*?\\f ', '\\wj should stop before a footnote and start again after it')
        s(r'\\em [^\\]+\\nd ', '\\nd inside \\em should be \\+nd')

    def checkCapitals(self, book):
        """ Sentences that start with a small letter """
        text, positions = book.text()
        for m in SMALL_LETTER.finditer(text):
            end, closing, word = m.groups()
            if not word[0].islower() or text[max(0, m.start() - 2):m.start()] == '. ':     # an ellipsis: . . .
                continue
            if end != '.':
                # “Where are you?” he asked
                if closing or word in GOES_ON:
                    continue
                # See! the day is coming
                sentence = re.split(r'[.?!;:,–“‘]', text[:m.start()])[-1]
                if end == '!' and len(sentence.split()) <= 3:
                    continue
            before = ' '.join(text[max(0, m.start() - 40):m.start()].split()[-3:])
            after = ' '.join(text[m.end():m.end() + 40].split()[:2])
            book.suggest(positions[m.start(3)], 'Small letter at the start of a sentence, "%s%s%s %s %s"'
                         % (before, end, closing, word, after))

    def checkWords(self, book):
        # Blank out the metadata, keeping everything in the same position
        u = re.sub(r'^\\(?:id|ide|rem|sts|h|toc)[0-9]? .*$', lambda m: ' ' * len(m.group(0)), book.usfm, flags=re.M)
        for kind, words in UNWANTED.items():
            for m in re.finditer(r'(?<![\w\\+-])(?:' + '|'.join(words) + r')(?![\w-])', u, re.I):
                book.suggest(m.start(), kind + ' "' + m.group(0).lower() + '"')
        for phrase in FEAR_OF_GOD:
            for m in re.finditer(re.escape(phrase), u):
                book.suggest(m.start(), 'Fear of God "' + phrase.strip() + '"')


def main(argv):
    try:
        opts, args = getopt.getopt(argv, "hs:", ["help", "source=", 'oeb'])
    except getopt.GetoptError:
        usage()
        return 2

    source = ''
    oeb = False
    for opt, arg in opts:
        if opt in ("-h", "--help"):
            usage()
            return 0
        elif opt in ("-s", "--source"):
            source = arg
        elif opt == "--oeb":
            oeb = True

    if source == '':
        usage()
        return 2

    if not os.path.isdir(source):
        print('There is no directory ' + os.path.abspath(source))
        return 2

    return 1 if Checker().check(source, oeb) else 0


def usage():
    print("""
            USFM-Tools Check
            ----------------

            USFM Checker

            -h or --help for these options
            -s or --source for directory of source .usfm files
            --oeb to run additional tests related to the OEB

            Errors make the command fail. Suggestions do not.

        """)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
