import csv
import json
import tempfile
import unittest
from pathlib import Path

from rq1_controller.trace_logger import RQ1TraceLogger


class TraceLoggerTests(unittest.TestCase):
    def test_ingestion_logs_event_without_raw_query(self):
        logger = RQ1TraceLogger("test-run")
        records = logger.log_ingestion(
            "I prefer concise answers.", source_turn=1,
            extraction={
                "ruleset_version": "extractor-v0.2",
                "events": [{"event_id": "e1", "dimension": "response_length",
                            "value": "brief", "operation": "SET",
                            "scope_kind": "GLOBAL", "evidence": "concise",
                            "rule_id": "LEN_BRIEF"}],
                "abstentions": [], "event_count": 1, "abstention_count": 0,
            },
        )
        self.assertEqual(records[0]["decision"], "event_extracted")
        self.assertNotIn("query_text", records[0])
        self.assertEqual(len(records[0]["input_sha256"]), 64)

    def test_abstention_is_logged_with_reason(self):
        logger = RQ1TraceLogger()
        records = logger.log_ingestion(
            "Maybe concise?", source_turn=2,
            extraction={"events": [], "abstentions": [{"evidence": "concise", "reason": "uncertain"}]},
        )
        self.assertEqual(records[0]["decision"], "abstained")
        self.assertEqual(records[0]["reason"], "uncertain")

    def test_lifecycle_transition_and_no_match_are_distinguished(self):
        logger = RQ1TraceLogger()
        changed = logger.log_boundary(
            {"boundary_type": "TASK_END", "task_id": "t1"},
            {"changed_events": [{"event_id": "e1", "lifecycle_status": "EXPIRED", "transition_reason": "TASK_END"}]},
        )
        no_change = logger.log_boundary(
            {"boundary_type": "TASK_END", "task_id": "t2"}, {"changed_events": []}
        )
        self.assertEqual(changed[0]["lifecycle_status"], "EXPIRED")
        self.assertEqual(no_change[0]["decision"], "no_matching_transition")

    def test_resolution_trace_is_captured(self):
        logger = RQ1TraceLogger()
        records = logger.log_resolution(
            "Explain coding.", source_turn=3,
            output={"classification": {"status": "MATCHED", "targets": ["coding"]},
                    "resolution": {"values": {"programming_language": "Python"},
                                   "trace": [{"dimension": "programming_language", "decision": "resolved", "event_id": "e1"}],
                                   "clarifications": {}}},
        )
        self.assertEqual(records[0]["stage"], "classification")
        self.assertEqual(records[1]["decision"], "resolved")

    def test_current_query_text_is_opt_in(self):
        logger = RQ1TraceLogger(include_query_text=True)
        records = logger.log_resolution(
            "Use prose.", source_turn=4,
            output={"classification": {}, "resolution": {"trace": [], "values": {}}},
        )
        self.assertEqual(records[0]["query_text"], "Use prose.")

    def test_jsonl_and_csv_exports(self):
        logger = RQ1TraceLogger("export-run")
        logger.log_ingestion("No examples.", source_turn=5,
                             extraction={"events": [], "abstentions": [], "event_count": 0, "abstention_count": 0})
        with tempfile.TemporaryDirectory() as tmp:
            jsonl = logger.write_jsonl(Path(tmp) / "nested" / "trace.jsonl")
            csv_path = logger.write_csv(Path(tmp) / "trace.csv")
            parsed = json.loads(jsonl.read_text(encoding="utf-8").splitlines()[0])
            self.assertEqual(parsed["run_id"], "export-run")
            with csv_path.open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["stage"], "extraction")

    def test_records_property_returns_copy(self):
        logger = RQ1TraceLogger()
        logger.log_ingestion("No examples.", source_turn=1,
                             extraction={"events": [], "abstentions": []})
        copied = logger.records
        copied[0]["decision"] = "tampered"
        self.assertNotEqual(logger.records[0]["decision"], "tampered")


if __name__ == "__main__":
    unittest.main()
