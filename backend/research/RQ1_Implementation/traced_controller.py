"""Trace-enabled facade for the existing RQ1 conversation controller."""
from __future__ import annotations
from pathlib import Path
from typing import Any, Mapping, Optional

from rq1_controller.conversation_controller import RQ1ConversationController
from rq1_controller.trace_logger import RQ1TraceLogger


class RQ1TracedConversationController:
    """Compose the existing controller and trace logger without changing either."""
    def __init__(self, run_id: str = "rq1-run", *, include_query_text: bool = False):
        self.controller = RQ1ConversationController()
        self.logger = RQ1TraceLogger(run_id, include_query_text=include_query_text)

    def ingest_user_turn(self, text: str, *, source_turn: int,
                         lifecycle_context: Optional[Mapping[str, Any]] = None):
        extraction = self.controller.ingest_user_turn(
            text, source_turn=source_turn, lifecycle_context=lifecycle_context
        )
        self.logger.log_ingestion(text, source_turn=source_turn, extraction=extraction)
        return extraction

    def apply_boundary(self, boundary: Mapping[str, Any]):
        result = self.controller.apply_boundary(boundary)
        self.logger.log_boundary(boundary, result)
        return result

    def resolve(self, query: str, *, source_turn: Optional[int] = None,
                lifecycle_context: Optional[Mapping[str, Any]] = None):
        output = self.controller.resolve(query, lifecycle_context=lifecycle_context)
        self.logger.log_resolution(query, source_turn=source_turn, output=output)
        return output

    def export(self, directory: str | Path, *, stem: str = "rq1_trace"):
        directory = Path(directory)
        return {
            "jsonl": self.logger.write_jsonl(directory / f"{stem}.jsonl"),
            "csv": self.logger.write_csv(directory / f"{stem}.csv"),
        }

    def event_history(self):
        return self.controller.event_history()

    @property
    def trace_records(self):
        return self.logger.records
