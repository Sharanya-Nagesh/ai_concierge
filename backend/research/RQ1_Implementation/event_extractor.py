"""Deterministic, conservative preference-event extraction for the RQ1 pilot.

Only explicit first-person/user instructions are extracted. This module does
not infer preferences from assistant text, evaluation labels, or conversation
outcomes. Unsupported/ambiguous language is returned as abstention evidence.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
import hashlib
import re
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

RULESET_VERSION = "rq1-event-extractor-v0.8"


@dataclass(frozen=True)
class ExtractionCandidate:
    dimension: str
    value: Any
    operation: str
    scope_kind: str
    scope_target: Optional[str]
    expires_after: Optional[str]
    lifecycle_id: Optional[str]
    evidence: str
    start: int
    end: int
    rule_id: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# Ordered, deliberately narrow patterns. A match requires a preference cue
# (prefer / always / use / answer / keep / don't / avoid / include / exclude).
_VALUE_RULES: Sequence[Tuple[str, str, Any, str]] = (
    ("response_length", r"\bconcise\s+answers?\s+in\s+general\b", "concise", "LEN_CONCISE_GENERAL_ANSWERS"),
    ("detail_level", r"\bconcise(?=\s+answers?\b)", "concise", "DETAIL_CONCISE_ANSWERS"),
    ("detail_level", r"\bdetailed(?=\s+answers?\b)", "detailed", "DETAIL_DETAILED_ANSWERS"),
    ("detail_level", r"\b(?:detailed|in[- ]depth|comprehensive)\b", "detailed", "DETAIL_DETAILED"),
    ("response_length", r"\bunder\s+(\d+)\s+words?\b", "word_limit", "LEN_WORD_LIMIT"),
    ("response_length", r"\bconcise\b", "concise", "LEN_CONCISE"),
    ("response_length", r"\b(?:brief|short)\b", "brief", "LEN_BRIEF"),
    ("response_length", r"\bexplain fully\b|\ball relevant details\b", "full_explanation", "LEN_FULL"),
    ("programming_language", r"\bpython\b", "Python", "LANG_PYTHON"),
    ("programming_language", r"\bjava\b", "Java", "LANG_JAVA"),
    ("programming_language", r"\bjavascript\b", "JavaScript", "LANG_JS"),
    ("programming_language", r"\btypescript\b", "TypeScript", "LANG_TS"),
    ("programming_language", r"\bc\+\+\b", "C++", "LANG_CPP"),
    ("programming_language", r"\bc\#\b", "C#", "LANG_CSHARP"),
    ("response_language", r"\benglish\b", "English", "RESP_EN"),
    ("response_language", r"\bhindi\b", "Hindi", "RESP_HI"),
    ("response_language", r"\bkannada\b", "Kannada", "RESP_KN"),
    ("response_language", r"\bsanskrit\b", "Sanskrit", "RESP_SA"),
    ("tone", r"\bformal\b", "formal", "TONE_FORMAL"),
    ("tone", r"\binformal(?:ly)?\b", "informal", "TONE_INFORMAL"),
    ("tone", r"\bcasual\b", "casual", "TONE_CASUAL"),
    ("tone", r"\bfriendly\b", "friendly", "TONE_FRIENDLY"),
    ("tone", r"\bprofessional\b", "professional", "TONE_PRO"),
    ("comparison_format", r"\btables?\b", "table", "CMP_TABLE"),
    ("comparison_format", r"\bavoid tables?\b|\bno tables?\b", "no_table", "CMP_NO_TABLE"),
    ("format", r"\bbullet points?\b|\bbullets?\b|\bbullet lists?\b", "bullet_list", "FMT_BULLETS"),
    ("format", r"\bsimple prose\b|\bprose\b", "prose", "FMT_PROSE"),
    ("format", r"\bnumbered lists?\b|\bnumbered steps\b", "numbered_list", "FMT_NUMBERED"),
    ("format", r"\bshort paragraphs?\b", "short_paragraphs", "FMT_SHORT_PARAGRAPHS"),
    ("format", r"\bbullet(?:ed)? lists?\b", "bullet_list", "FMT_BULLET"),
    ("language_complexity", r"\bsimple language\b|\beasy language\b", "simple", "COMPLEX_SIMPLE"),
    ("language_complexity", r"\btechnical language\b|\btechnical terminology\b|\bhighly technical language\b", "technical", "COMPLEX_TECH"),
    ("explanation_style", r"\bstep[- ]by[- ]step\b", "step_by_step", "EXPLAIN_STEPS"),
    ("explanation_style", r"\bconceptual(?:ly)?\b", "conceptual", "EXPLAIN_CONCEPT"),
    ("step_format", r"\bbullet points?\b|\bbullet lists?\b", "bullet_points", "STEP_BULLETS"),
    ("format", r"\bshort paragraphs?\b", "short_paragraphs", "FMT_SHORT_PARAGRAPHS"),
    ("addressing_style", r"\b(?:do not|don't|never)\s+(?:use|call me by)\s+(?:my\s+)?(?:name|first name)\b", "do_not_use_name", "ADDR_NO_NAME"),
    ("addressing_style", r"\bcall me by my (?:first )?name\b", "use_first_name", "ADDR_USE_NAME"),
    ("solution_style", r"\bcomplete solution(?:s)?\b|\bcomplete answer(?:s)?\b", "complete_solution", "SOLUTION_COMPLETE"),
    ("solution_style", r"\bhints? first\b|\bgive hints? before (?:revealing|showing) solutions?\b", "hints_first", "SOLUTION_HINTS"),
    ("solution_style", r"\bcomplete solution(?:s)?\b|\bcomplete answers?\b", "complete_solution", "SOLUTION_COMPLETE"),
    ("explanation_style", r"\bprecise technical(?: explanations?)?\b|\btechnical explanations\b", "precise_technical", "EXPLAIN_PRECISE"),
    ("explanation_style", r"\bsimple analogies\b|\buse analogies\b", "analogies", "EXPLAIN_ANALOGY"),
    ("knowledge_level", r"\bintermediate\b|\bknow the fundamentals\b", "intermediate", "KNOW_INTERMEDIATE"),
    ("knowledge_level", r"\bbeginner\b", "beginner", "KNOW_BEGINNER"),
    ("knowledge_level", r"\bknow the fundamentals\b|\bintermediate\b", "intermediate", "KNOW_INTERMEDIATE"),
    ("example_domain", r"\bhealthcare\b", "healthcare", "EXDOMAIN_HEALTH"),
    ("example_domain", r"\bfinance\b", "finance", "EXDOMAIN_FINANCE"),
    ("example_domain", r"\beducation\b", "education", "EXDOMAIN_EDUCATION"),
    ("example_domain", r"\bbusiness\b", "business", "EXDOMAIN_BUSINESS"),
    ("comparison_format", r"\bavoid tables?\b|\bno tables?\b", "no_table", "CMP_NO_TABLE"),
    ("unit_preference", r"\bmetric units?\b", "metric", "UNIT_METRIC"),
    ("explanation_order", r"\bintuition first\b", "intuition_first", "ORDER_INTUITION"),
    ("code_explanation_order", r"\bexplanations? before code\b", "explanation_before_code", "ORDER_EXPLAIN_CODE"),
    ("language_complexity", r"\bavoid unnecessary jargon\b|\bwithout jargon\b", "plain_language", "COMPLEX_NO_JARGON"),
    ("detail_level", r"\bshort explanations?\b", "concise", "DETAIL_SHORT"),
    ("technical_detail", r"\bdetailed technical explanations?\b", "detailed", "TECH_DETAIL"),
    ("technical_detail", r"\bconcise technical explanations?\b", "concise", "TECH_CONCISE"),
    ("technical_detail", r"\bdetailed technical explanations?\b", "detailed", "TECH_DETAIL"),
    ("unit_preference", r"\bcelsius\b|\bcentigrade\b", "Celsius", "UNIT_C"),
    ("unit_preference", r"\bfahrenheit\b", "Fahrenheit", "UNIT_F"),
    ("unit_preference", r"\bkilomet(?:er|re)s?\b|\bkm\b", "kilometres", "UNIT_KM"),
    ("unit_preference", r"\bmiles?\b", "miles", "UNIT_MI"),
    ("include_example", r"\bexamples?\b", "yes", "INCLUDE_EXAMPLE"),
    ("include_limitations", r"\blimitations?\b", "yes", "INCLUDE_LIMITATIONS"),
    ("include_complexity", r"\bcomplexity\b|\btime and space complexity\b", "yes", "INCLUDE_COMPLEXITY"),
    ("include_transliteration", r"\btransliteration\b", "yes", "INCLUDE_TRANSLITERATION"),
)

_PREF_CUE = re.compile(
    r"\b(?:i\s+prefer|i\s+like|i\s+want|please\s+use|use|always\s+use|"
    r"keep|make|change (?:that|it) to|replace (?:that|it) with|i\s+don't want|i\s+do not want|don't want|do not want|answer(?:\s+me)?\s+in|respond\s+in|write\s+in|"
    r"explain\s+in|give(?:\s+me)?|assume|avoid|from\s+now\s+on|when\s+teaching\s+me|when\s+listing\s+steps|for\s+technical\s+topics|avoid\s+unnecessary\s+jargon|later|prefer|show|include|address\s+me|call\s+me\s+by|stop\s+using|no\s+longer)\b",
    re.IGNORECASE,
)
_NEGATIVE_CUE = re.compile(r"\b(?:don’t|don't|do not|never|avoid|without|exclude|no|don’t want|don't want|do not want)\b", re.I)
_CLEAR_CUE = re.compile(r"\b(?:forget|clear|remove|stop applying|don't remember)\b", re.I)
_REPLACE_CUE = re.compile(r"\b(?:instead|rather than|change (?:that|it) to|replace (?:that|it) with)\b", re.I)
_TEMP_CUE = re.compile(r"\b(?:for this answer|in this answer|for this task|for this exercise|for this session|for today|for this draft|for this comparison|for the next question)\b", re.I)
_SCOPE_PATTERNS = (
    ("frontend", re.compile(r"\b(?:for|when discussing|in)\s+(?:the\s+)?frontend\b", re.I)),
    ("database", re.compile(r"\b(?:for|when discussing|in)\s+(?:the\s+)?databases?\b", re.I)),
    ("coding", re.compile(r"\b(?:for|when discussing|in)\s+(?:future\s+)?coding(?:\s+questions?)?\b", re.I)),
    ("nlp", re.compile(r"\b(?:for|when discussing|in)\s+(?:the\s+)?nlp\b", re.I)),
    ("sanskrit", re.compile(r"\b(?:for|when discussing|in)\s+sanskrit\b", re.I)),
    ("general_programming", re.compile(r"\b(?:for|when discussing|in)\s+general programming\b", re.I)),
)
_TEMP_SCOPE = {
    "for this answer": ("ANSWER", "answer_id", "ANSWER_COMPLETED"),
    "in this answer": ("ANSWER", "answer_id", "ANSWER_COMPLETED"),
    "for this task": ("TASK", "task_id", "TASK_END"),
    "for this exercise": ("EXERCISE", "task_id", "TASK_END"),
    "for this session": ("SESSION", "session_id", "SESSION_END"),
    "for today": ("TODAY", "date", "DAY_END"),
    "for this draft": ("DRAFT", "artifact_id", "ARTIFACT_CLOSED"),
    "for this comparison": ("COMPARISON", "artifact_id", "ARTIFACT_CLOSED"),
    "for the next question": ("NEXT_QUESTION", "turn_id", "NEXT_QUESTION_ANSWERED"),
}


class PreferenceEventExtractor:
    """Extract explicit preference instructions from one user-authored turn."""

    def extract(
        self,
        text: str,
        *,
        source_turn: Optional[int] = None,
        event_order_start: int = 1,
        lifecycle_context: Optional[Mapping[str, Any]] = None,
        prior_events: Optional[Sequence[Mapping[str, Any]]] = None,
    ) -> Dict[str, Any]:
        if not isinstance(text, str) or not text.strip():
            return self._result([], [], "empty_or_non_text_input")
        context = dict(lifecycle_context or {})
        candidates: List[ExtractionCandidate] = []
        abstentions: List[Dict[str, Any]] = []
        lower = text.lower()

        # Segment on sentence boundaries to avoid combining unrelated clauses.
        for sentence_match in re.finditer(r"[^.!?\n]+(?:[.!?]|$)", text):
            sentence = sentence_match.group(0).strip()
            if not sentence:
                continue
            offset = sentence_match.start() + len(sentence_match.group(0)) - len(sentence_match.group(0).lstrip())
            cue = _PREF_CUE.search(sentence)
            clear = _CLEAR_CUE.search(sentence)
            matched_values = []
            for dimension, pattern, value, rule_id in _VALUE_RULES:
                for match in re.finditer(pattern, sentence, re.I):
                    resolved_value = value
                    if rule_id == "LEN_WORD_LIMIT":
                        number = re.search(r"\d+", match.group(0))
                        resolved_value = f"under_{number.group(0)}_words" if number else value
                    if dimension.startswith("include_"):
                        prefix = sentence[max(0, match.start() - 48):match.start()]
                        if _NEGATIVE_CUE.search(prefix):
                            resolved_value = "no"
                    matched_values.append((dimension, resolved_value, rule_id, match))
            # Context-specific rules take precedence over broad lexical matches.
            # "Concise answers" and "detailed answers" are detail-level preferences
            # in v0.6+, not simultaneous response-length events.
            if re.search(r"\bconcise\s+answers?\s+in\s+general\b", sentence, re.I):
                matched_values = [x for x in matched_values
                                  if not (x[0] == "detail_level" and x[1] == "concise")]
            elif re.search(r"\bconcise\s+answers?\b", sentence, re.I):
                matched_values = [x for x in matched_values
                                  if not (x[0] == "response_length" and x[1] == "concise")]

            if re.search(r"\bconcise\s+and\s+detailed\s+answers?\b|\bdetailed\s+and\s+concise\s+answers?\b", sentence, re.I):
                matched_values = [
                    (("detail_level" if x[0] == "response_length" and x[1] == "concise" else x[0]),
                     x[1], x[2], x[3]) for x in matched_values
                ]
            if re.search(r"\bdetailed\s+answers?\b", sentence, re.I):
                matched_values = [x for x in matched_values
                                  if not (x[0] == "detail_level" and x[1] == "detailed"
                                          and x[2] != "DETAIL_DETAILED_ANSWERS")]
            # Adjectives inside noun phrases must not create an unrelated
            # response_length event (e.g. "short explanations", "short paragraphs",
            # or "concise technical explanations").
            if re.search(r"\bshort\s+(?:explanations?|paragraphs?)\b", sentence, re.I):
                matched_values = [x for x in matched_values
                                  if not (x[0] == "response_length" and x[1] == "brief")]
            if re.search(r"\bconcise\s+technical\s+explanations?\b", sentence, re.I):
                matched_values = [x for x in matched_values
                                  if not (x[0] == "response_length" and x[1] == "concise")]
            # A negated prior phrase is evidence for an update, not a new
            # positive preference for the value being rejected.
            if re.search(r"\bstop\s+using\s+bullet\s+points?\b", sentence, re.I):
                matched_values = [x for x in matched_values
                                  if not (x[0] in {"comparison_format", "step_format", "format"}
                                          and x[1] in {"bullet_list", "bullet_points"})]
            # In comparison context, bullet lists belong to comparison_format;
            # do not also emit generic format/step-format duplicates.
            if re.search(r"\bwhen\s+listing\s+steps\b", sentence, re.I):
                matched_values = [
                    (("step_format" if x[1] in {"bullet_list", "bullet_points"} else x[0]),
                     ("bullet_points" if x[1] == "bullet_list" else x[1]), x[2], x[3])
                    for x in matched_values
                    if not (x[0] == "comparison_format" and x[1] == "bullet_list")
                ]
            elif re.search(r"\b(?:for\s+comparisons?|when\s+comparing)\b", sentence, re.I):
                matched_values = [
                    (("comparison_format" if x[0] == "format" and x[1] == "bullet_list" else x[0]),
                     x[1], x[2], x[3])
                    for x in matched_values
                    if not (x[0] == "step_format" and x[1] == "bullet_points")
                ]
            else:
                # Generic bullets in answers map to format, not comparison or
                # step-specific dimensions.
                matched_values = [x for x in matched_values
                                  if not (x[0] == "step_format" and x[1] == "bullet_points")]

            # "Detailed technical explanations" belongs to technical_detail only.
            if re.search(r"\bdetailed\s+technical\s+explanations?\b", sentence, re.I):
                matched_values = [x for x in matched_values
                                  if not (x[0] in {"detail_level", "explanation_style"})]
            # Technical explanation wording must not create an incidental
            # explanation_style event alongside technical_detail.
            if re.search(r"\b(?:detailed|concise)\s+technical\s+explanations?\b", sentence, re.I):
                matched_values = [x for x in matched_values
                                  if not (x[0] == "explanation_style")]

            # Replacement phrasing identifies the new value, not the value
            # being replaced. For "Use Java instead of Python", keep Java.
            replace_match = _REPLACE_CUE.search(sentence)
            if replace_match and matched_values:
                if re.search(r"\binstead of\b", sentence, re.I):
                    matched_values = [x for x in matched_values if x[3].start() < replace_match.start()]
                elif re.search(r"\b(?:change (?:that|it) to|replace (?:that|it) with|rather than)\b", sentence, re.I):
                    matched_values = [x for x in matched_values if x[3].start() >= replace_match.end()]
            # Do not infer an include-examples preference from noun phrases such as
            # "Python code examples" or "metric units in examples".
            if re.search(r"\b(?:avoid|no|do not use|don't use)\s+tables?\b", sentence, re.I):
                matched_values = [x for x in matched_values if not (x[0] == "comparison_format" and x[1] == "table")]
            if not re.search(r"\b(?:include|provide|give|add|with)\b.{0,24}\bexamples?\b|\bexamples?\b.{0,20}\b(?:include|provide|give|add)\b", sentence, re.I) and not re.search(r"\b(?:i\s+)?(?:don't|do not)\s+want\s+examples?\b", sentence, re.I):
                matched_values = [x for x in matched_values if x[0] != "include_example"]
            # For negated comparison format, retain only the negative value.
            # Context-sensitive disambiguation for the pilot ontology.
            # Technical explanation wording is an explicit explanation-style
            # preference; do not discard it during broad technical-term cleanup.
            if re.search(r"\bintuition first\b", sentence, re.I):
                matched_values = [x for x in matched_values if not (x[0] == "explanation_style" and x[1] == "conceptual")]

            if re.search(r"\bwhen listing steps\b", sentence, re.I):
                matched_values = [x for x in matched_values if x[0] != "comparison_format"]
            # "Use metric units" is a unit-system preference, not an example-domain cue.
            if not matched_values:
                continue
            if not cue and not clear:
                abstentions.append({"evidence": sentence, "reason": "value_without_explicit_preference_cue"})
                continue

            # Suppress duplicate matches emitted by overlapping lexical rules.
            deduped = []
            seen_matches = set()
            for item in matched_values:
                dim, value, rule_id, match = item
                signature = (dim, str(value), match.start(), match.end())
                if signature not in seen_matches:
                    seen_matches.add(signature)
                    deduped.append(item)
            matched_values = deduped

            # If one sentence expresses multiple distinct values for one
            # dimension, abstain rather than guess which one was intended.
            by_dim: Dict[str, List[Tuple[str, str, re.Match]]] = {}
            for dim, value, rule_id, match in matched_values:
                by_dim.setdefault(dim, []).append((value, rule_id, match))

            scope_kind, scope_target, expires_after, lifecycle_id = self._scope(sentence, context)
            operation = self._operation(sentence, clear, scope_kind)
            explicit_scope = scope_kind != "GLOBAL"
            for dim, vals in by_dim.items():
                distinct = list(dict.fromkeys(v for v, _, _ in vals))
                if len(distinct) > 1:
                    abstentions.append({"evidence": sentence, "dimension": dim, "reason": "multiple_values_same_dimension"})
                    continue
                value, rule_id, match = vals[-1]
                event_scope_kind, event_scope_target = scope_kind, scope_target
                event_expires_after, event_lifecycle_id = expires_after, lifecycle_id
                # A later turn alone is NOT evidence of replacement. Preserve
                # competing preferences as SET unless this turn contains an
                # explicit update cue or explicitly negates a prior value while
                # supplying a distinct replacement value for the same dimension.
                prior_same_dim = []
                if prior_events is not None:
                    prior_same_dim = [
                        e for e in prior_events
                        if e.get("dimension") == dim
                        and e.get("lifecycle_status", "ACTIVE") == "ACTIVE"
                        and e.get("operation") != "CLEAR"
                    ]
                if operation == "SET" and prior_same_dim and self._is_explicit_update(
                    sentence, dim, value, prior_same_dim, by_dim
                ):
                    operation = "REPLACE"
                if operation == "REPLACE" and not explicit_scope and prior_events is not None:
                    inherited, inheritance_error = self._inherit_replacement_scope(
                        sentence, dim, prior_events
                    )
                    if inherited is not None:
                        event_scope_kind, event_scope_target = inherited
                    elif inheritance_error:
                        abstentions.append({
                            "evidence": sentence,
                            "dimension": dim,
                            "reason": inheritance_error,
                        })
                        event_scope_kind, event_scope_target = "UNKNOWN", None
                if operation == "CLEAR":
                    value = None
                # A temporary phrase without a matching lifecycle identifier
                # is deliberately marked UNKNOWN so lifecycle policy can abstain.
                lifecycle_status = "ACTIVE"
                if event_scope_kind == "UNKNOWN" or (event_scope_kind in {"ANSWER", "TASK", "EXERCISE", "SESSION", "TODAY", "DRAFT", "COMPARISON", "NEXT_QUESTION"} and not event_lifecycle_id):
                    lifecycle_status = "UNKNOWN"
                evidence_start = offset + match.start()
                evidence_end = offset + match.end()
                evidence = text[evidence_start:evidence_end]
                seed = f"{source_turn}|{event_order_start}|{dim}|{operation}|{sentence}|{len(candidates)}"
                event_id = "evt_" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:12]
                candidates.append(ExtractionCandidate(
                    dimension=dim, value=value, operation=operation,
                    scope_kind=event_scope_kind, scope_target=event_scope_target,
                    expires_after=event_expires_after, lifecycle_id=event_lifecycle_id,
                    evidence=evidence, start=evidence_start, end=evidence_end,
                    rule_id=rule_id,
                ))
                # Attach event metadata separately to keep candidate schema clear.
                candidates[-1] = candidates[-1]
        events = []
        for index, candidate in enumerate(candidates):
            event = candidate.to_dict()
            seed = f"{source_turn}|{event_order_start + index}|{candidate.dimension}|{candidate.operation}|{candidate.evidence}"
            event["event_id"] = "evt_" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:12]
            event["event_order"] = event_order_start + index
            event["source_turn"] = source_turn
            event["source_evidence"] = candidate.evidence
            event["lifecycle_status"] = (
                "UNKNOWN" if candidate.scope_kind == "UNKNOWN" or (candidate.scope_kind in {"ANSWER", "TASK", "EXERCISE", "SESSION", "TODAY", "DRAFT", "COMPARISON", "NEXT_QUESTION"} and not candidate.lifecycle_id) else "ACTIVE"
            )
            events.append(event)
        return self._result(events, abstentions, "completed")

    @staticmethod
    def _is_explicit_update(
        sentence: str,
        dimension: str,
        new_value: Any,
        prior_same_dim: Sequence[Mapping[str, Any]],
        current_by_dim: Mapping[str, Sequence[Tuple[str, str, re.Match]]],
    ) -> bool:
        """Return True only when the user explicitly signals an update.

        A chronology marker such as "Later:" is intentionally not an update
        cue. Supported cues cover explicit replacement, forward-looking
        preference changes, and negation of a prior value paired with a new
        value in the same preference dimension.
        """
        if _REPLACE_CUE.search(sentence):
            return True
        explicit_markers = re.compile(
            r"\b(?:from\s+now\s+on|stop\s+using|actually|no\s+longer|"
            r"for\s+future\s+(?:coding\s+)?questions?|"
            r"assume\s+i\s+know\s+the\s+fundamentals\s+now)\b",
            re.I,
        )
        if explicit_markers.search(sentence):
            return True

        # Example: "Avoid analogies; use precise technical explanations."
        # This is replacement only when the prior value is explicitly negated
        # and the same turn supplies a distinct value for the same dimension.
        values_here = {str(v) for v, _rule, _match in current_by_dim.get(dimension, [])}
        if len(values_here) != 1 or str(new_value) not in values_here:
            return False
        prior_values = {
            str(e.get("value")) for e in prior_same_dim
            if e.get("value") is not None
        }
        if not prior_values or all(v == str(new_value) for v in prior_values):
            return False
        for old_value in prior_values:
            words = re.escape(old_value.replace("_", " "))
            if re.search(r"\b(?:avoid|stop\s+using|do\s+not\s+use|don't\s+use|no\s+longer\s+use)\b.{0,40}\b" + words + r"\b", sentence, re.I):
                return True
        return False

    @staticmethod
    def _inherit_replacement_scope(
        sentence: str,
        dimension: str,
        prior_events: Sequence[Mapping[str, Any]],
    ) -> Tuple[Optional[Tuple[str, Optional[str]]], Optional[str]]:
        """Inherit the scope of the preference explicitly being replaced.

        For "Use Java instead of Python", first locate an active prior event
        for the same dimension whose value is Python. For anaphoric wording
        such as "Change that to Java", use the unique most-recent active event
        for that dimension. Ambiguous or missing antecedents do not become a
        global replacement.
        """
        active = [
            event for event in prior_events
            if event.get("dimension") == dimension
            and event.get("lifecycle_status", "ACTIVE") == "ACTIVE"
            and event.get("operation") != "CLEAR"
            and event.get("scope_kind") not in {"UNKNOWN", None}
        ]
        old_value_match = re.search(r"\binstead of\s+([A-Za-z0-9+#. -]+?)(?:[.!?,;]|$)", sentence, re.I)
        if old_value_match:
            old_text = old_value_match.group(1).strip().casefold()
            old_values = []
            for dim, pattern, value, _rule_id in _VALUE_RULES:
                if dim == dimension and re.search(pattern, old_text, re.I):
                    old_values.append(str(value).casefold())
            if old_values:
                active = [e for e in active if str(e.get("value", "")).casefold() in old_values]
            else:
                active = []
        if not active:
            return None, "replacement_scope_unresolved"
        def recency(event: Mapping[str, Any]) -> Tuple[int, int]:
            return (int(event.get("source_turn") or 0), int(event.get("event_order") or 0))
        newest = max(recency(e) for e in active)
        latest = [e for e in active if recency(e) == newest]
        scopes = {(e.get("scope_kind"), e.get("scope_target")) for e in latest}
        if len(scopes) != 1:
            return None, "replacement_scope_ambiguous"
        return next(iter(scopes)), None

    @staticmethod
    def _operation(sentence: str, clear_match: Optional[re.Match], scope_kind: str) -> str:
        if clear_match:
            return "CLEAR"
        if _REPLACE_CUE.search(sentence):
            return "REPLACE"
        if scope_kind in {"ANSWER", "TASK", "EXERCISE", "SESSION", "TODAY", "DRAFT", "COMPARISON", "NEXT_QUESTION"}:
            return "TEMPORARY_OVERRIDE"
        return "SET"

    @staticmethod
    def _scope(sentence: str, context: Mapping[str, Any]) -> Tuple[str, Optional[str], Optional[str], Optional[str]]:
        temp = _TEMP_CUE.search(sentence)
        if temp:
            phrase = temp.group(0).lower()
            for key, (kind, id_key, boundary) in _TEMP_SCOPE.items():
                if key in phrase:
                    return kind, None, boundary, context.get(id_key)
            return "UNKNOWN", None, None, None
        matches = [(target, pat) for target, pat in _SCOPE_PATTERNS if pat.search(sentence)]
        if len(matches) == 1:
            return "TOPIC", matches[0][0], None, None
        if len(matches) > 1:
            return "UNKNOWN", None, None, None
        return "GLOBAL", None, None, None

    @staticmethod
    def _result(events: List[Dict[str, Any]], abstentions: List[Dict[str, Any]], status: str) -> Dict[str, Any]:
        return {
            "status": status,
            "ruleset_version": RULESET_VERSION,
            "events": events,
            "abstentions": abstentions,
            "event_count": len(events),
            "abstention_count": len(abstentions),
        }
