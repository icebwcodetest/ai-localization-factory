"""命令列入口。"""

from __future__ import annotations

import argparse
import sys

from .config import ConfigError, load_config
from .adapters.formats import UnsupportedFormatError
from .synchronization import synchronize_catalogs
from .project_manager import initialize_project
from .release import ReleaseError, publish_json_overlays, rollback_release
from .health import inspect_memory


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
    init.add_argument("--ref", default="main", help="上游分支，預設 main")
    init.add_argument("--catalog-path", default="locales", help="上游既有語系目錄，相對於 Repository 根目錄")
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
    return parser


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
            print(f"同步失敗：{error}", file=sys.stderr)
            return 2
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
    if args.command == "release":
        try:
            result = publish_json_overlays(source_root=args.source_root,
                                           memory_path=args.memory, output_root=args.output_root,
                                           terminology_path=args.terminology)
        except (OSError, ValueError) as error:
            print(f"發布失敗：{error}", file=sys.stderr)
            return 2
        print(f"已發布 {result['release_id']}，涵蓋 {result['files']} 個語系檔。")
        return 0
    if args.command == "rollback":
        try:
            release_id = rollback_release(output_root=args.output_root, release_id=args.release_id)
        except (OSError, ValueError) as error:
            print(f"回滾失敗：{error}", file=sys.stderr)
            return 2
        print(f"目前語系版本已切回 {release_id}。")
        return 0
    if args.command == "health":
        try:
            counts, issues = inspect_memory(args.memory, args.terminology)
        except (OSError, ValueError) as error:
            print(f"健康檢查失敗：{error}", file=sys.stderr)
            return 2
        print("翻譯記憶：" + ", ".join(f"{key}={value}" for key, value in sorted(counts.items())))
        if issues:
            for issue in issues:
                print(f"錯誤：{issue}", file=sys.stderr)
            return 1
        print("翻譯記憶健康檢查通過。")
        return 0
    return 2
