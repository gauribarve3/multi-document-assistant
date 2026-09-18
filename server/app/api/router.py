import json
import os
import queue
import re
import threading
import uuid
import shutil
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
# pyrefly: ignore [missing-import]
from fastapi import APIRouter, Depends, Header, HTTPException, UploadFile, File, Form, BackgroundTasks
# pyrefly: ignore [missing-import]
from fastapi.responses import JSONResponse, StreamingResponse
# pyrefly: ignore [missing-import]
from sqlalchemy.orm import Session

from app.core.database import get_db, SessionLocal
from app.core.config import settings
from app.core.security import hash_password, verify_password, create_session_token, verify_session_token
from app.models.document import Document, DocumentChunk, DuplicationLog, QACitationLog, User, ChatSession, ChatMessage
from app.schemas.document import (
    DocumentResponse, QueryRequest, QueryResponse, DuplicationLogResponse,
    UserCreate, UserResponse, UserLogin, LoginResponse, ChatSessionCreate, ChatSessionResponse, ChatMessageResponse,
    OrchestratedResponse, FeedbackRequest, FlaggedFeedbackItem
)
from app.agents.orchestrator import run_orchestrated_query
from app.agents.agent_logger import AgentAuditTrail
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
# AUTH
# ─────────────────────────────────────────────────────────────────────────────
# Each workspace ("user") is password-protected. Session tokens are opaque,
# signed, expiring strings (see app.core.security) sent as a Bearer token and
# verified on every request that touches a specific user's data.

def get_current_user_id(authorization: Optional[str] = Header(None)) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or malformed Authorization header")
    token = authorization[len("Bearer "):]
    user_id = verify_session_token(token)
    if not user_id:
        raise HTTPException(status_code=401, detail="Session expired or invalid — please log in again")
    return user_id


def require_self(user_id: str, current_user_id: str = Depends(get_current_user_id)) -> str:
    """Dependency for path/body user_id params: the token must belong to that same user."""
    if user_id != current_user_id:
        raise HTTPException(status_code=403, detail="You do not have access to this workspace")
    return current_user_id


@router.post("/auth/login", response_model=LoginResponse)
def login(payload: UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.name.ilike(payload.name.strip())).first()
    if not user:
        raise HTTPException(status_code=401, detail="No workspace with that name")

    if not user.password_hash:
        # Workspace predates authentication being added — the first password
        # anyone enters for it becomes its password from now on.
        user.password_hash = hash_password(payload.password)
        db.commit()
    elif not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Incorrect password")

    token = create_session_token(user.id)
    return LoginResponse(token=token, user=user)


# ─────────────────────────────────────────────────────────────────────────────
# USER ENDPOINTS
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/users", response_model=List[UserResponse])
def list_users(db: Session = Depends(get_db)):
    # Names/avatars only (no password data) — needed to render the login screen.
    return db.query(User).order_by(User.created_at).all()


@router.post("/users", response_model=UserResponse)
def create_user(payload: UserCreate, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.name.ilike(payload.name.strip())).first()
    if existing:
        raise HTTPException(status_code=409, detail="A workspace with that name already exists")
    if len(payload.password) < 4:
        raise HTTPException(status_code=400, detail="Password must be at least 4 characters")
    user = User(
        id=str(uuid.uuid4()),
        name=payload.name.strip(),
        avatar_color=payload.avatar_color or "#6366f1",
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.delete("/users/{user_id}")
def delete_user(user_id: str, db: Session = Depends(get_db), _: str = Depends(require_self)):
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
def list_chat_sessions(user_id: str, db: Session = Depends(get_db), _: str = Depends(require_self)):
    return db.query(ChatSession).filter(ChatSession.user_id == user_id).order_by(ChatSession.created_at.desc()).all()


@router.post("/users/{user_id}/chats", response_model=ChatSessionResponse)
def create_chat_session(user_id: str, payload: ChatSessionCreate, db: Session = Depends(get_db), _: str = Depends(require_self)):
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
def delete_chat_session(user_id: str, session_id: str, db: Session = Depends(get_db), _: str = Depends(require_self)):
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
def get_chat_messages(user_id: str, session_id: str, db: Session = Depends(get_db), _: str = Depends(require_self)):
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
    db: Session = Depends(get_db),
    current_user_id: str = Depends(get_current_user_id),
):
    if user_id and user_id != current_user_id:
        raise HTTPException(status_code=403, detail="You do not have access to this workspace")
    user_id = current_user_id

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
    db: Session = Depends(get_db),
    current_user_id: str = Depends(get_current_user_id),
):
    if user_id and user_id != current_user_id:
        raise HTTPException(status_code=403, detail="You do not have access to this workspace")
    user_id = current_user_id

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
def get_document_status(document_id: str, db: Session = Depends(get_db), current_user_id: str = Depends(get_current_user_id)):
    """Poll the ingestion status of a document."""
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if doc.user_id and doc.user_id != current_user_id:
        raise HTTPException(status_code=403, detail="You do not have access to this document")
    return {
        "document_id": doc.id,
        "title": doc.title,
        "ingestion_status": doc.ingestion_status or "COMPLETED",
        "ingestion_error": doc.ingestion_error,
        "is_duplicate": doc.is_duplicate,
    }


