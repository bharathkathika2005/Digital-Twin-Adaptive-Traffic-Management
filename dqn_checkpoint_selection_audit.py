"""Pure decision helpers for a static DQN checkpoint provenance audit.

This module operates on caller-supplied metadata only. It intentionally has no
PyTorch import and never opens or deserializes checkpoint contents.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any


FAMILIES = ("original", "improved", "stability_aware", "adaptive_congestion")


class CheckpointAuditError(ValueError):
    """Candidate assignment or provenance metadata is inconsistent."""


def classify_candidate(candidate: Mapping[str, Any], expected_family: str) -> str:
    """Classify using source/metadata evidence, not filename or tensor loading."""
    if candidate.get("exists") is False:
        return "UNKNOWN"
    if candidate.get("hash_matches") is False:
        return "INCOMPATIBLE"
    family = candidate.get("source_family")
    if family is not None and family != expected_family:
        return "INCOMPATIBLE"
    if candidate.get("architecture_compatible") is False:
        return "INCOMPATIBLE"
    if (family == expected_family and candidate.get("exists") is True
            and candidate.get("training_script")
            and candidate.get("training_log") and candidate.get("training_seed") is not None
            and candidate.get("architecture_compatible") is True):
        return "COMPATIBILITY SUPPORTED BY METADATA"
    if family == expected_family or candidate.get("architecture_compatible") is True:
        return "POSSIBLE CANDIDATE — INSUFFICIENT EVIDENCE"
    return "UNKNOWN"


def validate_assignments(assignments: Mapping[str, str]) -> None:
    """Reject duplicate candidate use and unknown family keys."""
    unknown = set(assignments) - set(FAMILIES)
    if unknown:
        raise CheckpointAuditError(f"Unknown DQN family assignments: {sorted(unknown)}")
    paths = [str(Path(value).resolve()).casefold() for value in assignments.values()]
    duplicates = sorted({path for path in paths if paths.count(path) > 1})
    if duplicates:
        raise CheckpointAuditError(f"A checkpoint cannot be assigned to multiple families: {duplicates}")


def recommend_candidate(candidates: Sequence[Mapping[str, Any]], family: str,
                        *, selected_seed: int | None = None) -> Mapping[str, Any] | None:
    """Return only an explicit single seed choice with complete provenance.

    Multiple statistically distinct seeds are never silently ranked or chosen.
    ``selected_seed`` must come from an explicit evaluation selection decision.
    """
    if family not in FAMILIES:
        raise CheckpointAuditError(f"Unknown DQN family: {family!r}")
    eligible = [candidate for candidate in candidates
                if classify_candidate(candidate, family) == "COMPATIBILITY SUPPORTED BY METADATA"]
    if selected_seed is not None:
        eligible = [candidate for candidate in eligible if candidate.get("training_seed") == selected_seed]
    return eligible[0] if len(eligible) == 1 else None

