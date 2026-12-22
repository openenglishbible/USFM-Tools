# -*- coding: utf-8 -*-
#

import csv
import os

import abstractRenderer
import books


#
#   UTF-8 CSV file with a row for each verse: book, name, chapter, verse, text
#
#   Text only, without headings or footnotes. Psalm titles are verse 0.
#

class Renderer(abstractRenderer.AbstractRenderer):

    identity = 'csv renderer'
    suffix = '.csv'

    def __init__(self, inputDir, outputDir, outputName, config):
        self.outputName = outputName
        self.outputFilename = os.path.join(outputDir, outputName + self.suffix)
        self.outputDescription = self.outputFilename
        abstractRenderer.AbstractRenderer.__init__(self, inputDir, outputDir, outputName, config)
        self.inputDir = inputDir
        self.verses = []        # [book, name, chapter, verse, text]
        self.book = None        # eg 'GEN', or None in front matter
        self.name = ''
        self.chapter = ''
        self.inVerse = False
        self.inFootnote = False
        self.inName = False     # the divine name

    def render(self):
        self.loadUSFM(self.inputDir)
        self.run()
        for v in self.verses:
            v[4] = ' '.join(v[4].split())
        self.writeVerses()
        self.logger.info('Wrote ' + self.outputFilename)

    def writeVerses(self):
        with open(self.outputFilename, 'w', encoding='utf-8', newline='') as f:
            w = csv.writer(f)
            w.writerow(['book', 'name', 'chapter', 'verse', 'text'])
            w.writerows(self.verses)

    #   SUPPORT

    def startVerse(self, verse):
        self.verses.append([self.book, self.name, self.chapter, verse, ''])
        self.inVerse = True

    def add(self, text):
        if self.inVerse and not self.inFootnote:
            self.verses[-1][4] += text

    def newLine(self, token):       self.add(' ')
    def ignore(self, token):        pass

    #   TOKENS

    def render_id(self, token):
        number = int(books.bookKeyForIdValue(token.value))
        self.book = books.silNames[number] if number else None
        self.name = books.bookNames[number - 1] if number else ''
        self.chapter = ''
        self.inVerse = False
    def render_c(self, token):
        self.chapter = token.value.strip()
        self.inVerse = False
    def render_v(self, token):      self.startVerse(token.value.strip())
    def render_d(self, token):      self.startVerse('0')
    def render_text(self, token):
        if self.inVerse:
            self.add(token.value.replace('~', ' ').upper() if self.inName else token.value.replace('~', ' '))
        elif self.book and self.chapter and token.value.strip() and not self.inFootnote:
            self.logger.warning('Text outside a verse in %s %s: %r' % (self.book, self.chapter, token.value))
            self.unhandledLost.append(('text', token.value))

    def render_f_s(self, token):    self.inFootnote = True
    def render_f_e(self, token):    self.inFootnote = False
    def render_x_s(self, token):    self.inFootnote = True
    def render_x_e(self, token):    self.inFootnote = False
    def render_nd_s(self, token):   self.inName = True
    def render_nd_e(self, token):   self.inName = False

    render_p = render_m = render_mi = render_pi = render_li = render_nb = newLine
    render_q1 = render_q2 = render_q3 = render_b = render_pb = render_pbr = newLine

    render_periph = render_mt1 = render_mt2 = render_mt3 = ignore
    render_ms1 = render_ms2 = render_mr = render_r = render_sp = ignore
    render_s1 = render_s2 = render_s3 = ignore
    render_sc_s = render_sc_e = ignore
    render_fr = render_fr_e = render_ft = render_ft_e = ignore
    render_fk = render_fk_e = render_fq = render_fq_e = render_xo = render_xt = ignore
    render_wj_s = render_wj_e = render_qs_s = render_qs_e = ignore
    render_em_s = render_em_e = render_it_s = render_it_e = ignore
    render_sc_s = render_sc_e = render_qt_s = render_qt_e = ignore
    render_add_s = render_add_e = render_tl_s = render_tl_e = render_bk_s = render_bk_e = ignore
