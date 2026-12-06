import unittest

from ai_localization_factory.adapters.base import ExtractedMessage
from ai_localization_factory.providers.offline_mt import OfflineOpusMTProvider, _clean_translation, _is_english, _protect


class FakeSentencePiece:
    def encode(self, text, out_type=str):
        return [text]

    def decode(self, tokens):
        return "設定 {name}"


class FakeTranslator:
    def translate_batch(self, batches, **kwargs):
        return [type("Result", (), {"hypotheses": [["fake"]]})() for _ in batches]


class OfflineProviderTests(unittest.TestCase):
    def test_only_english_source_is_eligible(self):
        self.assertTrue(_is_english("Open settings"))
        self.assertFalse(_is_english("開啟設定"))

    def test_protects_placeholders_and_applies_glossary_translation(self):
        text, restore = _protect("Open {name} settings", {"settings": "設定"})
        self.assertIn("ZQPH0000QZ", text)
        self.assertIn("ZQPH0001QZ", text)
        self.assertEqual(set(restore.values()), {"{name}", "設定"})

    def test_rejects_repetitive_or_non_chinese_model_output(self):
        self.assertIsNone(_clean_translation("cmn_Hans 開開開開設定", "Open settings"))
        self.assertEqual(_clean_translation("開啟設定設定以配置您的賬戶。", "Open settings to configure your account."), "開啟設定以設定您的帳戶。")

    def test_translates_using_injected_runtime_without_downloading_model(self):
        provider = OfflineOpusMTProvider(runtime=(FakeTranslator(), FakeSentencePiece(),
                                                  FakeSentencePiece(), type("C", (), {
                                                      "convert": staticmethod(lambda value: value)
                                                  })()))
        result = provider.translate([ExtractedMessage(key="a", source="Open settings", location="test.json")],
                                    target_locale="zh-TW", terminology={})
        self.assertEqual(result, {"a": "設定 {name}"})

    def test_rejects_unsupported_locale(self):
        provider = OfflineOpusMTProvider(runtime=(None, None, None, None))
        with self.assertRaises(ValueError):
            provider.translate([], target_locale="ja-JP", terminology={})


if __name__ == "__main__":
    unittest.main()
