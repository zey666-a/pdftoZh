"""Small synthetic Advance PDFs keep these tests independent of private papers."""
import tempfile
import unittest
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from utils.math_variables import protect_variables, PROTECTED_PREFIX


class VariableTest(unittest.TestCase):
    def protect(self, commands, *, check_comma=False):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, 'input.pdf')
            with PdfWriter() as writer:
                page = writer.add_blank_page(width=300, height=200)
                fonts = DictionaryObject()
                for key, family in [('B', 'AdvOT123.B'), ('V', 'AdvOT123.BI'),
                                    ('I', 'AdvOT123.I'), ('R', 'AdvOT123'),
                                    ('M', 'AdvMacMthSyN')]:
                    font = DictionaryObject()
                    font[NameObject('/Type')] = NameObject('/Font')
                    font[NameObject('/Subtype')] = NameObject('/Type1')
                    font[NameObject('/BaseFont')] = NameObject('/ABCDEF+' + family)
                    fonts[NameObject('/' + key)] = writer._add_object(font)
                page['/Resources'][NameObject('/Font')] = fonts
                stream = DecodedStreamObject()
                stream.set_data(b'BT ' + commands + b' ET')
                page[NameObject('/Contents')] = writer._add_object(stream)
                writer.write(path)
            before = path.read_bytes()
            count = protect_variables(path, [0])
            if not count:
                self.assertEqual(path.read_bytes(), before)
            with PdfReader(path) as reader:
                ops = reader.pages[0].get_contents().operations
                if check_comma:
                    fonts = reader.pages[0]['/Resources']['/Font']
                    self.assertNotIn('/ToUnicode', fonts['/R'])
                    maps = [font.get_object()['/ToUnicode'].get_data()
                            for font in fonts.values() if '/ToUnicode' in font.get_object()]
                    self.assertEqual(len(maps), 1)
                    self.assertIn(b'<2C> <FE50>', maps[0])
                self.assertEqual(count, sum(op == b'Tf' and PROTECTED_PREFIX in args[0]
                                            for args, op in ops))
            return count

    def test_bold_and_bold_italic_with_scripts(self):
        for font in [b'/B', b'/V']:
            with self.subTest(font=font):
                self.assertEqual(self.protect(
                    font + b' 1 Tf 9 0 0 9 100 70 Tm (a) Tj '
                    b'/R 1 Tf 6 0 0 6 105 73 Tm (0) Tj'), 1)

    def test_same_font_subscript(self):
        self.assertEqual(self.protect(
            b'/I 1 Tf 9 0 0 9 30 50 Tm (N) Tj 6 0 0 6 36 48 Tm (k) Tj'), 1)

    def test_neighboring_symbol(self):
        self.assertEqual(self.protect(
            b'/B 10 Tf 20 30 Td (a) Tj /M 10 Tf 7 0 Td (=) Tj'), 1)

    def test_prose_and_distant_script_are_untouched(self):
        self.assertEqual(self.protect(
            b'/B 10 Tf (A) Tj /R 10 Tf ( paragraph) Tj /I 10 Tf (italic) Tj '
            b'/V 10 Tf (bold) Tj /M 10 Tf 6 0 Td (=) Tj '
            b'/B 10 Tf 100 0 Td (B) Tj /R 6 Tf 80 2 Td (1) Tj'), 0)

    def test_comma_alias_is_local_to_two_attached_indices(self):
        self.assertEqual(self.protect(
            b'/V 10 Tf 20 30 Td (x) Tj /I 7 Tf 6 -2 Td (k) Tj '
            b'/R 7 Tf 3 0 Td (,) Tj /I 7 Tf 2 0 Td (i) Tj '
            b'/R 10 Tf 5 2 Td (, prose) Tj', check_comma=True), 4)

    def test_normal_comma_between_italic_letters_keeps_body_font(self):
        self.assertEqual(self.protect(
            b'/I 10 Tf 20 30 Td (k) Tj /R 10 Tf 5 0 Td (,) Tj '
            b'/I 10 Tf 2 0 Td (i) Tj'), 2)
