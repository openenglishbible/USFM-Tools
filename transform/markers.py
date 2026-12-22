# -*- coding: utf-8 -*-
#
#   Reads the text of USFM, for verify. It does not use anything that the
#   renderers do, so that their mistakes are found.
#

import re

METADATA = {'id', 'ide', 'usfm', 'sts', 'rem', 'h', 'h1', 'h2', 'h3', 'toc1', 'toc2', 'toc3', 'periph', 'cp'}
HEADING = re.compile(r'((mt|mte|ms|s|imt|is)[0-9]?|imte|iot|r|mr|sr|sp|qa|cl|cd)$')
# Text goes on, with no space
INLINE = {'nd', 'wj', 'em', 'qs', 'it', 'sc', 'ft', 'fk', 'fq', 'add', 'bk', 'tl', 'sig', 'bd', 'bdit', 'qac', 'sls',
          'rq', 'dc', 'k', 'ord', 'pn', 'no', 'qt', 'w', 'wg', 'wh', 'ior', 'fqa', 'fl', 'fv', 'fdc', 'xt', 'xk', 'xq',
          'xot', 'xnt', 'xdc', 'ca', 'va', 'vp', 'fig', 'pro', 'ndx'}
LEFT_OUT = {'fig', 'pro', 'ndx'}
NUMBERS = {'ca', 'va', 'vp'}
NOTES = {'f', 'fe', 'x'}
REFERENCES = {'fr', 'xo'}

MARKER = re.compile(r'\\(\+?[a-z]+[0-9]?)(\*| ?)([^\\]*)')


def pieces(usfm):
    """ Yields (marker, whether it is a closing one, the text after it) for what can be seen """
    for m in MARKER.finditer(usfm):
        marker, closing, content = m.group(1).lstrip('+'), m.group(2) == '*', m.group(3)
        if not closing:
            if marker in LEFT_OUT:
                content = ''
            elif marker in NUMBERS:
                content = '(' + content.strip() + ') '
            elif marker in ('w', 'wg', 'wh'):
                content = content.partition('|')[0]
        yield marker, closing, content
