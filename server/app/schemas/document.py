from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime


# ─── User ────────────────────────────────────────────────────────────────────

class UserCreate(BaseModel):
    name: str
    password: str
    avatar_color: Optional[str] = "#6366f1"

class UserResponse(BaseModel):
    id: str
    name: str
    avatar_color: str
    created_at: datetime
    has_password: bool = True

    class Config:
        from_attributes = True

class UserLogin(BaseModel):
    name: str
    password: str

class LoginResponse(BaseModel):
    token: str
    user: UserResponse


# ─── Chat Session ─────────────────────────────────────────────────────────────

class ChatSessionCreate(BaseModel):
    title: Optional[str] = "New Chat"

class ChatSessionResponse(BaseModel):
    id: str
    user_id: str
    title: str
    created_at: datetime

    class Config:
        from_attributes = True

class ChatMessageResponse(BaseModel):
    id: str
    session_id: str
    role: str  # "user" or "assistant"
    content: str
    sources_json: Optional[List[Dict[str, Any]]] = None
    created_at: datetime

    class Config:
        from_attributes = True


# ─── Document ─────────────────────────────────────────────────────────────────

class DocumentBase(BaseModel):
    title: str
    source_type: str
    source_url_path: str
    publication_date: Optional[datetime] = None
    language: Optional[str] = "en"

class DocumentCreate(DocumentBase):
    sha256_hash: str

class DocumentResponse(DocumentBase):
    id: str
    user_id: Optional[str] = None
    created_at: datetime
    is_duplicate: bool
    duplicate_of_id: Optional[str] = None
    duplicate_type: Optional[str] = None
    pii_redacted: bool
    ingestion_status: Optional[str] = "COMPLETED"
    ingestion_error: Optional[str] = None

    class Config:
        from_attributes = True

class DocumentChunkResponse(BaseModel):
    id: str
    document_id: str
    chunk_index: int
    content: str
    metadata_json: Dict[str, Any]

    class Config:
        from_attributes = True


# ─── Retrieval / QA ───────────────────────────────────────────────────────────

class Citation(BaseModel):
    document_id: str
    document_title: str
    source_type: str
    source_url_path: str
    chunk_index: int
    page_number: Optional[int] = None
    timestamp: Optional[str] = None
    publication_date: Optional[str] = None
    supporting_excerpt: str

class SourceContribution(BaseModel):
    document_title: str
    contribution_percentage: float

class RetrievalChunk(BaseModel):
    id: str
    document_id: str
    document_title: str
    source_type: str
    content: str
    metadata: Dict[str, Any]
    score: float

class QueryRequest(BaseModel):
    query: str
    user_id: Optional[str] = None
    session_id: Optional[str] = None
    filters: Optional[Dict[str, Any]] = None
    # When set, skips gap discovery/confirmation and directly ingests these
    # specific sources (echoed back from a prior GapDetectionAudit.discovered_sources
    # that the user approved) — each a {"url", "title", "snippet"} dict.
    confirmed_gap_sources: Optional[List[Dict[str, str]]] = None

class DriftAnalysis(BaseModel):
    is_drift_detected: bool
    drift_type: Optional[str] = None  # CONTRADICTION or EVOLVING_KNOWLEDGE
    explanation: Optional[str] = None

class QueryResponse(BaseModel):
    query: str
    answer: str
    citations: List[Citation]
    retrieved_chunks: List[RetrievalChunk]
    source_contributions: List[SourceContribution]
    drift_analysis: Optional[DriftAnalysis] = None
    is_refused: bool
    missing_knowledge: Optional[str] = None
    suggested_sources: List[str] = []

class DuplicationLogResponse(BaseModel):
    id: str
    original_document_id: str
    original_title: str
    duplicate_document_id: str
    duplicate_title: str
    similarity_score: Optional[float] = None
    detected_at: datetime


# ─── Agentic Capability Schemas ───────────────────────────────────────────────

class CredibilityBadge(BaseModel):
    tier: str              # T1, T2, T3, T4
    score: float           # 0.0 – 1.0
    label: str             # e.g. "Peer-Reviewed", "News Organization"
    reasoning: str

class AgentLogEntry(BaseModel):
    agent_name: str
    action: str
    input_summary: str
    output_summary: str
    reasoning: str = ""
    duration_ms: float = 0.0
    timestamp: str = ""

class CritiqueIssue(BaseModel):
    type: str              # HALLUCINATION, UNSUPPORTED_CLAIM, MISSING_CITATION, CONTRADICTION, LOW_CONFIDENCE
    location: str          # the sentence or phrase
    explanation: str
    severity: str          # HIGH, MEDIUM, LOW

class CritiqueReport(BaseModel):
    issues: List[CritiqueIssue] = []
    faithfulness_score: float = 1.0
    needs_rewrite: bool = False

class AnswerDiffEntry(BaseModel):
    type: str              # "removed" or "added"
    text: str

class ReasoningStep(BaseModel):
    step: int
    sub_question: str
    sources_used: List[str] = []
    finding: str

class ReasoningChain(BaseModel):
    is_multi_hop: bool = False
    steps: List[ReasoningStep] = []
    synthesis: str = ""

class GapDiscoveredSource(BaseModel):
    url: str
    title: str
    snippet: str
    was_ingested: bool = False

class GapDetectionAudit(BaseModel):
    gap_detected: bool = False
    reason: str = ""
    search_queries: List[str] = []
    discovered_sources: List[GapDiscoveredSource] = []
    ingested_count: int = 0
    retrieval_improved: bool = False
    # True when sources were found but NOT yet ingested — the user must
    # approve before DocAssist pulls external content into their workspace.
    needs_confirmation: bool = False

class ClarificationResult(BaseModel):
    is_ambiguous: bool = False
    clarification_question: Optional[str] = None
    ambiguity_reason: Optional[str] = None

class UsageSummary(BaseModel):
    llm_call_count: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0
    total_duration_ms: float = 0.0

class OrchestratedResponse(BaseModel):
    """Superset of QueryResponse with all agent outputs."""
    # Core QA fields (backward-compatible with QueryResponse)
    query: str
    answer: str
    citations: List[Citation] = []
    retrieved_chunks: List[RetrievalChunk] = []
    source_contributions: List[SourceContribution] = []
    drift_analysis: Optional[DriftAnalysis] = None
    is_refused: bool = False
    missing_knowledge: Optional[str] = None
    suggested_sources: List[str] = []
    from_cache: bool = False

    # Agentic extensions
    clarification: Optional[ClarificationResult] = None
    reasoning_chain: Optional[ReasoningChain] = None
    credibility_badges: Dict[str, CredibilityBadge] = {}   # keyed by document_title
    gap_detection: Optional[GapDetectionAudit] = None
    critique_report: Optional[CritiqueReport] = None
    original_answer: Optional[str] = None                   # before critique rewrite
    answer_diff: List[AnswerDiffEntry] = []
    agent_logs: List[AgentLogEntry] = []
    usage: Optional[UsageSummary] = None
    confidence_score: Optional[float] = None   # 0-100, blends retrieval/credibility/faithfulness
    confidence_label: Optional[str] = None     # "High" | "Medium" | "Low"
    suggested_followups: List[str] = []
    message_id: Optional[str] = None           # persisted ChatMessage id, for feedback endpoints

class FeedbackRequest(BaseModel):
    rating: str  # "up" or "down"

class FlaggedFeedbackItem(BaseModel):
    message_id: str
    session_id: str
    session_title: str
    query: Optional[str] = None
    answer: str
    created_at: datetime
