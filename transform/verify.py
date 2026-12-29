#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
#   Checks that built files have the same text as the USFM they came from.
#
#   Each format is read back into a list of words, which must be the same as
#   the list from the USFM: the same words, in the same order, with nothing
#   run together. Verse numbers count as words where the format has them, and
#   footnotes come where they are referred to. The USFM is read here without
#   the parser that the renderers use, so that its mistakes are found too, and
#   again with usfmtc, the USFM Technical Committee's own parser.
#
#   PDFs need pdftotext, which comes with Poppler, and SWORD modules need mod2imp,
#   which comes with SWORD. The Typst file that a PDF is made from is checked too,
#   if it has been kept (saveTypst in the config).
#

import concurrent.futures
import csv
import getopt
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from html.parser import HTMLParser

sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), d) for d in ('support', '.')]
import books
import verifypdf
from markers import HEADING, INLINE, METADATA, NOTES, REFERENCES, pieces

import usfmtc

# The plain text format has these instead
PLAIN = {'‘': "'", '’': "'", '“': '"', '”': '"', '–': '--', '—': '--', '…': '...', '\u00a0': ' ', '~': ' ',
         '\u2060': ''}


def words(text):
    for a, b in PLAIN.items():
        text = text.replace(a, b)
    return text.lower().split()


def verseMark(number):
    # Most formats leave out the number of the first verse
    number = number.strip()
    return ' ' if number == '1' else ' \u27e8' + number + '\u27e9 '


def readFile(path, encoding='utf-8'):
    with open(path, encoding=encoding, newline='') as f:
        return f.read()


#
#   The USFM
#

def readUsfm(directory, headings=True, notes=True, references=True, numbers=True, titles=False,
             ranges=True, front=True):
    """ titles: psalm titles are verse 0. ranges: verse 4-5 is not just 4 """
    text = {}
    for name in os.listdir(directory):
        if name.endswith('.usfm') and not name.startswith('.'):
            with open(os.path.join(directory, name), encoding='utf-8') as f:
                usfm = f.read()
            text[books.bookID(usfm + '\n')] = usfm
    out = []
    for code in books.silNames:
        if code not in text or (code == 'FRT' and not (headings and front)):
            continue
        inNote = inVerse = False
        for marker, closing, content in pieces(text[code]):
            if marker in METADATA:
                continue
            elif HEADING.match(marker):
                # A heading is one line, so anything after that is text
                heading, _, content = content.partition('\n')
                if headings and heading.strip() != '~':
                    out.append(' ' + heading + ' ')
            elif marker == 'c':
                inVerse = False
                continue
            elif marker == 'v':
                number, _, content = content.replace('\n', ' ').partition(' ')
                if numbers:
                    out.append(verseMark(number if ranges else number.split('-')[0]))
                inVerse = True
            elif marker in NOTES:
                inNote = not closing
                content = content if closing else ''
                out.append(' ' if notes else '')
            elif marker in REFERENCES:
                content = content if references else ''
            elif marker == 'd' and titles:
                out.append(verseMark('0'))
                inVerse = True
            elif marker not in INLINE:
                out.append(' ')
            if (notes or not inNote) and (headings or inVerse):
                out.append(content)
    return words(''.join(out))


def readUsfmtc(directory):
    """ The same, using usfmtc. It leaves out the front matter. """
    skipped = {'h', 'h1', 'h2', 'h3', 'ide', 'usfm', 'sts', 'rem', 'toc1', 'toc2', 'toc3',
               'cp', 'pro', 'ndx'}
    blocks = {'para', 'chapter', 'note', 'table', 'row', 'cell'}
    text = {}

    def read(element, out):
        if element.tag not in ('book', 'figure') and element.get('style') not in skipped:
            space = ' ' if element.tag in blocks else ''
            if element.tag == 'verse' and element.get('number'):
                out.append(verseMark(element.get('number')))
                out += ['(%s) ' % element.get(n) for n in ('altnumber', 'pubnumber') if element.get(n)]
            out.append(space + (element.text or ''))
            for child in element:
                read(child, out)
            out.append(space)
        out.append(element.tail or '')

    for name in os.listdir(directory):
        if name.endswith('.usfm') and not name.startswith('.'):
            usfm = readFile(os.path.join(directory, name))
            out = []
            read(usfmtc.USX.fromUsfm(usfm).getroot(), out)
            text[books.bookID(usfm + '\n')] = ''.join(out)
    return words(' '.join(text[code] for code in books.silNames[1:] if code in text))


#
#   HTML
#

