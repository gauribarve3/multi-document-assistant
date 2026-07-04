"""
Agent Orchestrator — central coordinator that routes each query through
the full agentic pipeline:

1. Clarification Agent
2. Multi-Hop Planner
3. Retrieval (existing hybrid)
4. Credibility Agent
5. Gap Detection Agent (+ re-retrieval if needed)
6. Answer Generator (existing QA)
7. Critique Agent
"""

from typing import List, Dict, Any, Optional

from sqlalchemy.orm import Session

from app.agents.agent_logger import AgentAuditTrail, AgentTimer
from app.agents.clarification_agent import run_clarification_check
from app.agents.credibility_agent import score_chunks_credibility
from app.agents.gap_detection_agent import detect_and_fill_gap
from app.agents.multi_hop_agent import detect_multi_hop, run_multi_hop_retrieval
from app.agents.critique_agent import run_critique_pipeline

from app.services.retrieval import retrieve_hybrid_context
from app.services.qa import run_grounded_qa
from app.services.semantic_cache import semantic_cache

from app.models.document import Document
from app.schemas.document import (
    OrchestratedResponse, AgentLogEntry,
    ClarificationResult, ReasoningChain,
    CredibilityBadge, GapDetectionAudit,
    CritiqueReport, AnswerDiffEntry,
)


