"""命令列入口。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

from .config import ConfigError, load_config
from .adapters.formats import UnsupportedFormatError
from .synchronization import synchronize_catalogs
from .project_manager import initialize_from_app_url, initialize_project, publish_project_repository
from .release import ReleaseError, publish_json_overlays, rollback_release
from .health import inspect_memory
from .engine import translate_pending
from .maintenance import compact_translation_data
from .translation import load_provider
from .analyzer import analyze_repository, report_dict
from .ledger import record_failure, record_release, record_sync, record_task, record_test


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="localization-factory", description="驗證獨立 App 語系專案設定")
    subparsers = parser.add_subparsers(dest="command", required=True)
    validate = subparsers.add_parser("validate-config", help="驗證 JSON 專案設定")
    validate.add_argument("path", help="設定檔路徑")
    sync = subparsers.add_parser("sync", help="比對來源語系檔並更新增量待翻譯佇列")
    sync.add_argument("--source-root", required=True, help="上游既有語系目錄根路徑")
    sync.add_argument("--memory", default="localization/translation-memory.json", help="永久翻譯記憶路徑")
    sync.add_argument("--pending", default="localization/pending-translations.json", help="待翻譯佇列路徑")
    init = subparsers.add_parser("init-project", help="建立獨立 App 語系 Repository 骨架")
    init.add_argument("upstream_repository", help="上游 GitHub URL 或 owner/name")
    init.add_argument("--translation-repository", required=True, help="語系 Repository 的 owner/name")
    init.add_argument("--destination", required=True, help="新語系專案目錄")
    init.add_argument("--name", help="App 顯示名稱")
    init.add_argument("--ref", default="default", help="上游分支，預設使用 Repository 預設分支")
    init.add_argument("--catalog-path", default="auto", help="上游既有語系目錄；auto 會由 Analyzer 偵測")
    create = subparsers.add_parser("create-project", help="依 App GitHub URL 建立本機獨立語系專案")
    create.add_argument("upstream_repository", help="App 官方 GitHub URL 或 owner/name")
    create.add_argument("--owner", help="語系 Repository 擁有者；預設使用 GITHUB_REPOSITORY_OWNER")
    create.add_argument("--workspace", default="../localization-projects", help="語系專案工作目錄")
    create.add_argument("--ref", default="default", help="App 上游分支；預設使用 Repository 預設分支")
    create.add_argument("--catalog-path", default="auto", help="上游語系目錄；auto 會由 Analyzer 偵測")
    create.add_argument("--create-remote", action="store_true",
                        help="建立 private GitHub 語系 Repository 並推送初始提交")
    create.add_argument("--visibility", choices=("private", "public"), default="private",
                        help="新建語系 Repository 的可見度；預設 private")
    release = subparsers.add_parser("release", help="發布已確認的 JSON／ARB 語系覆蓋層")
    release.add_argument("--source-root", required=True, help="上游既有語系檔目錄")
    release.add_argument("--memory", default="localization/translation-memory.json", help="永久翻譯記憶路徑")
    release.add_argument("--terminology", default="localization/術語表.json", help="臺灣繁中術語表路徑")
    release.add_argument("--output-root", default=".", help="語系 Repository 根路徑")
    rollback = subparsers.add_parser("rollback", help="切回先前語系發布版本")
    rollback.add_argument("--output-root", default=".", help="語系 Repository 根路徑")
    rollback.add_argument("--release-id", help="指定要切回的版本；省略時使用前一版")
    health = subparsers.add_parser("health", help="檢查翻譯記憶及已發布譯文")
    health.add_argument("--memory", default="localization/translation-memory.json", help="永久翻譯記憶路徑")
    health.add_argument("--terminology", default="localization/術語表.json", help="臺灣繁中術語表路徑")
    health.add_argument("--output-root", default=".", help="已發布語系版本根路徑")
    compact = subparsers.add_parser("compact", help="每月整理記憶格式及重建佇列，不刪除譯文")
    compact.add_argument("--memory", default="localization/translation-memory.json", help="永久翻譯記憶路徑")
    compact.add_argument("--pending", default="localization/pending-translations.json", help="待翻譯佇列路徑")
    translate = subparsers.add_parser("translate", help="使用已安裝的 provider 外掛增量翻譯")
    translate.add_argument("--config", default="project.json", help="語系專案設定檔")
    translate.add_argument("--provider", help="覆寫設定中的 provider 名稱")
    translate.add_argument("--memory", default="localization/translation-memory.json", help="永久翻譯記憶路徑")
    translate.add_argument("--pending", default="localization/pending-translations.json", help="待翻譯佇列路徑")
    translate.add_argument("--terminology", default="localization/術語表.json", help="臺灣繁中術語表路徑")
    analyze = subparsers.add_parser("analyze", help="盤點 App 技術與既有語系資源")
    analyze.add_argument("root", nargs="?", default=".", help="已取得的 App 原始碼目錄")
    return parser


def _ledger_root(candidate: str | Path | None = None) -> Path | None:
    """只在已初始化的 App 語系專案內寫入執行紀錄。"""
    root = Path(candidate or Path.cwd()).resolve()
    return root if (root / "TASK_STATE.json").is_file() else None


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "validate-config":
        try:
            config = load_config(args.path)
        except ConfigError as error:
            print(f"設定無效：{error}", file=sys.stderr)
            return 2
        print(f"設定有效：{config.name}（{config.locale}，上游 {config.upstream.repository}@{config.upstream.ref}）")
        return 0
    if args.command == "sync":
        try:
            result = synchronize_catalogs(source_root=args.source_root,
                                         memory_path=args.memory, pending_path=args.pending)
        except (OSError, ValueError, UnsupportedFormatError) as error:
            if root := _ledger_root():
                record_failure(root, task="上游增量同步", error=str(error))
            print(f"同步失敗：{error}", file=sys.stderr)
            return 2
        if root := _ledger_root():
            record_sync(root, source_root=args.source_root,
                        added=len(result.diff.added), changed=len(result.diff.changed),
                        removed=len(result.diff.removed_keys), queue_size=result.queue_size,
                        no_changes=not result.changed)
        if not result.changed:
            print("無語系差異；略過記憶庫與佇列寫入。")
        else:
            print(f"已更新佇列：新增 {len(result.diff.added)}、變更 {len(result.diff.changed)}、"
                  f"移除 {len(result.diff.removed_keys)}；待處理 {result.queue_size} 筆。")
        return 0
    if args.command == "init-project":
        try:
            path = initialize_project(upstream_repository=args.upstream_repository,
                                      translation_repository=args.translation_repository,
                                      destination=args.destination, name=args.name,
                                      ref=args.ref, catalog_path=args.catalog_path)
        except (OSError, ValueError) as error:
            print(f"建立失敗：{error}", file=sys.stderr)
            return 2
        print(f"已建立語系專案骨架：{path}")
        return 0
    if args.command == "create-project":
        try:
            path = initialize_from_app_url(upstream_repository=args.upstream_repository,
                                           translation_owner=args.owner, workspace=args.workspace,
                                           ref=args.ref, catalog_path=args.catalog_path)
            if args.create_remote:
                project_data = json.loads((path / "project.json").read_text(encoding="utf-8"))
                publish_project_repository(path, project_data["translation_repository"],
                                           visibility=args.visibility)
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            print(f"建立失敗：{error}", file=sys.stderr)
            return 2
        if args.create_remote:
            print(f"已建立並推送獨立繁中語系 Repository：{path}")
        else:
            print(f"已建立並提交獨立繁中語系專案：{path}（尚未建立遠端 Repository）")
        return 0
    if args.command == "release":
        try:
            result = publish_json_overlays(source_root=args.source_root,
                                           memory_path=args.memory, output_root=args.output_root,
                                           terminology_path=args.terminology)
        except (OSError, ValueError) as error:
            if root := _ledger_root(args.output_root):
                record_failure(root, task="語系發布", error=str(error))
            print(f"發布失敗：{error}", file=sys.stderr)
            return 2
        if root := _ledger_root(args.output_root):
            if result["release_id"]:
                record_release(root, release_id=result["release_id"], files=int(result["files"]))
            else:
                record_task(root, task="語系發布", state="無變更", details={"files": 0})
        if not result["release_id"]:
            print("沒有可發布的已確認譯文；略過發布。")
        else:
            print(f"已發布 {result['release_id']}，涵蓋 {result['files']} 個語系檔。")
        return 0
    if args.command == "rollback":
        try:
            release_id = rollback_release(output_root=args.output_root, release_id=args.release_id)
        except (OSError, ValueError) as error:
            if root := _ledger_root(args.output_root):
                record_failure(root, task="語系回滾", error=str(error))
            print(f"回滾失敗：{error}", file=sys.stderr)
            return 2
        if root := _ledger_root(args.output_root):
            record_release(root, release_id=release_id, files=0, action="rollback")
        print(f"目前語系版本已切回 {release_id}。")
        return 0
    if args.command == "health":
        try:
            counts, issues = inspect_memory(args.memory, args.terminology, args.output_root)
        except (OSError, ValueError) as error:
            if root := _ledger_root(args.output_root):
                record_failure(root, task="翻譯記憶與發布健康檢查", error=str(error))
            print(f"健康檢查失敗：{error}", file=sys.stderr)
            return 2
        if root := _ledger_root(args.output_root):
            record_test(root, task="翻譯記憶與發布健康檢查", passed=not issues,
                        checks=["翻譯記憶格式", "佔位符與臺灣術語", "目前發布版本完整性"],
                        issues=issues)
        print("翻譯記憶：" + ", ".join(f"{key}={value}" for key, value in sorted(counts.items())))
        if issues:
            for issue in issues:
                print(f"錯誤：{issue}", file=sys.stderr)
            return 1
        print("翻譯記憶健康檢查通過。")
        return 0
    if args.command == "compact":
        try:
            result = compact_translation_data(memory_path=args.memory, pending_path=args.pending)
        except (OSError, ValueError, TypeError) as error:
            if root := _ledger_root():
                record_failure(root, task="每月翻譯資料整理", error=str(error))
            print(f"翻譯資料整理失敗：{error}", file=sys.stderr)
            return 2
        if root := _ledger_root():
            record_task(root, task="每月翻譯資料整理", state="完成",
                        details={"entries": result["entries"], "pending": result["pending"],
                                 "changed_files": result["changed_files"]})
        if result["changed_files"]:
            print(f"已整理 {result['entries']} 筆記憶及 {result['pending']} 筆待處理資料。")
        else:
            print("翻譯資料已是最新格式；略過無變更寫入。")
        return 0
    if args.command == "translate":
        try:
            config = load_config(args.config)
            provider_name = args.provider or config.translation_provider
            ledger_root = _ledger_root(Path(args.config).resolve().parent)
            if provider_name == "none":
                if ledger_root:
                    record_task(ledger_root, task="增量 AI 翻譯", state="略過",
                                details={"reason": "未設定翻譯 provider；佇列保留不變"})
                print("未設定翻譯 provider；保留待處理佇列且不呼叫外部服務。")
                return 0
            provider = load_provider(provider_name)
            if getattr(provider, "requires_paid", True) and not config.allow_paid_translation:
                if ledger_root:
                    record_failure(ledger_root, task="增量 AI 翻譯", error="目前設定禁止可能產生費用的 provider")
                print(f"provider {provider_name} 可能產生費用；目前設定禁止付費呼叫。", file=sys.stderr)
                return 2
            count, issues = translate_pending(provider=provider, memory_path=args.memory,
                                              pending_path=args.pending, terminology_path=args.terminology,
                                              target_locale=config.locale)
        except (OSError, ValueError, TypeError, ImportError, RuntimeError) as error:
            if root := _ledger_root(Path(args.config).resolve().parent):
                record_failure(root, task="增量 AI 翻譯", error=str(error))
            print(f"增量翻譯失敗：{error}", file=sys.stderr)
            return 2
        if ledger_root:
            record_task(ledger_root, task="增量 AI 翻譯", state="完成" if not issues else "待複核",
                        details={"translated": count, "issues": len(issues)})
        print(f"已翻譯 {count} 筆增量字串。")
        for issue in issues:
            print(f"待複核 {issue.key}：{issue.detail}", file=sys.stderr)
        return 1 if issues else 0
    if args.command == "analyze":
        try:
            report = analyze_repository(args.root)
        except (OSError, ValueError) as error:
            print(f"分析失敗：{error}", file=sys.stderr)
            return 2
        print(json.dumps(report_dict(report), ensure_ascii=False, indent=2))
        return 0
    return 2
