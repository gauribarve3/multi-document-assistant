# DocAssist — Multi-Document Intelligence Assistant

A multi-tenant, agentic Retrieval-Augmented Generation (RAG) assistant featuring dynamic web gap detection, multi-hop reasoning, self-correcting critique, and semantic query caching.

[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.100%2B-009688.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18.x-61dafb.svg)](https://react.dev/)
[![ChromaDB](https://img.shields.io/badge/ChromaDB-VectorStore-orange.svg)](https://www.trychroma.com/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

---

## 📖 Overview

DocAssist solves the critical limitations of standard Retrieval-Augmented Generation (RAG) systems. It restricts answers strictly to the ingested document corpus—refusing irrelevant questions entirely—while utilizing a cooperative multi-agent system to deliver grounded, reliable, and verified answers.

### The Problems DocAssist Solves:
1. **Targeted Knowledge Gaps**: If the user's query is relevant to the ingested files but references public context with gaps, standard RAG fails. DocAssist *autonomously searches and ingests specific public web sources* to fill the gap and complete the response. If the query is completely irrelevant to the corpus, the system strictly refuses to answer.
2. **Scanned & Unreadable Files**: Digital PDF parsers fail on scanned image pages. DocAssist implements a *hybrid parser with automatic Vision OCR fallback*.
3. **Slow, Thread-Blocking Ingestion**: Uploading large documents blocks the server. DocAssist processes uploads through an *asynchronous background queue* with live polling.
4. **Duplicate Costs & Stale Data**: Running heavy LLM generation pipelines for repeated questions drains API credits. DocAssist incorporates an *in-memory semantic query cache* with instant invalidation on document updates.
5. **Lack of Transparency**: Users are asked to blindly trust answers. DocAssist exposes a full *Agent Audit Trail* showing reasoning chains, source credibility scoring, and self-correction diffs.

---

## ⚡ Key Features

*   👥 **Multi-Tenant User Isolation**: Vectors and document stores are partitioned by user identity, ensuring zero data leakage between user sessions.
*   🔍 **Autonomous Gap Ingestion (Bounded)**: Automatically detects when a query is relevant to the corpus but lacks sufficient confidence/grounding locally. It generates targeted queries to fetch and index relevant public articles to fill the gap.
*   🧠 **Multi-Hop Reasoning Chain**: Automatically splits compound questions into sequenced sub-questions, runs distinct searches for each hop, and merges findings.
*   🛡️ **Self-Correcting Critique Pipeline**: Audits synthesized answers against source chunks for unsupported claims or hallucinations, generating a git-like insertion/deletion diff of corrections.
*   🥇 **Source Credibility Badging**: Scores documents into credibility tiers (e.g. Peer-Reviewed, News Org, User-Generated Content) based on structural trust and domain resolution.
*   ⏳ **Async Ingestion Queue**: Uploads return immediately with a `202 Accepted` status. Background workers parse, redact PII, hash, check duplicates, embed, and index while the UI displays real-time progress.
*   ⚡ **Semantic Query Cache**: Uses numpy cosine similarity matching ($>0.95$ threshold) on query embeddings to instantly return cached answers under $50\text{ms}$.
*   🔮 **Premium Glassmorphic Dashboard**: A futuristic, dark glass-themed UI containing live progress indicators, collapsible reasoning timelines, and real-time execution logs.

---

## 👥 Multi-Tenant Workspace & User Separation

DocAssist features a robust, multi-tenant directory and vector partition system to guarantee that private documents remain private.

*   **Workspace Partitioning**: All database records (SQLite metadata), chat histories, physical files on disk, and ChromaDB vector embeddings are isolated by a unique `user_id`.
*   **Default User Profiles**: Out-of-the-box, the app is initialized with three default workspaces:
    *   **Arjun**
    *   **Bhavna**
    *   **Chirag**
*   **Adding More Users**: You can dynamically add new users directly in the UI. Open the user dropdown menu in the top-left corner of the sidebar, enter a name, and click "Create User". This instantiates a brand new, empty, secure directory workspace.
*   **Zero-Leakage Security**: Data ingested by Bhavna is strictly isolated. Arjun or Chirag cannot view, retrieve, query, or reference Bhavna's documents, and vice versa. 
*   **Session-Wide Context**: Inside any user's workspace, creating a **New Chat** initiates a session that automatically references and queries **all** documents ingested under that specific user's folder hierarchy, giving you unified intelligence across your entire collection.

---

## 🛠️ Tech Stack

*   **Frontend**: React 18, Vite, Vanilla CSS (Glassmorphism design tokens)
*   **Backend**: Python 3.10+, FastAPI, SQLAlchemy, Uvicorn, Rank-BM25
*   **Database**: SQLite (metadata, session tracking, chat history), ChromaDB (Vector store)
*   **AI/LLM**: Google Gemini API (`gemini-2.0-flash`, `text-embedding-004`), Numpy
*   **Ingestion & Parsing**: PyMuPDF (fitz), pdfplumber, Pandas, BeautifulSoup4, youtube-transcript-api
*   **Tooling**: Git, pip, npm

---

## 📐 Architecture / Workflow

DocAssist routes every query through a structured agent pipeline before returning the final response.

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant FE as React Frontend
    participant SC as Semantic Cache
    participant OR as Agent Orchestrator
    participant CL as Clarification Agent
    participant VS as Hybrid Vector/BM25 Store
    participant GP as Gap Detection Agent
    participant CR as Critique Agent
    
    User->>FE: Submits query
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
                GP->>GP: Execute Web Search & Ingest max 2 sources
                GP->>VS: Re-index new sources
                GP->>VS: Re-run Hybrid Retrieval
                VS-->>OR: Return expanded candidate chunks
            end
            OR->>CR: Generate answer & run Critique check
            alt Hallucinations Detected
                CR->>CR: Correct answer & compute text diff
            end
            CR-->>OR: Return final corrected answer & diff
            OR->>SC: Store query embedding & response in cache
            OR-->>FE: Return OrchestratedResponse
            FE-->>User: Render answer, reasoning chain, diffs, & logs
        end
    end
```

---

## 📂 Project Structure

```
multi-document-assistant/
├── backend/
│   ├── app/
│   │   ├── agents/              # Multi-agent modules
│   │   │   ├── agent_logger.py  # Audit log tracer
│   │   │   ├── clarification_agent.py
│   │   │   ├── credibility_agent.py
│   │   │   ├── critique_agent.py
│   │   │   ├── gap_detection_agent.py
│   │   │   ├── multi_hop_agent.py
│   │   │   └── orchestrator.py  # Central coordinating pipeline
│   │   ├── api/
│   │   │   └── router.py        # FastAPI routes & polling endpoints
│   │   ├── core/
│   │   │   ├── ai_client.py     # Gemini generate/embed client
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
│   ├── requirements.txt         # Backend python dependencies
│   └── database.db              # SQLite Database
└── frontend/
    ├── src/
    │   ├── App.jsx              # Main React Dashboard
    │   └── index.css            # Stylesheets & animation keyframes
    ├── package.json             # NPM dependencies
    └── vite.config.js           # Vite dev server configuration
```

---

## 🚀 Installation & Setup

### Prerequisites
- Python 3.10 or higher
- Node.js 18.x or higher
- Google Gemini API Key (or OpenRouter API Key)

### 1. Clone the Repository
```bash
git clone https://github.com/gauribarve3/multi-document-assistant.git
cd multi-document-assistant
```

### 2. Set Up the Backend
```bash
cd backend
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
Create a `.env` file in the `backend/` directory:
```env
GEMINI_API_KEY="your-gemini-or-openrouter-api-key"
DATABASE_URL="sqlite:///./database.db"
CHROMA_DB_PATH="./chroma_db"
PII_REDACTION_ENABLED=True
SEMANTIC_DUP_THRESHOLD=0.92
RERANK_ENABLED=True
```

### 4. Run the Backend API Server
```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
The FastAPI swagger documentation will be available at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

### 5. Set Up and Run the Frontend
Open a new terminal window:
```bash
cd frontend
# Install node packages
npm install
# Start the Vite development server
npm run dev -- --host 127.0.0.1 --port 3000
```
Open [http://127.0.0.1:3000](http://127.0.0.1:3000) in your browser to view the application.

---

## 🔌 API Endpoints

| Endpoint | Method | Description |
|---|---|---|
| `/api/v1/users` | `GET` | Retrieve list of user profiles (Arjun, Bhavna, Chirag) |
| `/api/v1/users` | `POST` | Create a new tenant user profile |
| `/api/v1/users/{user_id}/chats` | `GET` | List chat conversations for a specific user |
| `/api/v1/documents/upload` | `POST` | Upload local files (Async - returns 202 Accepted) |
| `/api/v1/documents/url` | `POST` | Scrape and ingest Web URLs (Async) |
| `/api/v1/documents/{id}/status` | `GET` | Poll ingestion progress (`PROCESSING`, `COMPLETED`, `FAILED`) |
| `/api/v1/documents/{id}` | `DELETE` | Purge document from SQL, ChromaDB, disk, & invalidate semantic cache |
| `/api/v1/chat/query` | `POST` | Submit chat query (runs through the full orchestrated agent pipeline) |
| `/api/v1/duplicates/logs` | `GET` | View list of duplicate files filtered by hashing/semantics |
| `/api/v1/analytics/stats` | `GET` | View stats (modality distribution, duplicate counts) for a user |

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

---

## 🛣️ Roadmap

*   [ ] **Vector Database Sharding**: Distribute collections into separate ChromaDB instances per user to support massive corporate scaling.
*   [ ] **OAuth2 User Authentication**: Upgrade user profiles to secure password-hashed login credentials.
*   [ ] **Multi-Modal Document Visual Grounding**: Allow users to query charts/diagrams and view highlighted source bounding boxes directly in the UI.

---

## 🎥 Launch Video Showcase

Check out the 30-second product launch video demonstrating DocAssist's agentic pipeline, multi-tenant workspace separation, and lightning-fast semantic query cache:

[![Watch the Product Launch Video](brag-output/thumbnail_with_play.jpg)](brag-output/brag.mp4)

---

## 📄 License

Distributed under the MIT License. See `LICENSE` for more information.

