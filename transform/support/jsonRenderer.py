# -*- coding: utf-8 -*-
#

import json

import csvRenderer


#
#   JSON file with the same content as the CSV: books, chapters, then verses
#

class Renderer(csvRenderer.Renderer):

    identity = 'json renderer'
    suffix = '.json'

    def writeVerses(self):
        result = []
        for book, name, chapter, verse, text in self.verses:
            if not result or result[-1]['id'] != book:
                result.append({'id': book, 'name': name, 'chapters': []})
            chapters = result[-1]['chapters']
            if not chapters or chapters[-1]['chapter'] != chapter:
                chapters.append({'chapter': chapter, 'verses': []})
            chapters[-1]['verses'].append({'verse': verse, 'text': text})
        data = {'title': self.config.get('General', 'name'), 'release': self.outputName, 'books': result}
        with open(self.outputFilename, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
            f.write('\n')
