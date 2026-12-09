"""Adapters for constructing RQ1 baseline and proposed evidence payloads.

This module is deliberately gold-blind. It accepts only conversation history
and the current query. It does not call Ollama or read evaluation annotations.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Sequence, Tuple

from .conversation_controller import RQ1ConversationController


def split_user_turns(history: str) -> List[str]:
    """Split the pilot's newline-delimited history into user-authored turns.

    Recognized prefixes: User:, Later:. Assistant/System/Tool lines are excluded.
    Unprefixed non-empty lines are treated as user turns because the pilot
    source stores user-only histories in that form.
    """
    turns: List[str] = []
    for raw in str(history or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        match = re.match(r"^(User|Later)\s*:\s*(.*)$", line, flags=re.I)
        if match:
            content = match.group(2).strip()
            if content:
                turns.append(content)
            continue
        if re.match(r"^(Assistant|System|Tool)\s*:", line, flags=re.I):
            continue
        turns.append(line)
    return turns


def build_baseline_candidates(history: str) -> List[Dict[str, Any]]:
    """Return original user turns as retrievable memory candidates."""
    return [
        {"turn_index": i, "text": turn}
        for i, turn in enumerate(split_user_turns(history), start=1)
    ]


def build_proposed_evidence(history: str, query: str) -> Dict[str, Any]:
    """Run the existing v0.8 controller over chronological user turns."""
    controller = RQ1ConversationController()
    turns = split_user_turns(history)
    for index, turn in enumerate(turns, start=1):
        controller.ingest_user_turn(turn, source_turn=index)
    resolved = controller.resolve(query)
    resolution = resolved.get("resolution", {})
    values = resolution.get("values", {}) or {}
    sources = resolution.get("sources", {}) or {}
    clarifications = resolution.get("clarifications", {}) or {}

    # Compact, deterministic evidence serialization. No gold fields or labels.
    lines = []
    for dimension in sorted(values):
        value = values[dimension]
        source = sources.get(dimension, "")
        suffix = f" [source={source}]" if source else ""
        lines.append(f"{dimension}: {json.dumps(value, ensure_ascii=False)}{suffix}")
    for dimension in sorted(clarifications):
        lines.append(
            f"{dimension}: AMBIGUOUS; clarification required "
            f"({json.dumps(clarifications[dimension], ensure_ascii=False)})"
        )
    if not lines:
        lines.append("No applicable stored preference state was resolved.")
    return {
        "controller_version": "rq1-event-extractor-v0.8",
        "scope_status": resolved.get("classification", {}).get("status"),
        "scope_targets": resolved.get("classification", {}).get("targets", []),
        "evidence_text": "\n".join(lines),
        "active_event_count": resolved.get("active_event_count", 0),
        "needs_clarification": bool(resolution.get("needs_clarification", False)),
    }
