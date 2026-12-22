# -*- coding: utf-8 -*-

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'transform', 'support'))
from parseUsfm import ParseError, clean, tokenise


def parse(usfm):
    return tokenise(clean(usfm))


class TestParser(unittest.TestCase):

    def assertTokens(self, usfm, *tokens):
        self.assertEqual(parse(usfm), list(tokens))

    def testLines(self):
        self.assertTokens('\\id GEN Test\n\\s1 A heading\n\\c 1\n',
                          ('id', 'GEN Test'), ('s1', 'A heading'), ('c', '1'))

    def testParagraphs(self):
        self.assertTokens('\\p Text\n\\q2\n\\b\n\\m\n', ('p', ''), ('text', ' Text'), ('q2', ''), ('b', ''), ('m', ''))

    def testVerses(self):
        self.assertTokens('\\q \\v 1 One\n\\v 2-3 Two', ('q', ''), ('text', ' '), ('v', '1'), ('text', 'One'),
                          ('v', '2-3'), ('text', 'Two'))
        self.assertTokens('\\v 1\nOne', ('v', '1'), ('text', 'One'))
        self.assertTokens('\\v 1\n\\v 2 Two', ('v', '1'), ('v', '2'), ('text', 'Two'))

    def testStyles(self):
        self.assertTokens('the \\nd Lord\\nd*’s \\+nd Lord\\+nd*', ('text', 'the '), ('nd', ''), ('text', 'Lord'),
                          ('nd*', ''), ('text', '’s '), ('+nd', ''), ('text', 'Lord'), ('+nd*', ''))
        self.assertTokens('\\em\nword\\em*', ('em', ''), ('text', 'word'), ('em*', ''))

    def testNotes(self):
        self.assertTokens('a\\f + \\fr 1:2 \\ft Note.\\f* b', ('text', 'a'), ('f', '+'), ('text', ' '), ('fr', '1:2'),
                          ('text', ' '), ('ft', ''), ('text', 'Note.'), ('f*', ''), ('text', ' b'))

    def testTextOverLines(self):
        # Words on different lines stay apart
        self.assertTokens('\\p one\ntwo', ('p', ''), ('text', ' one'), ('text', ' two'))

    def testErrors(self):
        for usfm, line in (('\\p\n\\zz x', 2), ('\\p a \\s b', 1), ('\\p\n\n\\s\n', 3), ('\\p\n\\v \n', 2),
                           ('\\p a\\\\b', 1), ('\\p\\nd*x\\nd', 1)):
            with self.assertRaises(ParseError, msg=usfm) as e:
                parse(usfm)
            self.assertEqual(e.exception.lineNumber, line, usfm)


if __name__ == '__main__':
    unittest.main()
