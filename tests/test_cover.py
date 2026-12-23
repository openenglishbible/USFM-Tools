# -*- coding: utf-8 -*-
#
#   Checks that the cover of the PDF is made into an image, with QuickLook on
#   macOS and with pdftoppm elsewhere.
#
#   Run with: uv run python -m unittest discover -s tests
#

import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'transform', 'support'))
import typstRenderer


def pngSize(path):
    """ The width and height of a PNG, from its header """
    with open(path, 'rb') as f:
        header = f.read(24)
    assert header[:8] == b'\x89PNG\r\n\x1a\n', path + ' is not a PNG'
    return struct.unpack('>II', header[16:24])


class TestCover(unittest.TestCase):

    def setUp(self):
        typst = os.environ.get('TYPST', 'typst')
        if not shutil.which(typst):
            self.skipTest('typst is not installed')
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        # A cover the shape of the OEB's: taller than it is wide
        source = os.path.join(self.dir.name, 'cover.typ')
        with open(source, 'w') as f:
            f.write('#set page(width: 4in, height: 5in, fill: rgb("#336699"))\nCover\n')
        self.cover = os.path.join(self.dir.name, 'cover.pdf')
        subprocess.run([typst, 'compile', source, self.cover], check=True, capture_output=True)

    def check(self, quicklook):
        target = os.path.join(self.dir.name, 'out', 'cover.png')
        os.makedirs(os.path.dirname(target))
        typstRenderer.coverImage(self.cover, target, quicklook)
        width, height = pngSize(target)
        self.assertEqual(height, 1800)
        self.assertAlmostEqual(width, 1440, delta=2)

    def testPdftoppm(self):
        if not shutil.which('pdftoppm'):
            self.skipTest('pdftoppm is not installed')
        self.check(quicklook=False)

    def testQuickLook(self):
        if not shutil.which('qlmanage'):
            self.skipTest('qlmanage is only on macOS')
        self.check(quicklook=True)


if __name__ == '__main__':
    unittest.main()
