"""
Source Credibility Agent — scores each source for trustworthiness
and re-weights retrieval results accordingly.
"""

import json
import re
from typing import List, Dict, Any, Optional
from urllib.parse import urlparse

from app.agents.agent_logger import AgentAuditTrail, AgentTimer
from app.schemas.document import CredibilityBadge


# ── Rule-based domain heuristics ─────────────────────────────────────────────

_TIER1_DOMAINS = {
    "gov", "mil",  # government
}
_TIER1_PATTERNS = [
    "arxiv.org", "pubmed", "ncbi.nlm.nih.gov", "doi.org",
    "nature.com", "science.org", "springer.com", "wiley.com",
    "ieee.org", "acm.org", "thelancet.com", "nejm.org",
    "who.int", "un.org", "worldbank.org",
]

_TIER2_DOMAINS = {
    "edu", "ac.uk", "ac.jp",  # academic
}
_TIER2_PATTERNS = [
    "reuters.com", "bbc.com", "bbc.co.uk", "nytimes.com",
    "washingtonpost.com", "apnews.com", "theguardian.com",
    "economist.com", "ft.com", "bloomberg.com",
    "wikipedia.org",
]

_TIER4_PATTERNS = [
    "reddit.com", "quora.com", "stackoverflow.com",
    "medium.com", "substack.com", "tumblr.com",
    "facebook.com", "twitter.com", "x.com",
]

_TIER_META = {
    "T1": {"score": 0.95, "label": "Peer-Reviewed / Official"},
    "T2": {"score": 0.80, "label": "News / Academic Institution"},
    "T3": {"score": 0.60, "label": "Blog / Company Article"},
    "T4": {"score": 0.35, "label": "User-Generated Content"},
}


def _classify_by_url(url: str) -> Optional[str]:
    """Attempt rule-based tier classification from URL domain."""
    if not url:
        return None
    try:
        parsed = urlparse(url)
        domain = parsed.netloc.lower().lstrip("www.")
    except Exception:
        return None

    tld = domain.split(".")[-1] if "." in domain else ""

    # Tier 1 checks
    if tld in _TIER1_DOMAINS:
        return "T1"
    for pat in _TIER1_PATTERNS:
        if pat in domain:
            return "T1"

    # Tier 2 checks
    if tld in _TIER2_DOMAINS:
        return "T2"
    for pat in _TIER2_PATTERNS:
        if pat in domain:
            return "T2"

    # Tier 4 checks
    for pat in _TIER4_PATTERNS:
        if pat in domain:
            return "T4"

    return None  # ambiguous → defer to LLM


def _classify_by_source_type(source_type: str) -> Optional[str]:
    """Heuristic classification from document source_type."""
    st = (source_type or "").upper()
    if st == "PDF":
        return "T2"  # PDFs are often reports/papers; default T2
    if st == "YOUTUBE":
        return "T3"
    if st in ("CSV", "JSON"):
        return "T2"  # structured data is usually institutional
    return None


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
    return {}


def score_source_credibility(
    title: str,
    source_url: str,
    source_type: str,
    use_llm_fallback: bool = True,
    audit: Optional[AgentAuditTrail] = None,
) -> CredibilityBadge:
    """
    Score a single source and return a CredibilityBadge.
    Uses rule-based heuristics first; falls back to LLM for ambiguous sources.
    """
    tier = _classify_by_url(source_url)
    reasoning = f"URL domain heuristic matched tier {tier}" if tier else ""

    if not tier:
        tier = _classify_by_source_type(source_type)
        if tier:
            reasoning = f"Source type '{source_type}' mapped to tier {tier}"

    if not tier and use_llm_fallback:
        tier, reasoning = _llm_classify(title, source_url, source_type)

    if not tier:
        tier = "T3"
        reasoning = "Default tier — no strong signals detected"

    meta = _TIER_META[tier]
    return CredibilityBadge(
        tier=tier,
        score=meta["score"],
        label=meta["label"],
        reasoning=reasoning,
    )


def _llm_classify(title: str, source_url: str, source_type: str) -> tuple:
    """Use LLM to classify source credibility when heuristics are inconclusive."""
    from app.core.ai_client import ai_client

    prompt = f"""Classify this source into one of four credibility tiers.

Source Title: {title}
Source URL: {source_url or 'N/A (local file)'}
Source Type: {source_type}

Tiers:
T1 — Peer-reviewed journals, government publications, official reports
T2 — Major news organizations, academic institutions
T3 — Blogs, company articles, general websites
T4 — User-generated content, forums, social media

Return JSON:
{{
  "tier": "T1" | "T2" | "T3" | "T4",
  "reasoning": "Brief explanation"
}}"""

    try:
        response_text = ai_client.generate_content(
            prompt=prompt,
            response_mime_type="application/json",
            model="gemini-2.5-flash",
        )
        data = _extract_json_safe(response_text)
        tier = data.get("tier", "T3")
        if tier not in _TIER_META:
            tier = "T3"
        return tier, data.get("reasoning", "LLM classification")
    except Exception as e:
        print(f"Credibility LLM fallback failed: {e}")
        return "T3", "LLM classification failed — defaulting to T3"


def score_chunks_credibility(
    chunks: List[Dict[str, Any]],
    audit: AgentAuditTrail,
) -> Dict[str, CredibilityBadge]:
    """
    Score credibility for all unique sources in a set of retrieved chunks.
    Returns a dict keyed by document_title.
    Also re-weights chunk scores by credibility.
    """
    with AgentTimer() as timer:
        seen_titles = set()
        badges: Dict[str, CredibilityBadge] = {}

        for chunk in chunks:
            title = chunk.get("document_title", "Unknown")
            if title in seen_titles:
                continue
            seen_titles.add(title)

            source_url = chunk.get("metadata", {}).get("source_url_path", "")
            source_type = chunk.get("source_type", "")

            badge = score_source_credibility(
                title=title,
                source_url=source_url,
                source_type=source_type,
                use_llm_fallback=True,
                audit=audit,
            )
            badges[title] = badge

        # Re-weight chunk scores:  final = retrieval_score * 0.7 + credibility * 0.3
        for chunk in chunks:
            title = chunk.get("document_title", "Unknown")
            badge = badges.get(title)
            if badge:
                raw_score = chunk.get("score", 0.0)
                chunk["score"] = raw_score * 0.7 + badge.score * 0.3

        # Re-sort by weighted score
        chunks.sort(key=lambda c: c.get("score", 0.0), reverse=True)

    summary_parts = [f"{t}: {b.tier}" for t, b in badges.items()]
    audit.log(
        agent_name="CredibilityAgent",
        action="score_sources",
        input_summary=f"Scored {len(badges)} unique sources",
        output_summary=", ".join(summary_parts) or "No sources",
        reasoning="Rule-based heuristics + LLM fallback for ambiguous sources",
        duration_ms=timer.elapsed_ms,
    )

    return badges
