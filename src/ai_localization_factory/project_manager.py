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
    if upstream.casefold() == translations.casefold():
        raise ValueError("語系 Repository 必須與 App 上游 Repository 分開")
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
        "translation": {"provider": "none", "allow_paid": False},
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
    workflows = root / ".github" / "workflows"
    workflows.mkdir(parents=True, exist_ok=True)
    (workflows / "語系維護.yml").write_text(_maintenance_workflow(upstream, ref.strip(), catalog.as_posix()),
                                             encoding="utf-8")
    return root


def _maintenance_workflow(upstream: str, ref: str, catalog_path: str) -> str:
    # JSON string literals are valid YAML scalars and safely quote user-supplied values.
    upstream_yaml = json.dumps(upstream, ensure_ascii=False)
    ref_yaml = json.dumps(ref, ensure_ascii=False)
    catalog_yaml = json.dumps(catalog_path, ensure_ascii=False)
    return f'''name: App 繁中語系維護

on:
  workflow_dispatch:
    inputs:
      operation:
        description: 要執行的語系工作
        type: choice
        required: true
        default: sync
        options: [sync, health, publish, rollback, pause, resume]
  schedule:
    - cron: "15 */6 * * *"
    - cron: "0 3 * * *"

permissions:
  contents: write
  pull-requests: write
  actions: write

concurrency:
  group: localization-${{{{ github.repository }}}}
  cancel-in-progress: true

jobs:
  control:
    if: ${{{{ github.event_name == 'workflow_dispatch' && (inputs.operation == 'pause' || inputs.operation == 'resume') }}}}
    runs-on: ubuntu-latest
    steps:
      - name: 暫停或恢復語系排程
        env:
          GH_TOKEN: ${{{{ github.token }}}}
          REPOSITORY: ${{{{ github.repository }}}}
          OPERATION: ${{{{ inputs.operation }}}}
        run: |
          if gh api "repos/$REPOSITORY/actions/variables/LOCALIZATION_PAUSED" >/dev/null 2>&1; then
            gh api --method PATCH "repos/$REPOSITORY/actions/variables/LOCALIZATION_PAUSED" -f value="$([ "$OPERATION" = pause ] && echo true || echo false)"
          else
            gh api --method POST "repos/$REPOSITORY/actions/variables" -f name=LOCALIZATION_PAUSED -f value="$([ "$OPERATION" = pause ] && echo true || echo false)"
          fi

  maintain:
    if: ${{{{ vars.LOCALIZATION_PAUSED != 'true' && !(github.event_name == 'workflow_dispatch' && (inputs.operation == 'pause' || inputs.operation == 'resume')) }}}}
    runs-on: ubuntu-latest
    steps:
      - name: 取出語系 Repository
        uses: actions/checkout@v4
      - name: 設定 Python
        uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: 取出繁中化平台
        uses: actions/checkout@v4
        with:
          repository: icebwcodetest/ai-localization-factory
          ref: main
          path: .factory
      - name: 執行每日健康檢查
        if: ${{{{ (github.event_name == 'schedule' && github.event.schedule == '0 3 * * *') || (github.event_name == 'workflow_dispatch' && inputs.operation == 'health') }}}}
        run: PYTHONPATH=.factory/src python3 -m ai_localization_factory health --memory localization/translation-memory.json --terminology localization/術語表.json
      - name: 取出 App 上游語系檔
        if: ${{{{ (github.event_name == 'schedule' && github.event.schedule != '0 3 * * *') || (github.event_name == 'workflow_dispatch' && (inputs.operation == 'sync' || inputs.operation == 'publish' || inputs.operation == 'rollback')) }}}}
        uses: actions/checkout@v4
        with:
          repository: {upstream_yaml}
          ref: {ref_yaml}
          path: upstream
          fetch-depth: 1
      - name: 增量同步上游字串
        if: ${{{{ (github.event_name == 'schedule' && github.event.schedule != '0 3 * * *') || (github.event_name == 'workflow_dispatch' && inputs.operation == 'sync') }}}}
        env:
          CATALOG_PATH: {catalog_yaml}
        run: PYTHONPATH=.factory/src python3 -m ai_localization_factory sync --source-root "upstream/$CATALOG_PATH" --memory localization/translation-memory.json --pending localization/pending-translations.json
      - name: 建立翻譯佇列檢視 PR
        if: ${{{{ (github.event_name == 'schedule' && github.event.schedule != '0 3 * * *') || (github.event_name == 'workflow_dispatch' && inputs.operation == 'sync') }}}}
        uses: peter-evans/create-pull-request@v7
        with:
          title: "i18n: 同步上游繁中待翻譯字串"
          commit-message: "i18n: 更新繁中翻譯記憶與佇列"
          branch: automation/localization-sync
          delete-branch: true
      - name: 發布已確認語系覆蓋層
        if: ${{{{ github.event_name == 'workflow_dispatch' && inputs.operation == 'publish' }}}}
        env:
          CATALOG_PATH: {catalog_yaml}
        run: PYTHONPATH=.factory/src python3 -m ai_localization_factory release --source-root "upstream/$CATALOG_PATH" --memory localization/translation-memory.json --terminology localization/術語表.json --output-root .
      - name: 回滾語系覆蓋層
        if: ${{{{ github.event_name == 'workflow_dispatch' && inputs.operation == 'rollback' }}}}
        run: PYTHONPATH=.factory/src python3 -m ai_localization_factory rollback --output-root .
      - name: 建立發布或回滾檢視 PR
        if: ${{{{ github.event_name == 'workflow_dispatch' && (inputs.operation == 'publish' || inputs.operation == 'rollback') }}}}
        uses: peter-evans/create-pull-request@v7
        with:
          title: "i18n: 發布或回滾繁中語系覆蓋層"
          commit-message: "i18n: 更新繁中語系版本指標"
          branch: automation/localization-release
          delete-branch: true
'''
