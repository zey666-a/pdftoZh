"""Time the extra analysis only. Run from the repository root with Python."""
from pathlib import Path
from statistics import median
from types import SimpleNamespace as NS
import sys

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from utils.math_analysis import AdaptiveMathLayout


class FixedLayout:
    def handle_document(self, pages, *_):
        for page in pages:
            yield page, NS(names={0: 'plain text', 1: 'isolate_formula'}, boxes=[
                NS(cls=0, conf=0.99, xyxy=(10, 15, 585, 750)),
                NS(cls=1, conf=0.99, xyxy=(10, 760, 585, 800)),
            ])


def main():
    with pymupdf.open() as doc:
        for _ in range(10):
            page = doc.new_page()
            for row in range(50):
                page.insert_text((30, 40 + 14*row),
                    'For each sample, x = f(y) denotes a measurement and z is the index of the experiment.',
                    fontsize=10)
            page.insert_text((30, 778), 'x y z k t v p q r s', fontname='cour')
        pages = [NS(page_number=n) for n in range(len(doc))]
        config = NS(raise_if_cancelled=lambda: None)
        times = []
        for _ in range(4):
            wrapper = AdaptiveMathLayout(FixedLayout())
            results = list(wrapper.handle_document(pages, doc, config, None))
            metrics = wrapper.diagnostics()
            assert len(results) == 10 and metrics['inlineBoxes'] == 500, metrics
            times.append(metrics['analysisMs'])
        print('10 pages, 500 expressions. Warm-up (ms):', times[0],
              'runs (ms):', times[1:], 'median (ms):', median(times[1:]))


if __name__ == '__main__':
    main()
