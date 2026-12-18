from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Runbook:
    id: str
    title: str
    summary: str
    category: str
    priority: int
    confidence: float
    tool_patterns: tuple[str, ...]
    error_patterns: tuple[str, ...]
    diagnosis: str
    next_steps: tuple[str, ...]
    verification: tuple[str, ...]
    stop_conditions: tuple[str, ...]
    retry_safe: bool
    retry_reason: str
    evidence: str

    @classmethod
    def from_mapping(cls, raw: dict[str, Any]) -> Runbook:
        allowed = {
            "id",
            "title",
            "summary",
            "category",
            "priority",
            "confidence",
            "tool_patterns",
            "error_patterns",
            "diagnosis",
            "next_steps",
            "verification",
            "stop_conditions",
            "retry_safe",
            "retry_reason",
            "evidence",
        }
        extra = set(raw) - allowed
        missing = allowed - set(raw)
        if extra or missing:
            raise ValueError(
                f"Invalid runbook fields for {raw.get('id', '<unknown>')}: "
                f"missing={sorted(missing)}, unexpected={sorted(extra)}"
            )

        identifier = _required_string(raw["id"], "id")
        priority = raw["priority"]
        confidence = raw["confidence"]
        retry_safe = raw["retry_safe"]
        if not isinstance(priority, int) or isinstance(priority, bool):
            raise ValueError(f"{identifier}: priority must be an integer")
        if (
            not isinstance(confidence, (int, float))
            or isinstance(confidence, bool)
            or not 0.0 <= float(confidence) <= 1.0
        ):
            raise ValueError(f"{identifier}: confidence must be between 0 and 1")
        if not isinstance(retry_safe, bool):
            raise ValueError(f"{identifier}: retry_safe must be a boolean")

        return cls(
            id=identifier,
            title=_required_string(raw["title"], "title"),
            summary=_required_string(raw["summary"], "summary"),
            category=_required_string(raw["category"], "category"),
            priority=priority,
            confidence=float(confidence),
            tool_patterns=_string_tuple(raw["tool_patterns"], "tool_patterns", allow_empty=True),
            error_patterns=_string_tuple(raw["error_patterns"], "error_patterns"),
            diagnosis=_required_string(raw["diagnosis"], "diagnosis"),
            next_steps=_string_tuple(raw["next_steps"], "next_steps"),
            verification=_string_tuple(raw["verification"], "verification"),
            stop_conditions=_string_tuple(raw["stop_conditions"], "stop_conditions"),
            retry_safe=retry_safe,
            retry_reason=_required_string(raw["retry_reason"], "retry_reason"),
            evidence=_required_string(raw["evidence"], "evidence"),
        )


@dataclass(frozen=True)
class Advice:
    matched: bool
    tool: str
    runbook_id: str | None
    title: str
    confidence: float
    diagnosis: str
    next_steps: tuple[str, ...]
    verification: tuple[str, ...]
    stop_conditions: tuple[str, ...]
    retry_safe: bool
    retry_reason: str
    evidence: str

    @classmethod
    def from_runbook(cls, tool: str, runbook: Runbook) -> Advice:
        return cls(
            matched=True,
            tool=tool,
            runbook_id=runbook.id,
            title=runbook.title,
            confidence=runbook.confidence,
            diagnosis=runbook.diagnosis,
            next_steps=runbook.next_steps,
            verification=runbook.verification,
            stop_conditions=runbook.stop_conditions,
            retry_safe=runbook.retry_safe,
            retry_reason=runbook.retry_reason,
            evidence=runbook.evidence,
        )

    @classmethod
    def no_match(cls, tool: str) -> Advice:
        return cls(
            matched=False,
            tool=tool,
            runbook_id=None,
            title="No fixture-tested runbook matched",
            confidence=0.0,
            diagnosis=(
                "The available catalog does not contain a reliable match for this failure. "
                "Phoenix Rescue cannot infer the root cause from the supplied error."
            ),
            next_steps=(
                "Do not repeat an identical mutating call automatically.",
                "Inspect the current tool schema and protected upstream logs for missing evidence.",
                "Add and test a new runbook only after reproducing the failure safely.",
            ),
            verification=(
                "Reproduce the original failure with synthetic data before testing any recovery.",
            ),
            stop_conditions=(
                "Stop if the call may have changed external state and its outcome is unknown.",
            ),
            retry_safe=False,
            retry_reason="No verified recovery path is known; blind retries are not recommended.",
            evidence="No runbook matched; no recovery effectiveness is claimed.",
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": "1.0",
            "matched": self.matched,
            "tool": self.tool,
            "runbook_id": self.runbook_id,
            "title": self.title,
            "confidence": self.confidence,
            "diagnosis": self.diagnosis,
            "next_steps": list(self.next_steps),
            "verification": list(self.verification),
            "stop_conditions": list(self.stop_conditions),
            "retry": {"safe": self.retry_safe, "reason": self.retry_reason},
            "evidence": self.evidence,
        }


def _required_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value


def _string_tuple(value: Any, field: str, *, allow_empty: bool = False) -> tuple[str, ...]:
    if not isinstance(value, list) or (not value and not allow_empty):
        raise ValueError(f"{field} must be {'a' if allow_empty else 'a non-empty'} list")
    if not all(isinstance(item, str) and item.strip() for item in value):
        raise ValueError(f"{field} must contain only non-empty strings")
    return tuple(value)
