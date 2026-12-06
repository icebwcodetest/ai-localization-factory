import unittest

from ai_localization_factory.adapters.base import ExtractedMessage
from ai_localization_factory.translation import validate_batch


class TranslationValidationTests(unittest.TestCase):
    def test_requires_all_keys_and_preserves_placeholders(self):
        messages = [ExtractedMessage("a", "Hello {name}", "a.json"),
                    ExtractedMessage("b", "Save", "a.json")]
        issues = validate_batch(messages, {"a": "嗨 {user}", "extra": "多餘"})
        self.assertEqual({issue.code for issue in issues},
                         {"placeholder-mismatch", "missing", "unexpected"})

    def test_empty_translation_is_invalid(self):
        issues = validate_batch([ExtractedMessage("a", "Save", "a.json")], {"a": " "})
        self.assertIn("empty", {issue.code for issue in issues})

    def test_checks_preferred_taiwan_terminology(self):
        message = ExtractedMessage("a", "Open settings", "a.json")
        issues = validate_batch([message], {"a": "開啟設定"}, {"settings": "設定選項"})
        self.assertIn("terminology-mismatch", {issue.code for issue in issues})


if __name__ == "__main__":
    unittest.main()
