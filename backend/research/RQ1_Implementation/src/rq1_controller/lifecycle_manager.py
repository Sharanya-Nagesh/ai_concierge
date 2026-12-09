"""
RQ1 experimental treatment — lifecycle manager (v0.1).

This module is intentionally independent of proposed_controller_v0_5_0.py.
It manages lifecycle state only; it does not extract preferences, classify
query scope, call an LLM, or inspect evaluation gold labels.

Supported boundaries:
  ANSWER_COMPLETED(answer_id)
  NEXT_QUESTION_ANSWERED(turn_id)
  TASK_END(task_id)
  SESSION_END(session_id)
  DAY_END(date, timezone)
  ARTIFACT_CLOSED(artifact_id)
  TEST_HARNESS_EXPIRE_CURRENT_TEMPORARY_SCOPE

Unknown temporary boundaries remain UNKNOWN. No turn-count or idle-time
heuristics are used.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, date
from enum import Enum
from typing import Any, Dict, Iterable, List, Optional
import copy


class LifecycleStatus(str, Enum):
    ACTIVE = "ACTIVE"
    EXPIRED = "EXPIRED"
    CONSUMED = "CONSUMED"
    CLEARED = "CLEARED"
    SUPERSEDED = "SUPERSEDED"
    UNKNOWN = "UNKNOWN"


class BoundaryType(str, Enum):
    ANSWER_COMPLETED = "ANSWER_COMPLETED"
    NEXT_QUESTION_ANSWERED = "NEXT_QUESTION_ANSWERED"
    TASK_END = "TASK_END"
    SESSION_END = "SESSION_END"
    DAY_END = "DAY_END"
    ARTIFACT_CLOSED = "ARTIFACT_CLOSED"
    TEST_HARNESS_EXPIRE_CURRENT_TEMPORARY_SCOPE = (
        "TEST_HARNESS_EXPIRE_CURRENT_TEMPORARY_SCOPE"
    )


@dataclass
class LifecycleEvent:
    event_id: str
    dimension: str
    value: Any
    scope_kind: str
    scope_target: Optional[str] = None
    lifecycle_status: str = LifecycleStatus.ACTIVE.value
    expires_after: Optional[str] = None
    lifecycle_id: Optional[str] = None
    expires_at: Optional[str] = None
    source_evidence: Optional[str] = None
    source_turn: Optional[int] = None
    event_order: int = 0
    transition_reason: Optional[str] = None

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LifecycleEvent":
        # Accept both the normative nested lifecycle object and the flat
        # event form used by the first experimental implementation.
        d = copy.deepcopy(data)
        nested = d.pop("lifecycle", None) or {}
        return cls(
            event_id=str(d.get("event_id", "")),
            dimension=str(d.get("dimension", "")),
            value=d.get("value"),
            scope_kind=str(d.get("scope_kind", "GLOBAL")),
            scope_target=d.get("scope_target") or None,
            lifecycle_status=str(
                d.get("lifecycle_status", nested.get("status", "ACTIVE"))
            ).upper(),
            expires_after=d.get("expires_after", nested.get("expires_after")),
            lifecycle_id=d.get("lifecycle_id", nested.get("lifecycle_id")),
            expires_at=d.get("expires_at", nested.get("expires_at")),
            source_evidence=d.get("source_evidence", d.get("evidence")),
            source_turn=d.get("source_turn"),
            event_order=int(d.get("event_order", 0)),
            transition_reason=d.get("transition_reason"),
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class BoundaryEvent:
    boundary_type: str
    boundary_id: Optional[str] = None
    date_value: Optional[str] = None
    timezone: Optional[str] = None
    evidence: Optional[str] = None
    source: str = "production"

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BoundaryEvent":
        return cls(
            boundary_type=str(data["boundary_type"]).upper(),
            boundary_id=data.get("boundary_id") or data.get("task_id")
                or data.get("session_id") or data.get("answer_id")
                or data.get("turn_id") or data.get("artifact_id"),
            date_value=data.get("date") or data.get("date_value"),
            timezone=data.get("timezone"),
            evidence=data.get("evidence"),
            source=data.get("source", "production"),
        )


class LifecycleManager:
    """Deterministic event-lifecycle transition manager."""

    _SCOPE_TO_BOUNDARY = {
        "TURN": BoundaryType.NEXT_QUESTION_ANSWERED.value,
        "NEXT_QUESTION": BoundaryType.NEXT_QUESTION_ANSWERED.value,
        "ANSWER": BoundaryType.ANSWER_COMPLETED.value,
        "THIS_ANSWER": BoundaryType.ANSWER_COMPLETED.value,
        "TASK": BoundaryType.TASK_END.value,
        "EXERCISE": BoundaryType.TASK_END.value,
        "THIS_TASK": BoundaryType.TASK_END.value,
        "THIS_EXERCISE": BoundaryType.TASK_END.value,
        "SESSION": BoundaryType.SESSION_END.value,
        "THIS_SESSION": BoundaryType.SESSION_END.value,
        "DATE": BoundaryType.DAY_END.value,
        "TODAY": BoundaryType.DAY_END.value,
        "ARTIFACT": BoundaryType.ARTIFACT_CLOSED.value,
        "DRAFT": BoundaryType.ARTIFACT_CLOSED.value,
        "NOTE": BoundaryType.ARTIFACT_CLOSED.value,
        "RECIPE": BoundaryType.ARTIFACT_CLOSED.value,
        "COMPARISON": BoundaryType.ARTIFACT_CLOSED.value,
    }

    def __init__(self, events: Optional[Iterable[Dict[str, Any]]] = None):
        self.events: List[LifecycleEvent] = []
        self.trace: List[Dict[str, Any]] = []
        for raw in events or []:
            event = LifecycleEvent.from_dict(raw)
            if not event.event_id or not event.dimension:
                raise ValueError("Each lifecycle event requires event_id and dimension")
            self.events.append(event)

    def add_event(self, raw: Dict[str, Any]) -> Dict[str, Any]:
        event = LifecycleEvent.from_dict(raw)
        if not event.event_id or not event.dimension:
            raise ValueError("Each lifecycle event requires event_id and dimension")
        if any(e.event_id == event.event_id for e in self.events):
            raise ValueError(f"Duplicate event_id: {event.event_id}")
        if event.scope_kind.upper() in {"GLOBAL", "TOPIC", "DOMAIN"} and not event.expires_after:
            # A normal persistent preference is valid. A temporary event must
            # explicitly identify its lifecycle rather than being guessed.
            pass
        if event.expires_after and not event.lifecycle_id:
            event.lifecycle_status = LifecycleStatus.UNKNOWN.value
            event.transition_reason = "Temporary boundary has no lifecycle_id"
        elif event.expires_after:
            event.lifecycle_status = LifecycleStatus.ACTIVE.value
        self.events.append(event)
        self.trace.append({
            "action": "EVENT_ADDED",
            "event_id": event.event_id,
            "status": event.lifecycle_status,
            "reason": event.transition_reason,
        })
        return event.to_dict()

    def mark_unknown_temporary(self, event_id: str, reason: str = "No reliable expiry boundary"):
        event = self._get(event_id)
        if event.lifecycle_status == LifecycleStatus.ACTIVE.value:
            event.lifecycle_status = LifecycleStatus.UNKNOWN.value
            event.transition_reason = reason
            self._trace_transition(event, "UNKNOWN", reason)

    def apply_boundary(self, raw_boundary: Dict[str, Any]) -> List[Dict[str, Any]]:
        boundary = BoundaryEvent.from_dict(raw_boundary)
        if boundary.boundary_type not in {b.value for b in BoundaryType}:
            raise ValueError(f"Unsupported boundary type: {boundary.boundary_type}")

        if boundary.boundary_type == BoundaryType.DAY_END.value:
            if not boundary.date_value or not boundary.timezone:
                raise ValueError("DAY_END requires date and timezone")
        if boundary.boundary_type == BoundaryType.TEST_HARNESS_EXPIRE_CURRENT_TEMPORARY_SCOPE.value:
            if boundary.source != "test_harness":
                raise ValueError("Pilot expiry marker must use source='test_harness'")

        changed = []
        for event in self.events:
            if event.lifecycle_status not in {
                LifecycleStatus.ACTIVE.value,
                LifecycleStatus.UNKNOWN.value,
            }:
                continue
            if not self._matches(event, boundary):
                continue
            target_status = (
                LifecycleStatus.CONSUMED.value
                if boundary.boundary_type in {
                    BoundaryType.ANSWER_COMPLETED.value,
                    BoundaryType.NEXT_QUESTION_ANSWERED.value,
                }
                else LifecycleStatus.EXPIRED.value
            )
            reason = f"{boundary.boundary_type} matched lifecycle scope"
            if boundary.source == "test_harness":
                reason = "Explicit pilot test-harness expiry marker"
            event.lifecycle_status = target_status
            event.transition_reason = reason
            self._trace_transition(event, target_status, reason, boundary)
            changed.append(event.to_dict())
        return changed

    def effective_events(self, dimension: Optional[str] = None) -> List[Dict[str, Any]]:
        """Return active events only; history remains preserved in self.events."""
        out = []
        for event in sorted(self.events, key=lambda e: e.event_order):
            if event.lifecycle_status != LifecycleStatus.ACTIVE.value:
                continue
            if dimension and event.dimension != dimension:
                continue
            out.append(event.to_dict())
        return out

    def event_history(self) -> List[Dict[str, Any]]:
        return [e.to_dict() for e in self.events]

    def trace_log(self) -> List[Dict[str, Any]]:
        return copy.deepcopy(self.trace)

    def _get(self, event_id: str) -> LifecycleEvent:
        for event in self.events:
            if event.event_id == event_id:
                return event
        raise KeyError(event_id)

    def _matches(self, event: LifecycleEvent, boundary: BoundaryEvent) -> bool:
        expected = self._SCOPE_TO_BOUNDARY.get(event.scope_kind.upper())
        if boundary.boundary_type == BoundaryType.TEST_HARNESS_EXPIRE_CURRENT_TEMPORARY_SCOPE.value:
            # This marker is intentionally limited to the constructed pilot.
            return bool(event.expires_after or expected) and event.lifecycle_status in {
                LifecycleStatus.ACTIVE.value, LifecycleStatus.UNKNOWN.value
            }
        if expected != boundary.boundary_type:
            return False
        if event.lifecycle_id and boundary.boundary_id:
            return event.lifecycle_id == boundary.boundary_id
        if event.lifecycle_id and not boundary.boundary_id:
            return False
        if boundary.boundary_type == BoundaryType.DAY_END.value:
            # Expiry applies to date-scoped events whose stored date matches
            # the date that just ended. The caller provides an ISO date.
            event_date = (event.expires_at or "").split("T", 1)[0]
            return event_date == boundary.date_value
        return True

    def _trace_transition(
        self,
        event: LifecycleEvent,
        new_status: str,
        reason: str,
        boundary: Optional[BoundaryEvent] = None,
    ):
        self.trace.append({
            "action": "LIFECYCLE_TRANSITION",
            "event_id": event.event_id,
            "dimension": event.dimension,
            "from": "ACTIVE_OR_UNKNOWN",
            "to": new_status,
            "reason": reason,
            "boundary_type": boundary.boundary_type if boundary else None,
            "boundary_id": boundary.boundary_id if boundary else None,
            "boundary_source": boundary.source if boundary else None,
        })
