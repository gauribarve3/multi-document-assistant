import json
import re
import datetime
from typing import List, Dict, Any, Tuple
from sqlalchemy.orm import Session
from google import genai
from app.core.config import settings
from app.models.document import Document
from app.schemas.document import (
    QueryResponse, Citation, RetrievalChunk, SourceContribution, DriftAnalysis
)

GEMINI_MODEL = "gemini-2.5-flash"  # Alias that always resolves to Google's current flash model

def _extract_json(text: str) -> dict:
    """Robustly extract JSON from a model response that may include markdown wrapping."""
    try:
        return json.loads(text)
    except Exception:
        pass
    # Strip ```json ... ``` or ``` ... ``` wrapping
    clean = re.sub(r'```(?:json)?\s*', '', text).strip().rstrip('`').strip()
    try:
        return json.loads(clean)
    except Exception:
        pass
    # Find first {...} block
    match = re.search(r'\{.*\}', text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except Exception:
            pass
    raise ValueError(f"Cannot extract JSON from model response: {text[:300]}")

def run_grounded_qa(db: Session, query: str, chunks: List[Dict[str, Any]], detected_lang: str) -> QueryResponse:
    """
    Compiles context from chunks, calls Gemini for citation-focused synthesis,
    extracts inline citations, detects temporal drifts, and enforces domain boundaries.
    
    Returns:
        QueryResponse: Structured validation object
    """
    if not settings.GEMINI_API_KEY:
        return QueryResponse(
            query=query,
            answer="Gemini API Key is not configured. Please supply an API key in settings.",
            citations=[],
            retrieved_chunks=[],
            source_contributions=[],
            is_refused=True,
            missing_knowledge="API key configuration is missing."
        )
        
    if not chunks:
        return QueryResponse(
            query=query,
            answer="I do not have enough information to answer this question.",
            citations=[],
            retrieved_chunks=[],
            source_contributions=[],
            is_refused=True,
            missing_knowledge="No relevant documents were found in the knowledge database."
        )
        
    from app.core.ai_client import ai_client

    context_blocks = []
    doc_cache = {}
    
    # 1. Format context chunks
    for idx, c in enumerate(chunks):
        doc_id = c["document_id"]
        if doc_id not in doc_cache:
            doc = db.query(Document).filter(Document.id == doc_id).first()
            doc_cache[doc_id] = doc
            
        doc = doc_cache[doc_id]
        pub_date_str = "Unknown"
        if doc and doc.publication_date:
            pub_date_str = doc.publication_date.strftime("%Y-%m-%d")
            
        ref_label = f"Doc-{idx}"
        c["ref_label"] = ref_label
        c["pub_date"] = pub_date_str
        
        page_num = c["metadata"].get("page_number")
        timestamp = c["metadata"].get("timestamp")
        
        source_label = f"Title: {c['document_title']} | Modality: {c['source_type']} | Date: {pub_date_str}"
        if page_num:
            source_label += f" | Page: {page_num}"
        if timestamp:
            source_label += f" | Timestamp: {timestamp}"
            
        context_blocks.append(
            f"--- Reference Label: {ref_label} ---\n"
            f"Source Info: {source_label}\n"
            f"Content:\n{c['content']}"
        )
        
    context_str = "\n\n".join(context_blocks)
    
    # 2. Generative Instruction
    prompt = f"""You are a multi-source intelligence assistant. Your task is to answer the query below using ONLY the provided Context Blocks.

Query: {query}

Context Blocks:
{context_str}

CRITICAL INSTRUCTIONS:
1. CONCISENESS: Keep your answer SHORT — maximum 3 to 5 sentences total. Do not elaborate, list sub-points, or over-explain. State only the key fact(s) needed to answer the query.
2. GROUNDING: Answer the query ONLY using facts directly mentioned in the Context Blocks. Never use any external memory or make assumptions.
3. CITATIONS: For every assertion you include, append the matching Reference Label citation, e.g. "[Doc-0]". You can combine citations like "[Doc-0][Doc-1]".
4. KNOWLEDGE BOUNDARY: If the Context Blocks do not contain sufficient information to address the query, refuse to answer. Set the "is_refused" flag to true, start the "answer" field with: "I do not have enough information to answer this question.", and specify the missing knowledge.
5. DRIFT DETECTION: Look for contradictions or differences in numbers/claims across sources. If sources disagree with different publication dates, use drift_type "EVOLVING_KNOWLEDGE". Same-date contradictions use "CONTRADICTION".
6. OUTPUT STRUCTURE: Return your output as a single JSON object only.

JSON Structure:
{{
  "answer": "Concise grounded answer (max 3-5 sentences) with inline [Doc-X] citations, or the refusal message.",
  "is_refused": false,
  "missing_knowledge": null,
  "citations": [
    {{
      "reference_label": "Doc-0",
      "supporting_excerpt": "exact sentence copy from Doc-0 confirming the statement"
    }}
  ],
  "drift_analysis": {{
    "is_drift_detected": false,
    "drift_type": null,
    "explanation": null
  }}
}}
"""

    try:
        response_text = ai_client.generate_content(
            model=GEMINI_MODEL,
            prompt=prompt,
            response_mime_type="application/json"
        )
        data = _extract_json(response_text)
    except Exception as e:
        print(f"Error invoking Gemini QA model: {e}")
        return QueryResponse(
            query=query,
            answer="Failed to compile a response from the AI model.",
            citations=[],
            retrieved_chunks=[
                RetrievalChunk(
                    id=c["id"],
                    document_id=c["document_id"],
                    document_title=c["document_title"],
                    source_type=c["source_type"],
                    content=c["content"],
                    metadata=c["metadata"],
                    score=c["score"]
                ) for c in chunks
            ],
            source_contributions=[],
            is_refused=True,
            missing_knowledge=str(e)
        )
        
    answer = data.get("answer", "")
    is_refused = data.get("is_refused", False) or "I do not have enough information" in answer
    missing_knowledge = data.get("missing_knowledge")
    
    if "I do not have enough information" in answer:
        is_refused = True
        if not missing_knowledge:
            missing_knowledge = "The knowledge base chunks did not contain the answer."
            
    # Process citations
    citations_data = data.get("citations", [])
    citations: List[Citation] = []
    doc_cite_counts = {}
    
    for cite in citations_data:
        label = cite.get("reference_label")
        excerpt = cite.get("supporting_excerpt", "")
        
        matched_chunk = next((c for c in chunks if c["ref_label"] == label), None)
        if matched_chunk:
            doc_id = matched_chunk["document_id"]
            doc = doc_cache[doc_id]
            doc_title = matched_chunk["document_title"]
            doc_cite_counts[doc_title] = doc_cite_counts.get(doc_title, 0) + 1
            
            citations.append(Citation(
                document_id=doc_id,
                document_title=doc_title,
                source_type=matched_chunk["source_type"],
                source_url_path=doc.source_url_path if doc else "",
                chunk_index=matched_chunk["metadata"].get("chunk_index", 0),
                page_number=matched_chunk["metadata"].get("page_number"),
                timestamp=matched_chunk["metadata"].get("timestamp"),
                publication_date=matched_chunk["pub_date"],
                supporting_excerpt=excerpt
            ))
            
    # Source Contribution percentages
    source_contributions: List[SourceContribution] = []
    total_citations = len(citations)
    if total_citations > 0:
        for title, count in doc_cite_counts.items():
            source_contributions.append(SourceContribution(
                document_title=title,
                contribution_percentage=round((count / total_citations) * 100.0, 1)
            ))
    else:
        # Fallback to relative retrieval scores
        total_score = sum(c["score"] for c in chunks)
        if total_score > 0:
            doc_scores = {}
            for c in chunks:
                doc_scores[c["document_title"]] = doc_scores.get(c["document_title"], 0.0) + c["score"]
            for title, score in doc_scores.items():
                source_contributions.append(SourceContribution(
                    document_title=title,
                    contribution_percentage=round((score / total_score) * 100.0, 1)
                ))
                
    # Drift Analysis
    drift_data = data.get("drift_analysis", {})
    drift_analysis = DriftAnalysis(
        is_drift_detected=drift_data.get("is_drift_detected", False),
        drift_type=drift_data.get("drift_type"),
        explanation=drift_data.get("explanation")
    )
    
    # If query is refused, suggest top resources retrieved
    suggested_sources = []
    if is_refused:
        suggested_sources = list(set([c["document_title"] for c in chunks]))
        
    retrieved_chunks = [
        RetrievalChunk(
            id=c["id"],
            document_id=c["document_id"],
            document_title=c["document_title"],
            source_type=c["source_type"],
            content=c["content"],
            metadata=c["metadata"],
            score=c["score"]
        ) for c in chunks
    ]
    
    # Append the language metadata to answer text for explainability
    if detected_lang != "en" and not is_refused:
        # Translate the English answer back to the query language
        translated_answer = translate_text(answer, detected_lang)
        answer = f"{translated_answer}\n\n*(Source language: English. Query language: {detected_lang})*"
        
    return QueryResponse(
        query=query,
        answer=answer,
        citations=citations,
        retrieved_chunks=retrieved_chunks,
        source_contributions=source_contributions,
        drift_analysis=drift_analysis,
        is_refused=is_refused,
        missing_knowledge=missing_knowledge,
        suggested_sources=suggested_sources
    )

def translate_text(text: str, target_lang: str) -> str:
    """
    Translates text to target language using Gemini.
    """
    if not settings.GEMINI_API_KEY:
        return text
    from app.core.ai_client import ai_client
    prompt = f"Translate the following text into target language code '{target_lang}'. Do not add comments, only return the translation:\n\n{text}"
    try:
        response_text = ai_client.generate_content(
            model=GEMINI_MODEL,
            prompt=prompt
        )
        return response_text.strip()
    except Exception as e:
        print(f"Translation failed: {e}")
        return text

def generate_document_tldr(db: Session, document_id: str) -> str:
    """
    Retrieves document chunks, aggregates content, and generates a structured TLDR
    executive summary and bulleted takeaways using Gemini.
    """
    from app.models.document import DocumentChunk
    if not settings.GEMINI_API_KEY:
        return "Gemini API key is not configured."
        
    chunks = db.query(DocumentChunk).filter(DocumentChunk.document_id == document_id).order_by(DocumentChunk.chunk_index).limit(10).all()
    if not chunks:
        return "No content found for this document."
        
    text_content = "\n\n".join([c.content for c in chunks])
    from app.core.ai_client import ai_client
    
    prompt = (
        "Generate a structured TLDR summary for the following text. "
        "Provide a 1-sentence Executive Summary, followed by 3-5 bulleted Key Takeaways. "
        "Keep the language clear and strictly grounded.\n\n"
        f"Text:\n{text_content}"
    )
    
    try:
        response_text = ai_client.generate_content(
            model=GEMINI_MODEL,
            prompt=prompt
        )
        return response_text.strip()
    except Exception as e:
        return f"TLDR Generation Failed: {str(e)}"

def synthesize_documents_context(db: Session, document_ids: List[str], topic: str) -> str:
    """
    Retrieves key chunks from multiple documents and runs cross-document synthesis 
    and multi-source reasoning relative to a specific query topic.
    """
    from app.models.document import DocumentChunk, Document
    if not settings.GEMINI_API_KEY:
        return "Gemini API key is not configured."
        
    context_blocks = []
    for doc_id in document_ids:
        doc = db.query(Document).filter(Document.id == doc_id).first()
        if not doc:
            continue
        chunks = db.query(DocumentChunk).filter(DocumentChunk.document_id == doc_id).limit(3).all()
        doc_text = "\n".join([c.content for c in chunks])
        context_blocks.append(f"Document: {doc.title} (Date: {doc.publication_date})\nContent Snippet:\n{doc_text}")
        
    consolidated_context = "\n\n===\n\n".join(context_blocks)
    from app.core.ai_client import ai_client
    
    prompt = (
        f"Perform a multi-source reasoning analysis on the topic: '{topic}' "
        "using the retrieved document summaries below.\n"
        "Synthesize overlapping points, identify agreements, and call out temporal drift or "
        "contradictions explicitly.\n\n"
        f"Consolidated Sources:\n{consolidated_context}"
    )
    
    try:
        response_text = ai_client.generate_content(
            model=GEMINI_MODEL,
            prompt=prompt
        )
        return response_text.strip()
    except Exception as e:
        return f"Synthesis Failed: {str(e)}"

