"""可替換的翻譯供應者介面與不呼叫外部服務的品質檢查。"""

from __future__ import annotations

import re
from dataclasses import dataclass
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


def validate_translation(message: ExtractedMessage, translation: str) -> tuple[ValidationIssue, ...]:
    issues: list[ValidationIssue] = []
    if not translation.strip():
        issues.append(ValidationIssue(message.key, "empty", "譯文不可為空"))
    source_tokens = sorted(_PLACEHOLDER.findall(message.source))
    target_tokens = sorted(_PLACEHOLDER.findall(translation))
    if source_tokens != target_tokens:
        issues.append(ValidationIssue(message.key, "placeholder-mismatch",
                                      f"佔位符不同：來源 {source_tokens}；譯文 {target_tokens}"))
    return tuple(issues)


def validate_batch(messages: Sequence[ExtractedMessage], translations: Mapping[str, str]) -> tuple[ValidationIssue, ...]:
    issues: list[ValidationIssue] = []
    for message in messages:
        translation = translations.get(message.key)
        if translation is None:
            issues.append(ValidationIssue(message.key, "missing", "缺少對應譯文"))
        else:
            issues.extend(validate_translation(message, translation))
    unexpected = set(translations) - {message.key for message in messages}
    issues.extend(ValidationIssue(key, "unexpected", "供應者回傳未要求的鍵") for key in sorted(unexpected))
    return tuple(issues)
