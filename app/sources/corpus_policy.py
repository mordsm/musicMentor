"""Controlled corpus expansion policy for network melody sources."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.sources.sync_manifest import check_corpus_sync_manifest_record


@dataclass(frozen=True)
class CorpusExpansionStage:
    stage_id: str
    label: str
    target_entries: int
    max_entries: int
    required_top5_accuracy: float
    required_rights_status: str = "open"

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage_id": self.stage_id,
            "label": self.label,
            "target_entries": self.target_entries,
            "max_entries": self.max_entries,
            "required_top5_accuracy": self.required_top5_accuracy,
            "required_rights_status": self.required_rights_status,
        }


@dataclass(frozen=True)
class CorpusExpansionStatus:
    source_id: str
    entry_count: int
    indexed_count: int
    current_stage: CorpusExpansionStage
    next_stage: CorpusExpansionStage | None
    ready_for_next_stage: bool
    blockers: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "entry_count": self.entry_count,
            "indexed_count": self.indexed_count,
            "current_stage": self.current_stage.to_dict(),
            "next_stage": self.next_stage.to_dict() if self.next_stage else None,
            "ready_for_next_stage": self.ready_for_next_stage,
            "blockers": list(self.blockers),
        }

    def as_lines(self) -> tuple[str, ...]:
        lines = [
            f"source_id={self.source_id}",
            f"entry_count={self.entry_count}",
            f"indexed_count={self.indexed_count}",
            f"current_stage={self.current_stage.stage_id}",
            f"ready_for_next_stage={str(self.ready_for_next_stage).lower()}",
        ]
        if self.next_stage:
            lines.append(f"next_stage={self.next_stage.stage_id}")
        if self.blockers:
            lines.extend(f"blocker={blocker}" for blocker in self.blockers)
        return tuple(lines)


MUTOPIA_EXPANSION_STAGES: tuple[CorpusExpansionStage, ...] = (
    CorpusExpansionStage(
        stage_id="pilot_6",
        label="Six-piece live ingestion pilot",
        target_entries=6,
        max_entries=10,
        required_top5_accuracy=0.99,
    ),
    CorpusExpansionStage(
        stage_id="reviewed_25",
        label="Reviewed 25-piece corpus batch",
        target_entries=25,
        max_entries=35,
        required_top5_accuracy=0.99,
    ),
    CorpusExpansionStage(
        stage_id="reviewed_100",
        label="Reviewed 100-piece corpus batch",
        target_entries=100,
        max_entries=125,
        required_top5_accuracy=0.98,
    ),
    CorpusExpansionStage(
        stage_id="scaled_500",
        label="Scaled 500-piece corpus batch",
        target_entries=500,
        max_entries=600,
        required_top5_accuracy=0.97,
    ),
)


def corpus_expansion_policy_to_dict() -> dict[str, Any]:
    return {
        "source_id": "mutopia",
        "strategy": "allowlist_batches",
        "stages": [stage.to_dict() for stage in MUTOPIA_EXPANSION_STAGES],
        "required_controls": [
            "allowlisted source URLs only",
            "rights_status=open for every entry",
            "manifest check passes",
            "cache file and checksum recorded for every entry",
            "combined recognition benchmark recorded after each batch",
        ],
    }


def evaluate_mutopia_expansion_status(
    manifest: dict[str, Any],
    *,
    top5_accuracy: float | None = None,
    verify_cache: bool = False,
) -> CorpusExpansionStatus:
    entry_count = int(manifest.get("entry_count", len(manifest.get("entries", []))))
    indexed_count = int(manifest.get("indexed_count", 0))
    current_stage = _stage_for_entry_count(entry_count)
    next_stage = _next_stage(current_stage)
    blockers = list(_manifest_blockers(manifest, verify_cache=verify_cache))
    blockers.extend(_rights_blockers(manifest))
    if entry_count < current_stage.target_entries:
        blockers.append(f"entry_count below current stage target: {entry_count} < {current_stage.target_entries}")
    if top5_accuracy is None:
        blockers.append("top5_accuracy not provided for expansion gate")
    elif top5_accuracy < current_stage.required_top5_accuracy:
        blockers.append(
            f"top5_accuracy below stage requirement: {top5_accuracy:.4f} < {current_stage.required_top5_accuracy:.4f}"
        )
    ready_for_next_stage = next_stage is not None and not blockers and entry_count >= current_stage.target_entries
    return CorpusExpansionStatus(
        source_id=str(manifest.get("source_id", "unknown")),
        entry_count=entry_count,
        indexed_count=indexed_count,
        current_stage=current_stage,
        next_stage=next_stage,
        ready_for_next_stage=ready_for_next_stage,
        blockers=tuple(blockers),
    )


def _stage_for_entry_count(entry_count: int) -> CorpusExpansionStage:
    for stage in MUTOPIA_EXPANSION_STAGES:
        if entry_count <= stage.max_entries:
            return stage
    return MUTOPIA_EXPANSION_STAGES[-1]


def _next_stage(current_stage: CorpusExpansionStage) -> CorpusExpansionStage | None:
    stages = list(MUTOPIA_EXPANSION_STAGES)
    index = stages.index(current_stage)
    if index + 1 >= len(stages):
        return None
    return stages[index + 1]


def _manifest_blockers(manifest: dict[str, Any], *, verify_cache: bool) -> tuple[str, ...]:
    check = check_corpus_sync_manifest_record(manifest, verify_cache=verify_cache)
    return tuple(f"{issue.code}: {issue.entry_id}" for issue in check.issues)


def _rights_blockers(manifest: dict[str, Any]) -> tuple[str, ...]:
    blockers = []
    for entry in manifest.get("entries", []):
        if not isinstance(entry, dict):
            continue
        if entry.get("rights_status") != "open":
            blockers.append(f"rights_status not open: {entry.get('entry_id')}")
    return tuple(blockers)
