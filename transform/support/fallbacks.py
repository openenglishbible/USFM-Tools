# -*- coding: utf-8 -*-
#
#   What to do with a marker that a format does not support.
#
#   Each is treated as the nearest one that the format does support, so that its
#   text is never lost, and new formats only have to support the basic markers.
#

import re

import parseUsfm
import sharedLogger


def _numbered(marker, first, last, other):
    return {marker + str(n): other for n in range(first, last + 1)}


# marker: what it is like. Followed until there is one that the format supports
LIKE = {
    # Headings, and lines that go with them
    'mte': 'ms1', 'mte1': 'ms1', 'mte2': 'ms2', 'imt': 'ms1', 'imt1': 'ms1', 'imt2': 'ms2', 'imte': 'ms2',
    'ms2': 'ms1', 'is': 's1', 'is1': 's1', 'is2': 's2', 'iot': 's2', 's2': 's1',
    'r': 's2', 'mr': 's2', 'sr': 's2', 'sp': 's2', 'qa': 's2', 'cl': 's2', 'cd': 's2',
    # Paragraphs
    'm': 'p', 'pi': 'p', 'nb': 'm', 'mi': 'pi', 'li': 'pi', 'lh': 'p', 'lf': 'p', 'ph': 'li', 'pmo': 'm', 'pmc': 'm',
    'pmr': 'm', 'pc': 'p', 'pr': 'p', 'cls': 'p', 'tr': 'm',
    'ip': 'p', 'im': 'm', 'ipi': 'pi', 'imi': 'pi', 'ili': 'li', 'io': 'li', 'iex': 'p', 'ie': 'p', 'ib': 'b',
    # Poetry
    'q2': 'q1', 'q3': 'q2', 'qm': 'q1', 'qd': 'm', 'iq': 'q1',
    # Styles
    'sc': 'nd', 'it': 'em', 'add': 'em', 'bk': 'em', 'tl': 'em', 'sig': 'em', 'bd': 'em', 'bdit': 'em', 'qs': 'em',
    'qac': 'em', 'sis': 'em', 'sls': 'em',
    # Notes
    'fe': 'f', 'x': 'f', 'xo': 'fr', 'xt': 'ft',
}
for _marker, _last, _other in (('mt', 8, 'mt3'), ('mte', 8, 'ms2'), ('imt', 8, 'ms2'), ('ms', 8, 'ms2'), ('s', 8, 's2'),
                               ('is', 8, 's2')):
    LIKE.update((k, v) for k, v in _numbered(_marker, 3, _last, _other).items() if k != v)
LIKE.update({'mt0': 'mt1', 'mte0': 'ms1', 'imt0': 'ms1', 'ms0': 'ms1', 's0': 's1', 'is0': 's1', 'q0': 'q1', 'qm0': 'q1', 'iq0': 'q1'})
for _marker in ('pi', 'li', 'ph', 'io', 'ili'):
    LIKE.update(_numbered(_marker, 0, 8, _marker))
for _marker in ('q', 'qm', 'iq'):
    LIKE.update(_numbered(_marker, 4, 8, 'q3'))
LIKE.update({'qm1': 'q1', 'qm2': 'q2', 'qm3': 'q3', 'iq1': 'q1', 'iq2': 'q2', 'iq3': 'q3'})

# Lines whose text goes in a paragraph
LINES = {'qr': 'q2', 'qc': 'q1', 'lit': 'm'}

# No different from the text around them
PLAIN = {'rq', 'dc', 'k', 'ord', 'pn', 'no', 'qt', 'w', 'wg', 'wh', 'ior',
         'fk', 'ft', 'fq', 'fqa', 'fl', 'fp', 'fm', 'fv', 'fdc', 'xt', 'xk', 'xq', 'xot', 'xnt', 'xdc'}

CELL = re.compile(r'(th|thr|tc|tcr|trc)[0-9]?$')

# Another number for the chapter or verse
NUMBERS = {'ca', 'va', 'vp'}

# Not to be seen in the text: a picture, and words for an index
LEFT_OUT = {'fig', 'pro', 'ndx'}

# About the text, and not part of it
METADATA = {'cp', 'pb', 'fr*', 'xo*'} | {'h%d' % n for n in range(9)}


def prepare(tokens, supports):
    """ Yields tokens for a renderer. supports: a function that says if it has a marker """
    until = None            # leaving out text until this marker
    number = word = False
    for token in tokens:
        marker, value = token.tokenType, token.value
        if until:
            if marker == until:
                until = None
            continue
        if marker == 'text':
            if number:
                value = '(' + value.strip() + ') '
            elif word:
                # Something about the word can follow it: gnat|strong="G2971"
                value = value.partition('|')[0]
                word = False
            yield parseUsfm.UsfmToken('text', value) if value != token.value else token
            continue
        end = '*' if marker.endswith('*') else ''
        name = marker.rstrip('*').lstrip('+')
        if name in ('w', 'wg', 'wh'):
            word = not end
        while name in LIKE and not supports(name):
            name = LIKE[name]
        if supports(name):
            yield token if name + end == marker else parseUsfm.UsfmToken(name + end, value)
        elif name in LEFT_OUT:
            if name == 'fig':
                sharedLogger.currentLogger.warning('A picture was left out')
            until = marker + '*'
        elif name in NUMBERS:
            number = not end
        elif name in LINES:
            for t in prepare([parseUsfm.UsfmToken(LINES[name]), parseUsfm.UsfmToken('text', value)], supports):
                yield t
        elif name in PLAIN or CELL.match(name):
            if CELL.match(name):
                yield parseUsfm.UsfmToken('text', ' ')
            if value:
                yield parseUsfm.UsfmToken('text', value)
        elif name + end not in METADATA and marker not in METADATA:
            yield token
