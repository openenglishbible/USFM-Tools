# -*- coding: utf-8 -*-

import os
import re
import subprocess
import sys
import tempfile
import unittest

TRANSFORM = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'transform', 'transform.py')


def osis(usfm):
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, '32-Jonah.usfm'), 'w', encoding='utf-8') as f:
            f.write('\\id JON\n\\h Jonah\n\\mt Jonah\n' + usfm)
        p = subprocess.run([sys.executable, TRANSFORM, '--target=osis', '--usfmDir=' + d, '--builtDir=' + d,
                            '--name=T'], capture_output=True, text=True)
        if p.returncode:
            raise AssertionError(p.stdout + p.stderr)
        with open(os.path.join(d, 'T.osis.xml'), encoding='utf-8') as f:
            return re.sub(r'\n', '', f.read())


class TestOsis(unittest.TestCase):

    def testHeadingBeforeChapter(self):
        # It is the start of the new chapter, not the end of the old one
        out = osis('\\c 1\n\\p\n\\v 1 One.\n\\s A Heading\n\\c 2\n\\p\n\\v 1 Two.\n')
        self.assertRegex(out, r'One\.<verse eID="Jonah\.1\.1"/></p><chapter eID="Jonah\.1"/>'
                              r'<chapter osisID="Jonah\.2"[^>]*/><div type="section"><title>A Heading</title><p><verse')

    def testVerseEndsAfterItsText(self):
        out = osis('\\c 1\n\\p\n\\v 1 One \\wj two.\\wj*\n\\p\n\\v 2 Three.\n')
        self.assertIn('two.</q><verse eID="Jonah.1.1"/></p><p><verse osisID="Jonah.1.2"', out)


if __name__ == '__main__':
    unittest.main()
