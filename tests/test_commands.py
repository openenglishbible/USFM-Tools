# -*- coding: utf-8 -*-

import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, 'usfm-tools')


class TestCommands(unittest.TestCase):
    """ usfm-tools itself, run from another directory with relative paths """

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = temp.name
        shutil.copytree(os.path.join(ROOT, 'tests', 'usfm'), os.path.join(self.dir, 'in'))
        self.write('my.config', '[HTML]\nwebsiteName = From My Config\nfrontLogo = %s\n'
                   % os.path.join(ROOT, 'transform', 'support', 'htmlsupport', 'favicon.svg'))

    def write(self, name, text):
        with open(os.path.join(self.dir, name), 'w', encoding='utf-8') as f:
            f.write(text)

    def run_(self, *args):
        p = subprocess.run([TOOL] + list(args), cwd=self.dir, capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr

    def transform(self, target, *args):
        return self.run_('transform', '--target=' + target, '--usfmDir=in', '--builtDir=out', '--name=T', *args)

    def testRelativePaths(self):
        status, output = self.transform('html', '--config=my.config')
        self.assertEqual(status, 0, output)
        with open(os.path.join(self.dir, 'out', 'T_html', 'index.html'), encoding='utf-8') as f:
            self.assertIn('From My Config', f.read())
        status, output = self.run_('verify', '--usfmDir=in', '--builtDir=out', '--name=T')
        self.assertEqual(status, 0, output)
        self.assertIn('5 files:', self.run_('check', '-s', 'in')[1])

    def testHtmlWithoutBookTitle(self):
        self.write('in/50-Philippians.usfm', '\\id PHP\n\\c 1\n\\p\n\\v 1 A short sentence.\n')
        status, output = self.transform('html', '--config=my.config')
        self.assertEqual(status, 0, output)
        with open(os.path.join(self.dir, 'out', 'T_html', 'philippians.html'), encoding='utf-8') as f:
            page = f.read()
        self.assertEqual(page.count('<h1'), 1)
        self.assertRegex(page, r'<h1[^>]*>Philippians</h1>')
        status, output = self.run_('verify', '--usfmDir=in', '--builtDir=out', '--name=T')
        self.assertEqual(status, 0, output)

    def testUnreadableBook(self):
        with open(os.path.join(self.dir, 'in', '42-Luke.usfm'), 'ab') as f:
            f.write(b'\xff\xfe')
        status, output = self.transform('md')
        self.assertEqual(status, 1, output)
        self.assertIn('Could not read 42-Luke.usfm', output)

    def testMistakes(self):
        for args, message in ((['nope'], "no tool called 'nope'"), ([], 'usfm-tools TOOL'),
                              (['check', '-s', 'nope'], 'no directory'),
                              (['variant', '-s', 'nope', '-d', 'in', '-t', 'us'], 'no directory')):
            status, output = self.run_(*args)
            self.assertEqual(status, 2, output)
            self.assertIn(message, output)
        status, output = self.transform('nope')
        self.assertEqual(status, 2, output)
        self.assertRegex(output, "no target 'nope'. Choose one of: .*epub.*typst")
        status, output = self.transform('md', '--config=nope.config')
        self.assertEqual(status, 2, output)
        self.assertIn('no config file', output)

    def testHelp(self):
        for args in (['help'], ['check', '--help'], ['transform', '--help'], ['verify', '--help'],
                     ['report', '--help'], ['variant', '--help']):
            self.assertEqual(self.run_(*args)[0], 0, args)


if __name__ == '__main__':
    unittest.main()
