# PropMatch AI — Architecture Blueprint

## 1. System Vision

PropMatch AI is a hybrid property search and recommendation engine designed to translate natural-language buyer intent into ranked, explainable real estate recommendations.

## 2. Finalized Technology Stack

### Backend
- **Runtime**: Python 3.11+
- **Web Framework**: FastAPI + Uvicorn
- **Validation & Settings**: Pydantic v2 + `pydantic-settings`
- **Persistence**: SQLAlchemy 2.0 + SQLite (parameterized queries)

### Frontend
- **Framework**: React + TypeScript + Vite
- **Styling**: Tailwind CSS
- **Routing**: React Router
- **Server State**: TanStack Query
- **HTTP Client**: Axios

### AI & Retrieval Stack (Planned — Later Phases)
- **Structured Query Extraction**: Gemini API (`google-genai` SDK)
- **Dense Embeddings**: Sentence Transformers (`all-MiniLM-L6-v2`)
- **Vector Index**: FAISS (`IndexFlatIP`)
- **Data Processing**: Pandas & NumPy

## 3. Monorepo Layout & Module Responsibilities

| Module | Responsibility |
| :--- | :--- |
| `backend/app/core` | Configuration (`pydantic-settings`), logging, and global exception handling |
| `backend/app/db` | SQLAlchemy 2.0 `DeclarativeBase`, engine setup, and session lifecycle |
| `backend/app/api/routes` | Versioned HTTP route handlers (`/api/...`) |
| `backend/app/schemas` | Pydantic v2 request/response contracts |
| `backend/app/models` | SQLAlchemy ORM table definitions |
| `backend/app/services` | Domain business logic and orchestration |
| `backend/app/ai/extraction` | Future: Gemini-powered intent and constraint extraction |
| `backend/app/ai/embeddings` | Future: `all-MiniLM-L6-v2` encoding pipelines |
| `backend/app/ai/retrieval` | Future: FAISS `IndexFlatIP` + SQLite hybrid retrieval |
| `backend/app/ai/ranking` | Future: Multi-factor scoring and explainable ranking |
| `frontend/src` | Modular UI shell, typed API clients, TanStack Query hooks, and pages |

## 4. Phased Roadmap

1. **Phase 1 (Current)**: Monorepo scaffolding, FastAPI core, SQLite session layer, `/api/health`, React shell, live backend connectivity check.
2. **Phase 2**: Property domain schema, SQLite ingestion pipeline, and CRUD/filtering APIs.
3. **Phase 3**: Embedding generation (`all-MiniLM-L6-v2`) and FAISS `IndexFlatIP` index builder.
4. **Phase 4**: Gemini structured intent extraction (`google-genai`) and hybrid ranking engine.
5. **Phase 5**: Full interactive property discovery dashboard and recommendation explanations.
