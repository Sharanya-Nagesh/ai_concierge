import unittest

from rq1_controller.conversation_controller import RQ1ConversationController


class ConversationControllerTests(unittest.TestCase):
    def setUp(self):
        self.controller = RQ1ConversationController()

    def test_global_preference_extracts_and_resolves(self):
        result = self.controller.ingest_user_turn(
            "I prefer concise answers.", source_turn=1
        )
        self.assertEqual(result["event_count"], 1)
        resolved = self.controller.resolve("Explain photosynthesis.")
        self.assertEqual(resolved["resolution"]["values"]["detail_level"], "concise")

    def test_topic_replacement_inherits_scope_and_resolves_new_value(self):
        self.controller.ingest_user_turn("For coding, use Python.", source_turn=1)
        replacement = self.controller.ingest_user_turn(
            "Use Java instead of Python.", source_turn=2
        )
        event = replacement["events"][0]
        self.assertEqual(event["operation"], "REPLACE")
        self.assertEqual((event["scope_kind"], event["scope_target"]), ("TOPIC", "coding"))
        resolved = self.controller.resolve("Show a function to validate an email in a browser.")
        self.assertEqual(resolved["resolution"]["values"]["programming_language"], "Java")

    def test_task_override_expires_at_matching_boundary(self):
        self.controller.ingest_user_turn(
            "I prefer detailed answers.", source_turn=1
        )
        self.controller.ingest_user_turn(
            "For this task, use simple language.", source_turn=2,
            lifecycle_context={"task_id": "task-42"},
        )
        active = self.controller.resolve(
            "Explain database indexing.",
            lifecycle_context={"lifecycle_id": "task-42"},
        )
        self.assertEqual(active["resolution"]["values"]["language_complexity"], "simple")
        self.controller.apply_boundary({"boundary_type": "TASK_END", "task_id": "task-42"})
        history = self.controller.event_history()
        temporary = next(e for e in history if e["scope_kind"] == "TASK")
        self.assertEqual(temporary["lifecycle_status"], "EXPIRED")

    def test_unmatched_task_boundary_does_not_expire_event(self):
        self.controller.ingest_user_turn(
            "For this task, use simple language.", source_turn=1,
            lifecycle_context={"task_id": "task-42"},
        )
        self.controller.apply_boundary({"boundary_type": "TASK_END", "task_id": "other-task"})
        self.assertEqual(self.controller.event_history()[0]["lifecycle_status"], "ACTIVE")

    def test_extraction_abstention_does_not_create_event(self):
        result = self.controller.ingest_user_turn(
            "The answer should be concise.", source_turn=1
        )
        self.assertEqual(result["event_count"], 0)
        self.assertEqual(len(self.controller.event_history()), 0)


if __name__ == "__main__":
    unittest.main()
