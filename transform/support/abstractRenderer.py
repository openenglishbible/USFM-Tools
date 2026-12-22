# -*- coding: utf-8 -*-
#

import sharedLogger

import books
import fallbacks
import parseUsfm


class AbstractRenderer(object):
    
    def __init__(self, inputDir, outputDir, outputName, config):
        self.identity = 'abstract renderer' if not self.identity else self.identity
        self.outputDescription = outputName if not self.outputDescription else self.outputDescription
        self.logger = sharedLogger.currentLogger
        self.logger.info("\n  Building: " + inputDir +
                         "\n  as: " + self.outputDescription +
                         "\n  using: " + self.identity)
        self.oebFlag = False
        self.config = config
        # Tokens that reached render_unhandled: type -> count, plus every
        # dropped token that carried text content (real data loss).
        self.unhandledTokens = {}
        self.unhandledLost = []

    def setOEBFlag(self):
        self.oebFlag = True
        
    booksUsfm = None
    
    def loadUSFM(self, usfmDir):
        self.booksUsfm = books.loadBooks(usfmDir)

    def run(self, order='normal'):
        if order == 'normal':
            for bookName in books.silNames:
                self.renderBook(bookName)
        elif order == 'ntpsalms':
            for bookName in books.silNamesNTPsalms:
                self.renderBook(bookName)
        if self.unhandledTokens:
            summary = ', '.join('\\%s x%d' % (t, n)
                                for t, n in sorted(self.unhandledTokens.items()))
            self.logger.warning('Markers with no handler in this build: %s'
                                ' (%d carried text that was lost)'
                                % (summary, len(self.unhandledLost)))
            
    def supports(self, marker):
        """ Does this renderer have its own way of doing this marker? If not, see fallbacks.py """
        for name in ('render_' + marker + ending for ending in ('', '_s', '1')):
            if getattr(type(self), name, None) not in (None, getattr(AbstractRenderer, name, None)):
                return True
        # The basic ones of these are here because no format has to do anything
        return marker in ('id', 'ide', 'h', 'usfm', 'sts', 'rem', 'toc1', 'toc2', 'toc3')

    def renderBook(self, bookName):
        if bookName in self.booksUsfm:
            self.logger.debug('Rendering ' + bookName)
            tokens = parseUsfm.parseString(self.booksUsfm[bookName])
            for t in fallbacks.prepare(tokens, self.supports): t.renderOn(self)
            self.logger.debug('Rendered  ' + bookName)

    def render_periph(self, token): return self.render_unhandled(token)
        
    def render_id(self, token):     pass
    def render_ide(self, token):    pass
    # Metadata for tooling, not content: no renderer needs to output these.
    def render_h(self, token):      pass
    def render_usfm(self, token):   pass
    def render_sts(self, token):    pass

    def render_mt(self, token):     return self.render_mt1(token)
    def render_mt1(self, token):    return self.render_unhandled(token)
    def render_mt2(self, token):    return self.render_unhandled(token)
    def render_mt3(self, token):    return self.render_unhandled(token)

    def render_ms(self, token):      return self.render_ms1(token)
    def render_ms1(self, token):     return self.render_unhandled(token)
    def render_ms2(self, token):     return self.render_unhandled(token)
    def render_mr(self, token):      return self.render_unhandled(token)
    def render_mi(self, token):      return self.render_unhandled(token)

    def render_p(self, token):      return self.render_unhandled(token)
    def render_sp(self, token):     return self.render_unhandled(token)
    def render_m(self, token):      return self.render_unhandled(token)

    def render_s(self, token):      return self.render_s1(token)
    def render_s1(self, token):     return self.render_unhandled(token)
    def render_s2(self, token):     return self.render_unhandled(token)
    def render_s3(self, token):     return self.render_unhandled(token)

    def render_c(self, token):       return self.render_unhandled(token)
    def render_v(self, token):       return self.render_unhandled(token)

    def render_wj(self, token):      return self.render_wj_s(token)
    def render_wj_s(self, token):     return self.render_unhandled(token)
    def render_wj_e(self, token):     return self.render_unhandled(token)

    def render_text(self, token):    return self.render_unhandled(token)

    def render_q(self, token):      return self.render_q1(token)
    def render_q1(self, token):     return self.render_unhandled(token)
    def render_q2(self, token):     return self.render_unhandled(token)
    def render_q3(self, token):     return self.render_unhandled(token)

    # Embedded poetry and centred paragraphs: fall back to the plain equivalents
    def render_qm(self, token):     return self.render_qm1(token)
    def render_qm1(self, token):    return self.render_q1(token)
    def render_qm2(self, token):    return self.render_q2(token)
    def render_qm3(self, token):    return self.render_q3(token)
    def render_pc(self, token):     return self.render_p(token)

    def render_nb(self, token):      return self.render_unhandled(token)
    def render_b(self, token):       return self.render_unhandled(token)

    def render_qt(self, token):      return self.render_qt_s(token)
    def render_qt_s(self, token):     return self.render_unhandled(token)
    def render_qt_e(self, token):     return self.render_unhandled(token)

    def render_r(self, token):       return self.render_unhandled(token)

    def render_f(self, token):       return self.render_f_s(token)
    def render_f_s(self, token):      return self.render_unhandled(token)
    def render_f_e(self, token):      return self.render_unhandled(token)
    def render_fr(self, token):      return self.render_unhandled(token)    
    def render_fr_e(self, token):     return self.render_unhandled(token)    
    def render_fk(self, token):      return self.render_unhandled(token)    
    def render_ft(self, token):      return self.render_unhandled(token)    
    def render_fq(self, token):      return self.render_unhandled(token)    

    def render_it(self, token):      return self.render_it_s(token)
    def render_it_s(self, token):      return self.render_unhandled(token)
    def render_it_e(self, token):      return self.render_unhandled(token)
    def render_em(self, token):      return self.render_em_s(token)
    def render_em_s(self, token):      return self.render_unhandled(token)
    def render_em_e(self, token):      return self.render_unhandled(token)

    def render_qs(self, token):      return self.render_qs_s(token)
    def render_qs_s(self, token):      return self.render_unhandled(token)
    def render_qs_e(self, token):      return self.render_unhandled(token)

    def render_nd(self, token):       return self.render_nd_s(token)
    def render_nd_s(self, token):     return self.render_unhandled(token)
    def render_nd_e(self, token):     return self.render_unhandled(token)

    def render_pbr(self, token):     return self.render_unhandled(token)
    def render_d(self, token):       return self.render_unhandled(token) 
    def render_rem(self, token):     pass
    def render_pi(self, token):      return self.render_unhandled(token)
    def render_li(self, token):      return self.render_unhandled(token)

    def render_x(self, token):       return self.render_x_s(token)
    def render_x_s(self, token):      return self.render_unhandled(token)
    def render_x_e(self, token):      return self.render_unhandled(token)
    def render_xo(self, token):      return self.render_unhandled(token)
    def render_xt(self, token):      return self.render_unhandled(token)

    def render_xdc(self, token):     return self.render_xdc_s(token)
    def render_xdc_s(self, token):    return self.render_unhandled(token)
    def render_xdc_e(self, token):    return self.render_unhandled(token)

    def render_tl(self, token):      return self.render_tl_s(token)
    def render_tl_s(self, token):     return self.render_unhandled(token)
    def render_tl_e(self, token):     return self.render_unhandled(token)

    def render_add(self, token):     return self.render_add_s(token)
    def render_add_s(self, token):    return self.render_unhandled(token)
    def render_add_e(self, token):    return self.render_unhandled(token)
    
    def render_toc1(self, token):   pass
    def render_toc2(self, token):   pass
    def render_toc3(self, token):   pass

    def render_is1(self, token):    return self.render_unhandled(token)
    def render_ip(self, token):     return self.render_unhandled(token)
    def render_iot(self, token):    return self.render_unhandled(token)
    def render_io1(self, token):    return self.render_unhandled(token)
    def render_io2(self, token):    return self.render_unhandled(token)

    def render_ior(self, token):    return self.render_ior_s(token)
    def render_ior_s(self, token):  return self.render_unhandled(token)
    def render_ior_e(self, token):  return self.render_unhandled(token)
    
    def render_bk(self, token):     return self.render_bk_s(token)
    def render_bk_s(self, token):   return self.render_unhandled(token)
    def render_bk_e(self, token):   return self.render_unhandled(token)

    def render_sc(self, token):      return self.render_sc_s(token)
    def render_sc_s(self, token):     return self.render_unhandled(token)
    def render_sc_e(self, token):     return self.render_unhandled(token)

    def render_q_s(self, token):    return self.render_qs_s(token)
    def render_qs_s(self, token):  return self.render_unhandled(token)
    def render_qs_e(self, token):  return self.render_unhandled(token)

    def render_pb(self, token):     return self.render_unhandled(token)
    
    # Nested
    def render_nested_nd(self, token):       return self.render_nested_nd_s(token)
    def render_nested_nd_s(self, token):     return self.render_nd_s(token)
    def render_nested_nd_e(self, token):     return self.render_nd_e(token)
    

    # This is unknown!
    def render_unknown(self, token):
        self.logger.warning("Unknown token ignored: " + token.getType() + " of value '" + token.getValue() + "'" )

    # We do not specifically handle this! Dropping a marker is never silent:
    # warn on first sight of each type, and track any dropped text content
    # so builds can fail on real data loss (transform.py --strict).
    def render_unhandled(self, token):
        tokenType = token.getType()
        seen = self.unhandledTokens.get(tokenType, 0)
        self.unhandledTokens[tokenType] = seen + 1
        if token.getValue():
            self.unhandledLost.append((tokenType, token.getValue()))
        if seen == 0:
            self.logger.warning("No handler for \\%s - dropped from output (value: %r)"
                                % (tokenType, token.getValue()))
