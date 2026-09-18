"""
Clarification Agent — detects ambiguous queries and generates targeted
clarification questions derived from the user's actual corpus.
"""

import json
import re
from typing import List, Dict, Any, Optional

from app.agents.agent_logger import AgentAuditTrail, AgentTimer
from app.schemas.document import ClarificationResult


def _extract_json_safe(text: str) -> dict:
    """Extract JSON from LLM output that may include markdown wrapping."""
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
    return {"is_ambiguous": False}


def run_clarification_check(
    query: str,
    corpus_titles: List[str],
    corpus_snippets: List[str],
    audit: AgentAuditTrail,
) -> ClarificationResult:
    """
    Checks whether *query* is ambiguous given the user's corpus.

    Returns ClarificationResult with is_ambiguous=True and a targeted
    clarification question if the query is ambiguous, otherwise
    is_ambiguous=False.
    """
    from app.core.ai_client import ai_client

    if not corpus_titles:
        # No corpus → nothing to be ambiguous about
        return ClarificationResult(is_ambiguous=False)

    titles_str = "\n".join(f"- {t}" for t in corpus_titles[:20])
    snippets_str = "\n".join(f"• {s[:200]}" for s in corpus_snippets[:10])

    prompt = f"""You are an ambiguity detection agent. Analyze the user query and decide if it is ambiguous given the available corpus.

User Query: "{query}"

Available Document Titles:
{titles_str}

Sample Content Snippets:
{snippets_str}

RULES:
1. A query is ambiguous ONLY if it could reasonably refer to multiple distinct topics or entities that BOTH exist in the corpus.
2. A query that is simply broad or open-ended is NOT ambiguous — it is just a broad query.
3. If the query is clear and unambiguous, set is_ambiguous to false.
4. If ambiguous, write exactly ONE targeted clarification question that references specific corpus content.
5. NEVER ask generic questions like "Can you clarify?" or "What do you mean?"
6. The clarification question MUST mention the specific alternatives found in the corpus.

Return a JSON object:
{{
  "is_ambiguous": true/false,
  "clarification_question": "Your specific corpus-derived question" or null,
  "ambiguity_reason": "Brief explanation of why the query is ambiguous" or null
}}"""

    with AgentTimer() as timer:
        try:
            response_text = ai_client.generate_content(
                prompt=prompt,
                response_mime_type="application/json",
                model="gemini-2.5-flash",
            )
            data = _extract_json_safe(response_text)
        except Exception as e:
            print(f"Clarification agent failed: {e}")
            data = {"is_ambiguous": False}

    result = ClarificationResult(
        is_ambiguous=data.get("is_ambiguous", False),
        clarification_question=data.get("clarification_question"),
        ambiguity_reason=data.get("ambiguity_reason"),
    )

    audit.log(
        agent_name="ClarificationAgent",
        action="ambiguity_check",
        input_summary=f"Query: {query[:80]}",
        output_summary=f"Ambiguous: {result.is_ambiguous}"
            + (f" → {result.clarification_question}" if result.is_ambiguous else ""),
        reasoning=result.ambiguity_reason or "Query is clear",
        duration_ms=timer.elapsed_ms,
    )

    return result
