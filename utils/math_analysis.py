"""Infer math fonts inside one BabelDOC layout batch, using existing detections."""
from collections import defaultdict
from dataclasses import dataclass
import copy
import logging
import re
from time import perf_counter
from types import SimpleNamespace
from typing import NamedTuple

from utils.math_expression import OPERATORS, ranges
from utils.hook_report import record

logger = logging.getLogger(__name__)
WORDS = re.compile(r'\d+(?:\.\d+)?|[^\W\d_]+|[^\s]')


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
        label = result.names[int(box.cls)]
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
            if any(x0 < b[2] and x1 > b[0] and y0 < b[3] and y1 > b[1]
                   for b in excluded + display):
                continue
            for rect in body:
                if _contains(rect, x, y):
                    lines.append((rect, tokens))
                    break
    return lines


def annotate(result, lines, learned):
    """Rust expands each side by a point. Keep the new box within plain text."""
    additions = []
    for rect, tokens in lines:
        for start, end in ranges(tokens, learned):
            group = tokens[start:end + 1]
            x0, x1 = min(t.box[0] for t in group), max(t.box[2] for t in group)
            y0, y1 = min(t.box[1] for t in group), max(t.box[3] for t in group)
            # A following space inherits the formula tag. Include that space
            # so Rust does not split an index comma out as prose.
            if end + 1 < len(tokens) and any(t.text == ',' for t in group):
                gap = tokens[end + 1].box[0] - x1
                if 0 < gap <= 0.6 * group[0].size:
                    x1 += gap
            if (x1 - x0 <= 2 or y1 - y0 <= 2 or not _contains(rect, x0, y0)
                    or not _contains(rect, x1, y1)):
                continue
            additions.append((x0 + 1, y0 + 1, x1 - 1, y1 - 1))
    if not additions:
        return result, 0
    out = copy.copy(result)
    out.names = dict(result.names) if isinstance(result.names, dict) else dict(enumerate(result.names))
    cls = max(out.names, default=-1) + 1
    out.names[cls] = 'formula'
    # Keep the backend scalar type (Rust projection calls conf.item()).
    confidence = type(result.boxes[0].conf)(1.0)
    out.boxes = list(result.boxes) + [
        SimpleNamespace(cls=cls, xyxy=box, conf=confidence) for box in additions]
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
        start = perf_counter()
        learned = {font for font, stats in evidence.items() if stats.reliable()}
        elapsed += perf_counter() - start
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
        if count:
            record('math', 'applied', inline=count)
        logger.info('Inline math analysis: %s', self.metrics)