class TextReader(HTMLParser):
    """
    Subclasses say what each kind of element is: 'skip', 'verse', 'note', or
    'block' for one that separates words.
    """
    BLOCKS = {'p', 'div', 'br', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'li', 'aside', 'td'}
    EMPTY = {'br', 'input', 'img', 'meta', 'link', 'hr'}

    def __init__(self):
        HTMLParser.__init__(self)
        self.out = []
        self.stack = []         # (tag, kind)
        self.saved = []

    def kind(self, tag, attributes):
        return 'block' if tag in self.BLOCKS else ''

    def handle_starttag(self, tag, attrs):
        kind = self.kind(tag, dict(attrs))
        if kind:
            self.out.append(' ')
        if tag in self.EMPTY:
            return
        self.stack.append((tag, kind))
        if kind in ('skip', 'verse'):
            self.saved.append(self.out)
            self.out = []

    def handle_startendtag(self, tag, attrs):
        if tag in self.EMPTY:
            self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag not in [s[0] for s in self.stack]:
            return
        while True:
            top, kind = self.stack.pop()
            if kind in ('skip', 'verse'):
                inner = ''.join(self.out)
                self.out = self.saved.pop()
                self.out.append(verseMark(inner.strip('[] \n\u00a0')) if kind == 'verse' else ' ')
            elif kind:
                self.out.append(' ')
            if top == tag:
                return

    def handle_data(self, data):
        self.out.append(data)

    def read(self, text):
        self.feed(text)
        self.close()
        return ''.join(self.out)


class SinglePage(TextReader):
    def kind(self, tag, a):
        if a.get('class') == 'v-num':
            return 'verse'
        if a.get('class') == 'c-num':
            return 'skip'
        return TextReader.kind(self, tag, a)


def readSingleHtml(path):
    text = readFile(path)
    text = text[text.index('</p>', text.index('Document rendered')) + 4:]
    text = SinglePage().read(text)
    return words(re.sub(r'\[Note: (.*?) \]', r' \1 ', text, flags=re.S))


class SitePage(TextReader):
    def kind(self, tag, a):
        css = a.get('class', '')
        if tag == 'h1' and css == 'fallback-title':
            return 'skip'
        if tag in ('head', 'script', 'label') or a.get('id') in ('toolbar', 'nav-menu') \
                or css in ('chapternav', 'booknav', 'pagefooter', 'chapter'):
            return 'skip'
        if css == 'verse':
            return 'verse'
        if css == 'rightnote':
            return 'block'
        return TextReader.kind(self, tag, a)


def readSite(path):
    out = []
    for name in ['about'] + [b.lower().replace(' ', '-') for b in books.bookNames]:
        page = os.path.join(path, name + '.html')
        if os.path.exists(page):
            with open(page, encoding='utf-8') as f:
                out += words(SitePage().read(f.read()))
    return out


class EpubPage(TextReader):
    def __init__(self, notes):
        TextReader.__init__(self)
        self.notes = notes

    def kind(self, tag, a):
        css = a.get('class', '')
        if css == 'note':
            self.out.append(' ' + self.notes[a['href'][1:]] + ' ')
            return 'skip'
        if tag in ('head', 'aside') or css in ('c', 'chapters'):
            return 'skip'
        if css == 'v':
            return 'verse'
        return TextReader.kind(self, tag, a)


def readEpub(path):
    out = []
    with zipfile.ZipFile(path) as z:
        package = ET.fromstring(z.read('EPUB/content.opf'))
        files = {i.get('id'): i.get('href') for i in package.iter('{http://www.idpf.org/2007/opf}item')}
        for item in package.iter('{http://www.idpf.org/2007/opf}itemref'):
            name = files[item.get('idref')]
            if name in ('cover.xhtml', 'contents.xhtml'):
                continue
            text = z.read('EPUB/' + name).decode('utf-8')
            notes = {n: TextReader().read(t) for n, t in
                     re.findall(r'<aside [^>]*id="([^"]+)">(.*?)</aside>', text, re.S)}
            out += words(EpubPage(notes).read(text))
    return out


#
#   Other formats
#

def readMarkdown(path):
    text = readFile(path)
    text = re.sub(r'^% .*\n', '', text)
    text = re.sub(r'^(=+|-+)$', '', text, flags=re.M)
    text = re.sub(r'^#+ (.*?) #+$', r'\1', text, flags=re.M)
    text = re.sub(r'^\[[^\]:]* \d+\]$', '', text, flags=re.M)
    text = re.sub(r'^\|', '', text, flags=re.M)
    text = re.sub(r'\^\[(.*?)\]', r' \1 ', text, flags=re.S)
    text = re.sub(r' \[\d+:([^\]\s]+)\] ', lambda m: verseMark(m.group(1)), text)
    return words(text.replace('*', ''))


