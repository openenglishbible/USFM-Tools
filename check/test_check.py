# -*- coding: utf-8 -*-
#
#   Run with: uv run python -m unittest discover -s check
#

import contextlib
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check

# Obadiah has one chapter
START = '\\id OBA\n\\h Obadiah\n\\mt Obadiah\n\\c 1\n\\s Heading\n\\p\n'


def run(usfm, oeb=False, counts=False):
    """ Returns (number of errors, output). Most of the examples are too short for counts. """
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, '31-Obadiah.usfm'), 'w', encoding='utf-8') as f:
            f.write(usfm)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            checker = check.Checker()
            if not counts:
                checker.checkVerseCounts = lambda book: None
            errors = checker.check(d, oeb)
        return errors, out.getvalue()


class TestVerseCounts(unittest.TestCase):

    def testLastVerse(self):
        verses = ''.join('\\v %d A\n' % n for n in range(1, 21))
        self.assertIn('ERROR 1:20 (line 26): chapter 1 ends at verse 20, but should end at 21',
                      run(START + verses, counts=True)[1])
        self.assertEqual(run(START + verses + '\\v 21 A\n', counts=True)[0], 0)


class TestErrors(unittest.TestCase):

    def assertError(self, usfm, expected, count=1):
        errors, out = run(usfm)
        self.assertIn(expected, out)
        self.assertEqual(errors, count, out)

    def testGood(self):
        good = (START + '\\v 1 One \\nd Lord\\nd* two.\\f + \\fr 1:1 \\ft Or \\em x\\em*.\\f*\n\\b\n\\q\n\\v 2-3 Two\n'
                '\\q2 \\wj “Three \\+nd Lord\\+nd*.”\\wj*\n\\v 4a Four\n\\v 4b More\n\\m\n\\v 5 End.\n')
        self.assertEqual(run(good)[0], 0, run(good)[1])
        self.assertIn('0 suggestions', run(good)[1])

    def testVerses(self):
        self.assertError(START + '\\v 1 A\n\\v 3 B\n', 'ERROR 1:3 (line 8): verse 3 follows verse 1')
        self.assertError(START + '\\v 1 A\n\\v 1 B\n', 'verse 1 is repeated')
        self.assertError(START + '\\v 2 A\n', 'chapter starts at verse 2')
        self.assertError(START + '\\v 1\n\\v 2 B\n', 'verse 1 has no text')
        self.assertError(START + '\\v one A\n', 'without a verse number')
        # One verse out of place is not an error for every verse after it
        self.assertError(START + '\\v 1 A\n\\v 3 B\n\\v 2 C\n\\v 3a D\n\\v 4 E\n', 'verse 2 follows verse 3', 2)

    def testChapters(self):
        self.assertError(START + '\\v 1 A\n\\c 2\n\\p\n\\v 1 B\n', 'has 2 chapters, but should have 1')
        self.assertError(START.replace('OBA', 'JOL') + '\\v 1 A\n', 'ends at chapter 1 of 3')
        self.assertError(START.replace('OBA', 'JOL') + '\\v 1 A\n\\c 3\n\\p\n\\v 1 B\n', 'chapter 3 follows chapter 1')

    def testParagraphs(self):
        self.assertError(START + '\\v 1 A\n\\b\n\\v 2 B\n\\v 3 C\n', '1:2 (line 9): text with no')
        self.assertError(START + '\\v 1 A\n\\s Heading\n\\v 2 B\n', 'text with no')
        self.assertError(START + '\\v 1 A\n\\s Heading\nMore A\n\\p\n\\v 2 B\n', '1:1 (line 9): text with no')

    def testStyles(self):
        self.assertError(START + '\\v 1 \\wj A\n\\v 2 B\n', '\\wj is not closed')
        self.assertError(START + '\\v 1 \\nd Lord A\n', '\\nd is not closed')
        self.assertError(START + '\\v 1 A\\wj*\n', 'nothing to close')
        self.assertError(START + '\\v 1 A\\f + \\fr 1:1 \\ft B\n', '\\f is not closed')

    def testMarkers(self):
        self.assertError(START + '\\v 1 A \\sea B\n', 'unknown marker \\sea')
        self.assertError(START + '\\v 1 A\n\\b text\n', 'cannot have text')
        self.assertError('\\c 1\n\\p\n\\v 1 A\n', 'does not start with \\id')
        self.assertError(START + '\\v 1\n\\p A\n', 'put \\p before the verse')

    def testRemarks(self):
        for after in ('B\n', '\\v 2 B\n', '\\nd Lord\\nd* B\n'):
            self.assertError(START + '\\v 1 A\n\\rem Note\n' + after, 'text after \\rem is part of it')
        self.assertNotIn('part of it', run(START + '\\v 1 A\n\\rem Note\n\\m\nB\n\\v 2 C\n')[1])

    def testSecondParser(self):
        self.assertError(START + '\\v 1 A\\f + \\fr 1:1 \\ft B\\f* \\zz C\n', 'unknown marker \\zz')
        errors, out = run(START + '\\v 1 A\n\\p\n\\v 2 B\n')
        self.assertNotIn('usfmtc', out)

    def testNothingToCheck(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(check.Checker().check(d), 1)


class TestSuggestions(unittest.TestCase):

    def testStyle(self):
        errors, out = run(START + '\\v 1 It’s – fine , a - b.\n\\v 2 It\'s\n')
        self.assertEqual(errors, 0, out)
        for expected in ('Space before ,: 1:1', 'Hyphen, should be', 'Straight apostrophe: 1:2'):
            self.assertIn(expected, out)

    def testCapitals(self):
        def found(text):
            return 'Small letter' in run(START + '\\v 1 ' + text + '\n')[1]
        for text in ('It ended. then more.', 'He said “Go.” then he went.', 'Is it like Damascus? my hand did it.',
                     'This was a great day! we went.', 'It ended.\n\\p\n\\v 2 then more.',
                     'It ended.\\f + \\fr 1:1 \\ft Or stopped\\f* then more.', 'It ended.\n\\s A Heading\n\\p\nthen more.',
                     '\\wj “It ended.\\wj* \\wj then more.”\\wj*', 'It ended. ‘then’ more.'):
            self.assertTrue(found(text), text)
        for text in ('It ended. Then more.', '“Where are you?” he said.', '“Go!” he said.', 'See! the day comes.',
                     'It is long, alas! for us.', 'Is it not so? says the Lord.', 'Saul was . . . years old.',
                     'It went on;\n\\p\n\\v 2 and on.', 'It ended.\\f + \\fr 1:1 \\ft or stopped.\\f* Then more.',
                     'It ended. 5 more.', 'It ended. \\nd Lord\\nd*, hear.'):
            self.assertFalse(found(text), text)
        self.assertIn('"Now it ended. then more .": 1:2', run(START + '\\v 1 A.\n\\v 2 Now it ended. then more .\n')[1])

    def testWords(self):
        usfm = START + '\\rem the lad\n\\v 1 “Thou shall fear of the \\nd Lord\\nd*,” said a ladder.\n'
        self.assertNotIn('Archaic', run(usfm)[1])
        out = run(usfm, True)[1]
        for expected in ('Archaic "thou": 1:1', 'Old fashioned "shall"', 'Fear of God'):
            self.assertIn(expected, out)
        self.assertNotIn('lad"', out)

    def testFulness(self):
        # The old spelling, but not inside faithfulness
        out = run(START + '\\v 1 In the fulness of his faithfulness.\n', True)[1]
        self.assertIn('Old fashioned "fulness": 1:1', out)
        self.assertNotIn('faithfulness', out)


if __name__ == '__main__':
    unittest.main()
