import datetime
from sqlalchemy import Column, String, Integer, Text, Boolean, DateTime, Float, ForeignKey, JSON
from sqlalchemy.orm import relationship
from app.core.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    avatar_color = Column(String(20), default="#6366f1")
    password_hash = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    documents = relationship("Document", back_populates="user", cascade="all, delete-orphan")
    chat_sessions = relationship("ChatSession", back_populates="user", cascade="all, delete-orphan")

    @property
    def has_password(self) -> bool:
        return bool(self.password_hash)


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id = Column(String(36), primary_key=True, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(255), default="New Chat")
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    user = relationship("User", back_populates="chat_sessions")
    messages = relationship("ChatMessage", back_populates="session", cascade="all, delete-orphan")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(String(36), primary_key=True, index=True)
    session_id = Column(String(36), ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False)
    role = Column(String(20), nullable=False)  # "user" or "assistant"
    content = Column(Text, nullable=False)
    sources_json = Column(JSON, nullable=True)  # List of source dicts for assistant messages
    feedback = Column(String(10), nullable=True)  # "up" | "down" | None, assistant messages only
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    session = relationship("ChatSession", back_populates="messages")


class Document(Base):
    __tablename__ = "documents"

    id = Column(String(36), primary_key=True, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    title = Column(String(255), nullable=False)
    source_type = Column(String(50), nullable=False)  # PDF, WEB, YOUTUBE, AUDIO, STRUCTURED, IMAGE
    source_url_path = Column(Text, nullable=False)
    sha256_hash = Column(String(64), unique=False, nullable=False, index=True)
    publication_date = Column(DateTime, nullable=True)
    language = Column(String(10), default="en")
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    is_duplicate = Column(Boolean, default=False)
    duplicate_of_id = Column(String(36), nullable=True)
    duplicate_type = Column(String(50), nullable=True)  # EXACT, SEMANTIC
    pii_redacted = Column(Boolean, default=False)
    ingestion_status = Column(String(20), default="COMPLETED")  # PROCESSING, COMPLETED, FAILED
    ingestion_error = Column(Text, nullable=True)

    user = relationship("User", back_populates="documents")
    chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan")


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id = Column(String(36), primary_key=True, index=True)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    chunk_index = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    raw_content = Column(Text, nullable=True)
    metadata_json = Column(JSON, nullable=False)
    embedding_id = Column(String(255), nullable=True)

    document = relationship("Document", back_populates="chunks")


class DuplicationLog(Base):
    __tablename__ = "duplication_logs"

    id = Column(String(36), primary_key=True, index=True)
    original_document_id = Column(String(36), nullable=False)
    duplicate_document_id = Column(String(36), nullable=False)
    similarity_score = Column(Float, nullable=True)
    detected_at = Column(DateTime, default=datetime.datetime.utcnow)


class QACitationLog(Base):
    __tablename__ = "qa_citation_logs"

    id = Column(String(36), primary_key=True, index=True)
    user_id = Column(String(36), nullable=True, index=True)
    session_id = Column(String(36), nullable=True, index=True)
    query = Column(Text, nullable=False)
    generated_answer = Column(Text, nullable=False)
    latency_ms = Column(Float, nullable=True)
    total_tokens = Column(Integer, nullable=True)
    estimated_cost_usd = Column(Float, nullable=True)
    from_cache = Column(Boolean, default=False)
    llm_call_count = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
