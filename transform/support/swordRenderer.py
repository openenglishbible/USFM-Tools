# -*- coding: utf-8 -*-
#
#   Renders a module for SWORD Bible programs (crosswire.org), such as Xiphos,
#   And Bible, PocketSword and Eloquent, as a zip file they can install.
#
#   It needs osis2mod, which comes with SWORD ("brew install sword"), on PATH or
#   in the OSIS2MOD environment variable. Settings are in [SWORD] in the config.
#

import datetime
import os
import re
import shutil
import subprocess
import tempfile
import zipfile

import osisRenderer


class Renderer(osisRenderer.Renderer):

    def __init__(self, inputDir, outputDir, outputName, config):
        osisRenderer.Renderer.__init__(self, inputDir, outputDir, outputName, config)
        self.zipFilename = os.path.join(outputDir, outputName + '.sword.zip')

    def render(self):
        osis2mod = os.environ.get('OSIS2MOD') or shutil.which('osis2mod')
        if not osis2mod:
            raise RuntimeError('osis2mod not found: install SWORD, or set OSIS2MOD')
        with tempfile.TemporaryDirectory() as temp:
            self.outputFilename = os.path.join(temp, 'module.osis.xml')
            osisRenderer.Renderer.render(self)
            path = 'modules/texts/ztext/%s/' % self.module.lower()
            data = os.path.join(temp, 'sword', path)
            os.makedirs(data)
            pp = subprocess.run([osis2mod, data, self.outputFilename, '-z', 'z', '-b', '4',
                                 '-v', self.config.get('SWORD', 'versification')],
                                capture_output=True, text=True)
            # It can say that something is wrong and still succeed
            problems = [line for line in (pp.stdout + pp.stderr).split('\n')
                        if re.match(r'(ERROR|FATAL|WARNING)|INFO\(V11N\)', line)]
            for line in problems:
                self.logger.warning('osis2mod: ' + line)
            if pp.returncode != 0 or not os.listdir(data) or any(re.match('ERROR|FATAL', p) for p in problems):
                raise RuntimeError('osis2mod failed with status %d' % pp.returncode)
            size = sum(os.path.getsize(os.path.join(data, name)) for name in os.listdir(data))
            conf = 'mods.d/%s.conf' % self.module.lower()
            with zipfile.ZipFile(self.zipFilename, 'w', zipfile.ZIP_DEFLATED) as z:
                z.writestr(conf, self.conf(path, size))
                for name in sorted(os.listdir(data)):
                    z.write(os.path.join(data, name), path + name)
        self.logger.info('Wrote ' + self.zipFilename)

    def conf(self, path, size):
        setting = lambda name: ' '.join(self.config.get('SWORD', name).split())
        version = re.search(r'\d+(\.\d+)*', self.outputName)
        return '\n'.join([
            '[%s]' % self.module,
            'DataPath=./' + path,
            'ModDrv=zText',
            'SourceType=OSIS',
            'Encoding=UTF-8',
            'CompressType=ZIP',
            'BlockType=BOOK',
            'Versification=' + setting('versification'),
            'GlobalOptionFilter=OSISHeadings',
            'GlobalOptionFilter=OSISFootnotes',
            'GlobalOptionFilter=OSISRedLetterWords',
            'OSISqToTick=false',
            'Lang=' + setting('language'),
            'MinimumVersion=1.6.1',
            'Version=' + (version.group(0) if version else '1.0'),
            'SwordVersionDate=' + datetime.date.today().isoformat(),
            'InstallSize=%d' % size,
            'Description=' + setting('description'),
            'About=' + setting('about'),
            'DistributionLicense=' + setting('license'),
            ''])
