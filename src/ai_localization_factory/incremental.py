"""以鍵值與來源指紋計算最小受影響範圍。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .adapters.base import ExtractedMessage
from .memory import TranslationMemory, source_fingerprint
from .repair import suggest_exact_reuse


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
        if saved is None or saved.status == "removed":
            added.append(message)
        elif saved.source_hash != source_fingerprint(message.source) or saved.context != message.context:
            changed.append(message)
        else:
            unchanged.append(message)
    active_keys = {entry.key for entry in memory.entries() if entry.status != "removed"}
    removed = tuple(sorted(active_keys - current.keys()))
    return MessageDiff(tuple(added), tuple(changed), tuple(unchanged), removed)


def synchronize_memory(diff: MessageDiff, memory: TranslationMemory) -> None:
    """新增或變更來源時更新記憶；變更原文會保留舊譯文並標記 stale。"""
    for message in (*diff.added, *diff.changed):
        memory.update_source(key=message.key, source=message.source,
                             source_location=message.location, context=message.context)
    for key in diff.removed_keys:
        memory.mark_removed(key)
    suggest_exact_reuse(diff.added, memory)
