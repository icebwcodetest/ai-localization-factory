"""命令列入口。"""

from __future__ import annotations

import argparse
import sys

from .config import ConfigError, load_config


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="localization-factory", description="驗證獨立 App 語系專案設定")
    subparsers = parser.add_subparsers(dest="command", required=True)
    validate = subparsers.add_parser("validate-config", help="驗證 JSON 專案設定")
    validate.add_argument("path", help="設定檔路徑")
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
    return 2
