import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ai_localization_factory.project_manager import (
    initialize_from_app_url,
    initialize_project,
    publish_project_repository,
)


class ProjectManagerTests(unittest.TestCase):
    def test_creates_isolated_translation_project_without_cloning(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "sample-zh-tw"
            initialize_project(upstream_repository="https://github.com/example/sample-app.git",
                              translation_repository="icebw/sample-app-zh-tw",
                              destination=target, catalog_path="src/locales")
            config = json.loads((target / "project.json").read_text(encoding="utf-8"))
            self.assertEqual(config["upstream"]["repository"], "example/sample-app")
            self.assertEqual(config["catalog_path"], "src/locales")
            self.assertFalse(config["build_policy"]["allow_source_build"])
            self.assertEqual(config["translation"]["provider"], "offline-opus-mt")
            self.assertFalse(config["translation"]["allow_paid"])
            self.assertTrue((target / "localization/translation-memory.json").is_file())
            for record in ("APP_CONFIG.yaml", "SYNC_STATUS.json", "CHANGELOG.md",
                           "TEST_REPORT.json", "RELEASE_HISTORY.json", "TASK_STATE.json"):
                self.assertTrue((target / record).is_file(), record)
            workflow = (target / ".github/workflows/語系維護.yml").read_text(encoding="utf-8")
            self.assertIn('cron: "15 */6 * * *"', workflow)
            self.assertIn('cron: "0 3 * * *"', workflow)
            self.assertIn('cron: "30 4 1 * *"', workflow)
            self.assertIn('cron: "0 5 * * 0"', workflow)
            self.assertIn("github.event_name == 'push'", workflow)
            self.assertIn("actions/cache@v4", workflow)
            self.assertIn(".factory[offline-translation]", workflow)
            self.assertIn("44cb14586160b847", workflow)
            self.assertIn("inputs.operation == 'pause'", workflow)
            self.assertIn("ai_localization_factory release", workflow)
            self.assertIn("ai_localization_factory compact", workflow)
            self.assertIn("steps.release.outcome == 'failure'", workflow)
            self.assertIn("github.event.schedule == '0 5 * * 0'", workflow)
            weekly_health = workflow.split("name: 每日、每週及每月語系健康檢查", 1)[1].split(
                "name: 回滾語系覆蓋層", 1)[0]
            upstream_cycle = workflow.split("name: 取出 App 上游語系檔", 1)[1].split(
                "name: 每日、每週及每月語系健康檢查", 1)[0]
            self.assertIn("github.event.schedule == '0 5 * * 0'", weekly_health)
            self.assertNotIn("github.event.schedule == '0 5 * * 0'", upstream_cycle)
            self.assertIn("inputs.operation == 'sync' || inputs.operation == 'publish'", workflow)
            self.assertIn("steps.catalog.outputs.catalog_path", workflow)
            self.assertIn('ref: ""', workflow)
            self.assertIn("actions/upload-artifact@v4", workflow)
            self.assertIn("localization/pending-translations.json", workflow)
            self.assertIn("TEST_REPORT.md", workflow)
            sync_pr = workflow.split("name: 建立翻譯佇列檢視 PR", 1)[1].split(
                "name: 發布已確認語系覆蓋層", 1)[0]
            release_pr = workflow.split("name: 建立發布或回滾檢視 PR", 1)[1].split(
                "name: 保存本次執行紀錄", 1)[0]
            for record in ("SYNC_STATUS.json", "TASK_STATE.json", "CHANGELOG.md"):
                self.assertIn(record, sync_pr)
            for record in ("TEST_REPORT.json", "RELEASE_HISTORY.json", "TASK_STATE.json"):
                self.assertIn(record, release_pr)
            self.assertFalse((target / "upstream").exists())
            self.assertTrue((target / ".git").is_dir())
            self.assertEqual(subprocess.check_output(
                ["git", "-C", str(target), "log", "-1", "--format=%s"], text=True).strip(),
                "初始化獨立繁中語系專案")

    def test_publish_project_creates_private_remote_then_pushes_existing_origin(self):
        with tempfile.TemporaryDirectory() as directory:
            target = initialize_project(upstream_repository="example/app",
                                        translation_repository="icebwcodetest/app-zh-tw",
                                        destination=Path(directory) / "app-zh-tw")
            responses = [
                subprocess.CompletedProcess([], 0, "https://github.com/icebwcodetest/app-zh-tw.git", ""),
                subprocess.CompletedProcess([], 1, "", "not found"),
                subprocess.CompletedProcess([], 0, "", ""),
                subprocess.CompletedProcess([], 0, "", ""),
            ]
            with patch("ai_localization_factory.project_manager.subprocess.run",
                       side_effect=responses) as run:
                publish_project_repository(target, "icebwcodetest/app-zh-tw")
            self.assertEqual(run.call_count, 4)
            create_command = run.call_args_list[2].args[0]
            push_command = run.call_args_list[3].args[0]
            self.assertEqual(create_command,
                             ["gh", "repo", "create", "icebwcodetest/app-zh-tw", "--private"])
            self.assertEqual(push_command,
                             ["git", "-C", str(target.resolve()), "push", "-u", "origin", "main"])

    def test_existing_remote_is_reused_without_recreating_repository(self):
        with tempfile.TemporaryDirectory() as directory:
            target = initialize_project(upstream_repository="example/app",
                                        translation_repository="icebwcodetest/app-zh-tw",
                                        destination=Path(directory) / "app-zh-tw")
            responses = [
                subprocess.CompletedProcess([], 0, "https://github.com/icebwcodetest/app-zh-tw.git", ""),
                subprocess.CompletedProcess([], 0, '{"nameWithOwner":"icebwcodetest/app-zh-tw"}', ""),
                subprocess.CompletedProcess([], 0, "", ""),
            ]
            with patch("ai_localization_factory.project_manager.subprocess.run",
                       side_effect=responses) as run:
                publish_project_repository(target, "icebwcodetest/app-zh-tw")
            self.assertEqual(run.call_count, 3)
            self.assertEqual(run.call_args_list[-1].args[0],
                             ["git", "-C", str(target.resolve()), "push", "-u", "origin", "main"])

    def test_refuses_to_overwrite_nonempty_destination(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "project"
            target.mkdir()
            (target / "keep.txt").write_text("keep", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                initialize_project(upstream_repository="example/app",
                                   translation_repository="icebw/app-zh-tw", destination=target)
            self.assertEqual((target / "keep.txt").read_text(encoding="utf-8"), "keep")

    def test_rejects_catalog_path_traversal(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                initialize_project(upstream_repository="example/app",
                                   translation_repository="icebw/app-zh-tw",
                                   destination=Path(directory) / "new", catalog_path="../app")

    def test_requires_a_different_repository_for_translation_data(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "語系 Repository 必須與 App 上游 Repository 分開"):
                initialize_project(upstream_repository="example/app",
                                   translation_repository="example/app",
                                   destination=Path(directory) / "new")

    def test_create_from_app_url_derives_translation_repo_and_commits_locally(self):
        with tempfile.TemporaryDirectory() as directory:
            target = initialize_from_app_url(upstream_repository="https://github.com/example/app.git",
                                             translation_owner="icebwcodetest",
                                             workspace=directory)
            self.assertEqual(target.name, "app-zh-tw")
            self.assertEqual(subprocess.check_output(
                ["git", "-C", str(target), "remote", "get-url", "origin"], text=True).strip(),
                "https://github.com/icebwcodetest/app-zh-tw.git")

    def test_create_from_app_url_infers_owner_from_authenticated_github_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            run = subprocess.run

            def fake_run(command, **kwargs):
                if command[:2] == ["gh", "api"]:
                    return subprocess.CompletedProcess(command, 0, "icebwcodetest\n", "")
                return run(command, **kwargs)

            with patch.dict("os.environ", {"GITHUB_REPOSITORY_OWNER": ""}):
                with patch("ai_localization_factory.project_manager.subprocess.run", side_effect=fake_run) as gh:
                    target = initialize_from_app_url(upstream_repository="example/app", workspace=directory)
            self.assertEqual(gh.call_args_list[0].args[0], ["gh", "api", "user", "--jq", ".login"])
            self.assertEqual(subprocess.check_output(
                ["git", "-C", str(target), "remote", "get-url", "origin"], text=True).strip(),
                "https://github.com/icebwcodetest/app-zh-tw.git")


if __name__ == "__main__":
    unittest.main()
