# RQ1 Event-to-Resolution Pipeline v0.1

## Purpose

`RQ1ConversationController` orchestrates the already-separated deterministic
modules: event extraction, lifecycle management, scope classification and
scoped preference resolution.

## API

```python
controller = RQ1ConversationController()
controller.ingest_user_turn(
    "For coding, use Python.", source_turn=1
)
controller.ingest_user_turn(
    "Use Java instead of Python.", source_turn=2
)
result = controller.resolve("Write a function to reverse a string.")
```

For temporary scopes, supply lifecycle identifiers when extracting and when
resolving, then signal the actual boundary explicitly:

```python
controller.ingest_user_turn(
    "For this task, use simple language.",
    source_turn=3,
    lifecycle_context={"task_id": "task-42"},
)
controller.resolve(
    "Explain database indexing.",
    lifecycle_context={"lifecycle_id": "task-42"},
)
controller.apply_boundary({
    "boundary_type": "TASK_END", "task_id": "task-42"
})
```

## Data and evaluation separation

The controller accepts user-authored text and runtime lifecycle context only.
It has no API for expected values, gold labels, case IDs or evaluation outcomes.
Gold annotations remain in the evaluator and must not be imported by this
runtime path.

## Limitations

- Extraction is deterministic and lexical; unsupported or ambiguous language
  is intentionally not inferred.
- Scope inheritance for replacements depends on prior active events.
- The existing scope classifier ontology is pilot-specific; this does not
  establish open-domain or multilingual generalization.
- The existing 40-case TM/SC acceptance fixtures are manually annotated and
  do not measure automatic extraction accuracy on the 70-row source dataset.
- Lifecycle boundaries must be supplied explicitly by the caller.
