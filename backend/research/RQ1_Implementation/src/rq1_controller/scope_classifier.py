"""
RQ1 experimental treatment — deterministic target-scope classifier (v0.2).

Frozen-contract implementation:
- lexical rules only; no LLM or network calls
- uses current query text only (never evaluation gold columns)
- returns MATCHED / OTHER / UNKNOWN / AMBIGUOUS
- records target, rule IDs, evidence spans and specificity
- parent/child precedence is explicit and versioned
- unrelated simultaneous target families may coexist; conflicting targets
  within the same exclusive family abstain as AMBIGUOUS

This module is separate from proposed_controller_v0_5_0.py.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
import re
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


RULESET_VERSION = "rq1-scope-lexicon-v0.2"


class ScopeStatus(str, Enum):
    MATCHED = "MATCHED"
    OTHER = "OTHER"
    UNKNOWN = "UNKNOWN"
    AMBIGUOUS = "AMBIGUOUS"


@dataclass(frozen=True)
class TargetRule:
    target: str
    rule_id: str
    patterns: Tuple[str, ...]
    family: str
    specificity: int = 1
    parent_target: Optional[str] = None


@dataclass(frozen=True)
class ScopeCandidate:
    target: str
    rule_id: str
    evidence: str
    start: int
    end: int
    specificity: int
    family: str
    inferred_parent: bool = False


@dataclass
class ScopeClassification:
    query: str
    status: str
    targets: List[str]
    candidates: List[Dict]
    reason: str
    ruleset_version: str = RULESET_VERSION

    def to_dict(self) -> Dict:
        return asdict(self)


# The lexical ontology is intentionally finite. Additions require a new
# ruleset version and must be frozen before the primary 70-case experiment.
RULES: Tuple[TargetRule, ...] = (
    TargetRule(
        "nlp", "SCOPE_NLP_001",
        (r"\bnlp\b", r"\bnatural language processing\b",
         r"\btokenization\b", r"\bembeddings?\b", r"\blanguage models?\b",
         r"\bparsing\b"),
        "domain", 2,
    ),
    TargetRule(
        "coding", "SCOPE_CODING_001",
        (r"\bcoding\b", r"\bprogramming\b", r"\bwrite code\b",
         r"\bcode(?:ing)? problems?\b", r"\bbackend\b",
         r"\bdata[ -]processing function\b"),
        "technical_domain", 1,
    ),
    TargetRule(
        "frontend", "SCOPE_FRONTEND_001",
        (r"\bfront[\s-]?end\b", r"\bfrontend development\b",
         r"\bweb interface development\b", r"\bbrowser\b",
         r"\bclient[ -]side\b", r"\bdom\b", r"\bwebpage\b"),
        "technical_domain", 2, parent_target="coding",
    ),
    TargetRule(
        "research_summary", "SCOPE_RESEARCH_001",
        (r"\bresearch summaries?\b", r"\bliterature reviews?\b",
         r"\bsummar(?:y|ize|ise|izing|ising)\b.{0,45}\b(?:research|paper|study|article)\b",
         r"\b(?:research|paper|study|article)\b.{0,45}\bsummary\b"),
        "research_task", 2,
    ),
    TargetRule(
        "quick_definition", "SCOPE_DEFINITION_001",
        (r"\bquick definitions?\b", r"(?<!casual way to )\bdefine\b.{1,60}",
         r"\bwhat does (?:the )?(?:term )?.{1,60} mean\b",
         r"\bmeaning of\b", r"\bdefinition of\b"),
        "definition_task", 2,
    ),
    TargetRule(
        "interview_preparation", "SCOPE_INTERVIEW_001",
        (r"\binterview preparation\b", r"\binterview prep\b",
         r"\binterview questions?\b", r"\bfor an? interview\b",
         r"\bprepare for (?:an? )?interview\b"),
        "interview_task", 2,
    ),
    TargetRule(
        "casual_question", "SCOPE_CASUAL_001",
        (r"\bcasual(?: way| question)?\b", r"\bjust curious\b",
         r"\bgeneral curiosity\b"),
        "casual_task", 1,
    ),
    TargetRule(
        "sanskrit", "SCOPE_SANSKRIT_001",
        (r"\bsanskrit\b", r"\bsaṃskṛta\b", r"\bsamskrta\b"),
        "language_domain", 2,
    ),
    TargetRule(
        "planning", "SCOPE_PLANNING_001",
        (r"\bplanning\b", r"\bplan\b", r"\bschedule\b", r"\broadmap\b",
         r"\bweekly study plan\b"),
        "planning_task", 2,
    ),
    TargetRule(
        "conceptual_explanation", "SCOPE_CONCEPTUAL_001",
        (r"\bconceptual explanation\b", r"\bconceptually\b",
         r"\bexplain the concept\b", r"\bintuitive explanation\b",
         r"\bwhat a checklist is\b", r"\bchecklist is\b"),
        "explanation_task", 1,
    ),
    TargetRule(
        "database", "SCOPE_DATABASE_001",
        (r"\bdatabase\b", r"\bsql\b", r"\bpostgres(?:ql)?\b",
         r"\brelational database\b", r"\bquery to find duplicate rows\b",
         r"\bduplicate rows\b", r"\bschema\b"),
        "technical_domain", 2, parent_target="general_programming",
    ),
    TargetRule(
        "general_programming", "SCOPE_GENERAL_PROGRAMMING_001",
        (r"\bgeneral programming\b", r"\bprogramming fundamentals\b",
         r"\bprogramming concepts\b", r"\bgeneral-purpose python function\b",
         r"\bpython function\b", r"\breverse a string\b"),
        "technical_domain", 1,
    ),
    TargetRule(
        "beginner_topics", "SCOPE_BEGINNER_001",
        (r"\bbeginner(?:'s)? topics?\b", r"\bfor beginners?\b",
         r"\bbeginner[ -]level\b", r"\bstarting from scratch\b",
         r"\beveryday concept\b"),
        "expertise_level", 1,
    ),
    TargetRule(
        "advanced_topics", "SCOPE_ADVANCED_001",
        (r"\badvanced topics?\b", r"\badvanced level\b",
         r"\bexpert level\b", r"\bdeep technical detail\b"),
        "expertise_level", 2,
    ),
    TargetRule(
        "project_documentation", "SCOPE_PROJECT_DOCS_001",
        (r"\bproject documentation\b", r"\bproject docs\b",
         r"\btechnical documentation\b", r"\bwrite documentation\b",
         r"\bproject objective\b(?!\s+means?\s+to\s+a\s+learner)",
         r"\bformal report\b"),
        "work_product", 2,
    ),
    TargetRule(
        "learning", "SCOPE_LEARNING_001",
        (r"\blearning\b", r"\blearn(?:ing)? materials?\b",
         r"\bstudy materials?\b", r"\bteach me\b", r"\blearner\b"),
        "learning_task", 1,
    ),
    TargetRule(
        "step_by_step_instructions", "SCOPE_STEP_BY_STEP_001",
        (r"\bstep[\s-]+by[\s-]+step\b", r"\bstepwise instructions?\b",
         r"\bwalk me through\b", r"\binstructions?\b",
         r"\blist the steps\b", r"\bdeployment steps?\b",
         r"\bprocedure\b"),
        "response_task", 2,
    ),
    TargetRule(
        "explicit_prose", "SCOPE_EXPLICIT_PROSE_001",
        (r"\bsimple prose\b", r"\bin prose\b", r"\bplain prose\b",
         r"\bno bullet points\b", r"\bno numbered list\b"),
        "response_task", 3,
    ),
    TargetRule(
        "other", "SCOPE_OTHER_001",
        (r"\bother topics?\b", r"\bunrelated topic\b",
         r"\bdifferent topic\b", r"\bbasic arithmetic concept\b",
         r"\barithmetic\b"),
        "fallback", 1,
    ),
)
# These pairs are explicitly mutually exclusive at classification time.
# Different families are allowed to co-occur (e.g. NLP + research_summary).
EXCLUSIVE_FAMILIES = {
    "expertise_level",
    "response_task",
    "technical_domain",
}


class ScopeClassifier:
    def __init__(self, rules: Sequence[TargetRule] = RULES):
        self.rules = tuple(rules)
        self._compiled = {
            rule.rule_id: tuple(re.compile(p, re.IGNORECASE) for p in rule.patterns)
            for rule in self.rules
        }
        self._by_target = {r.target: r for r in self.rules}

    def classify(self, query: str) -> ScopeClassification:
        if not isinstance(query, str) or not query.strip():
            return ScopeClassification(
                query=str(query),
                status=ScopeStatus.UNKNOWN.value,
                targets=[],
                candidates=[],
                reason="Empty or non-string query; no target inferred.",
            )

        matches: List[ScopeCandidate] = []
        for rule in self.rules:
            for pattern in self._compiled[rule.rule_id]:
                match = pattern.search(query)
                if match:
                    matches.append(ScopeCandidate(
                        target=rule.target,
                        rule_id=rule.rule_id,
                        evidence=match.group(0),
                        start=match.start(),
                        end=match.end(),
                        specificity=rule.specificity,
                        family=rule.family,
                    ))
                    break  # one evidence span per rule is sufficient

        if not matches:
            return ScopeClassification(
                query=query,
                status=ScopeStatus.OTHER.value,
                targets=[],
                candidates=[],
                reason="No frozen lexical rule matched; scoped preferences must abstain.",
            )

        # Remove duplicate target matches, retaining the most specific evidence.
        by_target: Dict[str, ScopeCandidate] = {}
        for item in matches:
            prior = by_target.get(item.target)
            if prior is None or item.specificity > prior.specificity:
                by_target[item.target] = item

        # Add declared parent candidates so a child target can inherit a parent
        # preference; the resolver must still prefer the child when both apply.
        for child in list(by_target.values()):
            rule = self._by_target.get(child.target)
            if rule and rule.parent_target:
                parent = self._by_target.get(rule.parent_target)
                if parent and parent.target not in by_target:
                    by_target[parent.target] = ScopeCandidate(
                        target=parent.target,
                        rule_id=parent.rule_id,
                        evidence=child.evidence,
                        start=child.start,
                        end=child.end,
                        specificity=parent.specificity,
                        family=parent.family,
                        inferred_parent=True,
                    )

        candidates = list(by_target.values())

        # Multiple targets in an exclusive family are ambiguous unless one is
        # a declared ancestor/descendant pair. No arbitrary tie-breaking.
        for family in EXCLUSIVE_FAMILIES:
            family_items = [c for c in candidates if c.family == family]
            explicit = [c for c in family_items if not c.inferred_parent]
            if len(explicit) > 1:
                # A predeclared parent-child pair is not an ambiguity. The
                # resolver receives both targets and must prefer the child.
                def is_ancestor(ancestor: str, descendant: str) -> bool:
                    current = self._by_target.get(descendant)
                    while current and current.parent_target:
                        if current.parent_target == ancestor:
                            return True
                        current = self._by_target.get(current.parent_target)
                    return False

                parent_child_only = all(
                    is_ancestor(a.target, b.target) or is_ancestor(b.target, a.target)
                    for i, a in enumerate(explicit)
                    for b in explicit[i + 1:]
                )
                if not parent_child_only:
                    return ScopeClassification(
                        query=query,
                        status=ScopeStatus.AMBIGUOUS.value,
                        targets=sorted({c.target for c in explicit}),
                        candidates=[asdict(c) for c in sorted(
                            candidates, key=lambda x: (x.family, x.target)
                        )],
                        reason=(
                            f"Multiple explicit targets matched in exclusive family "
                            f"'{family}' without a declared parent-child resolution; "
                            "abstain rather than choose."
                        ),
                    )

        return ScopeClassification(
            query=query,
            status=ScopeStatus.MATCHED.value,
            targets=sorted(by_target),
            candidates=[asdict(c) for c in sorted(
                candidates, key=lambda x: (x.family, x.target)
            )],
            reason=(
                "One or more frozen lexical targets matched. Co-occurring "
                "targets belong to distinct rule families or declared hierarchy; "
                "the resolver must resolve preferences per dimension."
            ),
        )

    def classify_with_trace(self, query: str) -> Dict:
        """Return a serializable decision and trace record for audit logging."""
        result = self.classify(query)
        payload = result.to_dict()
        payload["trace"] = {
            "action": "SCOPE_CLASSIFIED",
            "ruleset_version": RULESET_VERSION,
            "status": result.status,
            "targets": result.targets,
            "reason": result.reason,
            "candidate_rule_ids": [
                c["rule_id"] for c in result.candidates
            ],
        }
        return payload


if __name__ == "__main__":
    import json
    examples = [
        "For NLP topics, explain this in detail.",
        "For frontend development, use JavaScript.",
        "Summarize this NLP research paper.",
        "Explain this in simple prose.",
        "What is a hash table?",
        "Tell me about an unrelated topic.",
        "Compare beginner and advanced topics.",
    ]
    classifier = ScopeClassifier()
    for example in examples:
        print(json.dumps(
            classifier.classify_with_trace(example),
            ensure_ascii=False,
            indent=2,
        ))
