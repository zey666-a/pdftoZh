"""Infer math fonts inside one BabelDOC layout batch, using existing detections."""
from collections import defaultdict
from dataclasses import dataclass
import copy
import logging
import re
from time import perf_counter
from types import SimpleNamespace
from typing import NamedTuple

logger = logging.getLogger(__name__)
OPERATORS = frozenset('=+−×÷±≤≥≠≈∈∉⊂⊆∑∫∏√∞∂∇→∝')
WORDS = re.compile(r'[^\W\d_]+|\d+|[^\s]', re.UNICODE)


class Token(NamedTuple):
    text: str
    font: str
    size: float
    baseline: float
    box: tuple


@dataclass
class Evidence:
    total: int = 0
    display: int = 0
    singles: int = 0
    symbols: int = 0
    words: int = 0

    def reliable(self):
        # One equation or a few footnote numbers must not promote a prose font.
        if self.total < 8 or self.words or self.singles < self.total * 0.6:
            return False
        return (self.display >= 6 and self.display >= self.total * 0.6
                or self.symbols >= 6 and self.symbols >= self.total * 0.5)


def _contains(rect, x, y):
    return rect[0] <= x <= rect[2] and rect[1] <= y <= rect[3]


def _tokens(line):
    for span in line['spans']:
        chars = span['chars']
        text = ''.join(c['c'] for c in chars)
        if len(text) != len(chars) or span['size'] <= 0:
            continue
        for match in WORDS.finditer(text):
            first, last = chars[match.start()], chars[match.end() - 1]
            x0, y0, _, y1 = first['bbox']
            yield Token(match[0], span['font'], span['size'], first['origin'][1],
                        (x0, y0, last['bbox'][2], y1))


def collect(native, result, evidence):
    """Keep word-sized tokens, not images or raw character dictionaries."""
    if native.rotation or native.cropbox != native.mediabox:
        return []
    body, display, excluded = [], [], []
    for box in result.boxes:
        label = result.names[box.cls]
        rect = tuple(map(float, box.xyxy))
        if label == 'plain text':
            body.append(rect)
        elif label == 'isolate_formula' and float(box.conf) >= 0.75:
            display.append(rect)
        else:
            excluded.append(rect)
    if not body and not display:
        return []
    lines = []
    for block in native.get_text('rawdict', flags=0)['blocks']:
        for line in block.get('lines', []):
            if tuple(line['dir']) != (1, 0):
                continue
            tokens = list(_tokens(line))
            if not tokens:
                continue
            for token in tokens:
                x0, y0, x1, y1 = token.box
                x, y = (x0 + x1) / 2, (y0 + y1) / 2
                stat = evidence[token.font]
                n = len(token.text)
                stat.total += n
                stat.singles += n == 1
                stat.symbols += token.text in OPERATORS
                stat.words += n >= 3 and token.text.isalpha()
                if any(_contains(b, x, y) for b in display):
                    stat.display += n
            x0, y0, x1, y1 = line['bbox']
            x, y = (x0 + x1) / 2, (y0 + y1) / 2
            if any(_contains(b, x, y) for b in excluded + display):
                continue
            for rect in body:
                if _contains(rect, x, y):
                    lines.append((rect, tokens))
                    break
    return lines


def ranges(tokens, learned):
    for i, token in enumerate(tokens):
        if (token.font in learned and len(token.text) == 1
                and (token.text in OPERATORS or token.text.isalpha() and token.text not in 'aAI')):
            yield i, i


def annotate(result, lines, learned):
    """Rust expands each side by a point. Keep the new box within plain text."""
    additions = []
    for rect, tokens in lines:
        for start, end in ranges(tokens, learned):
            group = tokens[start:end + 1]
            x0, x1 = group[0].box[0], group[-1].box[2]
            y0, y1 = min(t.box[1] for t in group), max(t.box[3] for t in group)
            if (x1 - x0 <= 2 or y1 - y0 <= 2 or not _contains(rect, x0, y0)
                    or not _contains(rect, x1, y1)):
                continue
            additions.append((x0 + 1, y0 + 1, x1 - 1, y1 - 1))
    if not additions:
        return result, 0
    import numpy as np
    out = copy.copy(result)
    out.names = dict(result.names) if isinstance(result.names, dict) else dict(enumerate(result.names))
    cls = max(out.names, default=-1) + 1
    out.names[cls] = 'formula'
    out.boxes = list(result.boxes) + [
        SimpleNamespace(cls=cls, xyxy=box, conf=np.float64(1)) for box in additions]
    return out, len(additions)


class AdaptiveMathLayout:
    def __init__(self, model):
        self.model = model
        self.metrics = {}

    def __getattr__(self, name):
        return getattr(object.__getattribute__(self, 'model'), name)

    def diagnostics(self):
        return {**getattr(self.model, 'diagnostics', dict)(), **self.metrics}

    def handle_document(self, pages, mupdf_doc, translate_config, save_debug_image):
        # LayoutService clears page slots on publication. Preserve page identities
        # and release each token list after use. Do not repeat YOLO inference.
        evidence = defaultdict(Evidence)
        pending = []
        elapsed = 0.0
        for page, result in self.model.handle_document(pages, mupdf_doc, translate_config, save_debug_image):
            start = perf_counter()
            try:
                lines = collect(mupdf_doc[page.page_number], result, evidence)
            except Exception:
                logger.warning('Skipping math analysis for page %s', page.page_number + 1, exc_info=True)
                lines = []
            pending.append((page, result, lines))
            elapsed += perf_counter() - start
        learned = {font for font, stats in evidence.items() if stats.reliable()}
        count = 0
        for page, result, lines in pending:
            translate_config.raise_if_cancelled()
            start = perf_counter()
            output, added = annotate(result, lines, learned)
            lines.clear()
            count += added
            elapsed += perf_counter() - start
            yield page, output
        self.metrics = dict(mathPages=len(pending), learnedFonts=len(learned),
                            inlineBoxes=count, analysisMs=round(elapsed * 1000, 1))
        logger.info('Inline math analysis: %s', self.metrics)
