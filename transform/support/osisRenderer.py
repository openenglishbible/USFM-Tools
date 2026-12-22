# -*- coding: utf-8 -*-
#
#   Renders OSIS XML, the format that SWORD modules are made from.
#
#   Verses are marked by a pair of empty elements, one at each end, as they do
#   not fit neatly inside paragraphs. Front matter is left out.
#

import os
import re
from xml.sax.saxutils import escape, quoteattr

import abstractRenderer
import books

OSIS_BOOKS = dict(zip(books.silNames[1:67], '''
    Gen Exod Lev Num Deut Josh Judg Ruth 1Sam 2Sam 1Kgs 2Kgs 1Chr 2Chr Ezra Neh Esth Job Ps Prov Eccl Song Isa Jer Lam
    Ezek Dan Hos Joel Amos Obad Jonah Mic Nah Hab Zeph Hag Zech Mal Matt Mark Luke John Acts Rom 1Cor 2Cor Gal Eph
    Phil Col 1Thess 2Thess 1Tim 2Tim Titus Phlm Heb Jas 1Pet 2Pet 1John 2John 3John Jude Rev'''.split()))

STYLES = {'nd': ('<divineName>', '</divineName>'), 'em': ('<hi type="italic">', '</hi>'),
          'it': ('<hi type="italic">', '</hi>'), 'qs': ('<hi type="italic">', '</hi>'),
          'wj': ('<q who="Jesus" marker="">', '</q>')}