def readPlainText(path):
    text = readFile(path)
    text = re.sub(r'^#.*$', '', text, flags=re.M)
    text = re.sub(r'^\s*\[(.*)\]\s*$', r'\1', text, flags=re.M)
    text = re.sub(r'\{\s+\((\S+)\)\s(.*?)\s\}', r' \1 \2 ', text, flags=re.S)
    return words(text.replace('*', ''))


def readRtf(path):
    text = readFile(path, 'cp1252')
    text = text[text.index('\\ftnbj') + 6:]
    text = re.sub(r'\{\\header .*?\\par\}', ' ', text, flags=re.S)
    # Line ends mean nothing in RTF
    text = text.replace('\r', '').replace('\n', '')
    text = re.sub(r'\{\\cf1\\f1\\fs22 [^}]*\}', ' ', text)
    text = re.sub(r'\{\\super\\f1\\cf2\\fs24 ([^}]*)\}', lambda m: verseMark(m.group(1)), text)
    text = re.sub(r'\{\\super\\chftn\}\{\\footnote\\pard\\plain\\chftn ', ' {', text)
    text = re.sub(r'\\uc1\\u(\d+)\*', lambda m: chr(int(m.group(1))), text)
    text = re.sub(r'\\par\b ?', ' ', text)
    text = re.sub(r'\\[a-z]+-?\d* ?', '', text)
    return words(re.sub(r'[{}]', '', text))


def readDocx(path):
    w = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
    with zipfile.ZipFile(path) as z:
        document = ET.fromstring(z.read('word/document.xml'))
        footnotes = ET.fromstring(z.read('word/footnotes.xml'))

    def read(paragraph, notes):
        out = [' ']
        for run in paragraph.iter(w + 'r'):
            text = ''.join(t.text or '' for t in run.iter(w + 't'))
            reference = run.find(w + 'footnoteReference')
            size = run.find(w + 'rPr/' + w + 'sz')
            if reference is not None:
                out.append(' ' + notes[reference.get(w + 'id')] + ' ')
            elif run.find(w + 'rPr/' + w + 'vertAlign') is not None:
                out.append(verseMark(text))
            elif size is not None and size.get(w + 'val') == '32':
                out.append(' ')     # chapter number
            else:
                out.append(text)
        return ''.join(out) + ' '

    notes = {n.get(w + 'id'): read(n, {}) for n in footnotes.iter(w + 'footnote')}
    return words(''.join(read(p, notes) for p in document.iter(w + 'p')))


def readAccordance(path):
    out = []
    for line in readFile(path, 'macroman').splitlines():
        m = re.match(r'\S+ \d+:(\S+) (.*)', line)
        if not m:
            raise ValueError('unexpected line: ' + line[:60])
        text = m.group(2).replace('¶', ' ').replace('<br>', ' ')
        text = re.sub(r'<sup>\[(.*?)\]</sup>', r' \1 ', text)
        out += words(verseMark(m.group(1)) + re.sub(r'</?[a-z]+>', '', text))
    return out


def readCsv(path):
    with open(path, encoding='utf-8', newline='') as f:
        return words(''.join(verseMark(r['verse']) + r['text'] for r in csv.DictReader(f)))


def readJson(path):
    with open(path, encoding='utf-8') as f:
        data = json.load(f)
    return words(''.join(verseMark(v['verse']) + v['text']
                         for b in data['books'] for c in b['chapters'] for v in c['verses']))


