import json
from typing import List, Dict, Any, Optional, Tuple
from sqlalchemy.orm import Session
from google import genai
from app.core.config import settings
from app.services.vector_store import vector_store_service
from app.services.bm25 import bm25_service


def detect_and_translate_query(query: str) -> Tuple[str, str]:
    """
    Identifies if the query is in a non-English language and translates
    it to English to maximize search alignment.

    Returns:
        Tuple: (language_code, translated_query_in_english)
    """
from app.core.ai_client import ai_client

def detect_and_translate_query(query: str) -> Tuple[str, str]:
    """
    Identifies if the query is in a non-English language and translates
    it to English to maximize search alignment.

    Returns:
        Tuple: (language_code, translated_query_in_english)
    """
    if not settings.GEMINI_API_KEY:
        return "en", query

    prompt = (
        f"Analyze this query: '{query}'\n"
        "Return a JSON object with two fields:\n"
        "1. 'language': ISO 639-1 code (e.g., 'es', 'fr', 'de', 'en')\n"
        "2. 'translated_query': The query translated to English (or the original query if it's already in English)."
    )

    try:
        response_text = ai_client.generate_content(
            model="gemini-2.5-flash",
            prompt=prompt,
            response_mime_type="application/json"
        )
        # Handle openrouter potentially not stripping markdown
        import re
        clean_text = re.sub(r'```(?:json)?\s*', '', response_text).strip().rstrip('`').strip()
        data = json.loads(clean_text)
        return data.get("language", "en"), data.get("translated_query", query)
    except Exception as e:
        print(f"Query translation failed: {e}")
        return "en", query


def reciprocal_rank_fusion(vector_results: List[Dict[str, Any]], bm25_results: List[Dict[str, Any]], k: int = 60) -> List[Dict[str, Any]]:
    """
    Combines Vector and Keyword ranks using Reciprocal Rank Fusion (RRF).
    """
    rrf_scores = {}
    chunk_map = {}

    for rank, item in enumerate(vector_results):
        chunk_id = item["id"]
        chunk_map[chunk_id] = item
        rrf_scores[chunk_id] = rrf_scores.get(chunk_id, 0.0) + (1.0 / (k + (rank + 1)))

    for rank, item in enumerate(bm25_results):
        chunk_id = item["id"]
        chunk_map[chunk_id] = item
        rrf_scores[chunk_id] = rrf_scores.get(chunk_id, 0.0) + (1.0 / (k + (rank + 1)))

    sorted_chunks = sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)

    fused_results = []
    for chunk_id, score in sorted_chunks:
        item = chunk_map[chunk_id]
        item["rrf_score"] = float(score)
        fused_results.append(item)

    return fused_results


def rerank_chunks(query: str, chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Reranks document chunks using Gemini to score relative document-query alignment.
    """
    if not settings.GEMINI_API_KEY or not chunks:
        return chunks

    candidates = []
    for idx, c in enumerate(chunks):
        candidates.append(f"Candidate ID: {idx}\nText:\n{c['content']}")

    prompt = (
        f"You are a search engine reranking model. Evaluate how helpful each candidate chunk "
        f"is for answering the query: '{query}'\n"
        "Return a JSON array of objects. Each object must have:\n"
        "- 'candidate_id': (integer)\n"
        "- 'relevance_score': (float from 0.0 to 10.0 representing query-relevance)\n\n"
        + "\n---\n".join(candidates)
    )

    try:
        response_text = ai_client.generate_content(
            model="gemini-2.5-flash",
            prompt=prompt,
            response_mime_type="application/json"
        )
        import re
        clean_text = re.sub(r'```(?:json)?\s*', '', response_text).strip().rstrip('`').strip()
        scores_list = json.loads(clean_text)

        score_map = {}
        for s in scores_list:
            score_map[int(s.get("candidate_id", -1))] = float(s.get("relevance_score", 0.0))

        for idx, chunk in enumerate(chunks):
            score = score_map.get(idx, 0.0)
            chunk["rerank_score"] = score
            chunk["score"] = score / 10.0

        chunks.sort(key=lambda x: x.get("rerank_score", 0.0), reverse=True)
    except Exception as e:
        print(f"Reranking operation failed: {e}. Falling back to RRF ordering.")
        for chunk in chunks:
            chunk["rerank_score"] = chunk.get("rrf_score", 0.0)
            chunk["score"] = chunk.get("rrf_score", 0.0)

    return chunks


def retrieve_hybrid_context(
    db: Session,
    query: str,
    limit: int = 5,
    filters: Optional[Dict[str, Any]] = None,
    user_id: Optional[str] = None
) -> Tuple[List[Dict[str, Any]], str, str]:
    """
    Orchestrates the hybrid retrieval flow scoped to a specific user:
    1. Detects and translates the query language if needed.
    2. Runs vector search (filtered by user_id) and BM25 search (scoped to user).
    3. Blends rankings via RRF.
    4. Reranks the top candidates using Gemini.

    Returns:
        Tuple: (Reranked Chunks, Detected Language, English Translated Query)
    """
    lang, eng_query = detect_and_translate_query(query)

    # Both retrieval paths are scoped to the active user. Vector search
    # depends on a live embedding provider — if that provider is down,
    # fall back to BM25-only results instead of failing the whole query.
    try:
        vec_results = vector_store_service.search(eng_query, limit=15, filters=filters, user_id=user_id)
    except Exception as e:
        print(f"[Retrieval] Vector search failed, falling back to BM25-only: {e}")
        vec_results = []
    bm25_results = bm25_service.search(db, eng_query, user_id=user_id or "anonymous", limit=15)

    fused_results = reciprocal_rank_fusion(vec_results, bm25_results)

    top_candidates = fused_results[:10]
    if settings.RERANK_ENABLED:
        reranked = rerank_chunks(eng_query, top_candidates)
    else:
        reranked = top_candidates
        for c in reranked:
            c["score"] = c.get("rrf_score", 0.0)

    return reranked[:limit], lang, eng_query
