# -*- coding: utf-8 -*-
#
#   Builds the small made-up books in tests/usfm in every format, and checks
#   that each has the same text as the USFM.
#
#   Run with: uv run python -m unittest discover -s tests
#

import contextlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
USFM = os.path.join(ROOT, 'tests', 'usfm')
TRANSFORM = os.path.join(ROOT, 'transform', 'transform.py')
sys.path.insert(0, os.path.join(ROOT, 'transform'))
import verify

# Libertinus comes with Typst, so there is nothing to download
CONFIG = """
[General]
name = Test Bible
[HTML]
frontLogo = %s
[Typst]
bodyFont = Libertinus Serif
saveTypst = true
[LargePrint]
# Few enough to need volumes
maxPages = 8
""" % os.path.join(ROOT, 'transform', 'support', 'htmlsupport', 'favicon.svg')

TARGETS = {'md': '.md', 'singlehtml': '.html', 'html': '_html', 'epub': '.epub', 'rtf': '.rtf', 'docx': '.docx',
           'ascii': '.txt', 'accordance': '.accordance.txt', 'csv': '.csv', 'json': '.json', 'typst': '.typ',
           'print': '.print.typ', 'largeprint': '.largeprint.typ', 'osis': '.osis.xml', 'sword': '.sword.zip'}

# What some of them need
PROGRAMS = {'typst': ('TYPST', 'typst'), 'print': ('TYPST', 'typst'), 'largeprint': ('TYPST', 'typst'),
            'sword': ('OSIS2MOD', 'osis2mod')}


class TestFormats(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.built = cls.dir.name
        config = os.path.join(cls.built, 'test.config')
        with open(config, 'w') as f:
            f.write(CONFIG)
        cls.running = {}
        for target in TARGETS:
            if target in PROGRAMS and not shutil.which(os.environ.get(*PROGRAMS[target])):
                continue
            cls.running[target] = subprocess.Popen(
                [sys.executable, TRANSFORM, '--target=' + target, '--usfmDir=' + USFM, '--builtDir=' + cls.built,
                 '--name=Test', '--config=' + config], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        cls.results = {t: (p.communicate()[0], p.returncode) for t, p in cls.running.items()}

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def checkFormat(self, target):
        if target not in self.results:
            self.skipTest(target + ' is not installed')
        output, status = self.results[target]
        self.assertEqual(status, 0, output)
        ending = TARGETS[target]
        read, options = verify.FORMATS[ending]
        expected = verify.readUsfm(USFM, **options)
        self.assertGreater(len(expected), 100)
        self.assertIsNone(verify.difference(expected, read(os.path.join(self.built, 'Test' + ending))))

    def testVolumes(self):
        if 'largeprint' not in self.results:
            self.skipTest('typst is not installed')
        output, status = self.results['largeprint']
        built = os.listdir(self.built)
        self.assertIn('Test.largeprint-1.pdf', built, output)
        self.assertIn('Test.largeprint-2.pdf', built, output)
        self.assertNotIn('Test.largeprint.pdf', built)
        self.assertIn('Test.print.pdf', built)
        for name in ('Test.print-cover.pdf', 'Test.largeprint-1-cover.pdf', 'Test.largeprint-2-cover.pdf'):
            self.assertIn(name, built)

    def testCoverSize(self):
        if 'print' not in self.results or not shutil.which('pdfinfo'):
            self.skipTest('typst or pdfinfo is not installed')
        info = lambda name: subprocess.run(['pdfinfo', os.path.join(self.built, name)], capture_output=True,
                                           text=True).stdout
        pages = int(re.search(r'Pages: +(\d+)', info('Test.print.pdf')).group(1))
        cover = info('Test.print-cover.pdf')
        self.assertRegex(cover, r'Pages: +1\n')
        width, height = re.search(r'Page size: +([\d.]+) x ([\d.]+)', cover).groups()
        self.assertAlmostEqual(float(width) / 72, 12.25 + 0.0025 * (pages + pages % 2), places=2)
        self.assertAlmostEqual(float(height) / 72, 9.25, places=2)

    def testPdfs(self):
        if 'typst' not in self.results or not shutil.which('pdftotext'):
            self.skipTest('typst or pdftotext is not installed')
        usfm = verify.readBooks(USFM)
        for ending, margin in verify.PDFS.items():
            paths = verify.pdfFiles(self.built, 'Test', ending)
            self.assertEqual(len(paths) > 1, ending == '.largeprint.pdf')
            self.assertIsNone(verify.verifypdf.comparePdf(paths, usfm, margin))
            # A word, a verse number, a footnote and an ending that are not in the PDF
            for a, b in (('poetry', 'prose'), ('\\v 2 ', '\\v 3 '), ('\\ft ', '\\ft Not '), (None, ' More.')):
                changed = [(code, text.replace(a, b, 1) if a else text + b) for code, text in usfm]
                self.assertNotEqual(changed, usfm)
                self.assertIsNotNone(verify.verifypdf.comparePdf(paths, changed, margin), (ending, a))
            if len(paths) > 1:
                self.assertIsNotNone(verify.verifypdf.comparePdf(paths[:-1], usfm, margin))

    def testHeadingsAreNotHyphenated(self):
        if 'typst' not in self.results or not shutil.which('pdftotext'):
            self.skipTest('typst or pdftotext is not installed')
        words = 'Extraordinarily incomprehensible responsibilities notwithstanding internationalisation ' \
                'characteristically misunderstanding Nebuchadnezzar'
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, '08-Ruth.usfm'), 'w') as f:
                f.write('\\id RUT\n\\h Ruth\n\\mt %s\n\\c 1\n\\ms %s\n\\s %s\n\\d %s\n\\p\n\\v 1 Short.\n' % ((words,) * 4))
            for target, ending in ('typst', '.pdf'), ('print', '.print.pdf'):
                subprocess.run([sys.executable, TRANSFORM, '--target=' + target, '--usfmDir=' + d, '--builtDir=' + d,
                                '--name=T', '--config=' + os.path.join(self.built, 'test.config')],
                               capture_output=True, check=True)
                text = subprocess.run(['pdftotext', os.path.join(d, 'T' + ending), '-'], capture_output=True,
                                      text=True).stdout
                self.assertIn('Nebuchadnezzar', text)
                self.assertNotRegex(text, '[-\u2010\u00ad]\\s')

    def testVerifyFindsMistakes(self):
        # Joined words, a missing word and a wrong verse number
        text = verify.readFile(os.path.join(self.built, 'Test.md'))
        for a, b in (('A chapter', 'Achapter'), ('They listened', 'They'), ('[2:3]', '[2:4]')):
            self.assertIn(a, text)
            with tempfile.TemporaryDirectory() as d:
                with open(os.path.join(d, 'Bad.md'), 'w', encoding='utf-8') as f:
                    f.write(text.replace(a, b, 1))
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(verify.verify(USFM, d, 'Bad'), 1)

    def testEveryTargetIsTested(self):
        support = os.path.join(ROOT, 'transform', 'support')
        targets = {m.group(1) for m in (re.fullmatch(r'(\w+)Renderer\.py', f) for f in os.listdir(support)) if m}
        self.assertEqual(targets - {'abstract'}, set(TARGETS))


for _target in TARGETS:
    setattr(TestFormats, 'test_' + _target, lambda self, t=_target: self.checkFormat(t))


if __name__ == '__main__':
    unittest.main()
