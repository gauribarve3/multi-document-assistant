"""
Gap Detection & Dynamic Ingestion Agent — detects insufficient corpus
coverage, searches the web for relevant public sources, ingests them,
and re-runs retrieval.
"""

import json
import re
import uuid
import hashlib
from typing import List, Dict, Any, Optional, Tuple

import requests
from bs4 import BeautifulSoup
from sqlalchemy.orm import Session

from app.agents.agent_logger import AgentAuditTrail, AgentTimer
from app.schemas.document import GapDetectionAudit, GapDiscoveredSource


# ── Confidence thresholds ────────────────────────────────────────────────────

SCORE_THRESHOLD = 0.25          # below this → corpus likely insufficient
MAX_INGESTION_PER_QUERY = 2     # never ingest more than 2 sources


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
    return []


# ── Web search via DuckDuckGo HTML scraping ──────────────────────────────────

def _search_duckduckgo(query: str, max_results: int = 5) -> List[Dict[str, str]]:
    """
    Search DuckDuckGo HTML version for results.
    Returns list of {url, title, snippet}.
    """
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    try:
        resp = requests.get(
            "https://html.duckduckgo.com/html/",
            params={"q": query},
            headers=headers,
            timeout=10,
        )
        resp.raise_for_status()
    except Exception as e:
        print(f"DuckDuckGo search failed: {e}")
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    results = []

    for result_div in soup.select(".result__body")[:max_results]:
        title_el = result_div.select_one(".result__title a")
        snippet_el = result_div.select_one(".result__snippet")

        if not title_el:
            continue

        href = title_el.get("href", "")
        # DuckDuckGo wraps URLs; try to extract the actual URL
        if "uddg=" in href:
            from urllib.parse import unquote, parse_qs, urlparse
            parsed = urlparse(href)
            qs = parse_qs(parsed.query)
            href = unquote(qs.get("uddg", [href])[0])

        results.append({
            "url": href,
            "title": title_el.get_text(strip=True),
            "snippet": snippet_el.get_text(strip=True) if snippet_el else "",
        })

    return results


# ── LLM-based search query generation ────────────────────────────────────────

def _generate_search_queries(query: str) -> List[str]:
    """Ask LLM to generate 2-3 targeted web search queries."""
    from app.core.ai_client import ai_client

    prompt = f"""Generate 2-3 web search queries that would help find public information to answer this question.
The searches should target authoritative, factual sources (government sites, journals, reputable news).

User Question: "{query}"

Return a JSON array of search query strings. Example:
["search query 1", "search query 2"]"""

    try:
        response_text = ai_client.generate_content(
            prompt=prompt,
            response_mime_type="application/json",
            model="gemini-2.0-flash",
        )
        queries = _extract_json_safe(response_text)
        if isinstance(queries, list):
            return [str(q) for q in queries[:3]]
    except Exception as e:
        print(f"Search query generation failed: {e}")

    # Fallback: use the original query
    return [query]


# ── LLM-based result ranking ─────────────────────────────────────────────────

def _rank_search_results(
    query: str,
    results: List[Dict[str, str]],
) -> List[Dict[str, str]]:
    """Rank search results by relevance using LLM."""
    if len(results) <= 2:
        return results

    from app.core.ai_client import ai_client

    candidates_str = "\n".join(
        f"[{i}] Title: {r['title']} | Snippet: {r['snippet'][:150]}"
        for i, r in enumerate(results)
    )

    prompt = f"""Rank these web search results by relevance and credibility for answering:
"{query}"

Candidates:
{candidates_str}

Return a JSON array of the candidate indices in order of most relevant first.
Example: [2, 0, 4, 1, 3]"""

    try:
        response_text = ai_client.generate_content(
            prompt=prompt,
            response_mime_type="application/json",
            model="gemini-2.0-flash",
        )
        ranking = _extract_json_safe(response_text)
        if isinstance(ranking, list):
            ranked = []
            for idx in ranking:
                if isinstance(idx, int) and 0 <= idx < len(results):
                    ranked.append(results[idx])
            # Append any not-ranked results at the end
            for r in results:
                if r not in ranked:
                    ranked.append(r)
            return ranked
    except Exception as e:
        print(f"Result ranking failed: {e}")

    return results


# ── Dynamic ingestion ────────────────────────────────────────────────────────

