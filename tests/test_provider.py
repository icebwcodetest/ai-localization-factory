import unittest
import sys
import types

from ai_localization_factory.adapters.base import ExtractedMessage
from ai_localization_factory.translation import load_provider, translate_messages


class FakeProvider:
    def translate(self, messages, *, target_locale, terminology):
        self.target_locale = target_locale
        return {messages[0].key: "你好 {name}"}


class ProviderTests(unittest.TestCase):
    def test_provider_is_only_called_with_the_requested_incremental_batch(self):
        provider = FakeProvider()
        message = ExtractedMessage("new-key", "Hello {name}", "a.json")
        translated, issues = translate_messages(provider, [message], terminology={})
        self.assertEqual(provider.target_locale, "zh-TW")
        self.assertEqual(translated, {"new-key": "你好 {name}"})
        self.assertFalse(issues)

    def test_invalid_provider_result_is_not_returned_as_release_candidate(self):
        provider = FakeProvider()
        provider.translate = lambda messages, **kwargs: {messages[0].key: "你好 {other}"}
        translated, issues = translate_messages(provider, [ExtractedMessage("k", "Hello {name}", "a.json")],
                                                terminology={})
        self.assertFalse(translated)
        self.assertIn("placeholder-mismatch", {issue.code for issue in issues})

    def test_loads_local_replaceable_provider_from_module_factory(self):
        module = types.ModuleType("temporary_test_provider")
        module.create = FakeProvider
        sys.modules[module.__name__] = module
        try:
            self.assertIsInstance(load_provider("temporary_test_provider:create"), FakeProvider)
        finally:
            del sys.modules[module.__name__]


if __name__ == "__main__":
    unittest.main()
