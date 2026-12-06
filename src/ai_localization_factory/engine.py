"""以可替換 provider 執行待處理字串的增量翻譯。"""

from __future__ import annotations

import json
from dataclasses import asdict, replace
from pathlib import Path
from typing import Mapping

from .adapters.base import ExtractedMessage
from .memory import TranslationMemory
from .translation import TranslationProvider, ValidationIssue, load_terminology, translate_messages


def translate_pending(*, provider: TranslationProvider, memory_path: str | Path,
                      pending_path: str | Path, terminology_path: str | Path | None = None,
                      target_locale: str = "zh-TW") -> tuple[int, tuple[ValidationIssue, ...]]:
    """只送出 pending/stale 且未人工確認的訊息，成功譯文標為 translated。"""
    memory = TranslationMemory(memory_path)
    messages = [ExtractedMessage(entry.key, entry.source, entry.source_location, entry.context)
                for entry in memory.entries()
                if entry.status in {"pending", "stale"} and not entry.human_confirmed]
    if not messages:
        return 0, ()
    terminology: Mapping[str, str] = (
        load_terminology(terminology_path)
        if terminology_path and Path(terminology_path).is_file() else {}
    )
    batch_size = getattr(provider, "max_messages", len(messages))
    if not isinstance(batch_size, int) or isinstance(batch_size, bool) or batch_size < 1:
        raise ValueError("翻譯 provider 的 max_messages 必須是正整數")
    max_batches = getattr(provider, "max_batches_per_run", None)
    if max_batches is not None and (
            not isinstance(max_batches, int) or isinstance(max_batches, bool) or max_batches < 1):
        raise ValueError("翻譯 provider 的 max_batches_per_run 必須是正整數或 None")
    translated_count = 0
    issues: list[ValidationIssue] = []
    for batch_index, start in enumerate(range(0, len(messages), batch_size)):
        batch, batch_issues = translate_messages(
            provider, messages[start:start + batch_size], terminology=terminology,
            target_locale=target_locale)
        issues.extend(batch_issues)
        for key, text in batch.items():
            entry = memory.get(key)
            if entry is None or entry.human_confirmed or entry.status not in {"pending", "stale"}:
                continue
            memory.upsert(replace(entry, translation=text, status="translated",
                                  human_confirmed=False))
        if batch:
            # 每批成功即保存；後續批次失敗時，排程重跑不會重付已完成的翻譯。
            memory.save()
            _write_pending_queue(memory, pending_path)
            translated_count += len(batch)
        if max_batches is not None and batch_index + 1 >= max_batches:
            break
    return translated_count, tuple(issues)


def _write_pending_queue(memory: TranslationMemory, path: str | Path) -> None:
    unresolved = [asdict(entry) for entry in memory.entries()
                  if entry.status in {"pending", "candidate", "stale"}]
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"schema_version": 1, "locale": "zh-TW",
                                  "entries": unresolved}, ensure_ascii=False, indent=2) + "\n",
                      encoding="utf-8")