@router.get("/documents", response_model=List[DocumentResponse])
def list_documents(db: Session = Depends(get_db), current_user_id: str = Depends(get_current_user_id)):
    return db.query(Document).filter(Document.user_id == current_user_id).all()


@router.delete("/documents/{document_id}")
def delete_document(document_id: str, db: Session = Depends(get_db), current_user_id: str = Depends(get_current_user_id)):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if doc.user_id and doc.user_id != current_user_id:
        raise HTTPException(status_code=403, detail="You do not have access to this document")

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

def _persist_chat_turn(db: Session, user_id: Optional[str], session_id: Optional[str], query: str, response: OrchestratedResponse) -> Optional[str]:
    """Shared persistence logic used by both the sync and streaming chat endpoints.
    Returns the persisted assistant ChatMessage id (for feedback endpoints), if any."""
    assistant_msg_id = None
    if session_id:
        # Auto-title the session from first user message
        session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
        if session and session.title == "New Chat":
            session.title = query[:60] + ("..." if len(query) > 60 else "")
            db.commit()

        # Save user message
        user_msg = ChatMessage(
            id=str(uuid.uuid4()),
            session_id=session_id,
            role="user",
            content=query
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
        assistant_msg_id = str(uuid.uuid4())
        assistant_msg = ChatMessage(
            id=assistant_msg_id,
            session_id=session_id,
            role="assistant",
            content=response.answer,
            sources_json=sources_for_storage
        )
        db.add(assistant_msg)
        db.commit()

    # Log citation + per-query analytics metrics
    usage = response.usage
    log_entry = QACitationLog(
        id=str(uuid.uuid4()),
        user_id=user_id,
        session_id=session_id,
        query=query,
        generated_answer=response.answer,
        latency_ms=usage.total_duration_ms if usage else None,
        total_tokens=usage.total_tokens if usage else None,
        estimated_cost_usd=usage.estimated_cost_usd if usage else None,
        from_cache=response.from_cache,
        llm_call_count=usage.llm_call_count if usage else None,
    )
    db.add(log_entry)
    db.commit()

    return assistant_msg_id


@router.post("/chat/query", response_model=OrchestratedResponse)
def query_knowledge_base(request: QueryRequest, db: Session = Depends(get_db), current_user_id: str = Depends(get_current_user_id)):
    if request.user_id and request.user_id != current_user_id:
        raise HTTPException(status_code=403, detail="You do not have access to this workspace")
    user_id = current_user_id
    session_id = request.session_id

    # Run the full agent orchestration pipeline
    response = run_orchestrated_query(
        db=db,
        query=request.query,
        user_id=user_id,
        session_id=session_id,
        filters=request.filters,
        confirmed_gap_sources=request.confirmed_gap_sources,
    )

    response.message_id = _persist_chat_turn(db, user_id, session_id, request.query, response)

    return response


# Friendly, user-facing labels for the raw agent/action names emitted on the
# audit trail, shown as live progress while the pipeline is still running.
_STAGE_LABELS = {
    ("SemanticCache", "cache_hit"): "Found a cached answer for a similar question...",
    ("ClarificationAgent", "ambiguity_check"): "Checking whether the question needs clarifying...",
    ("MultiHopAgent", "detect_complexity"): "Planning how to break down the question...",
    ("CredibilityAgent", "score_sources"): "Scoring the credibility of matched sources...",
    ("GapDetectionAgent", "check_corpus"): "Checking whether the corpus covers this...",
    ("GapDetectionAgent", "web_search"): "Searching the web to fill a knowledge gap...",
    ("GapDetectionAgent", "discover_candidates"): "Found possible external sources — awaiting your approval...",
    ("GapDetectionAgent", "ingest_confirmed"): "Ingesting the sources you approved...",
    ("Orchestrator", "re_retrieve"): "Re-searching the corpus with new sources...",
    ("ConfidenceAgent", "score_confidence"): "Scoring answer confidence...",
    ("FollowupAgent", "suggest_followups"): "Thinking of good follow-up questions...",
}


@router.post("/chat/query/stream")
def query_knowledge_base_stream(request: QueryRequest, current_user_id: str = Depends(get_current_user_id)):
    """
    Same pipeline as /chat/query, but streams live stage-progress events over
    Server-Sent Events while the (multi-second, multi-LLM-call) pipeline runs,
    followed by one final event carrying the full OrchestratedResponse.

    Runs in a background thread with its own DB session, since the orchestrator
    is fully synchronous and a request-scoped `Depends(get_db)` session cannot
    safely be touched from the streaming generator at the same time.
    """
    if request.user_id and request.user_id != current_user_id:
        raise HTTPException(status_code=403, detail="You do not have access to this workspace")
    user_id = current_user_id
    session_id = request.session_id
    events: "queue.Queue" = queue.Queue()

    def on_log(entry: dict) -> None:
        label = _STAGE_LABELS.get((entry["agent_name"], entry["action"]), f"{entry['agent_name']}: {entry['action']}")
        events.put({"type": "progress", "agent_name": entry["agent_name"], "label": label})

    def worker():
        thread_db = SessionLocal()
        try:
            audit = AgentAuditTrail(on_log=on_log)
            response = run_orchestrated_query(
                db=thread_db,
                query=request.query,
                user_id=user_id,
                session_id=session_id,
                filters=request.filters,
                audit=audit,
                confirmed_gap_sources=request.confirmed_gap_sources,
            )
            response.message_id = _persist_chat_turn(thread_db, user_id, session_id, request.query, response)
            events.put({"type": "done", "response": json.loads(response.model_dump_json())})
        except Exception as e:
            events.put({"type": "error", "message": str(e)})
        finally:
            thread_db.close()
            events.put(None)  # sentinel: stream complete

    threading.Thread(target=worker, daemon=True).start()

    def event_stream():
        while True:
            item = events.get()
            if item is None:
                break
            yield f"data: {json.dumps(item)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


# ─────────────────────────────────────────────────────────────────────────────
# ANALYTICS / MISC ENDPOINTS
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/documents/{document_id}/tldr")
def get_document_tldr(document_id: str, db: Session = Depends(get_db), current_user_id: str = Depends(get_current_user_id)):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if doc.user_id and doc.user_id != current_user_id:
        raise HTTPException(status_code=403, detail="You do not have access to this document")
    tldr = generate_document_tldr(db, document_id)
    return {"document_id": document_id, "tldr": tldr}


@router.post("/documents/synthesize")
def synthesize_documents(
    document_ids: List[str],
    topic: str = "general analysis",
    db: Session = Depends(get_db),
    current_user_id: str = Depends(get_current_user_id),
):
    owned = db.query(Document).filter(Document.id.in_(document_ids)).all()
    if any(d.user_id and d.user_id != current_user_id for d in owned):
        raise HTTPException(status_code=403, detail="You do not have access to one or more of these documents")
    synthesis = synthesize_documents_context(db, document_ids, topic)
    return {"synthesis": synthesis}


@router.get("/duplicates/logs", response_model=List[DuplicationLogResponse])
def get_duplication_logs(db: Session = Depends(get_db), current_user_id: str = Depends(get_current_user_id)):
    logs = db.query(DuplicationLog).all()
    output = []
    for log in logs:
        orig = db.query(Document).filter(Document.id == log.original_document_id).first()
        dup = db.query(Document).filter(Document.id == log.duplicate_document_id).first()
        if orig and dup and orig.user_id == current_user_id:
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
def get_analytics_stats(db: Session = Depends(get_db), current_user_id: str = Depends(get_current_user_id)):
    q = db.query(Document).filter(Document.user_id == current_user_id)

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


# ─────────────────────────────────────────────────────────────────────────────
# FEEDBACK (thumbs up/down + needs-review queue)
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/users/{user_id}/chats/{session_id}/messages/{message_id}/feedback")
def submit_message_feedback(
    user_id: str, session_id: str, message_id: str,
    payload: FeedbackRequest,
    db: Session = Depends(get_db),
    _: str = Depends(require_self),
):
    if payload.rating not in ("up", "down"):
        raise HTTPException(status_code=400, detail="rating must be 'up' or 'down'")

    message = db.query(ChatMessage).join(ChatSession).filter(
        ChatMessage.id == message_id,
        ChatMessage.session_id == session_id,
        ChatSession.user_id == user_id,
        ChatMessage.role == "assistant",
    ).first()
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")

    message.feedback = payload.rating
    db.commit()

    # A downvote means this answer was wrong or unhelpful — don't let the
    # semantic cache keep serving it (or anything else cached) for this user.
    if payload.rating == "down":
        semantic_cache.invalidate(user_id)

    return {"message": "Feedback recorded", "rating": payload.rating}


@router.get("/users/{user_id}/feedback/flagged", response_model=List[FlaggedFeedbackItem])
def list_flagged_feedback(user_id: str, db: Session = Depends(get_db), _: str = Depends(require_self)):
    """Every assistant answer this user downvoted, for a 'needs review' queue."""
    flagged = db.query(ChatMessage).join(ChatSession).filter(
        ChatSession.user_id == user_id,
        ChatMessage.role == "assistant",
        ChatMessage.feedback == "down",
    ).order_by(ChatMessage.created_at.desc()).all()

    items = []
    for msg in flagged:
        # The query is the nearest preceding user message in the same session.
        preceding = db.query(ChatMessage).filter(
            ChatMessage.session_id == msg.session_id,
            ChatMessage.role == "user",
            ChatMessage.created_at <= msg.created_at,
        ).order_by(ChatMessage.created_at.desc()).first()

        session = db.query(ChatSession).filter(ChatSession.id == msg.session_id).first()
        items.append(FlaggedFeedbackItem(
            message_id=msg.id,
            session_id=msg.session_id,
            session_title=session.title if session else "Untitled",
            query=preceding.content if preceding else None,
            answer=msg.content,
            created_at=msg.created_at,
        ))
    return items


# ─────────────────────────────────────────────────────────────────────────────
# QUERY ANALYTICS OVER TIME
# ─────────────────────────────────────────────────────────────────────────────

_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "in", "on", "at", "to", "for",
    "of", "and", "or", "what", "how", "why", "does", "do", "did", "this", "that",
    "with", "from", "about", "which", "who", "when", "can", "you", "me", "my",
    "it", "as", "be", "has", "have", "had", "i", "we", "our", "your",
}


