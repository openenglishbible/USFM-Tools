# -*- coding: utf-8 -*-

import importlib
import os
import sys
import unittest

SUPPORT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'transform', 'support')
sys.path.insert(0, SUPPORT)
import abstractRenderer
import fallbacks
import parseUsfm
import sharedLogger

KNOWN = parseUsfm.LINES | parseUsfm.PARAGRAPHS | parseUsfm.WORDS | parseUsfm.CHARACTERS | parseUsfm.CLOSING


class TestFallbacks(unittest.TestCase):

    def prepare(self, usfm, *supported):
        tokens = [parseUsfm.UsfmToken(m, v) for m, v in parseUsfm.tokenise(parseUsfm.clean(usfm))]
        return [(t.tokenType, t.value) for t in fallbacks.prepare(tokens, lambda m: m in supported)]

    def testNothingIsLost(self):
        sharedLogger.initLogger('ERROR')
        # Every format does something with every marker that the parser accepts
        for name in sorted(os.listdir(SUPPORT)):
            if not name.endswith('Renderer.py') or name == 'abstractRenderer.py':
                continue
            renderer = importlib.import_module(name[:-3]).Renderer
            supports = lambda marker: abstractRenderer.AbstractRenderer.supports(renderer.__new__(renderer), marker)
            for marker in KNOWN:
                for token in fallbacks.prepare([parseUsfm.UsfmToken(marker, 'x')], supports):
                    kind = token.tokenType.rstrip('*').lstrip('+')
                    self.assertTrue(kind == 'text' or supports(kind), '%s: %s became %s' % (name, marker, kind))

    def testNearest(self):
        self.assertEqual(self.prepare('\\li2 \\add a\\add*', 'p', 'em'),
                         [('p', ''), ('text', ' '), ('em', ''), ('text', 'a'), ('em*', '')])
        self.assertEqual(self.prepare('\\li2 \\add a\\add*', 'p', 'li', 'add'),
                         [('li', ''), ('text', ' '), ('add', ''), ('text', 'a'), ('add*', '')])

    def testSpecial(self):
        self.assertEqual(self.prepare('\\w gnat|strong="G2971"\\w*s'), [('text', 'gnat'), ('text', 's')])
        self.assertEqual(self.prepare('a\\pro b\\pro*c'), [('text', 'a'), ('text', 'c')])
        self.assertEqual(self.prepare('\\va 6\\va*'), [('text', '(6) ')])
        self.assertEqual(self.prepare('\\qr right', 'q1'), [('q1', ''), ('text', 'right')])


if __name__ == '__main__':
    unittest.main()
