# Event Extraction Specification v0.3

## Purpose
Address concrete ST/UP/CF audit mismatches without changing the source dataset or gold labels.

## Dimension mapping additions
- `detail_level`: detailed; `response_length`: concise / brief / short.
- `step_format`: bullet points when explicitly tied to listing steps.
- `language_complexity`: avoid unnecessary jargon → plain_language.
- `code_explanation_order`: explanations before code.
- `explanation_order`: intuition first.
- `unit_preference`: metric.
- `addressing_style`: use first name / do not use name.
- `solution_style`: hints first / complete solution.
- `explanation_style`: analogies / precise technical.
- `knowledge_level`: beginner / intermediate.
- `example_domain`: education / business / finance / healthcare.

## Conservative boundaries
1. A cue must support an explicit preference. The extractor must not infer an enduring preference from a task query.
2. Domain terms such as healthcare and finance must not be confused with `include_example`.
3. `comparison_format` and `step_format` remain distinct dimensions.
4. `detail_level` and `response_length` remain distinct dimensions.
5. CF histories can contain two valid events. The extractor records both; conflict handling belongs to the resolver and must not silently choose the later event unless the scenario is an explicit replacement.
6. Do not pass expected labels or evaluation-only columns into extraction.

## Validation
Ten focused unit tests cover representative additions. This is not a complete re-run of all 30 cases.