def readTypst(path):
    text = readFile(path)
    # The front matter, and then the first book, follow the settings
    text = text[text.index('\n#let mark('):]
    text = text[text.index('\n)\n') + 3:]
    text = re.sub(r'^#(pagebreak|bookmk|outline|v|place)\b.*$', '', text, flags=re.M)
    text = re.sub(r'^#(align\(center, move\(|centred\(text\(size: (14pt|1\.4em)\)).*$', '', text, flags=re.M)
    text = re.sub(r'^(#\[#metadata|#context|//).*$', '', text, flags=re.M)
    text = re.sub(r'#C\(\d+, "[^"]*"\);', ' ', text)
    text = re.sub(r'#V\(\d+, "([^"]*)"\);', lambda m: verseMark(m.group(1)), text)
    text = text.replace('#h(0.25em)', '')
    # Markup is stripped with a stack, as only some brackets are part of it
    out, stack, i = [], [], 0
    opening = re.compile(r'#(sec|title|ind|par|poem|pad|align|centred|footnote|smallcaps|emph|upper)\b((?:\([^\[\]]*)?)\[')
    while i < len(text):
        m = opening.match(text, i)
        if m:
            note = m.group(1) == 'footnote'
            inline = m.group(1) in ('smallcaps', 'emph', 'upper')
            out.append('' if inline else ' ')
            stack.append(' ' if note or not inline else '')
            i = m.end()
        elif text[i] == '\\' and i + 1 < len(text):
            out.append(text[i + 1])
            i += 2
        elif text[i] == ']' and stack:
            out.append(stack.pop())
            i += 1
            # What closes the call around it
            i = re.compile(r'\)*;?').match(text, i).end() if text[i:i + 1] in (')', ';') else i
        else:
            out.append(text[i])
            i += 1
    return words(''.join(out))


def readOsis(path):
    """ Front matter is not included """
    space = '{http://www.bibletechnologies.net/2003/OSIS/namespace}'
    blocks = {'title', 'p', 'l', 'note', 'div', 'chapter', 'lg'}
    out = []

    def read(element):
        tag = element.tag.replace(space, '')
        if tag == 'header':
            return
        gap = ' ' if tag in blocks else ''
        if tag == 'verse' and element.get('osisID'):
            out.append(verseMark(element.get('n')))
        out.append(gap + (element.text or ''))
        for child in element:
            read(child)
            out.append(child.tail or '')
        out.append(gap)

    read(ET.parse(path).getroot())
    return words(''.join(out))


def readSword(path):
    """ Installs the module in a temporary directory, and reads every entry in it """
    with tempfile.TemporaryDirectory() as temp:
        with zipfile.ZipFile(path) as z:
            z.extractall(temp)
            conf = [z.read(n).decode('utf-8') for n in z.namelist() if n.startswith('mods.d/')][0]
        name = re.match(r'\[(.*)\]', conf).group(1)
        pp = subprocess.run(['mod2imp', name], env=dict(os.environ, SWORD_PATH=temp), capture_output=True)
    if pp.returncode:
        raise ValueError('mod2imp: ' + pp.stderr.decode().strip())
    out, previous = [], ''
    for entry in pp.stdout.decode('utf-8').split('$$$')[1:]:
        place, _, content = entry.partition('\n')
        # Verses that are joined together each have the text of them all
        if not content.strip() or place.startswith('[') or content == previous:
            continue
        previous = content
        # Headings are part of the verse they come before
        end = re.search(r'<div [^>]*subType="x-preverse" eID=[^>]*>', content)
        before, after = (content[:end.start()], content[end.end():]) if end else ('', content)
        verse = place.rpartition(':')[2]
        for text in (before, verseMark(verse) if verse != '0' else '', after):
            text = re.sub(r'<(/?)(\w+)[^>]*>', lambda m: ' ' if m.group(2) in
                          ('title', 'p', 'l', 'lg', 'note', 'div', 'chapter') else '', text)
            out.append(html.unescape(text))
    return words(''.join(out))


#
#   Comparing
#

# file name ending: (reader, what of the USFM it should have)
FORMATS = {
    '.md': (readMarkdown, {}),
    '.html': (readSingleHtml, {}),
    '_html': (readSite, {}),
    '.epub': (readEpub, {}),
    '.rtf': (readRtf, {}),
    '.docx': (readDocx, {}),
    '.txt': (readPlainText, {'numbers': False}),
    '.typ': (readTypst, {}),
    '.osis.xml': (readOsis, {'front': False}),
    '.sword.zip': (readSword, {'front': False, 'ranges': False}),
    '.print.typ': (readTypst, {}),
    '.largeprint.typ': (readTypst, {}),
    '.accordance.txt': (readAccordance, {'headings': False, 'references': False, 'titles': True, 'ranges': False}),
    '.csv': (readCsv, {'headings': False, 'notes': False, 'titles': True}),
    '.json': (readJson, {'headings': False, 'notes': False, 'titles': True}),
}


# file name ending of a PDF: whether verse numbers are in the margin
PDFS = {'.pdf': True, '.print.pdf': False, '.largeprint.pdf': False}

# What it takes to read some of them
PROGRAMS = {'.sword.zip': 'mod2imp', '.pdf': 'pdftotext', '.print.pdf': 'pdftotext', '.largeprint.pdf': 'pdftotext'}


