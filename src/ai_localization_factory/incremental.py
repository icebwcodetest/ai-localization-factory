"""以鍵值與來源指紋計算最小受影響範圍。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .adapters.base import ExtractedMessage
from .memory import TranslationEntry, TranslationMemory, source_fingerprint


@dataclass(frozen=True)
class MessageDiff:
    added: tuple[ExtractedMessage, ...]
    changed: tuple[ExtractedMessage, ...]
    unchanged: tuple[ExtractedMessage, ...]
    removed_keys: tuple[str, ...]

    @property
    def is_empty(self) -> bool:
        return not (self.added or self.changed or self.removed_keys)

    @property
    def affected_count(self) -> int:
        return len(self.added) + len(self.changed) + len(self.removed_keys)


def calculate_diff(messages: Iterable[ExtractedMessage], memory: TranslationMemory) -> MessageDiff:
    added: list[ExtractedMessage] = []
    changed: list[ExtractedMessage] = []
    unchanged: list[ExtractedMessage] = []
    current: dict[str, ExtractedMessage] = {}
    for message in messages:
        if message.key in current:
            raise ValueError(f"提取結果有重複鍵：{message.key}")
        current[message.key] = message
        saved = memory.get(message.key)
        if saved is None:
            added.append(message)
        elif saved.source_hash != source_fingerprint(message.source) or saved.context != message.context:
            changed.append(message)
        else:
            unchanged.append(message)
    removed = tuple(sorted(set(entry.key for entry in memory.entries()) - current.keys()))
    return MessageDiff(tuple(added), tuple(changed), tuple(unchanged), removed)


def synchronize_memory(diff: MessageDiff, memory: TranslationMemory) -> None:
    """新增或變更來源時更新記憶；變更原文會保留舊譯文並標記 stale。"""
    for message in (*diff.added, *diff.changed):
        memory.update_source(key=message.key, source=message.source,
                             source_location=message.location, context=message.context)
    for key in diff.removed_keys:
        memory.mark_removed(key)
    _suggest_exact_reuse(diff.added, memory)


def _suggest_exact_reuse(added: tuple[ExtractedMessage, ...], memory: TranslationMemory) -> None:
    """只將唯一、同語系且上下文相同的舊譯文列為候選，不提升人工確認狀態。"""
    candidates: dict[tuple[str, str | None, str], set[str]] = {}
    for entry in memory.entries():
        if entry.status not in {"locked", "translated"} or not entry.translation:
            continue
        candidates.setdefault((entry.source, entry.context, entry.locale), set()).add(entry.translation)
    for message in added:
        existing = memory.get(message.key)
        if existing is None or existing.translation:
            continue
        matches = candidates.get((message.source, message.context, existing.locale), set())
        if len(matches) != 1:
            continue
        memory.upsert(TranslationEntry.create(
            key=message.key, source=message.source, source_location=message.location,
            context=message.context, locale=existing.locale, translation=next(iter(matches)),
            status="candidate", human_confirmed=False,
        ))
