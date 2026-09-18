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

import time
from typing import List, Dict, Any, Optional

from sqlalchemy.orm import Session

from app.core.ai_client import ai_client, start_usage_tracking, get_usage_summary
from app.agents.agent_logger import AgentAuditTrail, AgentTimer
from app.agents.clarification_agent import run_clarification_check
from app.agents.credibility_agent import score_chunks_credibility
from app.agents.gap_detection_agent import detect_and_discover_gap, ingest_confirmed_sources
from app.agents.multi_hop_agent import detect_multi_hop, run_multi_hop_retrieval
from app.agents.critique_agent import run_critique_pipeline
from app.agents.followup_agent import generate_followup_questions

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
    audit: Optional[AgentAuditTrail] = None,
    confirmed_gap_sources: Optional[List[Dict[str, str]]] = None,
) -> OrchestratedResponse:
    """
    Run the full agent orchestration pipeline for a user query.
    Returns an OrchestratedResponse containing the final answer and all
    agent outputs (audit logs, critique report, reasoning chain, etc.).

    Callers that want live progress events (e.g. the streaming chat endpoint)
    can pass in their own AgentAuditTrail wired with an `on_log` callback.
    """
    if audit is None:
        audit = AgentAuditTrail()
    pipeline_start = time.perf_counter()
    start_usage_tracking()

    # ── Step 0a: Check Semantic Cache ────────────────────────────────────
    query_embedding = None
    try:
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
        usage = get_usage_summary()
        usage["total_duration_ms"] = (time.perf_counter() - pipeline_start) * 1000.0
        return OrchestratedResponse(
            query=query,
            answer=clarification.clarification_question,
            is_refused=False,
            clarification=clarification,
            agent_logs=[AgentLogEntry(**log) for log in audit.get_logs()],
            usage=usage,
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

    # ── Step 5: Gap Detection (opt-in — discovery only unless pre-approved) ──
    # First, run QA to check if answer is refused
    qa_response = run_grounded_qa(db, eng_query, chunks, lang)

    if confirmed_gap_sources:
        # The user already approved these specific sources in a prior turn —
        # ingest them now instead of re-discovering/re-asking.
        gap_audit, should_re_retrieve = ingest_confirmed_sources(
            db=db,
            sources=confirmed_gap_sources,
            user_id=user_id or "anonymous",
            audit=audit,
        )
    else:
        # Only discover candidates and surface them for approval — never
        # ingest external content into the workspace without confirmation.
        gap_audit = detect_and_discover_gap(
            db=db,
            query=query,
            chunks=chunks,
            is_refused=qa_response.is_refused,
            user_id=user_id or "anonymous",
            audit=audit,
        )
        should_re_retrieve = False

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

    # ── Step 7: Confidence Score ──────────────────────────────────────────
    # Blends three signals already computed above into one 0-100 number:
    # how well the corpus matched (retrieval), how trustworthy the sources
    # are (credibility), and how faithful the answer is to those sources
    # (critique). Skipped for refusals — there's nothing to be confident about.
    confidence_score = None
    confidence_label = None
    if not qa_response.is_refused:
        with AgentTimer() as t_conf:
            retrieval_component = (
                sum(c.get("score", 0) for c in chunks) / len(chunks) if chunks else 0.0
            )
            credibility_component = (
                sum(b.score for b in credibility_badges.values()) / len(credibility_badges)
                if credibility_badges else 0.5
            )
            faithfulness_component = critique_result.get("critique_report", CritiqueReport()).faithfulness_score

            confidence_score = round(100 * (
                0.4 * min(retrieval_component, 1.0) +
                0.3 * min(credibility_component, 1.0) +
                0.3 * min(faithfulness_component, 1.0)
            ), 1)
            confidence_label = "High" if confidence_score >= 75 else "Medium" if confidence_score >= 50 else "Low"

        audit.log(
            agent_name="ConfidenceAgent",
            action="score_confidence",
            input_summary=f"retrieval={retrieval_component:.2f}, credibility={credibility_component:.2f}, faithfulness={faithfulness_component:.2f}",
            output_summary=f"{confidence_label} ({confidence_score}/100)",
            reasoning="Weighted blend: 40% retrieval match, 30% source credibility, 30% critique faithfulness",
            duration_ms=t_conf.elapsed_ms,
        )

    # ── Step 8: Follow-up Suggestions ─────────────────────────────────────
    suggested_followups: List[str] = []
    if not qa_response.is_refused:
        suggested_followups = generate_followup_questions(
            query=query, answer=final_answer, chunks=chunks, audit=audit,
        )

    usage = get_usage_summary()
    usage["total_duration_ms"] = (time.perf_counter() - pipeline_start) * 1000.0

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
        usage=usage,
        confidence_score=confidence_score,
        confidence_label=confidence_label,
        suggested_followups=suggested_followups,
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
