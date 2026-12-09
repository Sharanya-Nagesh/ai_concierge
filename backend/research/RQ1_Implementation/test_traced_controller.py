import tempfile
import unittest
from pathlib import Path

from traced_controller import RQ1TracedConversationController


class TraceIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.app = RQ1TracedConversationController(run_id="trace-test")

    def test_ingestion_and_resolution_are_traced(self):
        extraction = self.app.ingest_user_turn("I prefer concise answers.", source_turn=1)
        self.assertEqual(extraction["event_count"], 1)
        output = self.app.resolve("What is an API?", source_turn=2)
        stages = {r["stage"] for r in self.app.trace_records}
        self.assertIn("extraction", stages)
        self.assertIn("classification", stages)
        self.assertIn("resolution", stages)
        self.assertNotIn("query_text", self.app.trace_records[0])

    def test_raw_query_is_opt_in(self):
        app = RQ1TracedConversationController(include_query_text=True)
        app.ingest_user_turn("I prefer concise answers.", source_turn=1)
        self.assertEqual(app.trace_records[0]["query_text"], "I prefer concise answers.")

    def test_exports_jsonl_and_csv(self):
        self.app.ingest_user_turn("I prefer concise answers.", source_turn=1)
        with tempfile.TemporaryDirectory() as d:
            paths = self.app.export(d)
            self.assertTrue(paths["jsonl"].exists())
            self.assertTrue(paths["csv"].exists())
            self.assertGreater(paths["jsonl"].stat().st_size, 0)
            self.assertGreater(paths["csv"].stat().st_size, 0)

    def test_boundary_trace_is_emitted(self):
        self.app.ingest_user_turn("For this task, use simple language.", source_turn=1,
                                  lifecycle_context={"lifecycle_id": "task-1"})
        result = self.app.apply_boundary({"boundary_type": "TASK_END", "boundary_id": "task-1"})
        self.assertIn("lifecycle", {r["stage"] for r in self.app.trace_records})


if __name__ == "__main__":
    unittest.main()
