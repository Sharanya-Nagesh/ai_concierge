"""Integration adapter for the frozen RQ1 pilot components.

This adapter receives normalized events. It does not extract events from text
and never accepts evaluation gold labels. Event extraction is a separate
remaining module; the accompanying acceptance fixtures are manually annotated
from the case histories for deterministic downstream integration testing.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, Mapping, Optional

from .scope_classifier import ScopeClassifier
from .scoped_preference_resolver import ScopedPreferenceResolver


def restore_event_metadata(
    lifecycle_events: Iterable[Mapping[str, Any]],
    original_events: Iterable[Mapping[str, Any]],
):
    """Reattach extraction metadata omitted by the frozen lifecycle v0.1 schema.

    Lifecycle status comes from LifecycleManager; operation/evidence metadata
    comes from the original normalized event store. No gold/evaluator fields
    are accepted or copied.
    """
    metadata = {str(e.get("event_id")): dict(e) for e in original_events}
    merged = []
    for lifecycle_event in lifecycle_events:
        event_id = str(lifecycle_event.get("event_id"))
        item = dict(metadata.get(event_id, {}))
        item.update(dict(lifecycle_event))
        # LifecycleManager is authoritative for status; original event metadata
        # is authoritative for operation and extraction provenance.
        if event_id in metadata:
            for key in ("operation", "source_evidence", "evidence", "source_turn"):
                if key in metadata[event_id]:
                    item[key] = metadata[event_id][key]
        merged.append(item)
    return merged


class RQ1PreferencePipeline:
    def __init__(self):
        self.classifier = ScopeClassifier()
        self.resolver = ScopedPreferenceResolver()

    def resolve(
        self,
        query: str,
        active_events: Iterable[Mapping[str, Any]],
        lifecycle_context: Optional[Mapping[str, Any]] = None,
    ) -> Dict[str, Any]:
        classification = self.classifier.classify_with_trace(query)
        targets = set(classification.get("targets", []))
        constraints: Dict[str, Any] = {}
        # Frozen pilot rule: an explicit request for simple prose is a
        # current-turn constraint and must defeat stored numbered-list memory.
        if "explicit_prose" in targets and re.search(
            r"\bsimple\s+prose\b", query, re.IGNORECASE
        ):
            constraints["format"] = "prose"
        resolver_classification = {
            "status": classification["status"],
            "targets": classification["targets"],
            "current_constraints": constraints,
        }
        result = self.resolver.resolve(
            active_events,
            resolver_classification,
            lifecycle_context=lifecycle_context,
        )
        return {
            "classification": classification,
            "resolution": result.to_dict(),
        }
