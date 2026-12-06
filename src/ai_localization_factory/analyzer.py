"""盤點 App 技術標記與既有語系資源，避免安裝 App 依賴或建置。"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

from .adapters.discovery import detect_technologies
from .synchronization import IGNORED_PARTS, SUPPORTED_SUFFIXES

COMMON_LOCALE_DIRS = ("locales", "locale", "translations", "translation", "i18n",
                      "src/locales", "src/i18n", "static/locales", "static/i18n",
                      "assets/locales", "assets/i18n")


@dataclass(frozen=True)
class AnalysisReport:
    technologies: tuple[str, ...]
    localization_files: tuple[str, ...]
    suggested_catalog_roots: tuple[str, ...]
    supported_format_count: int
    source_only_localization: bool


def analyze_repository(repository_root: str | Path) -> AnalysisReport:
    root = Path(repository_root).resolve()
    if not root.is_dir():
        raise ValueError(f"App Repository 路徑不存在：{root}")
    files: list[str] = []
    root_counts: dict[str, int] = {}
    for relative in COMMON_LOCALE_DIRS:
        candidate = root / relative
        if candidate.is_dir():
            count = 0
            for path in candidate.rglob("*"):
                if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES:
                    if not any(part in IGNORED_PARTS for part in path.parts):
                        files.append(path.relative_to(root).as_posix())
                        count += 1
            if count:
                root_counts[relative] = count
    roots = tuple(sorted(root_counts, key=lambda item: (-root_counts[item], COMMON_LOCALE_DIRS.index(item))))
    source_dirs = (root / "src", root / "app", root / "static")
    source_only = not files and any(directory.exists() for directory in source_dirs)
    return AnalysisReport(tuple(detect_technologies(root)), tuple(sorted(set(files))),
                          roots, len(set(files)), source_only)


def report_dict(report: AnalysisReport) -> dict:
    return asdict(report)
