import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ai_localization_factory.cli import main


class CliTests(unittest.TestCase):
    def test_validate_config_command(self):
        content = '''{"schema_version":1,"name":"App","upstream":{"repository":"a/b","ref":"main"},"locale":"zh-TW","translation_repository":"a/b-zh-tw","build_policy":{"mode":"localization-only","allow_source_build":false}}'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "project.json"
            path.write_text(content, encoding="utf-8")
            with patch("builtins.print") as output:
                self.assertEqual(main(["validate-config", str(path)]), 0)
            self.assertIn("設定有效", output.call_args.args[0])

    def test_invalid_config_returns_error_code(self):
        with patch("sys.stderr"), patch("builtins.print"):
            self.assertEqual(main(["validate-config", "/path/that/does/not/exist.json"]), 2)

    def test_translate_skips_when_provider_is_not_configured(self):
        content = '''{"schema_version":1,"name":"App","upstream":{"repository":"a/b","ref":"main"},"locale":"zh-TW","translation_repository":"a/app-zh-tw","build_policy":{"mode":"localization-only","allow_source_build":false},"translation":{"provider":"none","allow_paid":false}}'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "project.json"
            path.write_text(content, encoding="utf-8")
            with patch("builtins.print") as output:
                self.assertEqual(main(["translate", "--config", str(path)]), 0)
            self.assertIn("不呼叫外部服務", output.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
