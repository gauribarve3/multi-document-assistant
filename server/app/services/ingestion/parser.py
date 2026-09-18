import hashlib
from typing import List, Dict, Any, Tuple
from app.services.ingestion.pdf_parser import parse_pdf
from app.services.ingestion.html_parser import parse_html
from app.services.ingestion.yt_parser import parse_youtube
from app.services.ingestion.media_parser import parse_image, parse_audio
from app.services.ingestion.structured_parser import parse_csv, parse_json
from app.services.pii import pii_redactor
from app.core.config import settings

def ingest_source(source_path_or_url: str, source_type: str) -> Tuple[List[Dict[str, Any]], str, List[Dict[str, Any]]]:
    """
    Main ingestion orchestrator. Dispatches parser, applies PII redaction 
    and returns document chunks, content SHA-256 hash, and PII logs.
    
    Args:
        source_path_or_url: Local file path or Web/YouTube URL
        source_type: One of PDF, WEB, YOUTUBE, AUDIO, IMAGE, CSV, JSON
        
    Returns:
        Tuple: (List of cleaned chunks, SHA-256 hash of original text, List of PII redaction logs)
    """
    # 1. Parse based on type
    s_type = source_type.upper()
    if s_type == "PDF":
        chunks, raw_text = parse_pdf(source_path_or_url)
    elif s_type == "WEB":
        chunks, raw_text = parse_html(source_path_or_url)
    elif s_type == "YOUTUBE":
        chunks, raw_text = parse_youtube(source_path_or_url)
    elif s_type == "AUDIO":
        chunks, raw_text = parse_audio(source_path_or_url)
    elif s_type == "IMAGE":
        chunks, raw_text = parse_image(source_path_or_url)
    elif s_type == "CSV":
        chunks, raw_text = parse_csv(source_path_or_url)
    elif s_type == "JSON":
        chunks, raw_text = parse_json(source_path_or_url)
    else:
        raise ValueError(f"Unsupported source modality: {source_type}")
        
    # 2. Compute SHA-256 hash of the original raw text
    sha256_hash = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
    
    # 3. Apply PII Redaction filters if enabled
    pii_logs = []
    processed_chunks = []
    for chunk in chunks:
        content = chunk["content"]
        metadata = chunk["metadata"]
        
        if settings.PII_REDACTION_ENABLED:
            clean_content, logs = pii_redactor.redact(content)
            pii_logs.extend(logs)
            processed_chunks.append({
                "content": clean_content,
                "raw_content": content,  # Preserve raw internally if needed for audits
                "metadata": metadata
            })
        else:
            processed_chunks.append({
                "content": content,
                "raw_content": content,
                "metadata": metadata
            })
            
    return processed_chunks, sha256_hash, pii_logs
