"""可替換的翻譯供應者介面與不呼叫外部服務的品質檢查。"""

from __future__ import annotations

import re
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Protocol, Sequence

from .adapters.base import ExtractedMessage


class TranslationProvider(Protocol):
    name: str

    def translate(self, messages: Sequence[ExtractedMessage], *, target_locale: str,
                  terminology: Mapping[str, str]) -> Mapping[str, str]:
        """只翻譯呼叫端提供的差異項目；供應者須自行揭露計費與隱私條款。"""


_PLACEHOLDER = re.compile(
    r"\{\{?\s*[\w.-]+\s*\}?\}|%\([\w.-]+\)[#0 +\-]?[\d.*]*[a-zA-Z]|"
    r"%[#0 +\-]?[\d.*]*[a-zA-Z]|\$\{[^}]+\}"
)


@dataclass(frozen=True)
class ValidationIssue:
    key: str
    code: str
    detail: str


def load_terminology(path: str | Path) -> Mapping[str, str]:
    """讀取由繁中專案保存的來源詞彙到臺灣繁中用詞對照表。"""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    terms = data.get("terms") if isinstance(data, dict) else None
    if not isinstance(terms, dict) or any(not isinstance(k, str) or not isinstance(v, str)
                                          for k, v in terms.items()):
        raise ValueError("術語表必須包含字串鍵值的 terms 物件")
    return terms


def validate_translation(message: ExtractedMessage, translation: str,
                         terminology: Mapping[str, str] | None = None) -> tuple[ValidationIssue, ...]:
    issues: list[ValidationIssue] = []
    if not translation.strip():
        issues.append(ValidationIssue(message.key, "empty", "譯文不可為空"))
    source_tokens = sorted(_PLACEHOLDER.findall(message.source))
    target_tokens = sorted(_PLACEHOLDER.findall(translation))
    if source_tokens != target_tokens:
        issues.append(ValidationIssue(message.key, "placeholder-mismatch",
                                      f"佔位符不同：來源 {source_tokens}；譯文 {target_tokens}"))
    for source_term, preferred in (terminology or {}).items():
        if source_term.casefold() in message.source.casefold() and preferred not in translation:
            issues.append(ValidationIssue(message.key, "terminology-mismatch",
                                          f"來源含「{source_term}」，譯文應使用「{preferred}」"))
    return tuple(issues)


def validate_batch(messages: Sequence[ExtractedMessage], translations: Mapping[str, str],
                   terminology: Mapping[str, str] | None = None) -> tuple[ValidationIssue, ...]:
    issues: list[ValidationIssue] = []
    for message in messages:
        translation = translations.get(message.key)
        if translation is None:
            issues.append(ValidationIssue(message.key, "missing", "缺少對應譯文"))
        else:
            issues.extend(validate_translation(message, translation, terminology))
    unexpected = set(translations) - {message.key for message in messages}
    issues.extend(ValidationIssue(key, "unexpected", "供應者回傳未要求的鍵") for key in sorted(unexpected))
    return tuple(issues)
