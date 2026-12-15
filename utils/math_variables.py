"""Protect Advance variables without protecting entire prose fonts.

Work on the disposable input copy only. A font switch containing exactly one
ASCII letter in an AdvOT*.I font is a variable candidate. Bold letters
also need a nearby math symbol or an attached script. Give that run a
separate font resource (same embedded glyphs and metrics) so BabelDOC can keep
it together with adjacent math symbols. Whole italic words keep their font.
"""
import re
from pathlib import Path
from utils import math_fonts

ITALIC = re.compile(r'^(?:[A-Z]{6}\+)?AdvOT[^+]*\.I(?:\+\w+)?$')
BOLD = re.compile(r'^(?:[A-Z]{6}\+)?AdvOT[^+]*\.BI?(?:\+\w+)?$')
PROTECTED_PREFIX = 'ZoteroMathItalic'


def _literal(operations):
    """Read original bytes without re-encoding the embedded font."""
    text = bytearray()
    for args, op in operations:
        if op == b'Tj':
            values = args[:1]
        elif op == b'TJ':
            values = args[0]
        elif op in (b"'", b'"'):
            return b''  # line-moving text operators need their own treatment
        else:
            continue
        for value in values:
            if isinstance(value, (str, bytes)):
                try:
                    data = value.original_bytes if isinstance(value, str) else value
                except AttributeError:
                    data = value.encode('latin-1')
                text.extend(data)
    return bytes(text).strip()


def variable_run(operations):
    return bool(re.fullmatch(rb'[A-Za-z]', _literal(operations)))


def _math_context(operations, symbols, italic):
    """Find font switches followed by a nearby script or math glyph.

    Advance PDFs often use Tf size 1 and put the actual size in Tm.
    Compare text line origins, never adjacent instructions across columns.
    Only handle horizontal text with known origins.
    """
    marked, pairs, commas = set(), set(), set()
    in_index = False
    pending_comma = None
    previous = font = None
    sx = sy = 1.0
    x = y = 0.0
    for pos, (args, op) in enumerate(operations):
        if op in (b'BT', b'ET', b'q', b'Q', b'Do', b'cm', b'T*', b"'", b'"'):
            previous = font = None
            in_index, pending_comma = False, None
            sx = sy = 1.0 if op == b'BT' else 0.0
            x = y = 0.0
        elif op == b'Tf':
            font, size, switch = args[0], float(args[1]), pos
        elif op == b'Tm':
            sx, b, c, sy, x, y = map(float, args)
            if b or c or sx <= 0 or sy <= 0:
                previous = None
                sx = sy = 0.0
        elif op in (b'Td', b'TD'):
            x += sx * float(args[0])
            y += sy * float(args[1])
        elif op in (b'Tj', b'TJ') and font and sy:
            height = size * sy
            starts_index, comma = False, None
            if previous:
                last, px, py, em, was_symbol = previous
                dx, dy = x - px, abs(y - py)
                if 0 < dx <= 1.5 * em:
                    if font in symbols and dy <= 0.5 * em:
                        marked.add(last)
                    if was_symbol and dy <= 0.5 * em:
                        marked.add(switch)
                    if (height < 0.85 * em and 0.1 * em <= dy <= 0.65 * em
                            and re.fullmatch(rb'[a-zA-Z0-9]', _literal([(args, op)]))):
                        if last == switch:
                            pairs.add(last)
                        else:
                            marked.add(last)
                        starts_index = font in italic
                    if dy <= 0.1 * em and abs(height - em) <= 0.1 * em:
                        if in_index and _literal([(args, op)]) == b',':
                            comma = switch
                        if pending_comma is not None and font in italic and variable_run([(args, op)]):
                            commas.add(pending_comma)
            in_index, pending_comma = starts_index, comma
            previous = switch, x, y, height, font in symbols
    return marked, pairs, commas


def _index_comma_map(writer):
    """Tag an isolated small comma as U+FE50; the source glyph stays intact.

    BabelDOC splits on ASCII commas even inside protected x_{k,i}. The
    compatibility character normalizes to ',' under NFKC. Only a dedicated
    one-byte comma alias uses this map, never the shared body font.
    """
    from pypdf.generic import DecodedStreamObject
    stream = DecodedStreamObject()
    stream.set_data(b"""/CIDInit /ProcSet findresource begin
12 dict begin begincmap
/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def
/CMapName /IndexComma def /CMapType 2 def
1 begincodespacerange <00> <FF> endcodespacerange
1 beginbfchar <2C> <FE50> endbfchar
endcmap CMapName currentdict /CMap defineresource pop end end
""")
    return writer._add_object(stream)


