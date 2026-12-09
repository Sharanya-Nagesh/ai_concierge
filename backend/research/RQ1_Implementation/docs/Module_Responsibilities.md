- `event_extractor.py`: deterministic extraction of explicit preference events from user-authored utterances; unsupported/ambiguous language abstains.
# Module Responsibilities

- `lifecycle_manager.py`: lifecycle state transitions and active-event selection.
- `scope_classifier.py`: deterministic current-query target classification.
- `scoped_preference_resolver.py`: scoped applicability, specificity, replacement, clearing, temporary overrides and conflict handling.
- `integration.py`: adapter joining classifier, lifecycle-filtered events and resolver.
- Event extraction: planned, not yet implemented; fixtures are manually annotated.
