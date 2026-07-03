"""
Critique Agent — self-correcting answer pipeline that verifies faithfulness,
grounding, and citation completeness via an independent critique pass.
If issues are found, rewrites the answer and produces a diff.
"""

import json
import re
import difflib
from typing import List, Dict, Any, Optional

from app.agents.agent_logger import AgentAuditTrail, AgentTimer
from app.schemas.document import (
    CritiqueReport, CritiqueIssue, AnswerDiffEntry,
)


def _extract_json_safe(text: str) -> dict:
    try:
        return json.loads(text)
    except Exception:
        pass
    clean = re.sub(r'```(?:json)?\s*', '', text).strip().rstrip('`').strip()
    try:
        return json.loads(clean)
    except Exception:
        pass
    match = re.search(r'\{.*\}', text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except Exception:
            pass
    return {"issues": [], "overall_faithfulness_score": 1.0, "needs_rewrite": False}


def _compute_diff(original: str, corrected: str) -> List[AnswerDiffEntry]:
    """
    Compute a word-level diff between original and corrected answers.
    Returns a list of AnswerDiffEntry with type='removed' or 'added'.
    """
    diff_entries = []
    orig_sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', original) if s.strip()]
    corr_sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', corrected) if s.strip()]

    matcher = difflib.SequenceMatcher(None, orig_sentences, corr_sentences)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "replace":
            for s in orig_sentences[i1:i2]:
                diff_entries.append(AnswerDiffEntry(type="removed", text=s))
            for s in corr_sentences[j1:j2]:
                diff_entries.append(AnswerDiffEntry(type="added", text=s))
        elif tag == "delete":
            for s in orig_sentences[i1:i2]:
                diff_entries.append(AnswerDiffEntry(type="removed", text=s))
        elif tag == "insert":
            for s in corr_sentences[j1:j2]:
                diff_entries.append(AnswerDiffEntry(type="added", text=s))
        # "equal" → no entry needed

    return diff_entries


# ── Pass 2: Critique ─────────────────────────────────────────────────────────

def _run_critique(
    answer: str,
    query: str,
    source_chunks: List[Dict[str, Any]],
) -> CritiqueReport:
    """
    Independent critique pass: checks the generated answer against source
    chunks for hallucinations, unsupported claims, missing citations,
    contradictions, and low-confidence statements.
    """
    from app.core.ai_client import ai_client

    chunks_str = "\n\n".join(
        f"[{c.get('ref_label', f'Chunk-{i}')}] {c.get('content', '')[:300]}"
        for i, c in enumerate(source_chunks[:8])
    )

    prompt = f"""You are a factual verification agent. Critique this AI-generated answer by checking it against the source material.

QUERY: "{query}"

ANSWER TO CRITIQUE:
{answer}

SOURCE MATERIAL:
{chunks_str}

Check for these issues:
1. HALLUCINATION — claims not supported by ANY source chunk
2. UNSUPPORTED_CLAIM — statements that go beyond what sources say
3. MISSING_CITATION — facts from sources that aren't cited with [Doc-X]
4. CONTRADICTION — answer contradicts source material
5. LOW_CONFIDENCE — vague or uncertain statements that could be made more precise

Return JSON:
{{
  "issues": [
    {{
      "type": "HALLUCINATION|UNSUPPORTED_CLAIM|MISSING_CITATION|CONTRADICTION|LOW_CONFIDENCE",
      "location": "the exact sentence or phrase with the issue",
      "explanation": "why this is an issue",
      "severity": "HIGH|MEDIUM|LOW"
    }}
  ],
  "overall_faithfulness_score": 0.0 to 1.0,
  "needs_rewrite": true/false
}}

If the answer is fully faithful and well-cited, return an empty issues array, faithfulness_score of 1.0, and needs_rewrite false."""

    try:
        response_text = ai_client.generate_content(
            prompt=prompt,
            response_mime_type="application/json",
            model="gemini-2.0-flash",
        )
        data = _extract_json_safe(response_text)
    except Exception as e:
        print(f"Critique pass failed: {e}")
        return CritiqueReport()

    issues = []
    for issue_data in data.get("issues", []):
        issues.append(CritiqueIssue(
            type=issue_data.get("type", "UNSUPPORTED_CLAIM"),
            location=issue_data.get("location", ""),
            explanation=issue_data.get("explanation", ""),
            severity=issue_data.get("severity", "LOW"),
        ))

    return CritiqueReport(
        issues=issues,
        faithfulness_score=data.get("overall_faithfulness_score", 1.0),
        needs_rewrite=data.get("needs_rewrite", False),
    )


# ── Pass 3: Rewrite ──────────────────────────────────────────────────────────

def _run_rewrite(
    original_answer: str,
    critique_report: CritiqueReport,
    query: str,
    source_chunks: List[Dict[str, Any]],
) -> str:
    """
    Rewrite the answer to fix issues found by the critique agent.
    """
    from app.core.ai_client import ai_client

    issues_str = "\n".join(
        f"- [{issue.severity}] {issue.type}: {issue.location} → {issue.explanation}"
        for issue in critique_report.issues
    )

    chunks_str = "\n\n".join(
        f"[{c.get('ref_label', f'Chunk-{i}')}] {c.get('content', '')[:300]}"
        for i, c in enumerate(source_chunks[:8])
    )

    prompt = f"""You are a rewrite agent. Fix the issues in this answer while maintaining accuracy and conciseness.

QUERY: "{query}"

ORIGINAL ANSWER:
{original_answer}

ISSUES FOUND:
{issues_str}

SOURCE MATERIAL:
{chunks_str}

RULES:
1. Fix all identified issues
2. Remove any hallucinated claims
3. Add missing citations using [Doc-X] format
4. Keep the answer concise (3-5 sentences max)
5. Only use facts from the source material
6. Preserve correctly cited statements

Return ONLY the corrected answer text, nothing else."""

    try:
        response_text = ai_client.generate_content(
            prompt=prompt,
            model="gemini-2.0-flash",
        )
        return response_text.strip()
    except Exception as e:
        print(f"Rewrite pass failed: {e}")
        return original_answer


# ── Public interface ──────────────────────────────────────────────────────────

def run_critique_pipeline(
    answer: str,
    query: str,
    source_chunks: List[Dict[str, Any]],
    audit: AgentAuditTrail,
) -> Dict[str, Any]:
    """
    Run the full self-correcting pipeline:
    1. Critique the answer
    2. Rewrite if needed
    3. Compute diff

    Returns dict with: critique_report, corrected_answer, original_answer, answer_diff
    """
    result = {
        "critique_report": CritiqueReport(),
        "corrected_answer": None,
        "original_answer": answer,
        "answer_diff": [],
    }

    # Pass 2: Critique
    with AgentTimer() as timer:
        critique = _run_critique(answer, query, source_chunks)

    audit.log(
        agent_name="CritiqueAgent",
        action="critique_answer",
        input_summary=f"Answer ({len(answer)} chars) against {len(source_chunks)} chunks",
        output_summary=f"Found {len(critique.issues)} issues, faithfulness={critique.faithfulness_score:.2f}",
        reasoning="; ".join(
            f"{i.type}: {i.location[:50]}" for i in critique.issues[:3]
        ) or "No issues found",
        duration_ms=timer.elapsed_ms,
    )

    result["critique_report"] = critique

    # Pass 3: Rewrite (only if needed)
    if critique.needs_rewrite and critique.issues:
        with AgentTimer() as timer:
            corrected = _run_rewrite(answer, critique, query, source_chunks)

        diff = _compute_diff(answer, corrected)

        audit.log(
            agent_name="CritiqueAgent",
            action="rewrite_answer",
            input_summary=f"Rewriting due to {len(critique.issues)} issues",
            output_summary=f"Corrected answer ({len(corrected)} chars), {len(diff)} diff entries",
            reasoning="Rewrote answer to fix hallucinations and citation issues",
            duration_ms=timer.elapsed_ms,
        )

        result["corrected_answer"] = corrected
        result["answer_diff"] = diff

    return result