class Renderer(abstractRenderer.AbstractRenderer):

    def __init__(self, inputDir, outputDir, outputName, config):
        self.identity = 'osis renderer'
        self.outputFilename = os.path.join(outputDir, outputName + '.osis.xml')
        self.outputDescription = self.outputFilename
        abstractRenderer.AbstractRenderer.__init__(self, inputDir, outputDir, outputName, config)
        self.inputDir = inputDir
        self.outputDir = outputDir
        self.outputName = outputName
        self.module = config.get('SWORD', 'module') or re.sub(r'[\d.]+|[^A-Za-z0-9_]', '', outputName) or 'Bible'
        self.out = []
        self.book = None        # eg 'Gen', or None in front matter
        self.chapter = ''
        self.chapterOpen = self.sectionOpen = self.majorOpen = False
        self.block = None       # the element that text is in: p, l or title
        self.lines = False      # in a group of lines of poetry
        self.styles = []        # as in the USFM. Any that are open in the XML are:
        self.openStyles = []
        self.verse = None       # osisIDs of the open verse
        self.verseEnd = 0       # where to end it, in self.out
        self.inNote = False
        self.headingAt = None   # in self.out, if there has been no text since

    def render(self):
        self.loadUSFM(self.inputDir)
        self.run()
        self.closeBook()
        name = escape(self.config.get('General', 'name'))
        versification = self.config.get('SWORD', 'versification')
        with open(self.outputFilename, 'w', encoding='utf-8') as f:
            f.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                    '<osis xmlns="http://www.bibletechnologies.net/2003/OSIS/namespace"'
                    ' xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
                    ' xsi:schemaLocation="http://www.bibletechnologies.net/2003/OSIS/namespace'
                    ' http://www.bibletechnologies.net/osisCore.2.1.1.xsd">\n'
                    '<osisText osisIDWork="%s" osisRefWork="Bible" xml:lang="%s" canonical="true">\n'
                    '<header>\n<work osisWork="%s">\n<title>%s</title>\n<identifier type="OSIS">Bible.%s</identifier>\n'
                    '<refSystem>Bible.%s</refSystem>\n</work>\n</header>\n'
                    % (self.module, self.config.get('SWORD', 'language'), self.module, name, self.module,
                       versification))
            f.write(''.join(self.out))
            f.write('</osisText>\n</osis>\n')
        self.logger.info('Wrote ' + self.outputFilename)

    #
    #   Elements
    #

    def closeBlock(self):
        while self.openStyles:
            self.out.append(STYLES[self.openStyles.pop()][1])
        if self.block:
            self.out.append('</%s>\n' % self.block)
            self.block = None

    def closeLines(self):
        self.closeBlock()
        if self.lines:
            self.out.append('</lg>\n')
            self.lines = False

    def openBlock(self, element, attributes=''):
        if element == 'l':
            self.closeBlock()
            if not self.lines:
                self.out.append('<lg>\n')
                self.lines = True
        else:
            self.closeLines()
        self.out.append('<' + element + attributes + '>')
        self.block = element

    def closeVerse(self):
        # Straight after its last text, even if that is inside an earlier paragraph
        if self.verse:
            self.out.insert(self.verseEnd, '<verse eID=%s/>' % quoteattr(self.verse))
            self.verse = None

    def closeSection(self):
        self.closeLines()
        if self.sectionOpen:
            self.out.append('</div>\n')
            self.sectionOpen = False

    def closeMajor(self):
        self.closeSection()
        if self.majorOpen:
            self.out.append('</div>\n')
            self.majorOpen = False

    def closeChapter(self):
        self.closeVerse()
        if self.chapterOpen:
            self.closeLines()
            self.out.append('<chapter eID="%s.%s"/>\n' % (self.book, self.chapter))
            self.chapterOpen = False

    def closeBook(self):
        if self.book:
            self.closeChapter()
            self.closeMajor()
            self.out.append('</div>\n')
        self.book = None

    def add(self, text):
        if not self.book:
            return
        if not self.block:
            if not text.strip():
                return
            self.openBlock('p')
        if not self.inNote and self.openStyles != self.styles:
            while self.openStyles and self.styles[:len(self.openStyles)] != self.openStyles:
                self.out.append(STYLES[self.openStyles.pop()][1])
            for style in self.styles[len(self.openStyles):]:
                self.out.append(STYLES[style][0])
                self.openStyles.append(style)
        self.out.append(text)
        if text.strip():
            self.headingAt = None
            # After the end of any styles that follow
            self.verseEnd = len(self.out)

    def startStyle(self, style):
        if self.inNote:
            self.out.append(STYLES[style][0])
        else:
            self.styles.append(style)

    def endStyle(self, style):
        if self.inNote:
            self.out.append(STYLES[style][1])
        elif style in self.styles:
            self.styles.reverse()
            self.styles.remove(style)
            self.styles.reverse()
            while len(self.openStyles) > len(self.styles) or self.openStyles != self.styles[:len(self.openStyles)]:
                self.out.append(STYLES[self.openStyles.pop()][1])
                if self.verseEnd == len(self.out) - 1:
                    self.verseEnd += 1

    def heading(self, kind, token):
        if self.book and token.value.strip() != '~':
            if kind == 'majorSection':
                self.closeMajor()
                self.majorOpen = True
            else:
                self.closeSection()
                self.sectionOpen = True
            if self.headingAt is None:
                self.headingAt = len(self.out)
            self.out.append('<div type="%s"><title>%s</title>\n' % (kind, escape(token.value.strip())))
        elif self.book:
            self.closeLines()

    #
    #   Tokens
    #

    def render_id(self, token):
        self.closeBook()
        self.styles = []
        self.book = OSIS_BOOKS.get(token.value[:3])
        self.chapter = ''
        if self.book:
            self.out.append('<div type="book" osisID="%s" canonical="true">\n' % self.book)

    def bookTitle(self, token):
        if self.book:
            self.out.append('<title type="main">%s</title>\n' % escape(token.value.strip()))
    render_mt1 = render_mt2 = render_mt3 = bookTitle

    def render_ms1(self, token):    self.heading('majorSection', token)
    render_ms2 = render_ms1
    def render_s1(self, token):     self.heading('section', token)
    render_s2 = render_s3 = render_s1

    def render_c(self, token):
        if self.book:
            # A heading just before this belongs to the new chapter
            verseOpen = self.verse is not None
            self.closeVerse()
            headings = []
            if self.headingAt is not None and self.chapterOpen:
                at = self.headingAt + verseOpen
                self.out, headings = self.out[:at], self.out[at:]
            else:
                self.closeLines()
            self.closeChapter()
            self.chapter = token.value.strip()
            ref = '%s.%s' % (self.book, self.chapter)
            self.out.append('<chapter osisID="%s" sID="%s" n="%s"/>\n' % (ref, ref, self.chapter))
            self.out += headings
            self.headingAt = None
            self.chapterOpen = True

    def render_v(self, token):
        if not self.book:
            return
        self.closeVerse()
        number = token.value.strip()
        if not re.match(r'\d', number):
            raise ValueError('%s %s has a verse called %r' % (self.book, self.chapter, number))
        first, last = [int(n) for n in (re.findall(r'\d+', number) * 2)[:2]]
        if '-' not in number:
            last = first
        if not self.block:
            self.openBlock('p')
        elif self.out and not self.out[-1].endswith((' ', '\n', '<p>')) and not self.out[-1].startswith('<l '):
            self.out.append(' ')        # for the line end before it
        while self.openStyles:
            self.out.append(STYLES[self.openStyles.pop()][1])
        self.verse = ' '.join('%s.%s.%d' % (self.book, self.chapter, n) for n in range(first, last + 1))
        self.out.append('<verse osisID="%s" sID="%s" n="%s"/>' % (self.verse, self.verse, number))
        self.verseEnd = len(self.out)

    def paragraph(self, token):
        if self.book:
            self.openBlock('p')
    render_p = render_m = render_pi = render_nb = render_li = paragraph

    def line(self, level):
        if self.book:
            self.openBlock('l', ' level="%d"' % level)
    def render_q1(self, token):     self.line(1)
    def render_q2(self, token):     self.line(2)
    def render_q3(self, token):     self.line(3)
    def render_b(self, token):
        if self.book:
            self.closeLines()
    def render_d(self, token):
        if self.book:
            self.openBlock('title', ' type="psalm" canonical="true"')

    def render_text(self, token):   self.add(escape(token.value.replace('~', '\u00a0')))

    def render_nd_s(self, token):   self.startStyle('nd')
    def render_nd_e(self, token):   self.endStyle('nd')
    def render_em_s(self, token):   self.startStyle('em')
    def render_em_e(self, token):   self.endStyle('em')
    def render_it_s(self, token):   self.startStyle('it')
    def render_it_e(self, token):   self.endStyle('it')
    def render_qs_s(self, token):   self.startStyle('qs')
    def render_qs_e(self, token):   self.endStyle('qs')
    def render_wj_s(self, token):   self.startStyle('wj')
    def render_wj_e(self, token):   self.endStyle('wj')

    def render_f_s(self, token):
        self.add('<note type="explanation">')
        self.inNote = True
    def render_f_e(self, token):
        self.inNote = False
        self.add('</note>')
    def render_fr(self, token):
        self.add('<reference type="annotateRef">%s</reference> ' % escape(token.value.strip()))
    def render_ft(self, token):     pass
    def render_ft_e(self, token):   pass
    def render_periph(self, token): pass
