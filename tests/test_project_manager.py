import json
import tempfile
import unittest
from pathlib import Path

from ai_localization_factory.project_manager import initialize_project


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
            self.assertTrue((target / "localization/translation-memory.json").is_file())
            workflow = (target / ".github/workflows/語系維護.yml").read_text(encoding="utf-8")
            self.assertIn('cron: "15 */6 * * *"', workflow)
            self.assertIn('cron: "0 3 * * *"', workflow)
            self.assertIn("inputs.operation == 'pause'", workflow)
            self.assertIn("ai_localization_factory release", workflow)
            self.assertFalse((target / "upstream").exists())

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


if __name__ == "__main__":
    unittest.main()