@router.get("/analytics/query-stats")
def get_query_analytics(
    days: int = 30,
    db: Session = Depends(get_db),
    current_user_id: str = Depends(get_current_user_id),
):
    """
    Aggregates the per-query analytics already captured in qa_citation_logs
    (latency, tokens, cost, cache hits) into daily trends plus a simple
    top-topics breakdown, for the Dashboard's "Query Analytics" section.
    """
    since = datetime.utcnow() - timedelta(days=days)
    logs = db.query(QACitationLog).filter(
        QACitationLog.user_id == current_user_id,
        QACitationLog.created_at >= since,
    ).order_by(QACitationLog.created_at).all()

    daily: Dict[str, Dict[str, Any]] = {}
    word_counts: Dict[str, int] = {}

    for log in logs:
        day = log.created_at.strftime("%Y-%m-%d")
        bucket = daily.setdefault(day, {"date": day, "query_count": 0, "cache_hits": 0, "total_cost_usd": 0.0})
        bucket["query_count"] += 1
        if log.from_cache:
            bucket["cache_hits"] += 1
        bucket["total_cost_usd"] += log.estimated_cost_usd or 0.0

        for word in re.findall(r"[a-zA-Z']+", log.query.lower()):
            if len(word) > 2 and word not in _STOPWORDS:
                word_counts[word] = word_counts.get(word, 0) + 1

    daily_series = []
    for bucket in sorted(daily.values(), key=lambda b: b["date"]):
        bucket["cache_hit_rate"] = round(bucket["cache_hits"] / bucket["query_count"] * 100, 1) if bucket["query_count"] else 0.0
        bucket["total_cost_usd"] = round(bucket["total_cost_usd"], 4)
        daily_series.append(bucket)

    top_topics = [
        {"word": w, "count": c}
        for w, c in sorted(word_counts.items(), key=lambda kv: kv[1], reverse=True)[:8]
    ]

    total_queries = len(logs)
    total_cache_hits = sum(1 for log in logs if log.from_cache)

    return {
        "days": days,
        "total_queries": total_queries,
        "overall_cache_hit_rate": round(total_cache_hits / total_queries * 100, 1) if total_queries else 0.0,
        "daily_series": daily_series,
        "top_topics": top_topics,
    }
