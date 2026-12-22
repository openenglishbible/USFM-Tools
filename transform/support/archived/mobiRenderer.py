# -*- coding: utf-8 -*-
#

import os
import subprocess
import tempfile

import epubRenderer

#
#   Converts the ePub. Requires Calibre ebook tools installed.
#

class Renderer(epubRenderer.Renderer):

    def __init__(self, inputDir, outputDir, outputName, config):
        self.tempDir = tempfile.TemporaryDirectory()
        epubRenderer.Renderer.__init__(self, inputDir, self.tempDir.name, outputName, config)
        self.mobiFilename = os.path.join(outputDir, outputName + '.mobi')

    def render(self):
        epubRenderer.Renderer.render(self)
        convert = os.path.join(self.config.get('ePub', 'calibre'), 'ebook-convert')
        pp = subprocess.run([convert, self.outputFilename, self.mobiFilename], capture_output=True, text=True)
        if pp.returncode != 0:
            raise RuntimeError('ebook-convert failed:\n' + pp.stdout + pp.stderr)
        self.logger.info('Wrote ' + self.mobiFilename)
