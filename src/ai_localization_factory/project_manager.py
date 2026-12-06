"""建立可獨立版本控制的 App 語系專案骨架。"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

from .config import _repository
from .ledger import initialize_records


def initialize_project(*, upstream_repository: str, translation_repository: str,
                       destination: str | Path, name: str | None = None,
                       ref: str = "default", catalog_path: str = "auto") -> Path:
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
        "translation": {"provider": "offline-opus-mt", "allow_paid": False},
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
        " 以 Git 永久保存翻譯及人工鎖定狀態。來源變更後，舊譯文會保留並標示待複核。\n\n" +
        "`APP_CONFIG.yaml`、`SYNC_STATUS.json`、`CHANGELOG.md`、`TEST_REPORT.md`、"
        "`RELEASE_HISTORY.json` 與 `TASK_STATE.json` 保存此 App 的設定摘要與可續作紀錄。\n\n" +
        ("已設定自動偵測既有語系目錄。" if catalog.as_posix() == "auto"
         else f"目前設定的既有語系目錄：`{catalog.as_posix()}`。")
        + "沒有可辨識的語系目錄或原始碼內嵌字串的 App，需先加入對應 Adapter。\n",
        encoding="utf-8")
    initialize_records(root, upstream=upstream, ref=ref.strip(),
                       translation_repository=translations, name=project_name,
                       catalog_path=catalog.as_posix())
    workflows = root / ".github" / "workflows"
    workflows.mkdir(parents=True, exist_ok=True)
    (workflows / "語系維護.yml").write_text(_maintenance_workflow(upstream, ref.strip(), catalog.as_posix()),
                                             encoding="utf-8")
    subprocess.run(["git", "init", "--quiet", "--initial-branch=main", str(root)],
                   check=True, capture_output=True, text=True)
    subprocess.run(["git", "-C", str(root), "remote", "add", "origin",
                    f"https://github.com/{translations}.git"],
                   check=True, capture_output=True, text=True)
    subprocess.run(["git", "-C", str(root), "add", "--all"],
                   check=True, capture_output=True, text=True)
    git_env = os.environ.copy()
    git_env.setdefault("GIT_AUTHOR_NAME", "AI Localization Factory")
    git_env.setdefault("GIT_AUTHOR_EMAIL", "localization-factory@localhost")
    git_env.setdefault("GIT_COMMITTER_NAME", git_env["GIT_AUTHOR_NAME"])
    git_env.setdefault("GIT_COMMITTER_EMAIL", git_env["GIT_AUTHOR_EMAIL"])
    subprocess.run(["git", "-C", str(root), "commit", "--quiet", "-m", "初始化獨立繁中語系專案"],
                   check=True, capture_output=True, text=True, env=git_env)
    return root


def initialize_from_app_url(*, upstream_repository: str, workspace: str | Path,
                            translation_owner: str | None = None,
                            ref: str = "default", catalog_path: str = "auto") -> Path:
    """從單一 App URL 推導獨立語系 Repository 名稱並初始化本機 Git 專案。"""
    normalized = _repository(upstream_repository, "upstream.repository")
    owner = translation_owner or os.environ.get("GITHUB_REPOSITORY_OWNER")
    if not owner:
        try:
            result = subprocess.run(["gh", "api", "user", "--jq", ".login"],
                                    check=True, capture_output=True, text=True)
        except (OSError, subprocess.CalledProcessError) as error:
            raise ValueError("未提供語系 Repository 擁有者，且無法從已登入的 GitHub CLI 判斷帳戶") from error
        owner = result.stdout.strip()
    if not owner or not owner.strip():
        raise ValueError("GitHub CLI 未回傳帳戶名稱；請提供 --owner 或設定 GITHUB_REPOSITORY_OWNER")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", owner.strip()):
        raise ValueError("GitHub 帳戶名稱格式錯誤")
    slug = normalized.split("/", 1)[1].removesuffix(".git")
    translation_name = slug if slug.lower().endswith("-zh-tw") else f"{slug}-zh-tw"
    translation_repository = f"{owner.strip()}/{translation_name}"
    destination = Path(workspace) / translation_name
    return initialize_project(upstream_repository=normalized,
                              translation_repository=translation_repository,
                              destination=destination, name=slug, ref=ref,
                              catalog_path=catalog_path)


def publish_project_repository(project_path: str | Path, repository: str,
                               visibility: str = "private") -> None:
    """建立或續用語系遠端 Repository，並推送已初始化的 main 分支。"""
    target = Path(project_path).resolve()
    normalized = _repository(repository, "translation_repository")
    if visibility not in {"private", "public"}:
        raise ValueError("語系 Repository 可見度必須是 private 或 public")
    remote = subprocess.run(["git", "-C", str(target), "remote", "get-url", "origin"],
                            check=True, capture_output=True, text=True).stdout.strip()
    if _repository(remote, "origin") != normalized:
        raise ValueError("本機 origin 與指定語系 Repository 不一致；拒絕推送")
    existing = subprocess.run(["gh", "repo", "view", normalized, "--json", "nameWithOwner"],
                              check=False, capture_output=True, text=True)
    if existing.returncode != 0:
        subprocess.run(["gh", "repo", "create", normalized, f"--{visibility}"],
                       check=True, capture_output=True, text=True)
    subprocess.run(["git", "-C", str(target), "push", "-u", "origin", "main"],
                   check=True, capture_output=True, text=True)


def _maintenance_workflow(upstream: str, ref: str, catalog_path: str) -> str:
    # JSON string literals are valid YAML scalars and safely quote user-supplied values.
    upstream_yaml = json.dumps(upstream, ensure_ascii=False)
    ref_yaml = '""' if ref == "default" else json.dumps(ref, ensure_ascii=False)
    return f'''name: App 繁中語系維護

on:
  workflow_dispatch:
    inputs:
      operation:
        description: 要執行的語系工作
        type: choice
        required: true
        default: sync
        options: [sync, health, publish, rollback, compact, pause, resume]
  push:
    branches: [main]
    paths:
      - "localization/translation-memory.json"
      - "localization/術語表.json"
  schedule:
    - cron: "15 */6 * * *"
    - cron: "0 3 * * *"
    - cron: "0 5 * * 0"
    - cron: "30 4 1 * *"

permissions:
  contents: write
  pull-requests: write
  actions: write

concurrency:
  group: localization-${{{{ github.repository }}}}
  cancel-in-progress: false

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
      - name: 讀取 provider 設定
        id: project
        run: python3 -c 'import json; print("provider=" + json.load(open("project.json", encoding="utf-8"))["translation"]["provider"])' >> "$GITHUB_OUTPUT"
      - name: 快取離線模型
        if: ${{{{ steps.project.outputs.provider == 'offline-opus-mt' }}}}
        uses: actions/cache@v4
        with:
          path: ~/.cache/ai-localization-factory
          key: opus-mt-en-zh-ct2-int8-${{{{ runner.os }}}}-44cb14586160b847
      - name: 安裝離線翻譯引擎
        if: ${{{{ steps.project.outputs.provider == 'offline-opus-mt' }}}}
        run: python -m pip install ".factory[offline-translation]"
      - name: 取出 App 上游語系檔
        if: ${{{{ (github.event_name == 'schedule' && (github.event.schedule == '15 */6 * * *')) || (github.event_name == 'workflow_dispatch' && (inputs.operation == 'sync' || inputs.operation == 'publish' || inputs.operation == 'rollback')) || github.event_name == 'push' }}}}
        uses: actions/checkout@v4
        with:
          repository: {upstream_yaml}
          ref: {ref_yaml}
          path: upstream
          fetch-depth: 1
      - name: 分析 App 並選擇語系目錄
        id: catalog
        if: ${{{{ (github.event_name == 'schedule' && (github.event.schedule == '15 */6 * * *')) || (github.event_name == 'workflow_dispatch' && (inputs.operation == 'sync' || inputs.operation == 'publish' || inputs.operation == 'rollback')) || github.event_name == 'push' }}}}
        env:
          PYTHONPATH: .factory/src
        run: |
          python3 - <<'PY'
          import json
          import os
          from pathlib import Path
          from ai_localization_factory.analyzer import analyze_repository
          config = json.loads(Path("project.json").read_text(encoding="utf-8"))
          requested = config.get("catalog_path", "auto")
          report = analyze_repository("upstream")
          if requested == "auto":
              candidates = report.suggested_catalog_roots
              if not candidates:
                  raise SystemExit("找不到既有語系目錄；此 App 需要原始碼 Adapter，未執行翻譯或建置。")
              requested = candidates[0]
          if not (Path("upstream") / requested).is_dir():
              raise SystemExit(f"設定的語系目錄不存在：{{requested}}")
          with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
              output.write(f"catalog_path={{requested}}\\n")
          print("技術：" + ", ".join(report.technologies))
          print(f"已盤點 {{report.supported_format_count}} 個語系檔")
          PY
      - name: 增量同步上游字串
        if: ${{{{ (github.event_name == 'schedule' && (github.event.schedule == '15 */6 * * *')) || (github.event_name == 'workflow_dispatch' && inputs.operation == 'sync') }}}}
        env:
          CATALOG_PATH: ${{{{ steps.catalog.outputs.catalog_path }}}}
        run: PYTHONPATH=.factory/src python3 -m ai_localization_factory sync --source-root "upstream/$CATALOG_PATH" --memory localization/translation-memory.json --pending localization/pending-translations.json
      - name: 增量 AI 翻譯
        if: ${{{{ steps.project.outputs.provider != 'none' && ((github.event_name == 'schedule' && (github.event.schedule == '15 */6 * * *')) || (github.event_name == 'workflow_dispatch' && inputs.operation == 'sync') || github.event_name == 'push') }}}}
        continue-on-error: true
        run: PYTHONPATH=.factory/src python3 -m ai_localization_factory translate --provider "${{{{ steps.project.outputs.provider }}}}" --memory localization/translation-memory.json --pending localization/pending-translations.json --terminology localization/術語表.json
      - name: 建立翻譯佇列檢視 PR
        if: ${{{{ (github.event_name == 'schedule' && (github.event.schedule == '15 */6 * * *')) || (github.event_name == 'workflow_dispatch' && inputs.operation == 'sync') }}}}
        uses: peter-evans/create-pull-request@v7
        with:
          title: "i18n: 同步上游繁中待翻譯字串"
          commit-message: "i18n: 更新繁中翻譯記憶與佇列"
          branch: automation/localization-sync
          delete-branch: true
          add-paths: |
            localization/translation-memory.json
            localization/pending-translations.json
            SYNC_STATUS.json
            TASK_STATE.json
            CHANGELOG.md
      - name: 發布已確認語系覆蓋層
        id: release
        if: ${{{{ (github.event_name == 'schedule' && (github.event.schedule == '15 */6 * * *')) || (github.event_name == 'workflow_dispatch' && (inputs.operation == 'sync' || inputs.operation == 'publish')) || github.event_name == 'push' }}}}
        env:
          CATALOG_PATH: ${{{{ steps.catalog.outputs.catalog_path }}}}
        run: PYTHONPATH=.factory/src python3 -m ai_localization_factory release --source-root "upstream/$CATALOG_PATH" --memory localization/translation-memory.json --terminology localization/術語表.json --output-root .
      - name: 每月整理翻譯資料
        if: ${{{{ (github.event_name == 'schedule' && github.event.schedule == '30 4 1 * *') || (github.event_name == 'workflow_dispatch' && inputs.operation == 'compact') }}}}
        run: PYTHONPATH=.factory/src python3 -m ai_localization_factory compact --memory localization/translation-memory.json --pending localization/pending-translations.json
      - name: 每日、每週及每月語系健康檢查
        if: ${{{{ (github.event_name == 'schedule' && (github.event.schedule == '0 3 * * *' || github.event.schedule == '0 5 * * 0' || github.event.schedule == '30 4 1 * *')) || (github.event_name == 'workflow_dispatch' && inputs.operation == 'health') }}}}
        id: health
        run: PYTHONPATH=.factory/src python3 -m ai_localization_factory health --memory localization/translation-memory.json --terminology localization/術語表.json --output-root .
      - name: 回滾語系覆蓋層
        id: rollback
        if: ${{{{ (github.event_name == 'workflow_dispatch' && inputs.operation == 'rollback') || (failure() && (steps.release.outcome == 'failure' || steps.health.outcome == 'failure')) }}}}
        continue-on-error: true
        run: PYTHONPATH=.factory/src python3 -m ai_localization_factory rollback --output-root .
      - name: 建立每月整理結果檢視 PR
        if: ${{{{ (github.event_name == 'schedule' && github.event.schedule == '30 4 1 * *') || (github.event_name == 'workflow_dispatch' && inputs.operation == 'compact') }}}}
        uses: peter-evans/create-pull-request@v7
        with:
          title: "i18n: 每月整理語系記憶與工作佇列"
          commit-message: "維護：整理語系記憶格式與待處理佇列"
          branch: automation/localization-compact
          delete-branch: true
          add-paths: |
            localization/translation-memory.json
            localization/pending-translations.json
            TASK_STATE.json
      - name: 建立發布或回滾檢視 PR
        if: ${{{{ always() && ((github.event_name == 'workflow_dispatch' && (inputs.operation == 'sync' || inputs.operation == 'publish' || inputs.operation == 'rollback')) || github.event_name == 'push' || (github.event_name == 'schedule' && (github.event.schedule == '15 */6 * * *')) || steps.rollback.outcome == 'success') }}}}
        uses: peter-evans/create-pull-request@v7
        with:
          title: "i18n: 發布或回滾繁中語系覆蓋層"
          commit-message: "i18n: 更新繁中語系版本指標"
          branch: automation/localization-release
          delete-branch: true
          add-paths: |
            current-release.json
            releases/**
            locales/zh-TW/**
            RELEASE_HISTORY.json
            TEST_REPORT.md
            TEST_REPORT.json
            TASK_STATE.json
            localization/translation-memory.json
            localization/pending-translations.json
            CHANGELOG.md
      - name: 保存本次執行紀錄
        if: ${{{{ always() }}}}
        uses: actions/upload-artifact@v4
        with:
          name: localization-run-${{{{ github.run_id }}}}
          path: |
            APP_CONFIG.yaml
            SYNC_STATUS.json
            CHANGELOG.md
            TEST_REPORT.md
            TEST_REPORT.json
            RELEASE_HISTORY.json
            TASK_STATE.json
          if-no-files-found: ignore
          retention-days: 90
'''
