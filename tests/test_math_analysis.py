"""No detector downloads or user documents are required for these tests."""
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

from utils.math_analysis import AdaptiveMathLayout, Evidence


def layout(label, confidence=0.95):
    return NS(names={0: label}, boxes=[NS(cls=0, conf=confidence, xyxy=(0, 0, 250, 40))])


def page(text, font='UnknownPublisher', rotation=0):
    chars = [dict(c=c, origin=(10 + i*6, 20), bbox=(10 + i*6, 10, 16 + i*6, 22))
             for i, c in enumerate(text)]
    line = dict(dir=(1, 0), bbox=(10, 10, 10 + 6*len(chars), 22),
                spans=[dict(font=font, size=10, chars=chars)])
    return NS(rotation=rotation, cropbox=(0, 0, 250, 40), mediabox=(0, 0, 250, 40),
              get_text=Mock(return_value={'blocks': [{'lines': [line]}]}))


class AdaptiveTest(unittest.TestCase):
    def run_batch(self, docs, results):
        model = NS(handle_document=Mock(side_effect=lambda pages, *_: zip(pages, results)))
        wrapper = AdaptiveMathLayout(model)
        pages = [NS(page_number=i) for i in range(len(docs))]
        config = NS(raise_if_cancelled=Mock())
        out = list(wrapper.handle_document(pages, docs, config, None))
        self.assertEqual(model.handle_document.call_count, 1)
        self.assertTrue(all(p is original for (p, _), original in zip(out, pages)))
        self.assertEqual(config.raise_if_cancelled.call_count, len(docs))
        return wrapper, [result for _, result in out]

    def test_later_display_informs_first_page_without_changing_shared_labels(self):
        docs = [page('x'), page('x y z t r v p s q')]
        results = [layout('plain text'), layout('isolate_formula')]
        model, out = self.run_batch(docs, results)
        self.assertEqual(model.diagnostics()['learnedFonts'], 1)
        self.assertEqual(out[0].names[out[0].boxes[-1].cls], 'formula')
        self.assertEqual(len(results[0].boxes), 1)
        self.assertEqual(results[0].names, {0: 'plain text'})
        self.assertIs(out[1], results[1])
        for doc in docs:
            doc.get_text.assert_called_once_with('rawdict', flags=0)
        # Reuse the same wrapper on a new document with the same font name.
        list(model.handle_document([NS(page_number=0)], [page('x')], Mock(), None))
        self.assertEqual(model.diagnostics()['inlineBoxes'], 0)

    def test_prose_weak_evidence_and_incompatible_coordinates(self):
        for text, confidence, rotation in [('ordinary text x', .99, 0), ('x', .50, 0), ('x', .99, 90)]:
            with self.subTest(text=text, conf=confidence):
                docs = [page(text, rotation=rotation), page('x y z t r v p s q')]
                model, _ = self.run_batch(docs, [layout('plain text'),
                                                 layout('isolate_formula', confidence)])
                self.assertEqual(model.diagnostics()['inlineBoxes'], 0)

    def test_statistics_require_multiple_observations(self):
        self.assertFalse(Evidence(total=5, display=5, singles=5).reliable())
        self.assertTrue(Evidence(total=10, symbols=7, singles=9).reliable())
        self.assertFalse(Evidence(total=100, display=7, singles=10).reliable())

