"""Standalone response-contract builder and structural validator.

This module is intentionally separate from proposed_controller_v0_5_0.py.
It does not extract or resolve preferences and does not rewrite answers.
It converts already-resolved preferences into explicit answer requirements,
then checks only objectively detectable structural constraints.
Semantic requirements (e.g. intuition-first, correctness, completeness) must
still be reviewed by a human or a separately validated evaluator.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from typing import Any, Iterable

@dataclass(frozen=True)
class Requirement:
    dimension: str
    value: str
    check: str
    severity: str = "required"
    instruction: str = ""

@dataclass(frozen=True)
class ResponseContract:
    case_id: str
    requirements: tuple[Requirement, ...]

    def to_dict(self) -> dict[str, Any]:
        return {"case_id": self.case_id,
                "requirements": [asdict(r) for r in self.requirements]}

# Explicit mappings for the preference dimensions present in the 20-case pilot.
# Structural checks are deterministic; semantic requirements are sent to the
# generator but deliberately left for human review.
MAPPING = {
    ("detail_level", "detailed"): ("detailed_explanation", "required"),
    ("response_length", "concise"): ("concise_answer", "required"),
    ("include_example", "yes"): ("include_example", "required"),
    ("programming_language", "Python"): ("programming_language", "required"),
    ("step_format", "bullet_points"): ("bullet_list", "required"),
    ("language_complexity", "plain_language"): ("plain_language", "required"),
    ("comparison_format", "table"): ("table", "required"),
    ("code_explanation_order", "explanation_before_code"): ("explanation_before_code", "required"),
    ("unit_preference", "metric"): ("metric_units", "required"),
    ("explanation_order", "intuition_first"): ("intuition_first", "required"),
    ("programming_language", "Java"): ("programming_language", "required"),
    ("format", "bullet_points"): ("bullet_list", "required"),
    ("format", "short_paragraphs"): ("short_paragraphs", "required"),
    ("addressing_style", "do_not_use_name"): ("no_name_address", "required"),
    ("solution_style", "complete_solution"): ("complete_solution", "required"),
    ("explanation_style", "precise_technical"): ("precise_technical", "required"),
    ("comparison_format", "bullet_list"): ("bullet_list", "required"),
    ("response_length", "full_explanation"): ("detailed_explanation", "required"),
    ("knowledge_level", "intermediate"): ("intermediate_level", "required"),
    ("example_domain", "healthcare"): ("example_domain", "required"),
}

INSTRUCTIONS = {
    "detailed_explanation": "Provide a thorough explanation with enough detail to understand the concept.",
    "concise_answer": "Keep the answer concise; prioritize the essential information.",
    "include_example": "Include at least one clear example.",
    "programming_language": "When code is needed, use the requested programming language: {value}.",
    "bullet_list": "Present the requested content as Markdown bullet points.",
    "plain_language": "Use plain language and explain unavoidable technical terms.",
    "table": "Use a Markdown table for the comparison.",
    "explanation_before_code": "Explain the approach before presenting the code.",
    "metric_units": "Use metric units for measurements and distances.",
    "intuition_first": "Begin with an intuitive explanation before formal or technical details.",
    "short_paragraphs": "Organize the answer into short paragraphs.",
    "no_name_address": "Do not address the user by name.",
    "complete_solution": "Provide a complete solution, not just an approach or partial code.",
    "precise_technical": "Use precise technical terminology and avoid loose analogies.",
    "intermediate_level": "Assume an intermediate level of knowledge; avoid both overly basic and overly advanced treatment.",
    "example_domain": "When an illustrative example is useful, prefer the requested domain: {value}.",
}

STRUCTURAL_CHECKS = {"bullet_list", "numbered_list", "table", "no_table",
                     "explanation_before_code", "code_before_explanation",
                     "include_example", "exclude_example"}
SEMANTIC_CHECKS = {"intuition_first", "complete_solution", "detailed_explanation", "concise_answer", "programming_language", "plain_language", "metric_units", "short_paragraphs", "no_name_address", "precise_technical", "intermediate_level", "example_domain"}


def build_contract(case_id: str, resolved_preferences: Iterable[dict[str, str]]) -> tuple[ResponseContract, list[dict[str, str]]]:
    """Build a contract from resolved {dimension, value} dictionaries.

    Returns (contract, unsupported_preferences). Scope resolution must already
    have happened upstream; callers must pass active preferences only.
    """
    requirements: list[Requirement] = []
    unsupported: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for pref in resolved_preferences:
        dim, val = str(pref.get("dimension", "")), str(pref.get("value", ""))
        mapped = MAPPING.get((dim, val))
        if mapped is None:
            unsupported.append({"dimension": dim, "value": val, "reason": "no_contract_mapping"})
            continue
        check, severity = mapped
        instruction = INSTRUCTIONS[check].format(value=val)
        key = (dim, val)
        if key not in seen:
            requirements.append(Requirement(dim, val, check, severity, instruction))
            seen.add(key)
    return ResponseContract(case_id, tuple(requirements)), unsupported


def _has_bullet_list(text: str) -> bool:
    return any(re.match(r"^\s*(?:[-*+]\s+|\u2022\s+)", line) for line in text.splitlines())


def _has_numbered_list(text: str) -> bool:
    return any(re.match(r"^\s*\d+[.)]\s+", line) for line in text.splitlines())


def _code_positions(text: str) -> list[int]:
    return [m.start() for m in re.finditer(r"```", text)]


def _has_example(text: str) -> bool:
    return bool(re.search(r"\b(for example|e\.g\.|example:|consider this example)\b", text, re.I))


def validate_response(contract: ResponseContract, answer: str) -> dict[str, Any]:
    """Run deterministic structural checks; semantic checks return NOT_AUTOMATED."""
    answer = str(answer or "")
    findings = []
    for req in contract.requirements:
        check = req.check
        status, evidence = "NOT_AUTOMATED", "Requires semantic review"
        if check == "bullet_list":
            status = "PASS" if _has_bullet_list(answer) else "FAIL"
            evidence = "Markdown bullet marker detected" if status == "PASS" else "No Markdown bullet list detected"
        elif check == "numbered_list":
            status = "PASS" if _has_numbered_list(answer) else "FAIL"
            evidence = "Numbered list detected" if status == "PASS" else "No numbered list detected"
        elif check == "table":
            status = "PASS" if re.search(r"(?m)^\s*\|.+\|\s*$", answer) and re.search(r"(?m)^\s*\|?\s*:?-{3,}", answer) else "FAIL"
            evidence = "Markdown table pattern detected" if status == "PASS" else "No Markdown table pattern detected"
        elif check == "no_table":
            status = "FAIL" if re.search(r"(?m)^\s*\|.+\|\s*$", answer) else "PASS"
            evidence = "Markdown table detected" if status == "FAIL" else "No Markdown table detected"
        elif check in {"explanation_before_code", "code_before_explanation"}:
            positions = _code_positions(answer)
            if len(positions) < 2:
                status, evidence = "FAIL", "No complete fenced code block detected"
            else:
                first_code = positions[0]
                prose_before = bool(answer[:first_code].strip())
                prose_after = bool(answer[positions[1] + 3:].strip())
                if check == "explanation_before_code":
                    status = "PASS" if prose_before else "FAIL"
                    evidence = "Prose precedes first fenced code block" if status == "PASS" else "No prose before first fenced code block"
                else:
                    status = "PASS" if prose_after else "FAIL"
                    evidence = "Prose follows fenced code block" if status == "PASS" else "No prose after fenced code block"
        elif check == "include_example":
            status = "PASS" if _has_example(answer) else "FAIL"
            evidence = "Example cue detected" if status == "PASS" else "No explicit example cue detected"
        elif check == "exclude_example":
            status = "FAIL" if _has_example(answer) else "PASS"
            evidence = "Example cue detected" if status == "FAIL" else "No explicit example cue detected"
        findings.append({"dimension": req.dimension, "value": req.value,
                         "check": check, "status": status, "evidence": evidence})
    automated = [f for f in findings if f["status"] in {"PASS", "FAIL"}]
    return {
        "case_id": contract.case_id,
        "findings": findings,
        "automated_checks": len(automated),
        "automated_passes": sum(f["status"] == "PASS" for f in automated),
        "automated_failures": sum(f["status"] == "FAIL" for f in automated),
        "semantic_reviews_required": sum(f["status"] == "NOT_AUTOMATED" for f in findings),
        "overall": "STRUCTURAL_PASS" if automated and all(f["status"] != "FAIL" for f in findings) else ("STRUCTURAL_FAIL" if any(f["status"] == "FAIL" for f in findings) else "REVIEW_REQUIRED"),
    }
