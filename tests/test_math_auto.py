import unittest

from utils.config import Config


class MathAutoTest(unittest.TestCase):
    def test_local_next_enables_font_detection_by_default(self):
        for options in ({}, {"autoOcr": True}, {"llm_api": {"extraData": {"other": 1}}}):
            with self.subTest(options=options):
                config = Config({"engine": "pdf2zh_next", **options})
                self.assertTrue(config.math_compatibility)

    def test_disabled_for_legacy_remote_and_forced_ocr(self):
        self.assertFalse(Config({"engine": "pdf2zh"}).math_compatibility)
        self.assertFalse(Config({"engine": "pdf2zh_next"}, auto_math=False).math_compatibility)
        config = Config({"engine": "pdf2zh_next", "ocr": True})
        self.assertFalse(config.math_compatibility)
        self.assertNotIn("math", config.ocr_fallbacks)

    def test_explicit_preference_overrides_default_and_extra_data(self):
        for disabled in (False, "false", 0):
            with self.subTest(disabled=disabled):
                request = {"engine": "pdf2zh_next", "llm_api": {
                    "extraData": {"mathCompatibility": disabled},
                }}
                self.assertFalse(Config(request).math_compatibility)
                request["mathCompatibility"] = True
                self.assertTrue(Config(request).math_compatibility)
                request["llm_api"]["extraData"]["mathCompatibility"] = True
                request["mathCompatibility"] = disabled
                self.assertFalse(Config(request).math_compatibility)

    def test_explicit_ocr_conflict_still_reports_fallback(self):
        config = Config({"engine": "pdf2zh_next", "ocr": True, "mathCompatibility": True})
        self.assertFalse(config.math_compatibility)
        self.assertIn("math", config.ocr_fallbacks)
