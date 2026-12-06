"""透過既有 Codex CLI 登入翻譯單批增量字串。"""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path
from typing import Mapping, Sequence

from ..adapters.base import ExtractedMessage


class CodexCLIProvider:
    """使用 Codex CLI 的既有登入；不自行管理金鑰或建立遠端服務。"""

    name = "codex-cli"
    requires_paid = True
    max_batches_per_run = 1

    def __init__(self, *, executable: str = "codex", max_messages: int = 80,
                 max_payload_bytes: int = 48_000, timeout_seconds: int = 300) -> None:
        if max_messages < 1 or max_payload_bytes < 1 or timeout_seconds < 1:
            raise ValueError("Codex CLI provider 的批次與逾時限制必須大於零")
        self.executable = executable
        self.max_messages = max_messages
        self.max_payload_bytes = max_payload_bytes
        self.timeout_seconds = timeout_seconds

    def translate(self, messages: Sequence[ExtractedMessage], *, target_locale: str,
                  terminology: Mapping[str, str]) -> Mapping[str, str]:
        if not messages:
            return {}
        if len(messages) > self.max_messages:
            raise ValueError(f"Codex CLI provider 單次最多翻譯 {self.max_messages} 筆字串")
        keys = [message.key for message in messages]
        if len(keys) != len(set(keys)):
            raise ValueError("Codex CLI provider 收到重複翻譯鍵")
        payload = {
            "target_locale": target_locale,
            "terminology": dict(terminology),
            "messages": [
                {"key": message.key, "source": message.source,
                 "context": message.context, "location": message.location}
                for message in messages
            ],
        }
        prompt = (
            "你是軟體介面翻譯員。請只翻譯 JSON messages 內的 source，使用指定 target_locale。"
            "遵守 terminology；保留所有格式佔位符、標籤及變數。"
            "只輸出符合提供 JSON Schema 的 JSON 物件，鍵必須與輸入 message key 完全一致，值只能是譯文。\n"
            + json.dumps(payload, ensure_ascii=False)
        )
        if len(prompt.encode("utf-8")) > self.max_payload_bytes:
            raise ValueError(f"Codex CLI provider 單次輸入不得超過 {self.max_payload_bytes} 位元組")

        schema = {
            "type": "object",
            "properties": {key: {"type": "string"} for key in keys},
            "required": keys,
            "additionalProperties": False,
        }
        with tempfile.TemporaryDirectory(prefix="localization-codex-") as temporary:
            directory = Path(temporary)
            schema_path = directory / "output-schema.json"
            output_path = directory / "translation.json"
            schema_path.write_text(json.dumps(schema, ensure_ascii=False), encoding="utf-8")
            command = [
                self.executable, "exec", "--ephemeral", "--sandbox", "read-only",
                "--skip-git-repo-check", "--output-schema", str(schema_path),
                "--output-last-message", str(output_path), "-",
            ]
            try:
                result = subprocess.run(command, input=prompt, text=True, capture_output=True,
                                        check=False, timeout=self.timeout_seconds, cwd=directory)
            except subprocess.TimeoutExpired as error:
                raise RuntimeError("Codex CLI 翻譯逾時；原待翻譯佇列應保留") from error
            if result.returncode != 0:
                raise RuntimeError(f"Codex CLI 翻譯失敗，結束碼 {result.returncode}；原待翻譯佇列應保留")
            try:
                decoded = json.loads(output_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as error:
                raise RuntimeError("Codex CLI 未產生有效的 JSON 翻譯結果") from error

        if not isinstance(decoded, dict) or not set(decoded).issubset(keys):
            raise ValueError("Codex CLI 回傳了未要求的翻譯鍵")
        if any(not isinstance(value, str) for value in decoded.values()):
            raise ValueError("Codex CLI 回傳的譯文必須全部是字串")
        return decoded