def run_orchestrated_query(
    db: Session,
    query: str,
    user_id: Optional[str] = None,
    session_id: Optional[str] = None,
    filters: Optional[Dict[str, Any]] = None,
) -> OrchestratedResponse:
    """
    Run the full agent orchestration pipeline for a user query.
    Returns an OrchestratedResponse containing the final answer and all
    agent outputs (audit logs, critique report, reasoning chain, etc.).
    """
    audit = AgentAuditTrail()

    # ── Step 0a: Check Semantic Cache ────────────────────────────────────
    query_embedding = None
    try:
        from app.core.ai_client import ai_client
        query_embedding = ai_client.embed_content(query)
        cached = semantic_cache.get(user_id or "anonymous", query_embedding)
        if cached:
            audit.log(
                agent_name="SemanticCache",
                action="cache_hit",
                input_summary=f"Query: {query[:80]}",
                output_summary="Returning cached response",
                reasoning="Semantically similar query was previously answered",
            )
            # Return the cached response with cache flag
            cached_response = OrchestratedResponse(**cached)
            cached_response.from_cache = True
            cached_response.agent_logs = [AgentLogEntry(**log) for log in audit.get_logs()]
            return cached_response
    except Exception as e:
        print(f"[SemanticCache] Cache lookup failed: {e}")

    # ── Step 0b: Gather corpus metadata for clarification ────────────────
    user_docs = db.query(Document).filter(Document.user_id == user_id).all() if user_id else []
    corpus_titles = [d.title for d in user_docs]
    corpus_snippets = [d.title for d in user_docs]  # title as a quick proxy

    # ── Step 1: Clarification Agent ──────────────────────────────────────
    with AgentTimer() as t1:
        clarification = run_clarification_check(
            query=query,
            corpus_titles=corpus_titles,
            corpus_snippets=corpus_snippets,
            audit=audit,
        )

    if clarification.is_ambiguous and clarification.clarification_question:
        # Return early with the clarification question
        return OrchestratedResponse(
            query=query,
            answer=clarification.clarification_question,
            is_refused=False,
            clarification=clarification,
            agent_logs=[AgentLogEntry(**log) for log in audit.get_logs()],
        )

    # ── Step 2: Multi-Hop Detection ──────────────────────────────────────
    is_multi_hop, sub_questions, reasoning_plan = detect_multi_hop(
        query=query, audit=audit
    )

    # ── Step 3: Retrieval ────────────────────────────────────────────────
    reasoning_chain = None

    if is_multi_hop and sub_questions:
        chunks, reasoning_chain = run_multi_hop_retrieval(
            db=db,
            query=query,
            sub_questions=sub_questions,
            user_id=user_id,
            filters=filters,
            audit=audit,
        )
        lang = "en"
        eng_query = query
    else:
        chunks, lang, eng_query = retrieve_hybrid_context(
            db, query, limit=5, filters=filters, user_id=user_id
        )

    # ── Step 4: Credibility Scoring ──────────────────────────────────────
    credibility_badges = score_chunks_credibility(chunks, audit)

    # ── Step 5: Gap Detection ────────────────────────────────────────────
    # First, run QA to check if answer is refused
    qa_response = run_grounded_qa(db, eng_query, chunks, lang)

    gap_audit, should_re_retrieve = detect_and_fill_gap(
        db=db,
        query=query,
        chunks=chunks,
        is_refused=qa_response.is_refused,
        user_id=user_id or "anonymous",
        audit=audit,
    )

    # If gap was filled, re-run retrieval and QA
    if should_re_retrieve:
        audit.log(
            agent_name="Orchestrator",
            action="re_retrieve",
            input_summary="Gap filled — re-running retrieval",
            output_summary="Re-retrieving with augmented corpus",
            reasoning="New sources were ingested by gap detection agent",
        )

        if is_multi_hop and sub_questions:
            chunks, reasoning_chain = run_multi_hop_retrieval(
                db=db,
                query=query,
                sub_questions=sub_questions,
                user_id=user_id,
                filters=filters,
                audit=audit,
            )
        else:
            chunks, lang, eng_query = retrieve_hybrid_context(
                db, query, limit=5, filters=filters, user_id=user_id
            )

        # Re-score credibility for new chunks
        credibility_badges = score_chunks_credibility(chunks, audit)

        # Re-run QA
        qa_response = run_grounded_qa(db, eng_query, chunks, lang)
        gap_audit.retrieval_improved = not qa_response.is_refused

    # ── Step 6: Critique Pipeline ────────────────────────────────────────
    original_answer = qa_response.answer
    critique_result = {
        "critique_report": CritiqueReport(),
        "corrected_answer": None,
        "original_answer": original_answer,
        "answer_diff": [],
    }

    # Only critique if QA produced a real answer (not refused)
    if not qa_response.is_refused:
        critique_result = run_critique_pipeline(
            answer=qa_response.answer,
            query=query,
            source_chunks=chunks,
            audit=audit,
        )

    # Determine final answer
    final_answer = qa_response.answer
    if critique_result.get("corrected_answer"):
        final_answer = critique_result["corrected_answer"]

    # ── Build response ───────────────────────────────────────────────────
    response = OrchestratedResponse(
        # Core QA fields
        query=query,
        answer=final_answer,
        citations=qa_response.citations,
        retrieved_chunks=qa_response.retrieved_chunks,
        source_contributions=qa_response.source_contributions,
        drift_analysis=qa_response.drift_analysis,
        is_refused=qa_response.is_refused,
        missing_knowledge=qa_response.missing_knowledge,
        suggested_sources=qa_response.suggested_sources,

        # Agentic extensions
        clarification=clarification,
        reasoning_chain=reasoning_chain,
        credibility_badges={
            title: badge for title, badge in credibility_badges.items()
        },
        gap_detection=gap_audit,
        critique_report=critique_result.get("critique_report", CritiqueReport()),
        original_answer=critique_result.get("original_answer"),
        answer_diff=critique_result.get("answer_diff", []),
        agent_logs=[AgentLogEntry(**log) for log in audit.get_logs()],
    )

    # ── Store in Semantic Cache ───────────────────────────────────────────
    if query_embedding and not response.is_refused:
        try:
            semantic_cache.put(
                user_id=user_id or "anonymous",
                query_embedding=query_embedding,
                query_text=query,
                response=response.model_dump(),
            )
        except Exception as e:
            print(f"[SemanticCache] Failed to cache response: {e}")

    return response
