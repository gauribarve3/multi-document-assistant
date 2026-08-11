import os
import uuid
import shutil
from datetime import datetime
from typing import List, Optional, Dict, Any
# pyrefly: ignore [missing-import]
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, BackgroundTasks
# pyrefly: ignore [missing-import]
from fastapi.responses import JSONResponse
# pyrefly: ignore [missing-import]
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.config import settings
from app.models.document import Document, DocumentChunk, DuplicationLog, QACitationLog, User, ChatSession, ChatMessage
from app.schemas.document import (
    DocumentResponse, QueryRequest, QueryResponse, DuplicationLogResponse,
    UserCreate, UserResponse, ChatSessionCreate, ChatSessionResponse, ChatMessageResponse,
    OrchestratedResponse
)
from app.agents.orchestrator import run_orchestrated_query
from app.services.ingestion.parser import ingest_source
from app.services.ingestion.ingestion_worker import process_document_async
from app.services.duplicate import calculate_hash, check_exact_duplicate
from app.services.vector_store import vector_store_service
from app.services.bm25 import bm25_service
from app.services.retrieval import retrieve_hybrid_context
from app.services.qa import run_grounded_qa, generate_document_tldr, synthesize_documents_context
from app.services.semantic_cache import semantic_cache

router = APIRouter()

UPLOAD_DIR = "./uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)


# ─────────────────────────────────────────────────────────────────────────────
# USER ENDPOINTS
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/users", response_model=List[UserResponse])
def list_users(db: Session = Depends(get_db)):
    return db.query(User).order_by(User.created_at).all()


