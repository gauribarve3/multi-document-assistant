"""
Follow-up Agent — proposes 2-3 natural next questions after a grounded
answer, reusing the same retrieved context so it costs one small extra
LLM call instead of a fresh retrieval pass.
"""

import json
import re
from typing import Any, Dict, List

from app.agents.agent_logger import AgentAuditTrail, AgentTimer


def _extract_json_array(text: str) -> List[str]:
    try:
        data = json.loads(text)
    except Exception:
        clean = re.sub(r'```(?:json)?\s*', '', text).strip().rstrip('`').strip()
        try:
            data = json.loads(clean)
        except Exception:
            match = re.search(r'\[.*\]', text, re.DOTALL)
            if not match:
                return []
            try:
                data = json.loads(match.group())
            except Exception:
                return []
    if isinstance(data, list):
        return [str(q).strip() for q in data if str(q).strip()]
    return []


def generate_followup_questions(
    query: str,
    answer: str,
    chunks: List[Dict[str, Any]],
    audit: AgentAuditTrail,
) -> List[str]:
    """Suggest up to 3 natural follow-up questions the corpus can likely answer."""
    from app.core.ai_client import ai_client

    if not chunks:
        return []

    context_titles = sorted({c.get("document_title", "Unknown") for c in chunks})

    prompt = f"""A user asked a question and received this grounded answer from their document corpus.
Suggest 2-3 natural follow-up questions they might ask next, that this same corpus could plausibly answer.

Original question: "{query}"
Answer given: "{answer}"
Source documents available: {', '.join(context_titles)}

Rules:
- Follow-ups must be answerable from the same kind of material (don't invent unrelated topics).
- Keep each question short (under 15 words).
- Do not repeat the original question.

Return a JSON array of strings, e.g. ["question 1", "question 2"]."""

    with AgentTimer() as timer:
        try:
            response_text = ai_client.generate_content(
                prompt=prompt,
                response_mime_type="application/json",
                model="gemini-2.5-flash",
            )
            followups = _extract_json_array(response_text)[:3]
        except Exception as e:
            print(f"Follow-up generation failed: {e}")
            followups = []

    audit.log(
        agent_name="FollowupAgent",
        action="suggest_followups",
        input_summary=f"Query: {query[:80]}",
        output_summary=f"Suggested {len(followups)} follow-up question(s)",
        reasoning="Derived from the same answer and source titles, no new retrieval needed",
        duration_ms=timer.elapsed_ms,
    )

    return followups