def _ingest_url(
    db: Session,
    url: str,
    title: str,
    user_id: str,
) -> bool:
    """Ingest a single URL into the user's corpus using the existing pipeline."""
    from app.services.ingestion.html_parser import parse_html
    from app.models.document import Document, DocumentChunk
    from app.services.vector_store import vector_store_service
    from app.services.bm25 import bm25_service

    try:
        chunks, full_text = parse_html(url)
        if not chunks:
            return False

        doc_id = str(uuid.uuid4())
        sha256 = hashlib.sha256(full_text.encode()).hexdigest()

        new_doc = Document(
            id=doc_id,
            user_id=user_id,
            title=f"[Auto] {title[:100]}",
            source_type="WEB",
            source_url_path=url,
            sha256_hash=sha256,
            is_duplicate=False,
            pii_redacted=False,
        )
        db.add(new_doc)
        db.flush()

        db_chunks = []
        for idx, chunk_data in enumerate(chunks):
            chunk_id = str(uuid.uuid4())
            chunk_obj = DocumentChunk(
                id=chunk_id,
                document_id=doc_id,
                chunk_index=idx,
                content=chunk_data["content"],
                metadata_json=chunk_data.get("metadata", {}),
            )
            db.add(chunk_obj)
            db_chunks.append({
                "id": chunk_id,
                "content": chunk_data["content"],
                "metadata_json": chunk_data.get("metadata", {}),
                "chunk_index": idx,
                "source_type": "WEB",
                "title": f"[Auto] {title[:100]}",
            })

        db.commit()
        vector_store_service.add_chunks(doc_id, db_chunks, user_id=user_id)
        bm25_service.invalidate_cache(user_id=user_id)
        return True
    except Exception as e:
        print(f"Dynamic ingestion failed for {url}: {e}")
        db.rollback()
        return False


# ── Main gap detection pipeline ──────────────────────────────────────────────

def detect_and_fill_gap(
    db: Session,
    query: str,
    chunks: List[Dict[str, Any]],
    is_refused: bool,
    user_id: str,
    audit: AgentAuditTrail,
) -> Tuple[GapDetectionAudit, bool]:
    """
    Detect if retrieval is insufficient and attempt to fill the gap
    by discovering and ingesting public web sources.

    Returns:
        (GapDetectionAudit, should_re_retrieve: bool)
    """
    with AgentTimer() as timer:
        # Step 1: Check if gap exists
        gap_detected = False
        reason = ""

        if is_refused:
            gap_detected = True
            reason = "QA model refused to answer — insufficient evidence in corpus"
        elif not chunks:
            gap_detected = True
            reason = "No chunks retrieved from corpus"
        else:
            avg_score = sum(c.get("score", 0) for c in chunks) / len(chunks)
            top_score = max(c.get("score", 0) for c in chunks)
            if top_score < SCORE_THRESHOLD:
                gap_detected = True
                reason = f"Top retrieval score ({top_score:.3f}) below threshold ({SCORE_THRESHOLD})"

        if not gap_detected:
            audit.log(
                agent_name="GapDetectionAgent",
                action="check_corpus",
                input_summary=f"Query: {query[:80]}",
                output_summary="Corpus sufficient — no gap detected",
                reasoning="Retrieval scores above threshold and QA not refused",
                duration_ms=timer.elapsed_ms,
            )
            return GapDetectionAudit(gap_detected=False), False

        # Step 2: Generate search queries
        search_queries = _generate_search_queries(query)

        # Step 3: Search the web
        all_results = []
        for sq in search_queries:
            results = _search_duckduckgo(sq, max_results=4)
            all_results.extend(results)

        # Deduplicate by URL
        seen_urls = set()
        unique_results = []
        for r in all_results:
            if r["url"] not in seen_urls:
                seen_urls.add(r["url"])
                unique_results.append(r)

        if not unique_results:
            audit.log(
                agent_name="GapDetectionAgent",
                action="web_search",
                input_summary=f"Searched for: {search_queries}",
                output_summary="No web results found",
                reasoning=reason,
                duration_ms=timer.elapsed_ms,
            )
            return GapDetectionAudit(
                gap_detected=True,
                reason=reason,
                search_queries=search_queries,
            ), False

        # Step 4: Rank results
        ranked_results = _rank_search_results(query, unique_results)

        # Step 5: Ingest top N
        discovered = []
        ingested_count = 0
        for r in ranked_results:
            was_ingested = False
            if ingested_count < MAX_INGESTION_PER_QUERY:
                success = _ingest_url(db, r["url"], r["title"], user_id)
                if success:
                    ingested_count += 1
                    was_ingested = True

            discovered.append(GapDiscoveredSource(
                url=r["url"],
                title=r["title"],
                snippet=r.get("snippet", ""),
                was_ingested=was_ingested,
            ))

    audit.log(
        agent_name="GapDetectionAgent",
        action="discover_and_ingest",
        input_summary=f"Gap: {reason}. Searched: {search_queries}",
        output_summary=f"Found {len(discovered)} sources, ingested {ingested_count}",
        reasoning=f"Corpus was insufficient. Discovered {len(unique_results)} candidate sources, "
                  f"ranked by relevance, ingested top {ingested_count}.",
        duration_ms=timer.elapsed_ms,
    )

    gap_audit = GapDetectionAudit(
        gap_detected=True,
        reason=reason,
        search_queries=search_queries,
        discovered_sources=discovered,
        ingested_count=ingested_count,
        retrieval_improved=ingested_count > 0,
    )

    return gap_audit, ingested_count > 0