def pdfFiles(builtDir, name, ending):
    """ The PDF, or its volumes in order """
    if os.path.exists(os.path.join(builtDir, name + ending)):
        return [os.path.join(builtDir, name + ending)]
    volumes = {}
    for f in os.listdir(builtDir):
        m = re.fullmatch(re.escape(name + ending[:-len('.pdf')]) + r'-(\d+)\.pdf', f)
        if m and ending != '.pdf':
            volumes[int(m.group(1))] = os.path.join(builtDir, f)
    return [volumes[n] for n in sorted(volumes)]


def readBooks(directory):
    """ Returns [(book, USFM)] in order """
    found = {}
    for name in os.listdir(directory):
        if name.endswith('.usfm') and not name.startswith('.'):
            usfm = readFile(os.path.join(directory, name))
            found[books.bookID(usfm + '\n')] = usfm
    return [(code, found[code]) for code in books.silNames if code in found]


def missing(ending):
    program = PROGRAMS.get(ending)
    if program and not shutil.which(program):
        print('  NOT CHECKED %s, as %s is not installed' % (ending, program))
        return True
    return False


def difference(expected, found):
    """ Describes the first difference, or returns None """
    if expected == found:
        return None
    i = 0
    while i < min(len(expected), len(found)) and expected[i] == found[i]:
        i += 1
    start = max(0, i - 5)
    return ('%d words, but should be %d. First difference:\n      USFM: %s\n      file: %s'
            % (len(found), len(expected), ' '.join(expected[start:i + 6]), ' '.join(found[start:i + 6])))


def checkUsfmtc(usfmDir):
    problem = difference(readUsfm(usfmDir, front=False), readUsfmtc(usfmDir))
    return problem and 'usfmtc reads the USFM differently: ' + problem.replace('file:', 'usfmtc:'), ''


def checkFile(usfmDir, path, ending):
    reader, options = FORMATS[ending]
    expected = readUsfm(usfmDir, **options)
    return difference(expected, reader(path)), ' (%d words)' % len(expected)


def checkPdf(usfmDir, paths, ending):
    return (verifypdf.comparePdf(paths, readBooks(usfmDir), PDFS[ending]),
            ' (%d volumes)' % len(paths) if len(paths) > 1 else '')


def verify(usfmDir, builtDir, name):
    """ Prints the result for each file, and returns the number that are wrong or could not be read """
    checks = [('', checkUsfmtc, (usfmDir,))]
    found = wrong = 0
    for ending in FORMATS:
        path = os.path.join(builtDir, name + ending)
        if os.path.exists(path):
            found += 1
            if not missing(ending):
                checks.append((name + ending, checkFile, (usfmDir, path, ending)))
    for ending in PDFS:
        paths = pdfFiles(builtDir, name, ending)
        if paths:
            found += 1
            if not missing(ending):
                checks.append((name + ending, checkPdf, (usfmDir, paths, ending)))
    # Side by side, but reported in order
    with concurrent.futures.ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        running = [(title, pool.submit(check, *args)) for title, check, args in checks]
        for title, result in running:
            try:
                problem, about = result.result()
            except Exception as e:
                problem = 'could not be read: %s: %s' % (type(e).__name__, e)
            if problem:
                wrong += 1
                print('  WRONG ' + (title + ': ' if title else '') + problem)
            elif title:
                print('  ok    ' + title + about)
    if not found:
        print('  WRONG nothing to check: no files called ' + name + ' in ' + builtDir)
        wrong += 1
    return wrong


def usage():
    print("""
        USFM-Tools Verify
        -----------------

        Checks that built files have the same text as the USFM.

        --usfmDir=/dir/of/usfm
        --builtDir=/dir/of/built/files
        --name=TranslationFileName (as given to transform)
    """)


def main(argv):
    try:
        opts, args = getopt.getopt(argv, 'h', ['help', 'usfmDir=', 'builtDir=', 'name='])
    except getopt.GetoptError:
        usage()
        return 2
    options = dict(opts)
    if '-h' in options or '--help' in options:
        usage()
        return 0
    if not all(o in options for o in ('--usfmDir', '--builtDir', '--name')):
        usage()
        return 2
    for o in ('--usfmDir', '--builtDir'):
        if not os.path.isdir(options[o]):
            print('There is no directory ' + os.path.abspath(options[o]))
            return 2
    print('Verifying ' + options['--builtDir'])
    return 1 if verify(options['--usfmDir'], options['--builtDir'], options['--name']) else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
