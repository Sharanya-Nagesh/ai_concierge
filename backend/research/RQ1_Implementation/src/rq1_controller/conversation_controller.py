"""Stateful event-to-resolution orchestration for the RQ1 pilot.

This controller joins the existing deterministic extractor, lifecycle manager,
scope classifier and scoped resolver. It does not read evaluation gold data,
call an LLM, or infer preference events from assistant-authored text.
"""
from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

from .event_extractor import PreferenceEventExtractor
from .integration import RQ1PreferencePipeline, restore_event_metadata
from .lifecycle_manager import LifecycleManager


class RQ1ConversationController:
    def __init__(self) -> None:
        self.extractor = PreferenceEventExtractor()
        self.lifecycle = LifecycleManager()
        self.pipeline = RQ1PreferencePipeline()
        self._event_metadata: Dict[str, Dict[str, Any]] = {}
        self._next_event_order = 1
        self._last_extraction: Dict[str, Any] = {
            "events": [], "abstentions": [], "event_count": 0,
            "abstention_count": 0,
        }

    def ingest_user_turn(
        self,
        text: str,
        *,
        source_turn: int,
        lifecycle_context: Optional[Mapping[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Extract and register events from one user-authored turn."""
        prior_events = [
            event for event in self._event_metadata.values()
            if event.get("lifecycle_status", "ACTIVE") == "ACTIVE"
        ]
        extracted = self.extractor.extract(
            text,
            source_turn=source_turn,
            event_order_start=self._next_event_order,
            lifecycle_context=lifecycle_context,
            prior_events=prior_events,
        )
        for event in extracted.get("events", []):
            # Lifecycle manager owns lifecycle status transitions. Extraction
            # provenance and operation are retained in the metadata store.
            registered = self.lifecycle.add_event(event)
            metadata = dict(event)
            metadata.update(registered)
            metadata["operation"] = event.get("operation", "SET")
            metadata["evidence"] = event.get("evidence")
            metadata["source_evidence"] = event.get("source_evidence")
            metadata["source_turn"] = event.get("source_turn")
            self._event_metadata[event["event_id"]] = metadata
            self._next_event_order = max(
                self._next_event_order, int(event.get("event_order", 0)) + 1
            )
        self._last_extraction = extracted
        return extracted

    def apply_boundary(self, boundary: Mapping[str, Any]) -> Dict[str, Any]:
        """Apply an explicit lifecycle boundary; no inferred expiry is used."""
        changed = self.lifecycle.apply_boundary(dict(boundary))
        for event in changed:
            event_id = str(event.get("event_id"))
            if event_id in self._event_metadata:
                self._event_metadata[event_id]["lifecycle_status"] = event.get(
                    "lifecycle_status"
                )
                self._event_metadata[event_id]["transition_reason"] = event.get(
                    "transition_reason"
                )
        return {"changed_events": changed, "lifecycle_trace": self.lifecycle.trace_log()}

    def resolve(
        self,
        query: str,
        *,
        lifecycle_context: Optional[Mapping[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Resolve the current query against lifecycle-active extracted events."""
        lifecycle_active = self.lifecycle.effective_events()
        active = restore_event_metadata(lifecycle_active, self._event_metadata.values())
        output = self.pipeline.resolve(
            query,
            active,
            lifecycle_context=lifecycle_context,
        )
        return {
            **output,
            "active_event_count": len(active),
            "extraction": {
                "ruleset_version": self._last_extraction.get("ruleset_version"),
                "event_count": self._last_extraction.get("event_count", 0),
                "abstention_count": self._last_extraction.get("abstention_count", 0),
            },
            "lifecycle_trace": self.lifecycle.trace_log(),
        }

    def event_history(self) -> list[Dict[str, Any]]:
        """Return complete event history with extraction metadata restored."""
        lifecycle_by_id = {
            str(event["event_id"]): event
            for event in self.lifecycle.event_history()
        }
        result = []
        for event_id, metadata in self._event_metadata.items():
            item = dict(metadata)
            item.update(lifecycle_by_id.get(event_id, {}))
            # The original operation remains authoritative; LifecycleEvent
            # intentionally has no operation field.
            item["operation"] = metadata.get("operation", "SET")
            result.append(item)
        return result
