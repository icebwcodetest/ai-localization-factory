import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from ai_localization_factory.adapters.base import ExtractedMessage
from ai_localization_factory.providers.codex_cli import CodexCLIProvider


class CodexCLIProviderTests(unittest.TestCase):
    def test_provider_is_treated_as_paid_by_default(self):
        self.assertTrue(CodexCLIProvider.requires_paid)

    def test_uses_existing_codex_login_and_returns_structured_translation(self):
        messages = [ExtractedMessage("ui.json:/save", "Save {name}", "ui.json", "button")]

        def fake_run(command, **kwargs):
            output_path = Path(command[command.index("--output-last-message") + 1])
            output_path.write_text('{"ui.json:/save":"儲存 {name}"}', encoding="utf-8")
            return subprocess.CompletedProcess(command, 0, "", "")

        with patch("ai_localization_factory.providers.codex_cli.subprocess.run", side_effect=fake_run) as run:
            result = CodexCLIProvider().translate(messages, target_locale="zh-TW",
                                                  terminology={"Save": "儲存"})
        self.assertEqual(result, {"ui.json:/save": "儲存 {name}"})
        command = run.call_args.args[0]
        self.assertEqual(command[1:3], ["exec", "--ephemeral"])
        self.assertIn("--sandbox", command)
        self.assertIn("--skip-git-repo-check", command)
        self.assertIn("--output-schema", command)
        self.assertIn("--output-last-message", command)
        self.assertEqual(Path(run.call_args.kwargs["cwd"]),
                         Path(command[command.index("--output-last-message") + 1]).parent)
        self.assertIn('"Save": "儲存"', run.call_args.kwargs["input"])
        self.assertIn("Save {name}", run.call_args.kwargs["input"])

    def test_rejects_oversized_batch_without_spending_model_usage(self):
        provider = CodexCLIProvider(max_messages=1)
        messages = [
            ExtractedMessage("a.json:/a", "First", "a.json"),
            ExtractedMessage("a.json:/b", "Second", "a.json"),
        ]
        with patch("ai_localization_factory.providers.codex_cli.subprocess.run") as run:
            with self.assertRaisesRegex(ValueError, "單次最多"):
                provider.translate(messages, target_locale="zh-TW", terminology={})
        run.assert_not_called()

    def test_rejects_output_with_missing_or_unrequested_keys(self):
        message = ExtractedMessage("ui.json:/save", "Save", "ui.json")

        def fake_run(command, **kwargs):
            output_path = Path(command[command.index("--output-last-message") + 1])
            output_path.write_text('{"unexpected":"值"}', encoding="utf-8")
            return subprocess.CompletedProcess(command, 0, "", "")

        with patch("ai_localization_factory.providers.codex_cli.subprocess.run", side_effect=fake_run):
            with self.assertRaisesRegex(ValueError, "翻譯鍵與要求不一致"):
                CodexCLIProvider().translate([message], target_locale="zh-TW", terminology={})


if __name__ == "__main__":
    unittest.main()
