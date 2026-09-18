"""
Async Ingestion Worker — runs the heavy ingestion pipeline
(parse → PII → hash → dedup → embed → index) in a background thread.

Called via FastAPI BackgroundTasks so the upload endpoint can return immediately.
"""

import os
import uuid
import traceback
from datetime import datetime
# pyrefly: ignore [missing-import]
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.config import settings
from app.models.document import Document, DocumentChunk, DuplicationLog
from app.services.ingestion.parser import ingest_source
from app.services.duplicate import calculate_hash, check_exact_duplicate
from app.services.vector_store import vector_store_service
from app.services.bm25 import bm25_service


def process_document_async(
    document_id: str,
    source_path_or_url: str,
    source_type: str,
    title: str,
    user_id: str | None,
    is_file_upload: bool = True,
):
    """
    Runs the full ingestion pipeline in a background thread.
    Updates the document's ingestion_status to COMPLETED or FAILED.
    """
    db: Session = SessionLocal()
    try:
        # 1. Parse and extract chunks
        chunks, content_hash, pii_logs = ingest_source(source_path_or_url, source_type)

        # 2. Update document hash and PII status
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            print(f"[IngestionWorker] Document {document_id} not found in DB. Aborting.")
            return

        doc.sha256_hash = content_hash
        doc.pii_redacted = len(pii_logs) > 0
        db.commit()

        # 3. Check exact duplicate
        exact_dup = check_exact_duplicate(db, content_hash)
        is_duplicate = False
        dup_of_id = None
        dup_type = None

        # Don't match against ourselves
        if exact_dup and exact_dup.id != document_id:
            is_duplicate = True
            dup_of_id = exact_dup.id
            dup_type = "EXACT"

        # 4. Store chunks in DB
        db_chunks = []
        for idx, chunk in enumerate(chunks):
            chunk_id = str(uuid.uuid4())
            new_chunk = DocumentChunk(
                id=chunk_id,
                document_id=document_id,
                chunk_index=idx,
                content=chunk["content"],
                raw_content=chunk.get("raw_content"),
                metadata_json=chunk["metadata"],
            )
            db.add(new_chunk)
            db_chunks.append({
                "id": chunk_id,
                "content": chunk["content"],
                "metadata_json": chunk["metadata"],
                "chunk_index": idx,
                "source_type": source_type.upper(),
                "title": title,
            })
        db.commit()

        # 5. Semantic duplicate check
        if not is_duplicate and db_chunks:
            first_chunk_text = db_chunks[0]["content"]
            matches = vector_store_service.search(first_chunk_text, limit=1, user_id=user_id)
            if matches and matches[0]["score"] > settings.SEMANTIC_DUP_THRESHOLD:
                is_duplicate = True
                dup_of_id = matches[0]["document_id"]
                dup_type = "SEMANTIC"

                dup_log = DuplicationLog(
                    id=str(uuid.uuid4()),
                    original_document_id=dup_of_id,
                    duplicate_document_id=document_id,
                    similarity_score=matches[0]["score"],
                )
                db.add(dup_log)

        # 6. Update duplicate status on document
        if is_duplicate:
            doc.is_duplicate = True
            doc.duplicate_of_id = dup_of_id
            doc.duplicate_type = dup_type
            db.commit()

            if dup_type == "EXACT" and exact_dup:
                dup_log = DuplicationLog(
                    id=str(uuid.uuid4()),
                    original_document_id=exact_dup.id,
                    duplicate_document_id=document_id,
                    similarity_score=1.0,
                )
                db.add(dup_log)
                db.commit()

        # 7. Index in vector store (non-duplicates only)
        if not is_duplicate:
            vector_store_service.add_chunks(document_id, db_chunks, user_id=user_id)
            bm25_service.invalidate_cache(user_id=user_id)

        # 8. Mark as completed
        doc.ingestion_status = "COMPLETED"
        db.commit()

        print(f"[IngestionWorker] [SUCCESS] Document '{title}' ({document_id}) ingested successfully. "
              f"Chunks: {len(db_chunks)}, Duplicate: {is_duplicate}")

    except Exception as e:
        # Log failure
        traceback.print_exc()
        # Clean up file on failure if it was a file upload
        if is_file_upload and os.path.exists(source_path_or_url):
            try:
                os.remove(source_path_or_url)
            except Exception:
                pass

        try:
            doc = db.query(Document).filter(Document.id == document_id).first()
            if doc:
                db.delete(doc)
                db.commit()
                print(f"[IngestionWorker] [CLEANED] Deleted failed document '{title}' ({document_id}) from DB")
        except Exception as delete_err:
            print(f"[IngestionWorker] Failed to delete document after failure: {delete_err}")

        print(f"[IngestionWorker] [FAILED] Document '{title}' ({document_id}) failed: {e}")

    finally:
        db.close()
