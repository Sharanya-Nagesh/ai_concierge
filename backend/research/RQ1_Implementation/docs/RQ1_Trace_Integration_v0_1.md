# RQ1 Trace Integration v0.1

## Purpose
Compose the existing stateful conversation controller and trace logger through a thin facade. No changes are made to the extractor, lifecycle manager, classifier, resolver, or logger.

## Trace coverage
- User-turn extraction events and abstentions.
- Explicit lifecycle boundary transitions.
- Query scope classification.
- Resolver trace decisions and clarification requirements.
- JSONL and CSV export.

## Privacy default
Raw query text is excluded. A SHA-256 input fingerprint is recorded. Raw text capture is opt-in and intended only for controlled debugging.

## Limitation
This is observability integration, not an evaluation of automatic extraction accuracy or evidence that the proposed controller outperforms the retrieval baseline.
