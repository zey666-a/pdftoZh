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