@router.post("/users", response_model=UserResponse)
def create_user(payload: UserCreate, db: Session = Depends(get_db)):
    # Idempotent: return existing user if name already taken (case-insensitive)
    existing = db.query(User).filter(User.name.ilike(payload.name.strip())).first()
    if existing:
        return existing
    user = User(
        id=str(uuid.uuid4()),
        name=payload.name.strip(),
        avatar_color=payload.avatar_color or "#6366f1"
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.delete("/users/{user_id}")
def delete_user(user_id: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    db.delete(user)
    db.commit()
    return {"message": "User deleted"}


# ─────────────────────────────────────────────────────────────────────────────
# CHAT SESSION ENDPOINTS
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/users/{user_id}/chats", response_model=List[ChatSessionResponse])
def list_chat_sessions(user_id: str, db: Session = Depends(get_db)):
    return db.query(ChatSession).filter(ChatSession.user_id == user_id).order_by(ChatSession.created_at.desc()).all()


@router.post("/users/{user_id}/chats", response_model=ChatSessionResponse)
def create_chat_session(user_id: str, payload: ChatSessionCreate, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    session = ChatSession(
        id=str(uuid.uuid4()),
        user_id=user_id,
        title=payload.title or "New Chat"
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


@router.delete("/users/{user_id}/chats/{session_id}")
def delete_chat_session(user_id: str, session_id: str, db: Session = Depends(get_db)):
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_id == user_id
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    db.delete(session)
    db.commit()
    return {"message": "Chat session deleted"}


@router.get("/users/{user_id}/chats/{session_id}/messages", response_model=List[ChatMessageResponse])
def get_chat_messages(user_id: str, session_id: str, db: Session = Depends(get_db)):
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_id == user_id
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail="Chat session not found")
    return db.query(ChatMessage).filter(
        ChatMessage.session_id == session_id
    ).order_by(ChatMessage.created_at).all()


# ─────────────────────────────────────────────────────────────────────────────
# DOCUMENT ENDPOINTS
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/documents/upload", response_model=DocumentResponse)
def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    source_type: str = Form(...),
    title: str = Form(...),
    user_id: Optional[str] = Form(None),
    publication_date: Optional[str] = Form(None),
    language: Optional[str] = Form("en"),
    db: Session = Depends(get_db)
):
    file_id = str(uuid.uuid4())
    _, ext = os.path.splitext(file.filename)
    saved_path = os.path.join(UPLOAD_DIR, f"{file_id}{ext}")

    with open(saved_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    pub_date = None
    if publication_date:
        try:
            pub_date = datetime.strptime(publication_date, "%Y-%m-%d")
        except ValueError:
            pub_date = datetime.utcnow()

    doc_id = str(uuid.uuid4())

    # Create document immediately with PROCESSING status
    new_doc = Document(
        id=doc_id,
        user_id=user_id,
        title=title,
        source_type=source_type.upper(),
        source_url_path=saved_path,
        sha256_hash="pending",
        publication_date=pub_date or datetime.utcnow(),
        language=language,
        ingestion_status="PROCESSING",
    )

    db.add(new_doc)
    db.commit()
    db.refresh(new_doc)

    # Enqueue heavy processing to background
    background_tasks.add_task(
        process_document_async,
        document_id=doc_id,
        source_path_or_url=saved_path,
        source_type=source_type,
        title=title,
        user_id=user_id,
        is_file_upload=True,
    )

    # Invalidate semantic cache for this user since corpus is changing
    if user_id:
        semantic_cache.invalidate(user_id)

    return new_doc


@router.post("/documents/url", response_model=DocumentResponse)
def ingest_url(
    background_tasks: BackgroundTasks,
    url: str = Form(...),
    source_type: str = Form(...),
    title: str = Form(...),
    user_id: Optional[str] = Form(None),
    publication_date: Optional[str] = Form(None),
    language: Optional[str] = Form("en"),
    db: Session = Depends(get_db)
):
    pub_date = None
    if publication_date:
        try:
            pub_date = datetime.strptime(publication_date, "%Y-%m-%d")
        except ValueError:
            pub_date = datetime.utcnow()

    doc_id = str(uuid.uuid4())

    new_doc = Document(
        id=doc_id,
        user_id=user_id,
        title=title,
        source_type=source_type.upper(),
        source_url_path=url,
        sha256_hash="pending",
        publication_date=pub_date or datetime.utcnow(),
        language=language,
        ingestion_status="PROCESSING",
    )

    db.add(new_doc)
    db.commit()
    db.refresh(new_doc)

    # Enqueue heavy processing to background
    background_tasks.add_task(
        process_document_async,
        document_id=doc_id,
        source_path_or_url=url,
        source_type=source_type,
        title=title,
        user_id=user_id,
        is_file_upload=False,
    )

    # Invalidate semantic cache for this user since corpus is changing
    if user_id:
        semantic_cache.invalidate(user_id)

    return new_doc


@router.get("/documents/{document_id}/status")
def get_document_status(document_id: str, db: Session = Depends(get_db)):
    """Poll the ingestion status of a document."""
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return {
        "document_id": doc.id,
        "title": doc.title,
        "ingestion_status": doc.ingestion_status or "COMPLETED",
        "ingestion_error": doc.ingestion_error,
        "is_duplicate": doc.is_duplicate,
    }


@router.get("/documents", response_model=List[DocumentResponse])
def list_documents(user_id: Optional[str] = None, db: Session = Depends(get_db)):
    q = db.query(Document)
    if user_id:
        q = q.filter(Document.user_id == user_id)
    return q.all()


@router.delete("/documents/{document_id}")
def delete_document(document_id: str, db: Session = Depends(get_db)):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    user_id = doc.user_id
    
    # 1. Delete physical file from disk
    if doc.source_url_path and os.path.exists(doc.source_url_path):
        try:
            os.remove(doc.source_url_path)
            print(f"[Router] Deleted physical file: {doc.source_url_path}")
        except Exception as e:
            print(f"[Router] Failed to delete file {doc.source_url_path}: {e}")

    # 2. Delete chunks from ChromaDB
    vector_store_service.delete_document(document_id)
    
    # 3. Delete document row from SQL DB (cascades to chunks)
    db.delete(doc)
    db.commit()
    
    # 4. Invalidate local services caches (BM25 and Semantic cache)
    bm25_service.invalidate_cache(user_id=user_id)
    semantic_cache.invalidate(user_id or "anonymous")
    
    return {"message": "Document deleted successfully"}


# ─────────────────────────────────────────────────────────────────────────────
# CHAT / QUERY ENDPOINT
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/chat/query", response_model=OrchestratedResponse)
def query_knowledge_base(request: QueryRequest, db: Session = Depends(get_db)):
    user_id = request.user_id
    session_id = request.session_id

    # Run the full agent orchestration pipeline
    response = run_orchestrated_query(
        db=db,
        query=request.query,
        user_id=user_id,
        session_id=session_id,
        filters=request.filters,
    )

    # Persist messages to chat session if session_id provided
    if session_id:
        # Auto-title the session from first user message
        session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
        if session and session.title == "New Chat":
            session.title = request.query[:60] + ("..." if len(request.query) > 60 else "")
            db.commit()

        # Save user message
        user_msg = ChatMessage(
            id=str(uuid.uuid4()),
            session_id=session_id,
            role="user",
            content=request.query
        )
        db.add(user_msg)

        # Build compact sources list for persistence
        sources_for_storage = [
            {
                "document_title": sc.document_title,
                "contribution_percentage": sc.contribution_percentage
            }
            for sc in response.source_contributions
        ]

        # Save assistant message with sources
        assistant_msg = ChatMessage(
            id=str(uuid.uuid4()),
            session_id=session_id,
            role="assistant",
            content=response.answer,
            sources_json=sources_for_storage
        )
        db.add(assistant_msg)
        db.commit()

    # Log citation metrics
    log_entry = QACitationLog(
        id=str(uuid.uuid4()),
        user_id=user_id,
        session_id=session_id,
        query=request.query,
        generated_answer=response.answer
    )
    db.add(log_entry)
    db.commit()

    return response


# ─────────────────────────────────────────────────────────────────────────────
# ANALYTICS / MISC ENDPOINTS
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/documents/{document_id}/tldr")
def get_document_tldr(document_id: str, db: Session = Depends(get_db)):
    tldr = generate_document_tldr(db, document_id)
    return {"document_id": document_id, "tldr": tldr}


@router.post("/documents/synthesize")
def synthesize_documents(
    document_ids: List[str],
    topic: str = "general analysis",
    db: Session = Depends(get_db)
):
    synthesis = synthesize_documents_context(db, document_ids, topic)
    return {"synthesis": synthesis}


@router.get("/duplicates/logs", response_model=List[DuplicationLogResponse])
def get_duplication_logs(db: Session = Depends(get_db)):
    logs = db.query(DuplicationLog).all()
    output = []
    for log in logs:
        orig = db.query(Document).filter(Document.id == log.original_document_id).first()
        dup = db.query(Document).filter(Document.id == log.duplicate_document_id).first()
        if orig and dup:
            output.append(DuplicationLogResponse(
                id=log.id,
                original_document_id=log.original_document_id,
                original_title=orig.title,
                duplicate_document_id=log.duplicate_document_id,
                duplicate_title=dup.title,
                similarity_score=log.similarity_score,
                detected_at=log.detected_at
            ))
    return output


@router.get("/analytics/stats")
def get_analytics_stats(user_id: Optional[str] = None, db: Session = Depends(get_db)):
    q = db.query(Document)
    if user_id:
        q = q.filter(Document.user_id == user_id)

    total_docs = q.count()
    duplicate_docs = q.filter(Document.is_duplicate == True).count()
    pii_redacted_docs = q.filter(Document.pii_redacted == True).count()

    modalities = ["PDF", "WEB", "YOUTUBE", "AUDIO", "IMAGE", "CSV", "JSON"]
    modality_counts = {}
    for m in modalities:
        modality_counts[m] = q.filter(Document.source_type == m).count()

    return {
        "total_documents": total_docs,
        "duplicate_documents": duplicate_docs,
        "pii_redacted_documents": pii_redacted_docs,
        "modality_distribution": modality_counts
    }
