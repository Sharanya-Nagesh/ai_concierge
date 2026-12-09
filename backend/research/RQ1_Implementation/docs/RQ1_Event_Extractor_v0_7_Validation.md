# RQ1 Event Extractor v0.7 Validation

## Test result
- Command: `python -m unittest discover -s src/rq1_controller/tests -v`
- Result: **129 tests passed, 0 failures, 0 errors**
- Scope: full current RQ1 implementation test suite, including extraction, controller integration, scope classification, lifecycle, resolver, trace, and v0.7 focused regressions.

## Focused v0.7 cases
1. Concise answers produce one `detail_level=concise` event.
2. Concise + detailed answers abstain as a same-dimension conflict.
3. "I don't want examples" produces `include_example=no`.
4. Detailed technical explanations produce only `technical_detail=detailed`.
5. Standalone detailed explanations remain `detail_level=detailed`.
6. Ruleset version is `rq1-event-extractor-v0.7`.

## Test maintenance note
Legacy assertions were updated where they contradicted the v0.6+ specification. In particular, `concise answers` now maps to `detail_level=concise`, rather than the earlier response-length mapping. These are specification-alignment updates, not removal of regression coverage.

## Limitations
A passing unit suite establishes consistency with the encoded tests, not broad natural-language accuracy. The 30-case ST/UP/CF audit and the planned 70-case paired experiment remain separate evaluation tasks. The original dataset and gold workbook were not modified by this patch.
