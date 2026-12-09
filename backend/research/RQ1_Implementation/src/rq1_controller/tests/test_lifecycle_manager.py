import unittest
from rq1_controller.lifecycle_manager import LifecycleManager, LifecycleStatus

def ev(event_id="e1", scope="SESSION", lifecycle_id="S1", expires_after="SESSION_END",
       dimension="response_length", value="concise", status="ACTIVE", expires_at=None):
    return {
        "event_id": event_id, "dimension": dimension, "value": value,
        "scope_kind": scope, "lifecycle_id": lifecycle_id,
        "expires_after": expires_after, "lifecycle_status": status,
        "expires_at": expires_at, "evidence": "temporary instruction"
    }

class TestLifecycleManager(unittest.TestCase):
    def test_session_end_expires_matching_session_only(self):
        m=LifecycleManager([ev("a","SESSION","S1"), ev("b","SESSION","S2")])
        changed=m.apply_boundary({"boundary_type":"SESSION_END","session_id":"S1"})
        self.assertEqual([x["event_id"] for x in changed],["a"])
        self.assertEqual(m.event_history()[0]["lifecycle_status"],"EXPIRED")
        self.assertEqual(m.event_history()[1]["lifecycle_status"],"ACTIVE")

    def test_task_end_restores_underlying_stable_preference(self):
        m=LifecycleManager([
            {"event_id":"stable","dimension":"response_length","value":"detailed","scope_kind":"GLOBAL"},
            ev("temp","TASK","T1","TASK_END",value="concise")
        ])
        m.apply_boundary({"boundary_type":"TASK_END","task_id":"T1"})
        active=m.effective_events("response_length")
        self.assertEqual([x["value"] for x in active],["detailed"])
        self.assertEqual(len(m.event_history()),2)

    def test_answer_completion_consumes_this_answer(self):
        m=LifecycleManager([ev(scope="THIS_ANSWER", lifecycle_id="A1", expires_after="ANSWER_COMPLETED")])
        m.apply_boundary({"boundary_type":"ANSWER_COMPLETED","answer_id":"A1"})
        self.assertEqual(m.event_history()[0]["lifecycle_status"],"CONSUMED")

    def test_next_question_consumed_after_eligible_answer(self):
        m=LifecycleManager([ev(scope="NEXT_QUESTION", lifecycle_id="Q2", expires_after="NEXT_QUESTION_ANSWERED")])
        m.apply_boundary({"boundary_type":"NEXT_QUESTION_ANSWERED","turn_id":"Q2"})
        self.assertEqual(m.event_history()[0]["lifecycle_status"],"CONSUMED")

    def test_day_end_requires_date_and_timezone(self):
        m=LifecycleManager([ev(scope="TODAY", lifecycle_id=None, expires_after="DAY_END", expires_at="2026-12-08T23:59:59+05:30")])
        with self.assertRaises(ValueError):
            m.apply_boundary({"boundary_type":"DAY_END","date":"2026-12-08"})
        m.apply_boundary({"boundary_type":"DAY_END","date":"2026-12-08","timezone":"Asia/Kolkata"})
        self.assertEqual(m.event_history()[0]["lifecycle_status"],"EXPIRED")

    def test_artifact_closed_expires_matching_artifact(self):
        m=LifecycleManager([ev(scope="DRAFT",lifecycle_id="draft-1",expires_after="ARTIFACT_CLOSED")])
        m.apply_boundary({"boundary_type":"ARTIFACT_CLOSED","artifact_id":"draft-1"})
        self.assertEqual(m.event_history()[0]["lifecycle_status"],"EXPIRED")

    def test_unknown_boundary_does_not_expire(self):
        m=LifecycleManager([ev("u","SESSION","S1")])
        m.mark_unknown_temporary("u","Vague 'for now' instruction")
        self.assertEqual(m.event_history()[0]["lifecycle_status"],"UNKNOWN")
        self.assertEqual(m.effective_events(),[])

    def test_no_automatic_expiry_from_turn_count(self):
        m=LifecycleManager([ev()])
        # Merely querying effective state does not expire anything.
        m.effective_events()
        self.assertEqual(m.event_history()[0]["lifecycle_status"],"ACTIVE")

    def test_test_harness_marker_requires_test_harness_source(self):
        m=LifecycleManager([ev()])
        with self.assertRaises(ValueError):
            m.apply_boundary({"boundary_type":"TEST_HARNESS_EXPIRE_CURRENT_TEMPORARY_SCOPE","source":"production"})
        m.apply_boundary({"boundary_type":"TEST_HARNESS_EXPIRE_CURRENT_TEMPORARY_SCOPE","source":"test_harness"})
        self.assertEqual(m.event_history()[0]["lifecycle_status"],"EXPIRED")

    def test_expired_event_preserved_in_history_but_not_effective(self):
        m=LifecycleManager([ev()])
        m.apply_boundary({"boundary_type":"SESSION_END","session_id":"S1"})
        self.assertEqual(len(m.event_history()),1)
        self.assertEqual(m.effective_events(),[])

    def test_duplicate_event_id_rejected(self):
        m=LifecycleManager([ev()])
        with self.assertRaises(ValueError):
            m.add_event(ev())

    def test_boundary_for_wrong_lifecycle_does_not_expire(self):
        m=LifecycleManager([ev()])
        m.apply_boundary({"boundary_type":"SESSION_END","session_id":"S2"})
        self.assertEqual(m.event_history()[0]["lifecycle_status"],"ACTIVE")

    def test_day_end_does_not_expire_other_date(self):
        m=LifecycleManager([ev(scope="TODAY", lifecycle_id=None, expires_after="DAY_END", expires_at="2026-12-08T23:59:59+05:30")])
        m.apply_boundary({"boundary_type":"DAY_END","date":"2026-12-07","timezone":"Asia/Kolkata"})
        self.assertEqual(m.event_history()[0]["lifecycle_status"],"ACTIVE")

    def test_trace_records_boundary_and_transition(self):
        m=LifecycleManager([ev()])
        m.apply_boundary({"boundary_type":"SESSION_END","session_id":"S1"})
        trace=m.trace_log()
        self.assertEqual(trace[-1]["to"],"EXPIRED")
        self.assertEqual(trace[-1]["boundary_type"],"SESSION_END")

if __name__ == "__main__":
    unittest.main()
