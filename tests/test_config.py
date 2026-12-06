import unittest

from ai_localization_factory.config import ConfigError, parse_config


VALID = {
    "schema_version": 1,
    "name": "範例 App",
    "upstream": {"repository": "https://github.com/example/app.git", "ref": "main"},
    "locale": "zh-TW",
    "translation_repository": "example/app-zh-tw",
    "build_policy": {"mode": "localization-only", "allow_source_build": False},
}


class ConfigTests(unittest.TestCase):
    def test_parses_repository_urls_without_cloning(self):
        config = parse_config(VALID)
        self.assertEqual(config.upstream.repository, "example/app")
        self.assertEqual(config.translation_repository, "example/app-zh-tw")
        self.assertFalse(config.build_policy.allow_source_build)

    def test_rejects_non_github_or_non_https_source(self):
        config = {**VALID, "upstream": {"repository": "http://example.com/app", "ref": "main"}}
        with self.assertRaises(ConfigError):
            parse_config(config)

    def test_rejects_source_build_in_localization_only_mode(self):
        config = {**VALID, "build_policy": {"mode": "localization-only", "allow_source_build": True}}
        with self.assertRaises(ConfigError):
            parse_config(config)

    def test_rejects_unsupported_locale(self):
        with self.assertRaises(ConfigError):
            parse_config({**VALID, "locale": "zh-CN"})

    def test_requires_separate_translation_repository(self):
        config = {**VALID, "translation_repository": "example/app"}
        with self.assertRaisesRegex(ConfigError, "語系 Repository 必須與 App 上游 Repository 分開"):
            parse_config(config)

    def test_rejects_catalog_path_traversal(self):
        with self.assertRaisesRegex(ConfigError, "不可離開"):
            parse_config({**VALID, "catalog_path": "../app"})

    def test_translation_provider_defaults_to_no_external_service(self):
        config = parse_config(VALID)
        self.assertEqual(config.translation_provider, "none")
        self.assertFalse(config.allow_paid_translation)


if __name__ == "__main__":
    unittest.main()
