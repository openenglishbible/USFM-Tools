# -*- coding: utf-8 -*-

import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VARIANT = os.path.join(HERE, 'variant', 'variant.py')
sys.path.insert(0, os.path.join(HERE, 'variant'))
import variant

JUDE = """\\id JUD
\\c 1
\\p
\\v 1 “My [us:honor|cth:honour],” he said, “it's ‘good’.”
\\v 2 [neut,nrsv:They|masc:He] went[jps: away].
"""


class TestRender(unittest.TestCase):

    def check(self, usfm, tags, expected):
        self.assertEqual(variant.render(usfm, tags), expected)

    def testChoosing(self):
        text = 'An option [test,t2:Hello, World!|oed:Goodbye].'
        self.check(text, ['oed'], 'An option Goodbye.')
        self.check(text, ['t2'], 'An option Hello, World!.')
        self.check(text, ['test', 't2'], 'An option Hello, World!.')
        self.check(text, ['other'], 'An option .')

    def testMoreThanOneCanBeChosen(self):
        self.check('[us:a|nrsv:b]', ['us', 'nrsv'], 'ab')

    def testEmpty(self):
        self.check('An option [test:Hello|oed:].', ['oed'], 'An option .')
        self.check('An option [:Hello|oed:something].', ['base'], 'An option Hello.')

    def testOnlyWholeTags(self):
        self.check('[us:a|usa:b]', ['usa'], 'b')

    def testKeepsLinesAndSpaces(self):
        self.check('\\v 1  a \n\n[us: b\n\\v 2 |cth:c] d\n', ['us'], '\\v 1  a \n\n b\n\\v 2  d\n')

    def testNonBreakingSpace(self):
        self.check('a\xa0b', [], 'a b')

    def testNotChosen(self):
        text = '\\c 2\n\\p\n\\v 3 a [kent:b|heb:c] [note:d] [us:e|cth:f]\n\\c 3\n[kent:g|heb:h]'
        self.assertEqual(variant.notChosen(text, ['us']), [('2:3', 'kent:b|heb:c'), ('3:0', 'kent:g|heb:h')])
        self.assertEqual(variant.notChosen(text, ['us', 'heb']), [])

    def testSwap(self):
        self.assertEqual(variant.swapPunctuation('“a ‘b’ c”'), '‘a “b” c’')
        self.assertEqual(variant.swapPunctuation(variant.swapPunctuation('“a ‘b’ c”')), '“a ‘b’ c”')


class TestCommand(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source, self.built = [os.path.join(temp.name, d) for d in ('source', 'built')]
        os.mkdir(self.source)
        os.mkdir(self.built)
        self.write('65-Jude.usfm.db', JUDE)

    def write(self, name, text):
        path = os.path.join(self.source, name)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(text)
        return path

    def run_(self, *options, status=0):
        result = subprocess.run([sys.executable, VARIANT, '-s', self.source, '-d', self.built] + list(options),
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, status, result.stderr)
        return result.stderr

    def built_(self, directory=None):
        with open(os.path.join(directory or self.built, '65-Jude.usfm'), encoding='utf-8') as f:
            return f.read()

    def testUs(self):
        self.assertEqual(self.run_('-t', 'us-nrsv-neut', '-b', 'all'), '')
        self.assertIn('\\v 1 “My honor,” he said, “it’s ‘good’.”\n\\v 2 They went.\n', self.built_())

    def testCth(self):
        self.run_('-t', 'cth-nrsv-neut', '-b', 'all', '--punctuation')
        # The apostrophe is not swapped
        self.assertIn('\\v 1 ‘My honour,’ he said, ‘it’s “good”.’\n', self.built_())

    def testCurlyApostrophe(self):
        self.write('65-Jude.usfm.db', JUDE.replace("it's", 'it’s'))
        self.run_('-t', 'us-nrsv', '-b', 'all')
        self.assertIn('it’s', self.run_('-t', 'cth-nrsv', '-b', 'all', '-p', status=1))

    def testNothingChosen(self):
        self.assertIn('65-Jude.usfm.db: 1 place with nothing for these tags, so words are missing. First: 1:2 [neut,nrsv:They',
                      self.run_('-t', 'us', '-b', 'all'))

    def testBooklist(self):
        self.write('66-Revelation.usfm.db', '\\id REV\n')
        books = self.write('books', '65-Jude.usfm\n')
        self.run_('-t', 'us-nrsv', '-b', books)
        self.assertEqual(os.listdir(self.built), ['65-Jude.usfm'])
        self.write('books', '65-Jude.usfm\n64-3 John.usfm\n')
        self.assertIn('64-3 John.usfm', self.run_('-t', 'us-nrsv', '-b', books, status=1))

    def testAll(self):
        self.run_('--all', status=1)        # no tags.db
        self.write('tags.db', '[spelling]\nus\ncth\n[gender]\nneut\nmasc\n'.replace('us\ncth', 'us=\ncth=')
                   .replace('neut\nmasc', 'neut=\nmasc='))
        self.run_('--all')
        self.assertIn('honour,” he said, “it’s ‘good’.”\n\\v 2 He', self.built_(self.built + 'cth-masc'))
        self.assertTrue(os.path.isdir(self.built + 'us-neut'))


if __name__ == '__main__':
    unittest.main()