class ExpressionTest(unittest.TestCase):
    @staticmethod
    def find(parts, learned=()):
        from utils.math_analysis import Token
        from utils.math_expression import ranges
        tokens = []
        x = 0
        for item in parts:
            text, size, y, gap = item if isinstance(item, tuple) else (item, 10, 10, .2)
            x += gap
            end = x + len(text)*size*.5
            tokens.append(Token(text, 'Unlisted-X', size, y, (x, y-size, end, y)))
            x = end
        return [''.join(t.text for t in tokens[a:b+1]) for a, b in ranges(tokens, learned)]

    def test_unknown_font_geometry_and_subscript_punctuation(self):
        k, comma, i = ('k', 7, 12, 0), (',', 7, 12, 0), ('i', 7, 12, 0)
        self.assertEqual(self.find(['Let', 'x', k, comma, i, '=', 'f', '(', 'y', ')',
                                    ',', 'where', 'y', ('2', 7, 7, 0), 'is']),
                         ['xk,i=f(y)', 'y2'])

    def test_equations_functions_and_multiple_variables(self):
        self.assertEqual(self.find(['Given', 'f', '(', 'g', '(', 'x', ')', ';', 'θ', ')',
                                    '=', 'α', '+', '0.5', 'and', 'y', '≤', 'z', '.']),
                         ['f(g(x);θ)=α+0.5', 'y≤z'])
        self.assertEqual(self.find(['E', '=', 'mc²']), ['E=mc²'])
        self.assertEqual(self.find(['E', '=', 'mc', ('2', 7, 7, 0)]), ['E=mc2'])

    def test_prose_dates_hyphens_and_unbalanced_delimiters(self):
        self.assertEqual(self.find(['The', 'i', '-', 'th', 'trial', '(', '2026', ')',
                                    'A', '(', 'reference', ')', 'x', '(', 'word', 'and',
                                    'H', ('2', 7, 12, 100), 'f', '(', 'x']), [])
        self.assertEqual(self.find(['A', 'standard', 'I', 'a', 'x'], {'Unlisted-X'}), ['x'])

    def test_bounded_malformed_input(self):
        self.assertEqual(self.find(['(']*800), [])
        self.assertEqual(self.find(['x', '=', ('y', 10, 10, 30)]), [])

    def test_attached_comma_keeps_trailing_space_out_of_next_word(self):
        from utils.math_analysis import Token, annotate
        def t(text, x, y, size):
            return Token(text, 'Plain', size, y, (x, y-size, x+4, y+1))
        tokens = [t('x', 5, 15, 10), t('k', 9, 17, 7), t(',', 13, 17, 7),
                  t('i', 17, 17, 7), t('and', 24, 15, 10)]
        out, count = annotate(layout('plain text'), [((0, 0, 90, 30), tokens)], set())
        self.assertEqual(count, 1)
        self.assertEqual(out.boxes[-1].xyxy[2] + 1, tokens[-1].box[0])


class IntegrationTest(unittest.TestCase):
    def test_job_reports_geometry_even_without_legacy_font_hits(self):
        import os
        from unittest.mock import patch
        from utils.hook_report import job_report, record
        effects = {}
        config = NS(skip_references=False, table_mode=None, math_compatibility=True)
        model = NS(handle_document=lambda pages, *_: zip(pages, [layout('plain text')]))
        with job_report(config, effects) as env, patch.dict(os.environ, env):
            record('math', 'none')
            result = list(AdaptiveMathLayout(model).handle_document(
                [NS(page_number=0)], [page('x=y')], Mock(), None))
        self.assertEqual(len(result[0][1].boxes), 2)
        self.assertEqual(effects['math']['status'], 'applied')
        self.assertEqual(effects['math']['inline'], 1)
        self.assertEqual(effects['math']['count'], 0)

    def test_ocr_and_explicit_patterns_bypass_analysis(self):
        from utils.math_compat import prepare_input
        for ocr, pattern in [('on', None), ('off', 'Custom')]:
            original = object()
            config = NS(doc_layout_model=original, resolved_ocr_mode=ocr,
                        formular_font_pattern=pattern)
            self.assertEqual(prepare_input(config), (None, set(), {}))
            self.assertIs(config.doc_layout_model, original)

    def test_no_learning_on_excluded_lines(self):
        result = layout('plain text')
        result.names[1] = 'table'
        result.boxes.append(NS(cls=1, conf=.95, xyxy=(8, 8, 35, 30)))
        model = NS(handle_document=lambda pages, *_: zip(pages, [result]))
        wrapped = AdaptiveMathLayout(model)
        out = list(wrapped.handle_document([NS(page_number=0)], [page('x=y')], Mock(), None))
        self.assertIs(out[0][1], result)
        self.assertEqual(wrapped.diagnostics()['inlineBoxes'], 0)
