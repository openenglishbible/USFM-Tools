# -*- coding: utf-8 -*-
#

import re
import sys

import sharedLogger


#
#   MARKERS, by what follows them
#

def numbered(*markers):
    return {m + n for m in markers for n in ('', '0', '1', '2', '3', '4', '5', '6', '7', '8')}

# The rest of the line
LINES = numbered('h', 'mt', 'mte', 'ms', 's', 'imt', 'is') | {
    'iot', 'imte',
    'usfm', 'id', 'ide', 'sts', 'rem', 'toc1', 'toc2', 'toc3',      # identification
    'mr', 'sr', 'r', 'sp', 'c', 'cl', 'cp', 'cd', 'qr', 'qc', 'qa', 'lit', 'periph'}

# Nothing: any text after them is separate
PARAGRAPHS = numbered('pi', 'li', 'ph', 'q', 'qm', 'io', 'ili', 'iq') | {
    'ip', 'ipi', 'im', 'imi', 'iex', 'ie', 'ib', 'lh', 'lf', 'qd',
    'd', 'p', 'm', 'pmo', 'pmc', 'pmr', 'mi', 'cls', 'pc', 'pr', 'tr', 'nb', 'b', 'pb'}

# A word, such as a verse number or the caller of a footnote
WORDS = {'f', 'fe', 'fv', 'fdc', 'x', 'xot', 'xnt', 'xdc', 'fr', 'xo'}

# Text, which is separate, up to a closing marker such as \\nd*
CHARACTERS = {
    'rq', 'ca', 'va', 'vp', 'qs', 'qac',
    'fm', 'fk', 'fq', 'fqa', 'fl', 'fp', 'ft',
    'add', 'bk', 'dc', 'k', 'nd', 'ord', 'pn', 'qt', 'sig', 'sis', 'tl', 'wj',
    'em', 'bd', 'it', 'bdit', 'no', 'sc', 'sls', 'ior',
    'fig', 'ndx', 'pro', 'w', 'wg', 'wh'}
# Inside another
CHARACTERS |= {'+' + m for m in CHARACTERS}
CLOSING = {m + '*' for m in CHARACTERS | WORDS - {'xo'}}

# The same, but with no closing marker
CHARACTERS |= numbered('th', 'thr', 'tc', 'tcr', 'trc') | {'xk', 'xq', 'xt'}

#
# PARSING
#

MARKER = re.compile(r'\\(\+?[A-Za-z0-9_$]+\*?)')
TEXT = re.compile(r'[^\n\\]+')
WORD = re.compile(r'[^ \\\n]+')


class ParseError(Exception):
    def __init__(self, message, text, position):
        Exception.__init__(self, message)
        start = text.rfind('\n', 0, position) + 1
        self.line = text[start:].split('\n', 1)[0]
        self.lineNumber = text.count('\n', 0, position) + 1
        self.column = position - start + 1


def tokenise(s):
    """ Returns a list of (marker, value), where the marker for text is 'text' """
    tokens = []
    i = 0
    while True:
        # Line ends only separate things
        while s.startswith('\n', i):
            i += 1
        if i >= len(s):
            return tokens
        start = i
        if s[i] != '\\':
            m = TEXT.match(s, i)
            tokens.append(('text', m.group(0)))
            i = m.end()
            continue
        m = MARKER.match(s, i)
        marker = m.group(1) if m else ''
        i = m.end() if m else i
        if marker in PARAGRAPHS or marker in CLOSING:
            tokens.append((marker, ''))
            continue
        if marker not in LINES and marker not in WORDS and marker not in CHARACTERS and marker != 'v':
            raise ParseError('Unknown marker', s, start)
        if s.startswith('\n', i) and marker not in LINES:
            # As good as a space. If more text follows, clean() has added one to it
            while s.startswith('\n', i):
                i += 1
            i -= not s.startswith(' ', i)
        elif not s.startswith(' ', i):
            raise ParseError('No space after \\' + marker, s, start)
        i += 1
        if marker in CHARACTERS:
            tokens.append((marker, ''))
            continue
        if marker in LINES and start > 0 and s[start - 1] != '\n':
            raise ParseError('\\' + marker + ' should start a line', s, start)
        m = (TEXT if marker in LINES else WORD).match(s, i)
        if not m:
            raise ParseError('Nothing after \\' + marker, s, start)
        tokens.append((marker, m.group(0)))
        i = m.end()
        if marker == 'v':
            # The space after the number is not part of the text
            if i < len(s) and s[i] not in ' \n':
                raise ParseError('No space after the verse number', s, start)
            while s.startswith('\n', i):
                i += 1
            if s.startswith(' ', i):
                i += 1


def parseString( unicodeString ):
    logger = sharedLogger.currentLogger
    try:
        tokens = tokenise(clean(unicodeString))
    except ParseError as e:
        logger.error('\nParse error in book ' + unicodeString.split('\n')[0] +
                     '\n    in line reading <' + e.line + '>' +
                     '\n             at line ' + str(e.lineNumber) + ', col ' + str(e.column) +
                     '\n              error ' + str(e))
        sys.exit(1)
    return [UsfmToken(marker, value) for marker, value in tokens]

def clean( unicodeString ):
    # We need to clean the input a bit. For a start, until
    # we work out what to do, non breaking spaces will be ignored
    # ie 0xa0
    # multiple spaces = one space, easier than doing it in parser
    u = unicodeString.replace('\r\n', '\n')
    u = u.replace('\xa0', ' ')
    u = ' '.join(u.split(' '))
    # The parser discards newlines, so where text runs on to a new line
    # start it with a space to keep the words apart
    u = re.sub(r'(?<=\S)(\n+)(?=[^\s\\])', r'\1 ', u)
    return u
    
#
# TOKENS
#

class UsfmToken(object):
    def __init__(self, tokenType="", value=""):
        self.value = value
        self.tokenType = tokenType
    def getValue(self): return self.value
    def getType(self):  return self.tokenType
    
    # Handler for 'is' style calls
    def __getattr__(self, name):
        if name[:3] == 'is_':
            return name[3:] == self.getType().lower().replace('*', '_e').replace('+', '_nested')
        else:
            return super.__getattr__(name)
            
    def renderOn(self, printer):
        name = 'render_' + self.getType().lower().replace('*', '_e').replace('+', 'nested_')
        # Fall back only when the handler is genuinely missing; an exception
        # raised inside a real handler must propagate, not silently reroute.
        m = getattr(printer, name, printer.render_unhandled)
        return m(self)
        
