"""Local inline expression boundaries, independent of PDF font names."""
import re

OPERATORS = frozenset('=+−×÷±≤≥≠≈∈∉⊂⊆∑∫∏√∞∂∇→∝')
BINARY = frozenset('=+−×÷±≤≥≠≈∈∉⊂⊆→∝<>')
FUNCTIONS = frozenset(('sin', 'cos', 'tan', 'log', 'ln', 'exp', 'lim', 'max', 'min'))
PAIRS = {'(': ')', '[': ']', '{': '}'}
VARIABLE = re.compile(r'[A-Za-zΑ-Ωα-ω𝐀-𝟿]')
NUMBER = re.compile(r'\d+(?:\.\d+)?')
POWER = re.compile(r'[A-Za-zΑ-Ωα-ω]{1,2}[⁰¹²³⁴⁵⁶⁷⁸⁹₀-₉]+')
# An upper bound on work even for pathological streams of delimiters.
MAX_EXPRESSION = 64


def _near(a, b, gap=0.5):
    em = max(a.size, b.size)
    return (-em * 0.7 <= b.box[0] - a.box[2] <= gap * em
            and abs(a.baseline - b.baseline) <= em * 0.7)


def _script(base, other):
    return (0.35 * base.size <= other.size <= 0.85 * base.size
            and 0.12 * base.size <= abs(base.baseline - other.baseline) <= 0.7 * base.size
            and _near(base, other, 0.3))


def _atom(text):
    return VARIABLE.fullmatch(text) or NUMBER.fullmatch(text)


def _operand(tokens, start, limit, depth=0):
    """Return the exclusive end and whether a script or function was found."""
    if start >= limit:
        return start, False
    first = tokens[start]
    end = start
    if POWER.fullmatch(first.text):
        return start + 1, True
    # Two adjacent letters with a raised power (e.g. mc squared).
    product = (start + 1 < limit and re.fullmatch('[a-z]{2}', first.text)
               and tokens[start + 1].text.isdecimal() and _script(first, tokens[start + 1])
               and tokens[start + 1].baseline < first.baseline)
    if _atom(first.text) or first.text in FUNCTIONS or product:
        end += 1
        if end < limit and _atom(tokens[end].text) and _script(first, tokens[end]):
            # Keep consecutive smaller indices together, including k,i.
            end += 1
            while end < limit and _near(tokens[end-1], tokens[end], 0.25):
                if _atom(tokens[end].text) and _script(first, tokens[end]):
                    end += 1
                elif (tokens[end].text == ',' and end + 1 < limit
                      and _atom(tokens[end+1].text) and _near(tokens[end], tokens[end+1], 0.25)
                      and max(tokens[end].size, tokens[end+1].size) <= 0.85 * first.size
                      and abs(tokens[end+1].baseline - tokens[end-1].baseline) < 0.15 * first.size):
                    end += 2
                else:
                    break
    if (depth < 4 and end < limit and tokens[end].text in PAIRS
            and (end == start or _near(tokens[end-1], tokens[end], 0.25))):
        closer = PAIRS[tokens[end].text]
        pos = end + 1
        while pos < limit and _near(tokens[pos-1], tokens[pos]):
            after, _ = _operand(tokens, pos, limit, depth + 1)
            if after == pos or after >= limit or not _near(tokens[after-1], tokens[after]):
                break
            if tokens[after].text == closer:
                # A parenthesized list item or citation alone is not math.
                return after + 1, end > start and not NUMBER.fullmatch(first.text)
            if tokens[after].text not in BINARY and tokens[after].text not in (',', ';'):
                break
            pos = after + 1
    if first.text in FUNCTIONS:
        return start, False
    return end, end > start + 1


def ranges(tokens, learned):
    """Yield non-overlapping inclusive spans. Never join lines or swallow words."""
    i = 0
    while i < len(tokens):
        first = tokens[i]
        limit = min(len(tokens), i + MAX_EXPRESSION)
        end, strong = _operand(tokens, i, limit)
        if end > i:
            while (end + 1 < limit and tokens[end].text in BINARY
                   and _near(tokens[end-1], tokens[end]) and _near(tokens[end], tokens[end+1])):
                after, _ = _operand(tokens, end + 1, limit)
                if after == end + 1:
                    break
                end, strong = after, True
        if strong:
            yield i, end - 1
            i = end
            continue
        if (first.font in learned and (first.text in OPERATORS or first.text in ('¼', 'ð', 'Þ', 'þ')
                or VARIABLE.fullmatch(first.text) and first.text not in 'aAI')):
            yield i, i
        i += 1
