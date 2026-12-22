# -*- coding: utf-8 -*-
#
#   Renders an EPUB 3 book: a page for each book of the Bible, a table of
#   contents down to chapters, and footnotes that pop up in readers that
#   support it. An EPUB 2 table of contents is included for older readers.
#
#   If epubcheck is on the PATH the result is checked with it, and the build
#   fails if it finds errors.
#

import datetime
import html
import os
import re
import shutil
import subprocess
import tempfile
import uuid
import zipfile

import abstractRenderer
import books

# Some older readers cannot open pages over about 300KB, so long books
# continue in another file at the first new chapter after this many characters.
SPLIT_SIZE = 180000

IMAGE_TYPES = {'.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png'}

CSS = """\
body { margin: 0 5%; }
h1, h2, h3, h4 { text-align: center; font-weight: normal; line-height: 1.3;
  page-break-after: avoid; break-after: avoid; -webkit-hyphens: none; hyphens: none; }
h1 { font-size: 1.6em; margin: 2em 0 1.5em 0; }
h1 span { display: block; }
h1 .mt2 { font-size: 0.75em; }
h1 .mt3 { font-size: 0.65em; }
h2, h3, h4 { font-style: italic; font-size: 1.1em; margin: 1.6em 0 0.6em 0; }
h2.ms { font-style: normal; font-size: 1.3em; margin-top: 2em; }
p { margin: 0; text-indent: 1.2em; }
p.m { text-indent: 0; }
p.pi { margin-left: 1.5em; margin-right: 1.5em; }
p.d { text-align: center; text-indent: 0; font-style: italic; margin-bottom: 0.6em; }
p.q1, p.q2, p.q3 { text-align: left; text-indent: -2em; }
p.q1 { margin-left: 3em; }
p.q2 { margin-left: 4.5em; }
p.q3 { margin-left: 6em; }
p.gap { margin-top: 0.8em; }
.c { font-weight: bold; font-size: 1.3em; }
.v { font-size: 0.65em; vertical-align: 0.4em; line-height: 0; }
.nd, .sc { font-variant: small-caps; }
a.note { text-decoration: none; }
p.chapters { text-align: center; text-indent: 0; line-height: 1.8; margin-bottom: 1.5em; }
aside { font-size: 0.9em; margin-top: 0.5em; }
aside p { text-indent: 0; }
nav ol, ul.books { list-style-type: none; }
.cover { margin: 0; text-align: center; }
.cover img { max-width: 100%; max-height: 100%; }
"""

PAGE = """\
<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="%(lang)s" xml:lang="%(lang)s">
<head>
<meta charset="utf-8"/>
<title>%(title)s</title>
<link rel="stylesheet" type="text/css" href="style.css"/>
</head>
<body%(attributes)s>
%(body)s
</body>
</html>
"""

CONTAINER = """\
<?xml version="1.0" encoding="utf-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles>
<rootfile full-path="EPUB/content.opf" media-type="application/oebps-package+xml"/>
</rootfiles>
</container>
"""


def escape(text):
    return html.escape(text, quote=True).replace('~', '\u00a0')


class Section(object):
    # The front matter page or book of the Bible that a run of files belongs to
    def __init__(self, number, title, slug):
        self.number = number        # 0 for front matter
        self.title = title
        self.slug = slug
        self.pages = [Page(slug + '.xhtml')]
        self.chapters = []          # (chapter, link)
        self.isContents = False


class Page(object):
    def __init__(self, filename):
        self.filename = filename
        self.blocks = []
        self.notes = []
        self.size = 0

    def add(self, block):
        self.blocks.append(block)
        self.size += len(block)


