# -*- coding: utf-8 -*-
#
#   Renders a large print PDF, to be printed and bound as a book.
#
#   As usual for large print, the type is 18 point and even notes are nearly as
#   big, lines are not justified or hyphenated, and there are no italics.
#
#   Settings are in the [LargePrint] section of the config, and fonts in [Typst].
#

import printRenderer
from typstRenderer import escapeText


class Renderer(printRenderer.Renderer):

    section = 'LargePrint'
    suffix = '.largeprint'
    preamble = {
        'justify': 'false',
        'leading': '0.25em',
        'noteSize': '0.89em',
        'contentsSize': '1em',
        'heading': 'strong(body)',
        'extra': '#show emph: it => strong(it.body)\n',
        'verse': 'text(weight: "bold", size: 0.72em, n)',
    }

    def smallCapOpening(self, s):
        return escapeText(s)
