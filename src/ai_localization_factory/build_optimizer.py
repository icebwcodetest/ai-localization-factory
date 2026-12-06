"""只對 Adapter 明確要求且設定允許的情況規劃 App 建置。"""

from __future__ import annotations

from dataclasses import dataclass

from .config import BuildPolicy
from .incremental import MessageDiff


@dataclass(frozen=True)
class BuildPlan:
    run_app_build: bool
    reason: str


def plan_build(diff: MessageDiff, policy: BuildPolicy, *, adapter_requires_build: bool = False) -> BuildPlan:
    if diff.is_empty:
        return BuildPlan(False, "沒有語系差異")
    if not adapter_requires_build:
        return BuildPlan(False, "語系可透過外部目錄或覆蓋層發布")
    if policy.mode != "adapter-required" or not policy.allow_source_build:
        return BuildPlan(False, "Adapter 要求建置，但專案政策未允許；停止以避免無授權重建 App")
    return BuildPlan(True, "Adapter 明確要求，且專案政策允許建置")