class Renderer(abstractRenderer.AbstractRenderer):

    def __init__(self, inputDir, outputDir, outputName, config):
        self.identity = 'ePub renderer'
        self.outputFilename = os.path.join(outputDir, outputName + '.epub')
        self.outputDescription = self.outputFilename
        abstractRenderer.AbstractRenderer.__init__(self, inputDir, outputDir, outputName, config)
        self.inputDir = inputDir
        self.outputName = outputName
        self.lang = config.get('ePub', 'language')
        self.sections = []
        self.subtitle = []
        self.noteCount = 0
        self.resetBook('')

    def resetBook(self, number):
        self.number = number
        self.section = None
        self.name = ''              # from \h
        self.titles = []            # pieces of the main title
        self.chapter = ''
        self.newChapter = False     # its number has not been printed yet
        self.anchor = ''            # id for the next block
        self.ids = set()
        self.majorHeadings = False
        self.block = None           # pieces of the open block, or None
        self.blockTag = ''
        self.styles = []            # open character styles: (marker, tag, html)
        self.lastChar = ''
        self.flush = True           # next paragraph follows a heading: no indent
        self.gap = False
        self.outer = None           # what a footnote interrupted

    def render(self):
        self.loadUSFM(self.inputDir)
        self.run()
        self.finishBook()
        if not any(s.isContents for s in self.sections):
            front = len([s for s in self.sections if s.number == 0])
            self.sections.insert(front, self.contentsSection())
        self.package()
        self.check()
        self.logger.info('Wrote ' + self.outputFilename)

    #
    #   Sections, blocks and text
    #

    def startSection(self, title, slug):
        self.section = Section(self.number, title, slug)
        self.sections.append(self.section)

    def contentsSection(self):
        s = Section(0, 'Contents', 'contents')
        s.isContents = True
        return s

    def ensureSection(self):
        if self.section is None:
            title = self.name or (books.bookNames[self.number - 1] if self.number else 'Front Matter')
            self.startSection(title, re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-'))

    def finishBook(self):
        self.closeBlock()
        self.flushTitles()

    def flushTitles(self):
        if self.titles:
            self.ensureSection()
            parts = ['<span class="%s">%s</span>' % (c, escape(t)) for c, t in self.titles]
            self.section.pages[-1].add('<h1>' + ' '.join(parts) + '</h1>')
            if self.number:
                self.section.pages[-1].add('{{{chapters}}}')
            self.titles = []

    def uniqueID(self, wanted):
        # Returns an id attribute, or nothing if the id is already used
        wanted = re.sub(r'[^A-Za-z0-9-]', '-', wanted)
        if wanted in self.ids:
            return ''
        self.ids.add(wanted)
        return ' id="' + wanted + '"'

    def openBlock(self, tag, css=''):
        self.closeBlock()
        self.flushTitles()
        self.ensureSection()
        page = self.section.pages[-1]
        if self.anchor and page.size > SPLIT_SIZE:
            page = Page('%s-%d.xhtml' % (self.section.slug, len(self.section.pages) + 1))
            self.section.pages.append(page)
        classes = css.split()
        if self.gap and page.blocks:
            classes.append('gap')
        self.gap = False
        attributes = ' class="' + ' '.join(classes) + '"' if classes else ''
        attributes += self.takeAnchor()
        self.blockTag = tag
        self.block = ['<' + tag + attributes + '>']
        self.block += [s[2] for s in self.styles]
        self.lastChar = ' '

    def takeAnchor(self):
        # Links to a chapter go to the heading above it, if there is one
        if not self.anchor:
            return ''
        anchor, self.anchor = self.anchor, ''
        attribute = self.uniqueID(anchor)
        if attribute:
            self.section.chapters.append((self.chapter, self.section.pages[-1].filename + '#' + anchor))
        return attribute

    def closeBlock(self):
        if self.block is None:
            return
        start, body = self.block[0], ''.join(self.block[1:])
        body += ''.join('</' + s[1] + '>' for s in reversed(self.styles))
        body = re.sub(r'<(em|span)( [^>]*)?>(\s*)</\1>', r'\3', body)
        body = re.sub(r'[ \t\n]+', ' ', body).strip(' ')
        self.block = None
        if body:
            self.section.pages[-1].add(start + body + '</' + self.blockTag + '>')
        elif ' id="' in start:
            # Nothing in it, but it is where a chapter starts
            self.section.pages[-1].add('<div' + re.search(r' id="[^"]*"', start).group(0) + '></div>')

    def paragraph(self, css=''):
        if self.flush and css == '':
            css = 'm'
        self.flush = False
        self.openBlock('p', css)

    def heading(self, value, css=''):
        if value.strip() == '~':
            self.closeBlock()
            self.gap = True
            return
        self.closeBlock()
        self.flushTitles()
        self.ensureSection()
        first = not any(b.startswith('<h1') for p in self.section.pages for b in p.blocks)
        if self.number == 0 and first:
            level = 1
        elif css == 'ms':
            level = 2
        else:
            level = 3 if self.majorHeadings else 2
        if css == 'ms' and level == 2:
            self.majorHeadings = True
        if css == 'sub':
            level += 1
            css = ''
        self.gap = False
        self.openBlock('h%d' % level, css if level > 1 else '')
        self.addText(value)
        self.closeBlock()
        self.flush = True

    def addText(self, text):
        if self.block is None:
            if not text.strip():
                return
            self.paragraph()
        self.block.append(escape(text))
        if text:
            self.lastChar = text[-1]

    def addSpace(self):
        # The parser drops the line end before a verse, which is a space
        if self.lastChar not in ' [(“‘':
            self.block.append(' ')

    def startStyle(self, marker, tag, css=''):
        opening = '<' + tag + (' class="' + css + '"' if css else '') + '>'
        if self.block is None:
            self.paragraph()
        self.styles.append((marker, tag, opening))
        self.block.append(opening)

    def endStyle(self, marker):
        # Close it, along with any styles opened inside it that are still open
        if marker not in [s[0] for s in self.styles]:
            return
        reopen = []
        while True:
            style = self.styles.pop()
            if self.block is not None:
                self.block.append('</' + style[1] + '>')
            if style[0] == marker:
                break
            reopen.insert(0, style)
        for style in reopen:
            self.styles.append(style)
            if self.block is not None:
                self.block.append(style[2])

    #
    #   Books and headings
    #

    def render_id(self, token):
        self.finishBook()
        self.resetBook(int(books.bookKeyForIdValue(token.value)))

    def render_h(self, token):
        if self.number:
            self.name = token.value.strip()

    def render_periph(self, token):
        self.finishBook()
        title = token.value.strip()
        self.flush = True
        if title == 'Table of Contents':
            self.section = self.contentsSection()
            self.sections.append(self.section)
        else:
            self.startSection(title, re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-'))

    def mainTitle(self, token, css):
        self.closeBlock()
        self.titles.append((css, token.value.strip()))
        if self.number == 0 and css != 'mt1':
            self.subtitle.append(token.value.strip())
        self.flush = True

    def render_mt1(self, token):     self.mainTitle(token, 'mt1')
    def render_mt2(self, token):     self.mainTitle(token, 'mt2')
    def render_mt3(self, token):     self.mainTitle(token, 'mt3')
    def render_ms1(self, token):     self.heading(token.value, 'ms')
    def render_ms2(self, token):     self.heading(token.value, 'ms')
    def render_s1(self, token):      self.heading(token.value)
    def render_s2(self, token):      self.heading(token.value, 'sub')
    def render_s3(self, token):      self.heading(token.value, 'sub')

    def lineOf(self, token, css):
        self.openBlock('p', css)
        self.addText(token.value)
        self.closeBlock()

    def render_r(self, token):       self.lineOf(token, 'd')
    def render_sp(self, token):      self.lineOf(token, 'd')

    #
    #   Paragraphs and poetry
    #

    def render_p(self, token):       self.paragraph()
    def render_m(self, token):       self.paragraph('m')
    def render_mi(self, token):      self.paragraph('m pi')
    def render_nb(self, token):      self.paragraph('m')
    def render_pi(self, token):      self.paragraph('m pi')
    def render_li(self, token):      self.paragraph('m pi')
    def render_d(self, token):       self.openBlock('p', 'd')
    def render_q1(self, token):      self.paragraph('q1')
    def render_q2(self, token):      self.paragraph('q2')
    def render_q3(self, token):      self.paragraph('q3')
    def render_b(self, token):
        self.closeBlock()
        self.gap = True
    def render_pb(self, token):      pass
    def render_pbr(self, token):
        if self.block is not None:
            self.block.append('<br/>')
            self.lastChar = ' '

    #
    #   Chapters, verses and text
    #

    def render_c(self, token):
        self.chapter = token.value.strip()
        self.newChapter = True
        self.anchor = 'c' + self.chapter

    def render_v(self, token):
        verse = token.value.strip()
        if self.block is None:
            self.paragraph()
        self.addSpace()
        if self.newChapter:
            self.newChapter = False
            attributes = self.takeAnchor()
            self.block.append('<span class="c"%s>%s</span>\u00a0' % (attributes, escape(self.chapter)))
            if verse == '1':
                self.block[-1] = '<span%s>' % self.uniqueID('v' + self.chapter + '-1') + self.block[-1] + '</span>'
                self.lastChar = ' '
                return
        attribute = self.uniqueID('v' + self.chapter + '-' + verse)
        self.block.append('<span class="v"%s>%s</span>\u00a0' % (attribute, escape(verse)))
        self.lastChar = ' '

    def render_text(self, token):    self.addText(token.value)

    #
    #   Character styles
    #

    def render_wj_s(self, token):    self.startStyle('wj', 'span', 'wj')
    def render_wj_e(self, token):    self.endStyle('wj')
    def render_nd_s(self, token):    self.startStyle('nd', 'span', 'nd')
    def render_nd_e(self, token):    self.endStyle('nd')
    def render_sc_s(self, token):    self.startStyle('sc', 'span', 'sc')
    def render_sc_e(self, token):    self.endStyle('sc')
    def render_em_s(self, token):    self.startStyle('em', 'em')
    def render_em_e(self, token):    self.endStyle('em')
    def render_it_s(self, token):    self.startStyle('it', 'em')
    def render_it_e(self, token):    self.endStyle('it')
    def render_qs_s(self, token):    self.startStyle('qs', 'em')
    def render_qs_e(self, token):    self.endStyle('qs')

    #
    #   Footnotes: collected at the end of the page they are on
    #

    def render_f_s(self, token):
        if self.block is None:
            self.paragraph()
        self.noteCount += 1
        n = str(self.noteCount)
        self.block.append('<a class="note" epub:type="noteref" role="doc-noteref" '
                          'id="r%s" href="#n%s">*</a>' % (n, n))
        self.outer = (self.block, self.blockTag, self.styles, self.lastChar)
        self.block, self.styles, self.lastChar = [], [], ' '
        self.noteReference = self.chapter

    def render_fr(self, token):      self.noteReference = token.value.strip()
    def render_fr_e(self, token):    pass
    def render_ft(self, token):      pass
    def render_ft_e(self, token):    pass
    def render_fk(self, token):      pass
    def render_fk_e(self, token):    pass
    def render_fq(self, token):      pass
    def render_fq_e(self, token):    pass

    def render_f_e(self, token):
        while self.styles:
            self.endStyle(self.styles[-1][0])
        body = re.sub(r'[ \t\n]+', ' ', ''.join(self.block)).strip(' ')
        n = str(self.noteCount)
        self.section.pages[-1].notes.append(
            '<aside epub:type="footnote" role="doc-footnote" id="n%s"><p><a href="#r%s">%s</a> %s</p></aside>'
            % (n, n, escape(self.noteReference), body))
        self.block, self.blockTag, self.styles, self.lastChar = self.outer

    #
    #   Building the file
    #

    def page(self, title, body, attributes=''):
        return PAGE % {'lang': escape(self.lang), 'title': escape(title),
                       'body': body, 'attributes': attributes}

    def link(self, href, text):
        return '<a href="' + href + '">' + escape(text) + '</a>'

    def chapterLinks(self, section):
        if len(section.chapters) < 2:
            return ''
        return ('<p class="chapters">'
                + ' '.join(self.link(href, c) for c, href in section.chapters) + '</p>')

    def contentsBody(self):
        def group(title, wanted):
            items = ['<li>' + self.link(s.pages[0].filename, s.title) + '</li>'
                     for s in self.sections if wanted(s) and not s.isContents]
            if not items:
                return ''
            heading = '<h2>' + title + '</h2>\n' if title else ''
            return heading + '<ul class="books">\n' + '\n'.join(items) + '\n</ul>\n'
        return ('<h1>Contents</h1>\n' + group('', lambda s: s.number == 0)
                + group('Old Testament', lambda s: 1 <= s.number <= 39)
                + group('New Testament', lambda s: s.number >= 40))

    def navBody(self, hasCover):
        lines = ['<nav epub:type="toc" role="doc-toc" id="toc">', '<h1>Contents</h1>', '<ol>']
        for s in self.sections:
            entry = '<li>' + self.link(s.pages[0].filename, s.title)
            if len(s.chapters) > 1:
                entry += '\n<ol>\n' + '\n'.join('<li>' + self.link(href, s.title + ' ' + c) + '</li>'
                                                for c, href in s.chapters) + '\n</ol>'
            lines.append(entry + '</li>')
        lines += ['</ol>', '</nav>', '<nav epub:type="landmarks" id="landmarks" hidden="hidden">',
                  '<h2>Landmarks</h2>', '<ol>']
        if hasCover:
            lines.append('<li><a epub:type="cover" href="cover.xhtml">Cover</a></li>')
        lines.append('<li><a epub:type="toc" href="contents.xhtml">Contents</a></li>')
        text = [s for s in self.sections if s.number]
        if text:
            lines.append('<li><a epub:type="bodymatter" href="%s">Start of text</a></li>'
                         % text[0].pages[0].filename)
        return '\n'.join(lines + ['</ol>', '</nav>'])

    def ncx(self, identifier, title):
        order = 0
        points = []
        def point(text, href):
            nonlocal order
            order += 1
            return ('<navPoint id="p%d" playOrder="%d"><navLabel><text>%s</text></navLabel><content src="%s"/>'
                    % (order, order, escape(text), href))
        for s in self.sections:
            # The first chapter can be at the very top of the book, but is a different target
            points.append(point(s.title, s.pages[0].filename))
            if len(s.chapters) > 1:
                points += [point(s.title + ' ' + c, href) + '</navPoint>' for c, href in s.chapters]
            points.append('</navPoint>')
        return ('<?xml version="1.0" encoding="utf-8"?>\n'
                '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">\n<head>\n'
                '<meta name="dtb:uid" content="%s"/>\n<meta name="dtb:depth" content="2"/>\n'
                '<meta name="dtb:totalPageCount" content="0"/>\n<meta name="dtb:maxPageNumber" content="0"/>\n'
                '</head>\n<docTitle><text>%s</text></docTitle>\n<navMap>\n%s\n</navMap>\n</ncx>\n'
                % (identifier, escape(title), '\n'.join(points)))

    def opf(self, identifier, title, pages, cover):
        get = lambda option: self.config.get('ePub', option).strip()
        meta = ['<dc:identifier id="uid">' + identifier + '</dc:identifier>',
                '<dc:identifier>' + escape(self.outputName) + '</dc:identifier>',
                '<dc:title>' + escape(title) + '</dc:title>',
                '<dc:language>' + escape(self.lang) + '</dc:language>',
                '<dc:creator id="creator">' + escape(get('authors')) + '</dc:creator>',
                '<meta refines="#creator" property="role" scheme="marc:relators">aut</meta>',
                '<meta refines="#creator" property="file-as">' + escape(get('authors')) + '</meta>']
        if self.subtitle:
            meta.append('<dc:description>' + escape(' '.join(self.subtitle)) + '</dc:description>')
        for name in ('publisher', 'rights'):
            if get(name):
                meta.append('<dc:%s>%s</dc:%s>' % (name, escape(get(name)), name))
        now = datetime.datetime.now(datetime.timezone.utc)
        meta.append('<meta property="dcterms:modified">' + now.strftime('%Y-%m-%dT%H:%M:%SZ') + '</meta>')
        meta += ['<meta property="schema:%s">%s</meta>' % m for m in (
            ('accessMode', 'textual'),
            ('accessModeSufficient', 'textual'),
            ('accessibilityFeature', 'structuralNavigation'),
            ('accessibilityFeature', 'tableOfContents'),
            ('accessibilityFeature', 'readingOrder'),
            ('accessibilityHazard', 'none'),
            ('accessibilitySummary', 'All of the content is text, with headings and a table of '
                                     'contents linked to every chapter.'))]
        items = ['<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
                 '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
                 '<item id="css" href="style.css" media-type="text/css"/>']
        spine = []
        if cover:
            meta.append('<meta name="cover" content="cover-image"/>')
            items.append('<item id="cover-image" href="%s" media-type="%s" properties="cover-image"/>' % cover)
        for n, name in enumerate(pages, 1):
            items.append('<item id="page%d" href="%s" media-type="application/xhtml+xml"/>' % (n, name))
            spine.append('<itemref idref="page%d"/>' % n)
        guide = '<reference type="toc" title="Contents" href="contents.xhtml"/>\n'
        if cover:
            guide = '<reference type="cover" title="Cover" href="cover.xhtml"/>\n' + guide
        return ('<?xml version="1.0" encoding="utf-8"?>\n'
                '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid" xml:lang="%s">\n'
                '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">\n%s\n</metadata>\n'
                '<manifest>\n%s\n</manifest>\n<spine toc="ncx">\n%s\n</spine>\n<guide>\n%s</guide>\n</package>\n'
                % (escape(self.lang), '\n'.join(meta), '\n'.join(items), '\n'.join(spine), guide))

    def package(self):
        title = self.config.get('ePub', 'title')
        # The same for every build of this release, so that readers treat a
        # rebuilt copy as the same book
        identifier = 'urn:uuid:' + str(uuid.uuid5(uuid.NAMESPACE_URL,
                                                  'usfm-tools/' + title + '/' + self.outputName))
        pages = {}
        cover = None
        coverFile = self.config.get('ePub', 'cover')
        extension = os.path.splitext(coverFile)[1].lower()
        if os.path.exists(coverFile) and extension in IMAGE_TYPES:
            cover = ('cover' + extension, IMAGE_TYPES[extension])
            pages['cover.xhtml'] = self.page(title, '<div class="cover"><img src="%s" alt="Cover of the %s"/></div>'
                                             % (cover[0], escape(title)), ' class="cover" epub:type="cover"')
        else:
            self.logger.warning('No cover image: ' + coverFile)
        for s in self.sections:
            if s.isContents:
                s.pages[0].blocks = [self.contentsBody()]
            for p in s.pages:
                body = '\n'.join(p.blocks).replace('{{{chapters}}}', self.chapterLinks(s))
                if p.notes:
                    body += '\n<hr/>\n' + '\n'.join(p.notes)
                pages[p.filename] = self.page(s.title, body)

        fd, temp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(self.outputFilename)), suffix='.part')
        try:
            with os.fdopen(fd, 'wb') as f, zipfile.ZipFile(f, 'w', zipfile.ZIP_DEFLATED) as z:
                # Must be first, and not compressed
                z.writestr('mimetype', 'application/epub+zip', zipfile.ZIP_STORED)
                z.writestr('META-INF/container.xml', CONTAINER)
                z.writestr('EPUB/content.opf', self.opf(identifier, title, pages, cover))
                z.writestr('EPUB/nav.xhtml', self.page('Contents', self.navBody(cover)))
                z.writestr('EPUB/toc.ncx', self.ncx(identifier, title))
                z.writestr('EPUB/style.css', CSS)
                if cover:
                    z.write(coverFile, 'EPUB/' + cover[0])
                for name, content in pages.items():
                    z.writestr('EPUB/' + name, content)
            os.chmod(temp, 0o644)
            os.replace(temp, self.outputFilename)
        finally:
            if os.path.exists(temp):
                os.remove(temp)

    def check(self):
        epubcheck = shutil.which('epubcheck')
        if not epubcheck:
            self.logger.info('epubcheck is not installed, so the ePub was not checked')
            return
        pp = subprocess.run([epubcheck, self.outputFilename], capture_output=True, text=True)
        if pp.returncode != 0:
            raise RuntimeError('epubcheck found errors:\n' + pp.stdout + pp.stderr)