def protect_variables(path, page_indices):
    """Return the number of protected runs; preserve input bytes if none match."""
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import ContentStream, DictionaryObject, NameObject

    path = Path(path)
    reader = PdfReader(path)
    writer = PdfWriter(clone_from=reader)
    count = 0
    for index in page_indices:
        page = writer.pages[index]
        resources = page.get('/Resources')
        if resources is None:
            continue
        resources = resources.get_object()
        fonts = resources.get('/Font')
        if fonts is None:
            continue
        fonts = fonts.get_object()
        names = {name: str(ref.get_object().get('/BaseFont', '')).lstrip('/')
                 for name, ref in fonts.items()}
        italic = {name for name, family in names.items() if ITALIC.fullmatch(family)}
        candidates = italic | {name for name, family in names.items() if BOLD.fullmatch(family)}
        if not candidates:
            continue
        # Resource dictionaries can be shared with unselected pages.
        resources = DictionaryObject(resources)
        fonts = DictionaryObject(fonts)
        resources[NameObject('/Font')] = fonts
        page[NameObject('/Resources')] = resources
        content = ContentStream(page.get_contents(), writer)
        operations = content.operations
        symbols = {name for name, family in names.items() if math_fonts.detect([family])}
        context, pairs, commas = _math_context(operations, symbols, italic)
        aliases = {}
        restores = []
        for pos, (args, op) in enumerate(operations):
            if op != b'Tf' or (args[0] not in candidates and pos not in commas):
                continue
            end = pos + 1
            while end < len(operations) and operations[end][1] not in (b'Tf', b'ET', b'BT', b'q', b'Q', b'Do'):
                end += 1
            # Only change a run that ends with a font reset or text-object end.
            # This avoids leaking our alias through a graphics-state save.
            if end == len(operations) or operations[end][1] not in (b'Tf', b'ET'):
                continue
            run = operations[pos + 1:end]
            if pos in commas:
                if (_literal(run) != b',' or args[0] not in names
                        or not math_fonts.base_name(names[args[0]]).startswith('AdvOT')
                        or fonts[args[0]].get('/Subtype') not in ('/Type1', '/TrueType')):
                    continue
            elif pos in pairs:
                # A base letter and its script can share one Tf (e.g. N_k).
                shows = [item for item in run if item[1] in (b'Tj', b'TJ', b"'", b'"')]
                if len(shows) != 2 or not all(variable_run([item]) for item in shows):
                    continue
            elif (args[0] not in italic and pos not in context) or not variable_run(run):
                continue
            original = args[0]
            key = original, pos in commas
            if key not in aliases:
                alias = NameObject('/' + PROTECTED_PREFIX + str(len(aliases)))
                while alias in fonts:
                    alias = NameObject(str(alias) + '_')
                font = DictionaryObject(fonts[original].get_object())
                if pos in commas:
                    font[NameObject('/ToUnicode')] = _index_comma_map(writer)
                font[NameObject('/BaseFont')] = NameObject(f'/{PROTECTED_PREFIX}-{index}-{len(aliases)}')
                descriptor = font.get('/FontDescriptor')
                if descriptor is not None:
                    descriptor = DictionaryObject(descriptor.get_object())
                    descriptor[NameObject('/FontName')] = font[NameObject('/BaseFont')]
                    font[NameObject('/FontDescriptor')] = writer._add_object(descriptor)
                fonts[alias] = writer._add_object(font)
                aliases[key] = alias
            operations[pos] = ([aliases[key], args[1]], op)
            if operations[end][1] == b'ET':
                # BT/ET do not reset the current font in the PDF text state.
                restores.append((end, ([original, args[1]], b'Tf')))
            count += 1
        if aliases:
            for end, operation in reversed(restores):
                operations.insert(end, operation)
            page.replace_contents(content)
    if count:
        temp = path.with_suffix('.math.tmp.pdf')
        try:
            writer.write(temp)
            reader.close()
            writer.close()
            temp.replace(path)
        finally:
            if temp.exists():
                temp.unlink()
    else:
        reader.close()
        writer.close()
    return count
