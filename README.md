# DocAssist — Multi-Document Intelligence Assistant

A multi-tenant, agentic Retrieval-Augmented Generation (RAG) assistant featuring dynamic web gap detection (now opt-in), multi-hop reasoning, self-correcting critique, confidence scoring, and semantic query caching.

[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.100%2B-009688.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18.x-61dafb.svg)](https://react.dev/)
[![ChromaDB](https://img.shields.io/badge/ChromaDB-VectorStore-orange.svg)](https://www.trychroma.com/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

---

## 📖 Overview

DocAssist solves the critical limitations of standard Retrieval-Augmented Generation (RAG) systems. It restricts answers strictly to the ingested document corpus—refusing irrelevant questions entirely—while utilizing a cooperative multi-agent system to deliver grounded, reliable, and verified answers.

### The Problems DocAssist Solves:
1. **Targeted Knowledge Gaps**: If the user's query is relevant to the ingested files but references public context with gaps, standard RAG fails. DocAssist *discovers candidate public web sources and asks for approval before ingesting anything* — it never pulls external content into a workspace silently. If the query is completely irrelevant to the corpus, the system strictly refuses to answer.
2. **Scanned & Unreadable Files**: Digital PDF parsers fail on scanned image pages. DocAssist implements a *hybrid parser with automatic Vision OCR fallback*.
3. **Slow, Thread-Blocking Ingestion**: Uploading large documents blocks the server. DocAssist processes uploads through an *asynchronous background queue* with live polling.
4. **Duplicate Costs & Stale Data**: Running heavy LLM generation pipelines for repeated questions drains API credits. DocAssist incorporates an *in-memory semantic query cache* with instant invalidation on document updates or a thumbs-down.
5. **Lack of Transparency**: Users are asked to blindly trust answers. DocAssist exposes a full *Agent Audit Trail* with reasoning chains, source credibility scoring, self-correction diffs, a blended confidence score, and per-query cost/latency.
6. **Single-Provider Fragility**: Free-tier LLM quotas are easy to exhaust and models get deprecated. DocAssist tries a direct Gemini key first, automatically falls back to OpenRouter, and retries transient overload errors before giving up.

---

## ⚡ Key Features

*   🔐 **Real Authentication**: Every workspace is password-protected (PBKDF2-hashed, signed session tokens) — no more "click a name to switch users." Every API endpoint verifies the session token server-side.
*   👥 **Multi-Tenant User Isolation**: Vectors and document stores are partitioned by user identity, ensuring zero data leakage between user sessions.
*   🔍 **Opt-In Gap Filling**: Detects when a query is relevant to the corpus but lacks sufficient confidence/grounding locally, discovers candidate public sources, and *asks for explicit approval* before ingesting anything into the workspace.
*   🧠 **Multi-Hop Reasoning Chain**: Automatically splits compound questions into sequenced sub-questions, runs distinct searches for each hop, and merges findings.
*   🛡️ **Self-Correcting Critique Pipeline**: Audits synthesized answers against source chunks for unsupported claims or hallucinations, generating a git-like insertion/deletion diff of corrections.
*   🎯 **Blended Confidence Score**: Every answer gets a 0-100 High/Medium/Low confidence rating combining retrieval match, source credibility, and critique faithfulness.
*   🥇 **Source Credibility Badging**: Scores documents into credibility tiers (e.g. Peer-Reviewed, News Org, User-Generated Content) based on structural trust and domain resolution.
*   💬 **Live Pipeline Progress**: Chat responses stream real stage-by-stage status over Server-Sent Events instead of a blind spinner, since a full multi-agent pass can take 30-60+ seconds.
*   👍 **Feedback Loop**: Thumbs up/down on any answer; a downvote clears the semantic cache and files the answer into a "Needs Review" queue on the Dashboard.
*   💡 **Follow-up Suggestions**: Every grounded answer proposes 2-3 natural next questions, reusing the same retrieved context.
*   📈 **Query Analytics**: Dashboard tracks query volume, cache hit rate, and top topics over time, built on per-query cost/latency data.
*   🔗 **Visual Source Grounding**: Click any citation to expand the full retrieved source chunk (with page number), not just a one-line excerpt.
*   ⏳ **Async Ingestion Queue**: Uploads return immediately with a `202 Accepted` status. Background workers parse, redact PII, hash, check duplicates, embed, and index while the UI displays real-time progress.
*   ⚡ **Semantic Query Cache**: Uses numpy cosine similarity matching ($>0.95$ threshold) on query embeddings to instantly return cached answers under $50\text{ms}$.
*   🔮 **Dark Neutral Dashboard**: A slate-and-blue glass-themed UI containing live progress indicators, collapsible reasoning timelines, and real-time execution logs.

---

## 👥 Multi-Tenant Workspace & User Separation

DocAssist features a robust, multi-tenant directory and vector partition system to guarantee that private documents remain private.

*   **Workspace Partitioning**: All database records (SQLite metadata), chat histories, physical files on disk, and ChromaDB vector embeddings are isolated by a unique `user_id`.
*   **Password-Protected Workspaces**: Every workspace requires a password (PBKDF2-HMAC-SHA256 hashed) and issues a signed, expiring session token on login. Every endpoint that touches a specific user's data verifies that token server-side and rejects mismatched access with `403`.
*   **Default User Profiles**: Out-of-the-box, the app is initialized with three default workspaces — **Arjun**, **Bhavna**, **Chirag** — created before authentication existed. The *first password anyone enters* for one of these becomes its password from then on.
*   **Creating New Workspaces**: Use the "Create workspace" toggle on the login screen — enter a name and password to instantiate a brand new, empty, secure directory workspace.
*   **Zero-Leakage Security**: Data ingested by Bhavna is strictly isolated. Arjun or Chirag cannot view, retrieve, query, or reference Bhavna's documents, and vice versa — enforced both by data partitioning and by auth checks on every request. 
*   **Session-Wide Context**: Inside any user's workspace, creating a **New Chat** initiates a session that automatically references and queries **all** documents ingested under that specific user's folder hierarchy, giving you unified intelligence across your entire collection.

---

## 🛠️ Tech Stack

*   **Client**: React 18, Vite, react-markdown + remark-gfm, Vanilla CSS (dark neutral design tokens, blue accent)
*   **Server**: Python 3.10+, FastAPI, SQLAlchemy, Uvicorn, Rank-BM25, Server-Sent Events for streaming
*   **Auth**: PBKDF2-HMAC-SHA256 password hashing + HMAC-signed session tokens (stdlib only, no passlib/JWT dependency)
*   **Database**: SQLite (metadata, session tracking, chat history, per-query analytics), ChromaDB (Vector store)
*   **AI/LLM**: Google Gemini API (`gemini-2.5-flash`, `gemini-embedding-001`), with OpenRouter as an automatic fallback provider and transient-error retry, Numpy
*   **Ingestion & Parsing**: PyMuPDF (fitz), pdfplumber, Pandas, BeautifulSoup4, youtube-transcript-api
*   **Tooling**: Git, pip, npm

---

## 📐 Architecture / Workflow

DocAssist routes every query through a structured agent pipeline before returning the final response.

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant FE as React Client
    participant SC as Semantic Cache
    participant OR as Agent Orchestrator
    participant CL as Clarification Agent
    participant VS as Hybrid Vector/BM25 Store
    participant GP as Gap Detection Agent
    participant CR as Critique Agent
    participant CO as Confidence + Follow-up Agents

    User->>FE: Submits query (authenticated, streamed over SSE)
    FE->>SC: Check semantic cache
    alt Cache Hit (Similarity > 0.95)
        SC-->>FE: Return cached OrchestratedResponse
        FE-->>User: Render answer with ⚡ Cached badge
    else Cache Miss
        FE->>OR: Run orchestrator pipeline
        OR->>CL: Run clarification check
        alt Query is Ambiguous
            CL-->>FE: Ask clarification question
            FE-->>User: Prompt user for clarification
        else Query is Clear
            OR->>VS: Initial Hybrid Retrieval
            VS-->>OR: Return top candidate chunks
            OR->>GP: Analyze retrieval confidence & gaps
            alt Gap Detected (Low confidence)
                GP->>GP: Discover & rank candidate web sources (no ingestion yet)
                GP-->>FE: Surface sources, ask for approval
                FE-->>User: "Found N sources — ingest & retry?"
                opt User approves
                    User->>FE: Confirms specific sources
                    FE->>OR: Resend query with confirmed_gap_sources
                    OR->>GP: Ingest approved sources only
                    GP->>VS: Re-index new sources
                    GP->>VS: Re-run Hybrid Retrieval
                    VS-->>OR: Return expanded candidate chunks
                end
            end
            OR->>CR: Generate answer & run Critique check
            alt Hallucinations Detected
                CR->>CR: Correct answer & compute text diff
            end
            CR-->>OR: Return final corrected answer & diff
            OR->>CO: Score confidence & suggest follow-ups
            CO-->>OR: Confidence (0-100) + 2-3 follow-up questions
            OR->>SC: Store query embedding & response in cache
            OR-->>FE: Return OrchestratedResponse
            FE-->>User: Render answer, confidence, reasoning chain, diffs, follow-ups & logs
        end
    end
```

---

## 📂 Project Structure

```
multi-document-assistant/
├── server/
│   ├── app/
│   │   ├── agents/              # Multi-agent modules
│   │   │   ├── agent_logger.py  # Audit log tracer
│   │   │   ├── clarification_agent.py
│   │   │   ├── credibility_agent.py
│   │   │   ├── critique_agent.py
│   │   │   ├── gap_detection_agent.py  # Discover + confirm + ingest, split for opt-in filling
│   │   │   ├── followup_agent.py       # Suggests next questions from the same context
│   │   │   ├── multi_hop_agent.py
│   │   │   └── orchestrator.py  # Central coordinating pipeline
│   │   ├── api/
│   │   │   └── router.py        # FastAPI routes & polling endpoints
│   │   ├── core/
│   │   │   ├── ai_client.py     # Gemini/OpenRouter generate/embed client
│   │   │   ├── security.py      # Password hashing & session tokens
│   │   │   ├── config.py        # Pydantic settings
│   │   │   └── database.py      # SQLite session & migrations
│   │   ├── models/              # SQLAlchemy schemas (Document, Message)
│   │   ├── schemas/             # Pydantic validation schemas
│   │   └── services/
│   │       ├── ingestion/       # Modular ingestion workers
│   │       │   ├── parser.py    # Main parser router
│   │       │   ├── pdf_parser.py # PDF with Vision OCR fallback
│   │       │   ├── structured_parser.py # Smart CSV grouping & stats
│   │       │   └── ingestion_worker.py # Background task queue processor
│   │       ├── bm25.py          # BM25 keyword indexer
│   │       ├── semantic_cache.py # In-memory cosine similarity cache
│   │       └── vector_store.py  # ChromaDB client wrapper
│   ├── requirements.txt         # Server python dependencies
│   └── database.db              # SQLite Database
└── client/
    ├── src/
    │   ├── components/          # UI split by feature area
    │   │   ├── LoginScreen.jsx
    │   │   ├── Sidebar.jsx
    │   │   ├── ChatPanel.jsx
    │   │   ├── SourcesPanel.jsx
    │   │   ├── IngestPanel.jsx
    │   │   ├── DashboardPanel.jsx
    │   │   └── UserAvatar.jsx
    │   ├── constants.js          # Shared UI constants (icons, colors)
    │   ├── App.jsx                # App state, data fetching, and layout
    │   └── index.css              # Stylesheets & design tokens
    ├── package.json              # NPM dependencies
    └── vite.config.js            # Vite dev server configuration
```

---

## 🚀 Installation & Setup

### Prerequisites
- Python 3.10 or higher
- Node.js 18.x or higher
- Google Gemini API Key (get a free one at [aistudio.google.com/apikey](https://aistudio.google.com/apikey))

### 1. Clone the Repository
```bash
git clone https://github.com/gauribarve3/multi-document-assistant.git
cd multi-document-assistant
```

### 2. Set Up the Server
```bash
cd server
# Create virtual environment
python -m venv venv
# Activate virtual environment (Windows)
.\venv\Scripts\activate
# Activate virtual environment (Mac/Linux)
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Configure Environment Variables
Create a `.env` file in the `server/` directory:
```env
GEMINI_API_KEY="your-gemini-api-key"
OPENROUTER_API_KEY=""
DATABASE_URL="sqlite:///./database.db"
CHROMA_DB_PATH="./chroma_db"
PII_REDACTION_ENABLED=True
SEMANTIC_DUP_THRESHOLD=0.92
RERANK_ENABLED=True
```
`SECRET_KEY` (used to sign login sessions) is generated automatically on first run and saved back to this file — you don't need to set it yourself.

### 4. Run the Server
```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
The FastAPI swagger documentation will be available at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

### 5. Set Up and Run the Client
Open a new terminal window:
```bash
cd client
# Install node packages
npm install
# Start the Vite development server
npm run dev -- --host 127.0.0.1 --port 3000
```
Open [http://127.0.0.1:3000](http://127.0.0.1:3000) in your browser. Every workspace is password-protected — the first password you enter for a given workspace name sets it, so pick one and remember it.

---

## 🔌 API Endpoints

Every endpoint below except `/auth/login` and `GET /users` requires an `Authorization: Bearer <token>` header from a successful login, and checks that the token's user matches the workspace being accessed.

| Endpoint | Method | Description |
|---|---|---|
| `/api/v1/auth/login` | `POST` | Log in to a workspace by name + password; returns a session token |
| `/api/v1/users` | `GET` | Public list of workspace names/avatars (for the login screen) |
| `/api/v1/users` | `POST` | Create a new password-protected tenant workspace |
| `/api/v1/users/{user_id}/chats` | `GET` | List chat conversations for a specific user |
| `/api/v1/documents/upload` | `POST` | Upload local files (Async - returns 202 Accepted) |
| `/api/v1/documents/url` | `POST` | Scrape and ingest Web URLs (Async) |
| `/api/v1/documents/{id}/status` | `GET` | Poll ingestion progress (`PROCESSING`, `COMPLETED`, `FAILED`) |
| `/api/v1/documents/{id}` | `DELETE` | Purge document from SQL, ChromaDB, disk, & invalidate semantic cache |
| `/api/v1/chat/query` | `POST` | Submit chat query (runs through the full orchestrated agent pipeline) |
| `/api/v1/chat/query/stream` | `POST` | Same pipeline, streamed over Server-Sent Events with live stage progress |
| `/api/v1/users/{user_id}/chats/{session_id}/messages/{message_id}/feedback` | `POST` | Thumbs up/down an answer; a downvote clears the semantic cache |
| `/api/v1/users/{user_id}/feedback/flagged` | `GET` | List all downvoted answers for the "Needs Review" queue |
| `/api/v1/duplicates/logs` | `GET` | View list of duplicate files filtered by hashing/semantics |
| `/api/v1/analytics/stats` | `GET` | View stats (modality distribution, duplicate counts) for a user |
| `/api/v1/analytics/query-stats` | `GET` | Daily query volume, cache hit rate trend, and top topics over time |

---

## 🧠 Engineering Decisions & Challenges

### 1. The Windows Console encoding issue (`cp1252 charmap`)
*   **Challenge**: The background worker threads print output statements containing checkmarks (`✓`) and crossmarks (`✗`) to log progress. On Windows environments, Python's default console encoding throws `UnicodeEncodeError: 'charmap' codec can't encode character...`, which caused uvicorn to crash and set the ingestion task status to `FAILED`.
*   **Decision**: Replaced all Unicode icons in Python console logs with safe ASCII tags (`[SUCCESS]`, `[FAILED]`).

### 2. Sandbox Confirmation Dialog Blocking
*   **Challenge**: In sandboxed browser previews, iframes, or IDE preview panels, standard blocking native popups like `window.confirm()` are automatically dismissed/cancelled before users can click them, preventing document deletion.
*   **Decision**: Implemented a stateful **inline 2-step confirmation** mechanism in the React UI. Clicking the delete icon transitions the button inline to show `⚠️ Confirm Delete` and `Cancel`, providing a 100% reliable delete process.

### 3. Scanned PDF Ingestion
*   **Challenge**: Regular PDF text extraction (`pdfplumber`) returns empty strings for scanned files, leading to zero vector indexing.
*   **Decision**: Implemented a hybrid parser. If text extraction yields `< 50` characters, PyMuPDF (`fitz`) renders pages to PNG images, which are automatically sent to the Gemini Vision API for high-fidelity OCR, extracting tabular structures in Markdown.

### 4. Free-Tier LLM Quota Is Easy to Exhaust
*   **Challenge**: A single chat query fires 8-10 sequential LLM calls (clarification, multi-hop planning, translation, reranking, credibility, gap discovery, QA, critique, confidence, follow-ups). Google's free tier caps at ~20 requests/minute per model, so a couple of real questions can exhaust it — and Google periodically retires older model names (`gemini-2.0-flash`, `text-embedding-004`) entirely.
*   **Decision**: `ai_client.py` tries a direct Gemini key first, automatically falls back to OpenRouter if configured, and retries transient 503/429 errors honoring the server's suggested backoff (capped) before failing over. Model names are centralized so a future deprecation is a one-line fix, not a silent outage.

### 5. Auth Without New Dependencies
*   **Challenge**: Needed real password hashing and session tokens without pulling in `passlib`/`bcrypt` (native compilation risk) or `python-jose`/`PyJWT`.
*   **Decision**: `security.py` implements PBKDF2-HMAC-SHA256 password hashing and HMAC-signed, expiring session tokens using only the Python standard library. A `SECRET_KEY` is generated and persisted to `.env` automatically on first run.

### 6. Opt-In, Not Automatic, Web Ingestion
*   **Challenge**: The original Gap Detection Agent silently scraped and ingested external web pages into a user's private workspace whenever local retrieval confidence was low — a real concern for anyone privacy-conscious about what ends up in their corpus.
*   **Decision**: Split gap detection into a discovery step (search + rank candidates, no ingestion) and a separate ingestion step that only runs once the user explicitly approves specific sources from the chat UI.

---

## 🛣️ Roadmap

*   [ ] **Vector Database Sharding**: Distribute collections into separate ChromaDB instances per user to support massive corporate scaling.
*   [ ] **Shared Workspace Roles**: Owner/viewer permissions on a single workspace instead of one account per corpus.
*   [ ] **Multi-Modal Document Visual Grounding**: Allow users to query charts/diagrams and view highlighted source bounding boxes directly in the UI.
*   [ ] **Targeted Cache Invalidation**: Invalidate only the specific downvoted cache entry instead of a user's whole semantic cache.
*   [ ] **Exportable Research Reports**: Bundle a chat thread and its citations into a shareable Markdown/PDF writeup.

---

## 🎥 Launch Video Showcase

Check out the 30-second product launch video demonstrating DocAssist's agentic pipeline, multi-tenant workspace separation, and lightning-fast semantic query cache:

![DocAssist Product Launch Video](brag-output/brag.gif)

---

## 📄 License

Distributed under the MIT License. See `LICENSE` for more information.

