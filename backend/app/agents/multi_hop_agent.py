"""
Multi-Hop Reasoning Agent — detects complex queries requiring evidence
from multiple sources, decomposes them into sub-questions, retrieves
evidence independently, and synthesizes a reasoning chain.
"""

import json
import re
from typing import List, Dict, Any, Tuple, Optional

from sqlalchemy.orm import Session

from app.agents.agent_logger import AgentAuditTrail, AgentTimer
from app.schemas.document import ReasoningChain, ReasoningStep


def _extract_json_safe(text: str) -> Any:
    try:
        return json.loads(text)
    except Exception:
        pass
    clean = re.sub(r'```(?:json)?\s*', '', text).strip().rstrip('`').strip()
    try:
        return json.loads(clean)
    except Exception:
        pass
    match = re.search(r'[\[\{].*[\]\}]', text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except Exception:
            pass
    return {}


def detect_multi_hop(
    query: str,
    audit: AgentAuditTrail,
) -> Tuple[bool, List[str], str]:
    """
    Detect if a query requires multi-hop reasoning and, if so,
    decompose it into sub-questions.

    Returns:
        (is_multi_hop, sub_questions, reasoning_plan)
    """
    from app.core.ai_client import ai_client

    prompt = f"""Analyze this query and determine if it requires multi-hop reasoning — i.e., does answering it require combining evidence from multiple different facts, documents, or perspectives?

Query: "{query}"

A query IS multi-hop if it:
- Compares or contrasts multiple entities
- Requires chaining facts (A relates to B, B relates to C, therefore...)
- Asks about relationships between topics covered in separate documents
- Needs temporal analysis across multiple time points

A query is NOT multi-hop if:
- It asks a single factual question
- It asks for a definition or explanation of one concept
- It's a simple lookup

If multi-hop, decompose into 2-4 independent sub-questions that can each be answered from a single source.

Return JSON:
{{
  "is_multi_hop": true/false,
  "sub_questions": ["sub-question 1", "sub-question 2"],
  "reasoning_plan": "Brief description of the reasoning strategy"
}}"""

    with AgentTimer() as timer:
        try:
            response_text = ai_client.generate_content(
                prompt=prompt,
                response_mime_type="application/json",
                model="gemini-2.0-flash",
            )
            data = _extract_json_safe(response_text)
        except Exception as e:
            print(f"Multi-hop detection failed: {e}")
            data = {"is_multi_hop": False}

    is_multi_hop = data.get("is_multi_hop", False)
    sub_questions = data.get("sub_questions", [])
    reasoning_plan = data.get("reasoning_plan", "")

    # Validation: if multi-hop but no sub-questions, fall back
    if is_multi_hop and len(sub_questions) < 2:
        is_multi_hop = False
        sub_questions = []

    audit.log(
        agent_name="MultiHopAgent",
        action="detect_complexity",
        input_summary=f"Query: {query[:80]}",
        output_summary=f"Multi-hop: {is_multi_hop}, {len(sub_questions)} sub-questions"
            if is_multi_hop else "Single-hop query",
        reasoning=reasoning_plan or "Direct single-source retrieval sufficient",
        duration_ms=timer.elapsed_ms,
    )

    return is_multi_hop, sub_questions, reasoning_plan


def run_multi_hop_retrieval(
    db: Session,
    query: str,
    sub_questions: List[str],
    user_id: Optional[str],
    filters: Optional[Dict[str, Any]],
    audit: AgentAuditTrail,
) -> Tuple[List[Dict[str, Any]], ReasoningChain]:
    """
    Run independent retrieval for each sub-question, then merge results.

    Returns:
        (merged_chunks, reasoning_chain)
    """
    from app.services.retrieval import retrieve_hybrid_context

    steps = []
    all_chunks = []
    seen_chunk_ids = set()

    with AgentTimer() as timer:
        for i, sub_q in enumerate(sub_questions):
            # Retrieve independently for each sub-question
            sub_chunks, _, _ = retrieve_hybrid_context(
                db, sub_q, limit=3, filters=filters, user_id=user_id
            )

            sources_used = list(set(
                c.get("document_title", "Unknown") for c in sub_chunks
            ))

            # Build a finding summary from top chunk
            finding = sub_chunks[0]["content"][:200] + "..." if sub_chunks else "No evidence found"

            steps.append(ReasoningStep(
                step=i + 1,
                sub_question=sub_q,
                sources_used=sources_used,
                finding=finding,
            ))

            # Merge chunks, deduplicate by ID
            for chunk in sub_chunks:
                cid = chunk.get("id", "")
                if cid not in seen_chunk_ids:
                    seen_chunk_ids.add(cid)
                    all_chunks.append(chunk)

    # Sort merged chunks by score
    all_chunks.sort(key=lambda c: c.get("score", 0.0), reverse=True)

    reasoning_chain = ReasoningChain(
        is_multi_hop=True,
        steps=steps,
        synthesis=f"Combined evidence from {len(steps)} sub-questions across "
                  f"{len(set(c.get('document_title') for c in all_chunks))} sources",
    )

    audit.log(
        agent_name="MultiHopAgent",
        action="multi_hop_retrieval",
        input_summary=f"{len(sub_questions)} sub-questions",
        output_summary=f"Retrieved {len(all_chunks)} total chunks across {len(steps)} steps",
        reasoning=reasoning_chain.synthesis,
        duration_ms=timer.elapsed_ms,
    )

    return all_chunks, reasoning_chain
