"""建立可獨立版本控制的 App 語系專案骨架。"""

from __future__ import annotations

import json
from pathlib import Path

from .config import _repository


def initialize_project(*, upstream_repository: str, translation_repository: str,
                       destination: str | Path, name: str | None = None,
                       ref: str = "main", catalog_path: str = "locales") -> Path:
    upstream = _repository(upstream_repository, "upstream.repository")
    translations = _repository(translation_repository, "translation_repository")
    if not ref.strip():
        raise ValueError("上游分支名稱不可為空")
    catalog = Path(catalog_path)
    if catalog.is_absolute() or ".." in catalog.parts:
        raise ValueError("catalog_path 必須是來源 Repository 內的相對路徑")
    slug = upstream.rsplit("/", 1)[-1]
    project_name = (name or slug).strip()
    if not project_name:
        raise ValueError("專案名稱不可為空")
    root = Path(destination)
    if root.exists() and (not root.is_dir() or any(root.iterdir())):
        raise FileExistsError(f"目的地必須不存在或是空目錄：{root}")
    root.mkdir(parents=True, exist_ok=True)
    config = {
        "schema_version": 1,
        "name": project_name,
        "upstream": {"repository": upstream, "ref": ref.strip()},
        "locale": "zh-TW",
        "translation_repository": translations,
        "catalog_path": catalog.as_posix(),
        "build_policy": {"mode": "localization-only", "allow_source_build": False},
    }
    (root / "project.json").write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
    localization = root / "localization"
    localization.mkdir(exist_ok=True)
    (localization / "translation-memory.json").write_text(
        '{\n  "schema_version": 1,\n  "locale": "zh-TW",\n  "entries": {}\n}\n', encoding="utf-8")
    (localization / "pending-translations.json").write_text(
        '{\n  "schema_version": 1,\n  "locale": "zh-TW",\n  "entries": []\n}\n', encoding="utf-8")
    (localization / "術語表.json").write_text(
        '{\n  "locale": "zh-TW",\n  "terms": {}\n}\n', encoding="utf-8")
    locale_directory = root / "locales" / "zh-TW"
    locale_directory.mkdir(parents=True, exist_ok=True)
    (locale_directory / ".gitkeep").write_text("", encoding="utf-8")
    (root / "README.md").write_text(
        f"# {project_name} 臺灣繁體中文語系\n\n"
        f"上游：`{upstream}@{ref.strip()}`。此儲存庫只保存 `{project_name}` 的繁體中文語系、"
        "永久翻譯記憶與同步報告；App 原始碼及建置產物由上游維護。\n\n"
        "`project.json` 設定來源與目標語系。`localization/translation-memory.json`"
        " 以 Git 永久保存翻譯及人工鎖定狀態。來源變更後，舊譯文會保留並標示待複核。\n\n"
        f"目前設定的既有語系目錄：`{catalog.as_posix()}`。請在啟用自動同步前確認該路徑包含來源語系檔；"
        "沒有此目錄或原始碼內嵌字串的 App，需先加入對應 Adapter。\n",
        encoding="utf-8")
    return root
