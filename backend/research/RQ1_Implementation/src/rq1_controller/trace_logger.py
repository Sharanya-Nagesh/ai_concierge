"""Structured, privacy-conscious trace logger for the RQ1 pilot.

The logger records extraction, lifecycle and resolution decisions without
requiring changes to the controller. Raw user text is never stored by default;
only a SHA-256 fingerprint is recorded unless include_query_text=True.
"""
from __future__ import annotations

import csv
import hashlib
import json
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, Iterable, Mapping, Optional


class RQ1TraceLogger:
    """Collect append-only, JSON-serializable RQ1 execution trace records."""

    def __init__(self, run_id: str = "rq1-run", *, include_query_text: bool = False):
        self.run_id = str(run_id)
        self.include_query_text = bool(include_query_text)
        self._records: list[Dict[str, Any]] = []
        self._sequence = 0

    @property
    def records(self) -> list[Dict[str, Any]]:
        return deepcopy(self._records)

    def log_ingestion(
        self,
        user_text: str,
        *,
        source_turn: int,
        extraction: Mapping[str, Any],
    ) -> list[Dict[str, Any]]:
        """Record extracted events and abstentions for one user turn."""
        base = {
            "source_turn": int(source_turn),
            "ruleset_version": extraction.get("ruleset_version"),
            "input_sha256": self._fingerprint(user_text),
        }
        if self.include_query_text:
            base["query_text"] = user_text

        emitted = []
        events = extraction.get("events", []) or []
        for event in events:
            emitted.append(self._append({
                **base,
                "stage": "extraction",
                "decision": "event_extracted",
                "event_id": event.get("event_id"),
                "dimension": event.get("dimension"),
                "value": event.get("value"),
                "operation": event.get("operation"),
                "scope_kind": event.get("scope_kind"),
                "scope_target": event.get("scope_target"),
                "lifecycle_id": event.get("lifecycle_id"),
                "evidence": event.get("evidence"),
                "rule_id": event.get("rule_id"),
            }))
        for abstention in extraction.get("abstentions", []) or []:
            emitted.append(self._append({
                **base,
                "stage": "extraction",
                "decision": "abstained",
                "dimension": abstention.get("dimension"),
                "evidence": abstention.get("evidence"),
                "reason": abstention.get("reason"),
            }))
        if not emitted:
            emitted.append(self._append({
                **base,
                "stage": "extraction",
                "decision": "no_event",
                "event_count": int(extraction.get("event_count", 0)),
                "abstention_count": int(extraction.get("abstention_count", 0)),
            }))
        return deepcopy(emitted)

    def log_boundary(self, boundary: Mapping[str, Any], result: Mapping[str, Any]) -> list[Dict[str, Any]]:
        """Record lifecycle transitions returned by LifecycleManager."""
        changed = result.get("changed_events", []) or []
        emitted = []
        if changed:
            for event in changed:
                emitted.append(self._append({
                    "stage": "lifecycle",
                    "decision": "status_transition",
                    "boundary_type": boundary.get("boundary_type"),
                    "boundary_id": boundary.get("boundary_id") or boundary.get("task_id")
                        or boundary.get("session_id") or boundary.get("answer_id")
                        or boundary.get("turn_id") or boundary.get("artifact_id"),
                    "event_id": event.get("event_id"),
                    "lifecycle_status": event.get("lifecycle_status"),
                    "transition_reason": event.get("transition_reason"),
                }))
        else:
            emitted.append(self._append({
                "stage": "lifecycle",
                "decision": "no_matching_transition",
                "boundary_type": boundary.get("boundary_type"),
                "boundary_id": boundary.get("boundary_id") or boundary.get("task_id")
                    or boundary.get("session_id") or boundary.get("answer_id")
                    or boundary.get("turn_id") or boundary.get("artifact_id"),
            }))
        return deepcopy(emitted)

    def log_resolution(
        self,
        query: str,
        *,
        source_turn: Optional[int],
        output: Mapping[str, Any],
    ) -> list[Dict[str, Any]]:
        """Record classifier and resolver decisions from controller output."""
        classification = output.get("classification", {}) or {}
        resolution = output.get("resolution", {}) or {}
        base = {
            "source_turn": source_turn,
            "input_sha256": self._fingerprint(query),
            "classification_status": classification.get("status"),
            "classification_targets": classification.get("targets"),
        }
        if self.include_query_text:
            base["query_text"] = query

        emitted = [self._append({
            **base,
            "stage": "classification",
            "decision": "classified",
            "classification_evidence": classification.get("evidence"),
        })]
        for item in resolution.get("trace", []) or []:
            emitted.append(self._append({
                **base,
                "stage": "resolution",
                **dict(item),
            }))
        for dimension, values in (resolution.get("clarifications", {}) or {}).items():
            emitted.append(self._append({
                **base,
                "stage": "resolution",
                "decision": "clarification_required",
                "dimension": dimension,
                "candidate_values": values,
            }))
        if not resolution.get("trace") and not resolution.get("clarifications"):
            emitted.append(self._append({
                **base,
                "stage": "resolution",
                "decision": "no_resolution_trace",
                "resolved_values": resolution.get("values", {}),
            }))
        return deepcopy(emitted)

    def write_jsonl(self, path: str | Path) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8", newline="\n") as handle:
            for record in self._records:
                handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
        return target

    def write_csv(self, path: str | Path) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        columns = [
            "run_id", "sequence", "stage", "decision", "source_turn",
            "event_id", "dimension", "value", "operation", "scope_kind",
            "scope_target", "lifecycle_id", "lifecycle_status", "reason",
            "transition_reason", "boundary_type", "boundary_id",
            "classification_status", "classification_targets", "input_sha256",
            "ruleset_version", "rule_id", "evidence", "query_text",
        ]
        with target.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            for record in self._records:
                row = dict(record)
                for key in ("classification_targets", "candidate_values", "resolved_values"):
                    if key in row and not isinstance(row[key], str):
                        row[key] = json.dumps(row[key], ensure_ascii=False, sort_keys=True)
                writer.writerow(row)
        return target

    def _append(self, payload: Mapping[str, Any]) -> Dict[str, Any]:
        self._sequence += 1
        record = {
            "run_id": self.run_id,
            "sequence": self._sequence,
            **deepcopy(dict(payload)),
        }
        self._records.append(record)
        return record

    @staticmethod
    def _fingerprint(text: str) -> str:
        return hashlib.sha256(str(text).encode("utf-8")).hexdigest()
