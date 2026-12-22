# -*- coding: utf-8 -*-

import datetime
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, 'report'))
import report

TAGS = ['us', 'nrsv']


def write(directory, **files):
    os.makedirs(directory, exist_ok=True)
    for name, usfm in files.items():
        with open(os.path.join(directory, {'oba': '31-Obadiah.usfm.db', 'jud': '65-Jude.usfm.db'}[name]), 'w') as f:
            f.write(usfm)


def oba(text, status='IN RELEASE'):
    return '\\id OBA\n\\rem STATUS\n\\rem ' + status + '\n\\h Obadiah\n\\mt Obadiah\n\\c 1\n\\p\n' + text


class TestReport(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = os.path.join(temp.name, 'usfm')

    def testProgress(self):
        write(self.dir, oba=oba('\\v 1-2 One.\n\\v 3 \\f + \\fr 1:3 \\ft Left out.\\f*\n\\v 4\n', 'Complete'), jud='\\c 1\n\\p\n\\v 1 Jude.\n')
        out = '\n'.join(report.progress(self.dir, ['31-Obadiah.usfm'], TAGS))
        self.assertIn('| Obadiah | yes | 3 of 21 |  | Complete |', out)
        self.assertIn('| Jude |  | 1 of 25 |', out)
        self.assertIn('| Genesis |  | 0 of 1533 |', out)
        for problem in ('Obadiah is in the release, but its status does not say',
                        'Obadiah says it is complete, but has 3 of 21', 'Obadiah does not have 1:4-21', 'Obadiah has verse numbers with no text: 1',
                        '65-Jude.usfm.db does not start with an \\id'):
            self.assertIn(problem, out)

    def testCompare(self):
        old, new = self.dir + '1', self.dir + '2'
        write(old, oba=oba('\\v 1 A “small” word.\\f + \\fr 1:1 \\ft Note.\\f*\n\\v 2 Same.\n\\v 3 Gone.\n'))
        write(new, oba=oba('\\v 1 A ‘large’ word.\\f + \\fr 1:1 \\ft Note!\\f*\n\\v 2 Same.\n\\s New\n\\v 4 More.\n'),
              jud='\\id JUD\n\\c 1\n\\p\n\\v 1 Jude.\n')
        out = report.compare(old, new)
        for line in ('| Obadiah | 1 | 1 | 1 | 2 headings or notes |', '| Jude | 1 |  |  | new book |', 'Added: 1:4',
                     'Removed: 1:3', '* 1:1 A ~~“small”~~ **‘large’** word.', '* 1:1 (note) ~~Note.~~ **Note!**',
                     '* 1:4 (heading) **New**'):
            self.assertIn(line, out)
        self.assertIn('No differences.', report.compare(new, new))

    def testCompareEditions(self):
        write(self.dir + '1', oba=oba('\\v 1 “My honor,” he said.\n\\v 2 “Yes.”\n'))
        write(self.dir + '2', oba=oba('\\v 1 ‘My honour,’ he said.\n\\v 2 ‘Yes.’\n'))
        out = '\n'.join(report.compare(self.dir + '1', self.dir + '2', editions=True))
        self.assertIn('**honour,’**', out)
        self.assertNotIn('1:2', out)

    def testCompareWithTag(self):
        git = ['git', '-C', self.dir, '-c', 'user.name=T', '-c', 'user.email=t@example.com', '-c',
               'commit.gpgsign=false']
        write(self.dir, oba=oba('\\v 1 Old.\n'))
        for command in (['init', '-q'], ['add', '.'], ['commit', '-q', '-m', 'x'], ['tag', '--no-sign', 'v1']):
            subprocess.run(git + command, check=True)
        write(self.dir, oba=oba('\\v 1 New.\n'))
        self.assertIn('* 1:1 ~~Old.~~ **New.**', report.compare(self.dir + '@v1', self.dir))
        with self.assertRaises(report.ReportError):
            report.compare(self.dir + '@v2', self.dir)

    def testConsistency(self):
        write(self.dir, oba=oba('\\v 1 The [us:honor|cth:honour] of a sea-shore.\n\\v [nrsv:2|jps:3] An honor, a seashore.\n'
                                '\\v 4 Passover passover' + ', Passover' * 25 + '\n'))
        out = '\n'.join(report.consistency(self.dir, None, TAGS))
        self.assertIn('| honor | cth has honour | 1 | 1 | Obadiah 1:2 |', out)
        self.assertIn('| sea-shore | 1 | seashore | 1 |', out)
        self.assertIn('| passover | 1 | 25 | Obadiah 1:4: Passover **passover**, Passover, Passover, Passover, |', out)

    def testIgnore(self):
        write(self.dir, oba=oba('\\v 1 The [us:honor|cth:honour] of a sea-shore.\n\\v 2 An honor, a seashore.\n'
                                '\\v 3 Passover passover' + ', Passover' * 25 + '\n'))
        path = os.path.join(self.dir, 'checked')

        def result(text):
            with open(path, 'w') as f:
                f.write(text)
            return '\n'.join(report.consistency(self.dir, None, TAGS, ignore=path))
        self.assertIn('Nothing found.', result('honor # a name\nseashore\n\npassover: Obadiah 1:3\n'))
        self.assertIn('| honor |', result('honor: Obadiah 1:1, Jude\n'))
        self.assertIn('* honor: Obadiah 1:1, Jude', result('honor: Obadiah 1:1, Jude\n'))
        self.assertNotIn('| honor |', result('honor: Obadiah 1\n'))
        for bad in ('honor: Obediah 1:2', 'honor:'):
            with self.assertRaises(report.ReportError):
                result(bad)

    def testCapitals(self):
        write(self.dir, oba=oba('\\v 1 ' + 'a sea, and they went, ' * 30 + '\n\\v 2 Near the Dead Sea, They saw a Sea.\n'))
        out = '\n'.join(report.consistency(self.dir, None, TAGS))
        self.assertIn('| Sea | 1 | 30 | Obadiah 1:2: They saw a **Sea**. |', out)
        self.assertIn('| They | 1 | 30 | Obadiah 1:2: the Dead Sea, **They** saw a Sea. |', out)

    def testDraft(self):
        old, new = self.dir + '1', self.dir + '2'
        write(old, oba=oba('\\v 1 Towards it, towards him, towards, towards, towards.\n\\v 2 Gone.\n'))
        write(new, oba=oba('\\s New\n\\v 1 Towards it, toward him, toward, toward, toward.\n\\v 3 More.\n'),
              jud='\\id JUD\n\\c 1\n\\p\n\\v 1 Jude.\n')
        out = report.draft(old, new, '2026.12', None, TAGS, datetime.date(2026, 12, 1))
        self.assertEqual(out[0], 'Summary of changes to the 2026.12 Release (December 2026)')
        for line in ('- Added Jude.', '- Added verses: Obadiah 1:3.', '- Removed verses: Obadiah 1:2.',
                     '- Revised Obadiah (1 of 2 verses).', '- New or changed section headings in Obadiah.'):
            self.assertIn(line, out)
        self.assertIn('- No changes to the text.', report.draft(new, new))

    def testBrokenVariant(self):
        write(self.dir, oba=oba('\\v 1 A [us:b|cth:c\n'))
        result = subprocess.run([sys.executable, os.path.join(HERE, 'variant', 'variant.py'), '-s', self.dir, '-d',
                                 self.dir, '-t', 'us', '-b', 'all'], capture_output=True)
        self.assertEqual(result.returncode, 1)


if __name__ == '__main__':
    unittest.main()
