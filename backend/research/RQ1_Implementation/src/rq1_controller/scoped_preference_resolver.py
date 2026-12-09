"""Deterministic scoped preference resolution for the RQ1 pilot.

The resolver consumes normalized events and a scope-classifier result. It does
not extract events, infer targets, or mutate lifecycle state.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple


# Child -> parent. Keep this ontology aligned with the frozen pilot ontology.
DEFAULT_PARENT: Dict[str, str] = {
    "frontend": "coding",
    "coding": "general",
    "database": "general_programming",
    "general_programming": "general",
}


@dataclass
class ResolutionResult:
    values: Dict[str, Any] = field(default_factory=dict)
    sources: Dict[str, str] = field(default_factory=dict)
    clarifications: Dict[str, List[Any]] = field(default_factory=dict)
    excluded_event_ids: List[str] = field(default_factory=list)
    trace: List[Dict[str, Any]] = field(default_factory=list)

    @property
    def needs_clarification(self) -> bool:
        return bool(self.clarifications)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "values": dict(self.values),
            "sources": dict(self.sources),
            "clarifications": dict(self.clarifications),
            "excluded_event_ids": list(self.excluded_event_ids),
            "trace": list(self.trace),
            "needs_clarification": self.needs_clarification,
        }


class ScopedPreferenceResolver:
    """Resolve active preferences by dimension, scope match and specificity.

    Expected event keys:
      event_id, dimension, value, scope_kind, scope_target, operation,
      event_order, lifecycle_status, lifecycle_id

    Classification keys:
      status (MATCHED / OTHER / UNKNOWN / AMBIGUOUS), targets (list[str]),
      optional current_constraints ({dimension: value})

    lifecycle_context may contain lifecycle_id. Lifecycle transitions are owned
    by the lifecycle manager; this class only checks that a temporary event is
    attached to the current lifecycle instance.
    """

    def __init__(self, parent_map: Optional[Mapping[str, str]] = None):
        self.parent_map = dict(parent_map or DEFAULT_PARENT)

    def resolve(
        self,
        events: Iterable[Mapping[str, Any]],
        classification: Mapping[str, Any],
        lifecycle_context: Optional[Mapping[str, Any]] = None,
    ) -> ResolutionResult:
        result = ResolutionResult()
        lifecycle_context = lifecycle_context or {}
        status = str(classification.get("status", "UNKNOWN")).upper()
        targets = {self._norm(x) for x in classification.get("targets", []) if x}
        current_constraints = dict(classification.get("current_constraints", {}) or {})

        # Preserve input order as a deterministic tie-breaker when event_order
        # is absent. Never use source row/gold labels as resolver inputs.
        ordered = sorted(
            list(events),
            key=lambda e: (self._order(e.get("event_order")), str(e.get("event_id", ""))),
        )
        eligible: List[Mapping[str, Any]] = []
        for event in ordered:
            event_id = str(event.get("event_id", "<unknown>"))
            if str(event.get("lifecycle_status", "ACTIVE")).upper() != "ACTIVE":
                result.excluded_event_ids.append(event_id)
                result.trace.append({"event_id": event_id, "decision": "excluded_non_active"})
                continue
            op = str(event.get("operation", "SET")).upper()
            if op == "TEMPORARY_OVERRIDE":
                expected_lifecycle = event.get("lifecycle_id")
                current_lifecycle = lifecycle_context.get("lifecycle_id")
                if not expected_lifecycle or expected_lifecycle != current_lifecycle:
                    result.excluded_event_ids.append(event_id)
                    result.trace.append({"event_id": event_id, "decision": "excluded_lifecycle_mismatch"})
                    continue
            if not self._scope_matches(event, status, targets, lifecycle_context):
                result.excluded_event_ids.append(event_id)
                result.trace.append({"event_id": event_id, "decision": "scope_not_applicable"})
                continue
            eligible.append(event)

        # Apply REPLACE and CLEAR as event-history operations within an exact
        # dimension + scope identity. They do not erase other scopes.
        surviving: List[Mapping[str, Any]] = []
        for event in eligible:
            op = str(event.get("operation", "SET")).upper()
            if op in {"REPLACE", "CLEAR"}:
                dim = str(event.get("dimension", ""))
                identity = self._scope_identity(event)
                prior = [
                    old for old in surviving
                    if str(old.get("dimension", "")) == dim
                    and self._scope_identity(old) == identity
                ]
                if prior:
                    prior_ids = {str(x.get("event_id", "<unknown>")) for x in prior}
                    surviving = [x for x in surviving if str(x.get("event_id", "<unknown>")) not in prior_ids]
                    result.trace.append({
                        "event_id": str(event.get("event_id", "<unknown>")),
                        "decision": "superseded_same_scope" if op == "REPLACE" else "cleared_same_scope",
                        "prior_event_ids": sorted(prior_ids),
                    })
                if op == "CLEAR":
                    result.trace.append({"event_id": str(event.get("event_id", "<unknown>")), "decision": "clear_applied"})
                    continue
            elif op not in {"SET", "TEMPORARY_OVERRIDE"}:
                result.excluded_event_ids.append(str(event.get("event_id", "<unknown>")))
                result.trace.append({"event_id": str(event.get("event_id", "<unknown>")), "decision": "excluded_unknown_operation"})
                continue
            surviving.append(event)

        by_dimension: Dict[str, List[Mapping[str, Any]]] = {}
        for event in surviving:
            by_dimension.setdefault(str(event.get("dimension", "")), []).append(event)

        for dimension, candidates in by_dimension.items():
            ranked = [(self._rank(e, status, targets), e) for e in candidates]
            best_rank = max(rank for rank, _ in ranked)
            best = [e for rank, e in ranked if rank == best_rank]
            # At the same specificity and priority, differing values are a
            # genuine conflict. Repeated identical values are harmless.
            distinct_values = []
            for event in best:
                value = event.get("value")
                if value not in distinct_values:
                    distinct_values.append(value)
            if len(distinct_values) > 1:
                result.clarifications[dimension] = distinct_values
                result.trace.append({
                    "dimension": dimension,
                    "decision": "clarification_required",
                    "rank": list(best_rank),
                    "event_ids": [str(e.get("event_id", "<unknown>")) for e in best],
                })
                continue
            chosen = best[-1]
            result.values[dimension] = chosen.get("value")
            result.sources[dimension] = str(chosen.get("event_id", "<unknown>"))
            result.trace.append({
                "dimension": dimension,
                "decision": "resolved",
                "event_id": result.sources[dimension],
                "rank": list(best_rank),
            })

        # Current-turn explicit instructions are constraints, not memories.
        # They take precedence without rewriting or deleting stored events.
        for dimension, value in current_constraints.items():
            result.values[str(dimension)] = value
            result.sources[str(dimension)] = "CURRENT_QUERY"
            result.clarifications.pop(str(dimension), None)
            result.trace.append({
                "dimension": str(dimension),
                "decision": "current_query_override",
                "value": value,
            })
        return result

    def _scope_matches(
        self,
        event: Mapping[str, Any],
        status: str,
        targets: set,
        lifecycle_context: Mapping[str, Any],
    ) -> bool:
        kind = str(event.get("scope_kind", "GLOBAL")).upper()
        target = self._norm(event.get("scope_target", ""))
        if kind == "GLOBAL":
            return True
        # Lifecycle scopes are matched by the lifecycle instance, never by
        # lexical topic classification. This is essential for TM cases.
        lifecycle_scopes = {
            "TURN", "NEXT_QUESTION", "ANSWER", "THIS_ANSWER", "TASK",
            "EXERCISE", "THIS_TASK", "THIS_EXERCISE", "SESSION",
            "THIS_SESSION", "DATE", "TODAY", "ARTIFACT", "DRAFT",
            "NOTE", "RECIPE", "COMPARISON", "THIS_DRAFT",
            "THIS_COMPARISON", "THIS_PROBLEM", "THIS_NOTE", "THIS_RECIPE",
        }
        if kind in lifecycle_scopes:
            expected_lifecycle = event.get("lifecycle_id")
            active_ids = set(lifecycle_context.get("lifecycle_ids", []) or [])
            current_id = lifecycle_context.get("lifecycle_id")
            if current_id:
                active_ids.add(current_id)
            return bool(expected_lifecycle and expected_lifecycle in active_ids)
        if status in {"UNKNOWN", "AMBIGUOUS"}:
            return False
        if kind in {"TOPIC", "DOMAIN", "TARGET", "GENERAL"}:
            if target == "general":
                return status == "OTHER" or "general" in targets
            return status == "MATCHED" and target in targets
        return False

    def _rank(self, event: Mapping[str, Any], status: str, targets: set) -> Tuple[int, int, int]:
        op = str(event.get("operation", "SET")).upper()
        temporary = 1 if op == "TEMPORARY_OVERRIDE" else 0
        kind = str(event.get("scope_kind", "GLOBAL")).upper()
        target = self._norm(event.get("scope_target", ""))
        if kind == "GLOBAL":
            specificity = 0
            depth = 0
        elif target == "general":
            specificity = 1
            depth = 0
        else:
            specificity = 2
            depth = self._depth(target)
        # Specificity remains primary; a temporary override wins over a
        # stable event at the same scope rank only while its lifecycle is valid.
        return (specificity, depth, temporary)

    def _depth(self, target: str) -> int:
        depth, seen, current = 0, set(), target
        while current in self.parent_map and current not in seen:
            seen.add(current)
            current = self.parent_map[current]
            depth += 1
        return depth

    @staticmethod
    def _scope_identity(event: Mapping[str, Any]) -> Tuple[str, str]:
        return (
            str(event.get("scope_kind", "GLOBAL")).upper(),
            ScopedPreferenceResolver._norm(event.get("scope_target", "")),
        )

    @staticmethod
    def _norm(value: Any) -> str:
        return "_".join(str(value or "").strip().lower().replace("-", " ").split())

    @staticmethod
    def _order(value: Any) -> float:
        try:
            return float(value)
        except (TypeError, ValueError):
            return 0.0
