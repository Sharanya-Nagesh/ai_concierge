import unittest

from rq1_controller.conversation_controller import RQ1ConversationController
from rq1_controller.trace_logger import RQ1TraceLogger


class TraceLoggerPipelineTests(unittest.TestCase):
    def test_trace_captures_actual_extraction_resolution_and_lifecycle(self):
        controller = RQ1ConversationController()
        logger = RQ1TraceLogger("trace-integration-test")

        user_text = "I prefer concise answers."
        extraction = controller.ingest_user_turn(user_text, source_turn=1)
        logger.log_ingestion(user_text, source_turn=1, extraction=extraction)

        query = "Explain photosynthesis."
        output = controller.resolve(query)
        logger.log_resolution(query, source_turn=2, output=output)

        boundary = {"boundary_type": "TASK_END", "task_id": "unrelated-task"}
        boundary_result = controller.apply_boundary(boundary)
        logger.log_boundary(boundary, boundary_result)

        records = logger.records
        self.assertTrue(any(r["decision"] == "event_extracted" for r in records))
        self.assertTrue(any(r["decision"] == "resolved" for r in records))
        self.assertTrue(any(r["decision"] == "no_matching_transition" for r in records))
        self.assertEqual(output["resolution"]["values"]["detail_level"], "concise")


if __name__ == "__main__":
    unittest.main()
