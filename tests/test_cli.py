import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ai_localization_factory.cli import _ledger_root, main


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

    def test_monthly_compact_command_rebuilds_queue(self):
        from ai_localization_factory.memory import TranslationEntry, TranslationMemory

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            memory_path = root / "memory.json"
            memory = TranslationMemory(memory_path)
            memory.upsert(TranslationEntry.create(key="todo", source="Todo",
                                                  source_location="en.json"))
            memory.save()
            pending_path = root / "pending.json"
            with patch("builtins.print") as output:
                self.assertEqual(main(["compact", "--memory", str(memory_path),
                                       "--pending", str(pending_path)]), 0)
            self.assertEqual(json.loads(pending_path.read_text(encoding="utf-8"))["entries"][0]["key"],
                             "todo")
            self.assertIn("已整理", output.call_args.args[0])

    def test_codex_cli_provider_is_blocked_without_explicit_paid_permission(self):
        content = '''{"schema_version":1,"name":"App","upstream":{"repository":"a/b","ref":"main"},"locale":"zh-TW","translation_repository":"a/app-zh-tw","build_policy":{"mode":"localization-only","allow_source_build":false},"translation":{"provider":"ai_localization_factory.providers.codex_cli:CodexCLIProvider","allow_paid":false}}'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "project.json"
            path.write_text(content, encoding="utf-8")
            with patch("ai_localization_factory.providers.codex_cli.subprocess.run") as run, \
                 patch("sys.stderr"):
                self.assertEqual(main(["translate", "--config", str(path)]), 2)
            run.assert_not_called()

    def test_create_project_can_provision_remote_when_explicitly_requested(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "app-zh-tw"
            root.mkdir()
            (root / "project.json").write_text(
                '{"translation_repository":"icebwcodetest/app-zh-tw"}', encoding="utf-8")
            with patch("ai_localization_factory.cli.initialize_from_app_url", return_value=root), \
                 patch("ai_localization_factory.cli.publish_project_repository") as publish, \
                 patch("builtins.print") as output:
                result = main(["create-project", "example/app", "--owner", "icebwcodetest",
                               "--workspace", directory, "--create-remote"])
            self.assertEqual(result, 0)
            publish.assert_called_once_with(root, "icebwcodetest/app-zh-tw", visibility="private")
            self.assertIn("已建立並推送", output.call_args.args[0])

    def test_execution_ledger_is_only_written_inside_initialized_project(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertIsNone(_ledger_root(root))
            (root / "TASK_STATE.json").write_text('{"schema_version":1}', encoding="utf-8")
            self.assertEqual(_ledger_root(root), root.resolve())


if __name__ == "__main__":
    unittest.main()
