"""固定版本、無 API 費用的英文至臺灣繁體中文離線翻譯 provider。"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import stat
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Mapping, Sequence

from ..adapters.base import ExtractedMessage

MODEL_URL = (
    "https://huggingface.co/Second-Dawn-Lab/owll-language-packs/resolve/"
    "d024a4c5340ae7a4d73d28482579b43afc0fc238/opus-mt-en-zh-ct2-int8.zip"
)
MODEL_SHA256 = "44cb14586160b847d0999fd161d032f505bd9c50fb17c58348ec9fe7f39c40a0"
MODEL_SIZE = 71_072_458
MODEL_ID = "opus-mt-en-zh-ct2-int8"
_MODEL_FILES = {"config.json", "model.bin", "shared_vocabulary.json", "source.spm", "target.spm"}
_PLACEHOLDER = re.compile(
    r"\{\{?\s*[\w.-]+\s*\}?\}|%\([\w.-]+\)[#0 +\-]?[\d.*]*[a-zA-Z]|"
    r"%[#0 +\-]?[\d.*]*[a-zA-Z]|\$\{[^}]+\}"
)
_ASCII_LETTERS = re.compile(r"[A-Za-z]")
_CJK_OR_LATIN = re.compile(r"[A-Za-z\u3400-\u9fff]")
_MAX_UNCOMPRESSED = 200_000_000


class OfflineOpusMTProvider:
    """以快取的 CTranslate2 int8 模型翻譯，只接收英文來源字串。"""

    name = "offline-opus-mt"
    requires_paid = False
    max_messages = 80
    max_batches_per_run = 1

    def __init__(self, *, model_directory: str | Path | None = None, runtime=None) -> None:
        cache_root = Path(os.environ.get(
            "LOCALIZATION_MODEL_CACHE",
            Path.home() / ".cache" / "ai-localization-factory",
        ))
        self.model_directory = Path(model_directory) if model_directory else cache_root / MODEL_ID
        self._runtime = runtime

    def translate(self, messages: Sequence[ExtractedMessage], *, target_locale: str,
                  terminology: Mapping[str, str]) -> Mapping[str, str]:
        if target_locale != "zh-TW":
            raise ValueError("離線 OPUS-MT provider 目前只支援 zh-TW")
        if len(messages) > self.max_messages:
            raise ValueError(f"離線翻譯單批最多 {self.max_messages} 筆")
        eligible = [message for message in messages if _is_english(message.source)]
        if not eligible:
            return {}

        translator, source_processor, target_processor, opencc = self._load_runtime()
        protected: list[dict[str, str]] = []
        encoded: list[list[str]] = []
        for message in eligible:
            text, restore = _protect(message.source, terminology)
            protected.append(restore)
            encoded.append(source_processor.encode(text, out_type=str))
        results = translator.translate_batch(encoded, beam_size=3, max_decoding_length=128,
                                            no_repeat_ngram_size=3, repetition_penalty=1.15)
        output: dict[str, str] = {}
        for message, result, restore in zip(eligible, results, protected):
            hypotheses = getattr(result, "hypotheses", None)
            if not hypotheses or not hypotheses[0]:
                continue
            translated = _clean_translation(
                opencc.convert(target_processor.decode(hypotheses[0])), message.source
            )
            if translated is None:
                continue
            for token, original in restore.items():
                translated = translated.replace(token, original)
            output[message.key] = translated.strip()
        return output

    def _load_runtime(self):
        if self._runtime is not None:
            return self._runtime
        try:
            import ctranslate2
            import sentencepiece
            from opencc import OpenCC
        except ImportError as error:
            raise RuntimeError(
                "缺少離線翻譯套件；請安裝 ai-localization-factory[offline-translation]"
            ) from error

        model_path = self._ensure_model()
        translator = ctranslate2.Translator(
            str(model_path), device="cpu", compute_type="int8",
            inter_threads=1, intra_threads=2,
        )
        source = sentencepiece.SentencePieceProcessor(model_file=str(model_path / "source.spm"))
        target = sentencepiece.SentencePieceProcessor(model_file=str(model_path / "target.spm"))
        return translator, source, target, OpenCC("s2twp")

    def _ensure_model(self) -> Path:
        if _valid_model(self.model_directory):
            return self.model_directory
        parent = self.model_directory.parent
        parent.mkdir(parents=True, exist_ok=True)
        archive_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                prefix=".opus-mt-download-", suffix=".zip", dir=parent, delete=False
            ) as temporary:
                archive_path = Path(temporary.name)
                request = urllib.request.Request(
                    MODEL_URL, headers={"User-Agent": "ai-localization-factory/0.1"}
                )
                digest = hashlib.sha256()
                size = 0
                with urllib.request.urlopen(request, timeout=120) as response:
                    while chunk := response.read(1024 * 1024):
                        size += len(chunk)
                        if size > MODEL_SIZE:
                            raise RuntimeError("離線模型下載大小超出固定規格")
                        digest.update(chunk)
                        temporary.write(chunk)
            if size != MODEL_SIZE or digest.hexdigest() != MODEL_SHA256:
                raise RuntimeError("離線模型 SHA-256 驗證失敗；已拒絕安裝模型")
            return _install_model(archive_path, self.model_directory, parent)
        except (OSError, urllib.error.URLError, zipfile.BadZipFile) as error:
            raise RuntimeError("無法取得或安裝固定版本的離線模型") from error
        finally:
            if archive_path and archive_path.exists():
                archive_path.unlink()


def create_provider() -> OfflineOpusMTProvider:
    return OfflineOpusMTProvider()


def _clean_translation(text: str, source: str) -> str | None:
    """修正常見繁中詞彙並拒絕明顯失控的模型輸出。"""
    cleaned = text.strip().replace("賬戶", "帳戶").replace("配置", "設定")
    cleaned = re.sub(r"([\u3400-\u9fff]{2,4})\\1", r"\\1", cleaned)
    if (
        not _CJK_OR_LATIN.search(cleaned)
        or not re.search(r"[\u3400-\u9fff]", cleaned)
        or "cmn_Hans" in cleaned
        or len(cleaned) > max(24, len(source) * 4)
        or any(character * 4 in cleaned for character in set(cleaned))
    ):
        return None
    return cleaned


def _is_english(text: str) -> bool:
    letters = _ASCII_LETTERS.findall(text)
    meaningful = _CJK_OR_LATIN.findall(text)
    return bool(letters) and len(letters) / max(1, len(meaningful)) >= 0.55


def _protect(source: str, terminology: Mapping[str, str]) -> tuple[str, dict[str, str]]:
    protected = source
    restore: dict[str, str] = {}
    index = 0

    def replace_with_token(match: re.Match[str], value: str) -> str:
        nonlocal index
        token = f"ZQPH{index:04d}QZ"
        index += 1
        restore[token] = value
        return token

    protected = _PLACEHOLDER.sub(lambda match: replace_with_token(match, match.group(0)), protected)
    for source_term, preferred in sorted(terminology.items(), key=lambda item: len(item[0]), reverse=True):
        if not source_term:
            continue
        pattern = re.compile(re.escape(source_term), re.IGNORECASE)
        protected = pattern.sub(lambda match: replace_with_token(match, preferred), protected)
    return protected, restore


def _valid_model(path: Path) -> bool:
    return path.is_dir() and all((path / name).is_file() for name in _MODEL_FILES)


def _install_model(archive: Path, destination: Path, parent: Path) -> Path:
    with tempfile.TemporaryDirectory(prefix=".opus-mt-extract-", dir=parent) as temporary:
        stage = Path(temporary)
        total_size = 0
        with zipfile.ZipFile(archive) as package:
            for info in package.infolist():
                member = Path(info.filename)
                mode = info.external_attr >> 16
                if member.is_absolute() or ".." in member.parts or stat.S_ISLNK(mode):
                    raise RuntimeError("離線模型封裝包含不安全的檔案路徑")
                total_size += info.file_size
                if total_size > _MAX_UNCOMPRESSED:
                    raise RuntimeError("離線模型解壓縮大小超出安全上限")
            package.extractall(stage)
        candidates = [
            item.parent for item in stage.rglob("model.bin")
            if all((item.parent / name).is_file() for name in _MODEL_FILES)
        ]
        if len(candidates) != 1:
            raise RuntimeError("離線模型封裝缺少必要檔案或檔案結構不明")
        staged_model = stage / "ready"
        shutil.copytree(candidates[0], staged_model)
        if destination.exists():
            shutil.rmtree(destination)
        staged_model.rename(destination)
    return destination
