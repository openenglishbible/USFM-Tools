# -*- coding: utf-8 -*-
#
#   The cover of a book to be printed: the back, spine and front in one page.
#
#   Sizes are for a paperback from Amazon KDP (kdp.amazon.com/help/topic/G201953020).
#   Other printers need the same things, but their paper can be thicker or thinner.
#

import os
import re
import shutil
import struct
import tempfile

BLEED = 0.125           # inches that are cut off at the edges
SPINE_MARGIN = 0.0625   # on each side of what is on the spine
SPINE_PAGES = 79        # the fewest for there to be anything on it
SAFE = 0.375            # nothing to read nearer to an edge than this
PAPER = {'cream': 0.0025, 'white': 0.002252}    # inches for each page
RESOLUTION = 300

TEMPLATE = """#set document(title: "%(title)s: cover")
#set page(width: %(pageWidth).4fin, height: %(pageHeight).4fin, margin: 0in, fill: %(background)s)
#set text(font: ("%(font)s", "Georgia"), size: 12pt, lang: "en", fill: %(colour)s, hyphenate: false)
#let panel(x, width, body) = place(top + left, dx: x, dy: %(bleed)fin + %(safe)fin,
  box(width: width, height: %(height)fin - %(safe)fin * 2, body))

// Front
#panel(%(front).4fin + %(safe)fin, %(width)fin - %(safe)fin * 2)[
  #set align(center)
  %(picture)s
  %(volume)s
]

// Back, with room for a barcode at the bottom right
#panel(%(bleed)fin + %(safe)fin, %(width)fin - %(safe)fin * 2)[
  #set par(justify: false, leading: 0.7em, spacing: 1.2em)
  #v(0.5in)
  %(back)s
]
#place(top + left, dx: %(bleed)fin + %(width)fin - 2.25in, dy: %(bleed)fin + %(height)fin - 1.45in,
  rect(width: 2in, height: 1.2in, fill: white, stroke: none))
%(spine)s
"""


def pictureSize(path):
    """ (width, height) in pixels of a JPEG or PNG, or None """
    with open(path, 'rb') as f:
        data = f.read()
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return struct.unpack('>II', data[16:24])
    i = 2
    while data[:2] == b'\xff\xd8' and i + 9 < len(data) and data[i] == 0xff:
        if data[i + 1] in range(0xc0, 0xd0) and data[i + 1] not in (0xc4, 0xc8, 0xcc):
            height, width = struct.unpack('>HH', data[i + 5:i + 9])
            return width, height
        i += 2 + struct.unpack('>H', data[i + 2:i + 4])[0]
    return None


def quoted(text):
    return '#"' + text.replace('\\', '\\\\').replace('"', '\\"') + '"'


def colour(value):
    if not re.fullmatch(r'#[0-9a-fA-F]{6}', value):
        raise ValueError('A colour has to be like #1a2b3c, not ' + value)
    return 'rgb("%s")' % value


def thickness(paper):
    try:
        return PAPER[paper] if paper in PAPER else float(paper)
    except ValueError:
        raise ValueError('paper has to be cream, white, or the inches for each page, not ' + paper)


def make(renderer, filename, pages, volume='', contents=''):
    """ volume: such as Volume 1 of 3. contents: such as Genesis to Job """
    setting = renderer.setting
    title = renderer.config.get('General', 'name')
    width, height = float(setting('width')), float(setting('height'))
    pages += pages % 2
    spine = pages * thickness(setting('paper'))
    values = {
        'title': title.replace('\\', '\\\\').replace('"', '\\"'), 'font': renderer.config.get('Typst', 'bodyFont'),
        'width': width, 'height': height, 'bleed': BLEED, 'safe': SAFE, 'front': BLEED + width + spine,
        'pageWidth': 2 * BLEED + 2 * width + spine, 'pageHeight': 2 * BLEED + height,
        'background': colour(setting('coverBackground')), 'colour': colour(setting('coverText')), 'spine': '',
        'volume': '', 'back': '\n\n'.join(quoted(p.strip()) for p in setting('backText').split('\n') if p.strip()),
    }
    with tempfile.TemporaryDirectory() as directory:
        picture = setting('cover')
        if os.path.isfile(picture):
            name = 'picture' + os.path.splitext(picture)[1].lower()
            shutil.copy(picture, os.path.join(directory, name))
            wide, high = width - 2 * SAFE, height - 2 * SAFE - (1.3 if volume else 0)
            values['picture'] = '#box(width: %fin, height: %fin, align(center + horizon, image("%s", width: 100%%, ' \
                                'height: 100%%, fit: "contain")))' % (wide, high, name)
            size = pictureSize(picture)
            if size:
                scale = max(size[0] / wide, size[1] / high)
                if scale < RESOLUTION:
                    renderer.logger.warning('%s is %d dots per inch on the cover. Printers ask for %d, which is %d x %d'
                                            % (picture, scale, RESOLUTION, size[0] * RESOLUTION / scale,
                                               size[1] * RESOLUTION / scale))
        else:
            values['picture'] = '#v(%fin)\n#text(size: 34pt, %s)\n' % (height * 0.25, quoted(title)[1:])
        if volume:
            values['volume'] = '#place(bottom + center, stack(spacing: 0.7em, text(size: 20pt, %s), text(size: 15pt, %s)))' \
                               % (quoted(volume)[1:], quoted(contents)[1:])
        if pages >= SPINE_PAGES:
            room = spine - 2 * SPINE_MARGIN
            size = min(room * 72 * 0.7, 22)
            if size >= 7:
                # Reads downwards, as is usual in English
                values['spine'] = (
                    '#place(top + left, dx: %.4fin, dy: %fin, box(width: %.4fin, height: %fin, align(center + horizon, '
                    'rotate(90deg, reflow: true, box(width: %fin, text(size: %.2fpt)[%s #h(1fr) %s])))))'
                    % (BLEED + width, BLEED + SAFE, spine, height - 2 * SAFE, height - 2 * SAFE, size, quoted(title),
                       quoted(contents)))
        typ = os.path.join(directory, 'cover.typ')
        with open(typ, 'w', encoding='utf-8') as f:
            f.write(TEMPLATE % values)
        renderer.compile(typ, filename)
    renderer.logger.info('Wrote %s: %.3f x %.3f inches, with a spine of %.3f inches for %d pages'
                         % (filename, values['pageWidth'], values['pageHeight'], spine, pages))
