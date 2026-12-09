import unittest
from rq1_controller.scoped_preference_resolver import ScopedPreferenceResolver


class ResolverTests(unittest.TestCase):
    def setUp(self):
        self.resolver = ScopedPreferenceResolver()
        self.matched = {"status": "MATCHED", "targets": ["frontend", "coding"]}

    def ev(self, event_id, value, **kwargs):
        base = {
            "event_id": event_id, "dimension": "programming_language", "value": value,
            "scope_kind": "GLOBAL", "scope_target": "", "operation": "SET",
            "event_order": 1, "lifecycle_status": "ACTIVE",
        }
        base.update(kwargs)
        return base

    def test_global_preference_applies(self):
        r = self.resolver.resolve([self.ev("e1", "Python")], self.matched)
        self.assertEqual(r.values["programming_language"], "Python")

    def test_child_scope_beats_parent_and_global(self):
        events = [
            self.ev("g", "Java", event_order=1),
            self.ev("p", "JavaScript", scope_kind="TOPIC", scope_target="coding", event_order=2),
            self.ev("c", "TypeScript", scope_kind="TOPIC", scope_target="frontend", event_order=3),
        ]
        r = self.resolver.resolve(events, self.matched)
        self.assertEqual(r.values["programming_language"], "TypeScript")
        self.assertEqual(r.sources["programming_language"], "c")

    def test_replace_only_replaces_same_scope(self):
        events = [
            self.ev("global", "Java", event_order=1),
            self.ev("old", "Python", scope_kind="TOPIC", scope_target="frontend", event_order=2),
            self.ev("replace", "TypeScript", scope_kind="TOPIC", scope_target="frontend", operation="REPLACE", event_order=3),
        ]
        r = self.resolver.resolve(events, self.matched)
        self.assertEqual(r.values["programming_language"], "TypeScript")
        self.assertEqual(r.sources["programming_language"], "replace")

    def test_clear_only_clears_matching_scope_and_falls_back_global(self):
        events = [
            self.ev("global", "Java", event_order=1),
            self.ev("local", "Python", scope_kind="TOPIC", scope_target="frontend", event_order=2),
            self.ev("clear", None, scope_kind="TOPIC", scope_target="frontend", operation="CLEAR", event_order=3),
        ]
        r = self.resolver.resolve(events, self.matched)
        self.assertEqual(r.values["programming_language"], "Java")

    def test_temporary_override_requires_same_lifecycle(self):
        event = self.ev("temp", "Rust", operation="TEMPORARY_OVERRIDE", lifecycle_id="task-7")
        r_bad = self.resolver.resolve([self.ev("stable", "Python"), event], self.matched, {"lifecycle_id": "task-8"})
        r_good = self.resolver.resolve([self.ev("stable", "Python"), event], self.matched, {"lifecycle_id": "task-7"})
        self.assertEqual(r_bad.values["programming_language"], "Python")
        self.assertEqual(r_good.values["programming_language"], "Rust")

    def test_temporary_override_does_not_destroy_stable_event(self):
        stable = self.ev("stable", "Python")
        temp = self.ev("temp", "Rust", operation="TEMPORARY_OVERRIDE", lifecycle_id="task-7", event_order=2)
        during = self.resolver.resolve([stable, temp], self.matched, {"lifecycle_id": "task-7"})
        after = self.resolver.resolve([stable, temp], self.matched, {"lifecycle_id": "task-8"})
        self.assertEqual(during.values["programming_language"], "Rust")
        self.assertEqual(after.values["programming_language"], "Python")

    def test_temporary_override_wins_at_same_scope_rank_only(self):
        stable_specific = self.ev("specific", "TypeScript", scope_kind="TOPIC", scope_target="frontend")
        temp_global = self.ev("temp_global", "Rust", operation="TEMPORARY_OVERRIDE", lifecycle_id="task-7", event_order=2)
        r = self.resolver.resolve([stable_specific, temp_global], self.matched, {"lifecycle_id": "task-7"})
        self.assertEqual(r.values["programming_language"], "TypeScript")

    def test_equal_rank_conflict_requires_clarification(self):
        events = [
            self.ev("a", "Python", scope_kind="TOPIC", scope_target="frontend"),
            self.ev("b", "TypeScript", scope_kind="TOPIC", scope_target="frontend", event_order=2),
        ]
        r = self.resolver.resolve(events, self.matched)
        self.assertTrue(r.needs_clarification)
        self.assertEqual(set(r.clarifications["programming_language"]), {"Python", "TypeScript"})

    def test_same_value_at_equal_rank_is_not_conflict(self):
        events = [
            self.ev("a", "Python", scope_kind="TOPIC", scope_target="frontend"),
            self.ev("b", "Python", scope_kind="TOPIC", scope_target="frontend", event_order=2),
        ]
        r = self.resolver.resolve(events, self.matched)
        self.assertFalse(r.needs_clarification)
        self.assertEqual(r.values["programming_language"], "Python")

    def test_unknown_target_blocks_scoped_but_keeps_global(self):
        events = [
            self.ev("g", "Python"),
            self.ev("s", "Rust", scope_kind="TOPIC", scope_target="frontend", event_order=2),
        ]
        r = self.resolver.resolve(events, {"status": "UNKNOWN", "targets": []})
        self.assertEqual(r.values["programming_language"], "Python")
        self.assertIn("s", r.excluded_event_ids)

    def test_other_uses_general_fallback_only(self):
        events = [
            self.ev("g", "Python"),
            self.ev("general", "Java", scope_kind="TOPIC", scope_target="general", event_order=2),
            self.ev("nlp", "Rust", scope_kind="TOPIC", scope_target="nlp", event_order=3),
        ]
        r = self.resolver.resolve(events, {"status": "OTHER", "targets": []})
        self.assertEqual(r.values["programming_language"], "Java")
        self.assertIn("nlp", r.excluded_event_ids)

    def test_current_query_constraint_overrides_memory(self):
        events = [self.ev("memory", "numbered_list")]
        classification = {
            "status": "MATCHED", "targets": ["explicit_prose"],
            "current_constraints": {"format": "prose"},
        }
        r = self.resolver.resolve(events, classification)
        self.assertEqual(r.values["format"], "prose")
        self.assertEqual(r.sources["format"], "CURRENT_QUERY")

    def test_non_active_events_are_excluded(self):
        event = self.ev("expired", "Rust", lifecycle_status="EXPIRED")
        r = self.resolver.resolve([event], self.matched)
        self.assertNotIn("programming_language", r.values)
        self.assertIn("expired", r.excluded_event_ids)


if __name__ == "__main__":
    unittest.main()
