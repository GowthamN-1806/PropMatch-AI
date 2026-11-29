# PropMatch AI — Hybrid Property Search, Explainable Recommendations & Grounded RAG Assistant

An end-to-end AI engineering portfolio project combining natural-language preference extraction, SQL hard-constraint filtering with transparent relaxation, semantic FAISS retrieval, multi-criteria explainable hybrid ranking, feedback-driven personalization, and a citation-verified conversational property assistant over a synthetic Dubai real-estate dataset.

> **Demo & Synthetic Data Notice**: All 150 property listings (`pm-dxb-001` through `pm-dxb-150`), community area guides, pricing, service charges, annual rent estimates, and rental yields in PropMatch AI are **synthetic demonstration data** created solely for portfolio engineering evaluation. Nothing in this repository constitutes financial, real-estate, or official DLD market advice.

---

## Table of Contents

1. [Overview](#1-overview)
2. [Key Capabilities](#2-key-capabilities)
3. [System Architecture](#3-system-architecture)
4. [Technology Stack](#4-technology-stack)
5. [Dual Retrieval System (`property.faiss` vs `chunk.faiss`)](#5-dual-retrieval-system)
6. [Project Structure](#6-project-structure)
7. [Dataset & Synthetic Data Policy](#7-dataset--synthetic-data-policy)
8. [Setup & Environment Configuration](#8-setup--environment-configuration)
9. [Seeding & Index Build Commands](#9-seeding--index-build-commands)
10. [Running Backend & Frontend](#10-running-backend--frontend)
11. [API Endpoints Reference](#11-api-endpoints-reference)
12. [Hybrid Ranking & Personalization](#12-hybrid-ranking--personalization)
13. [RAG Grounding & Safety Controls](#13-rag-grounding--safety-controls)
14. [Testing, Evaluation & Performance Summary](#14-testing-evaluation--performance-summary)
15. [Security & Audit Highlights](#15-security--audit-highlights)
16. [Frontend Features & UX](#16-frontend-features--ux)
17. [Known Limitations & Implemented Scope Boundaries](#17-known-limitations--implemented-scope-boundaries)
18. [Portfolio Documentation Index](#18-portfolio-documentation-index)

---

## 1. Overview

Traditional property portals force rigid dropdown filters that ignore lifestyle intent, while pure vector search ignores hard budget limits and produces opaque scores. PropMatch AI bridges both paradigms:

- **Structured Precision**: Budget ceilings, bedroom counts, property types, communities, and must-have transit rules are enforced deterministically in SQLite before scoring (`budget_max` is never relaxed).
- **Qualitative Discovery**: `all-MiniLM-L6-v2` embeddings capture lifestyle cues (waterfront walks, quiet villas, family parks, vibrant dining districts) in FAISS `IndexFlatIP`.
- **Transparent Math**: Every match surfaces exact `[0, 1]` component scores, dynamic active weights, positive reasons, and honest trade-off cautions.
- **Grounded Evidence Q&A**: A dedicated RAG pipeline retrieves from 372 curated knowledge chunks (`chunk.faiss`), enforces token budgets, validates `[Sx]` citations, resolves numeric slots strictly from SQLite records, and safely abstains on unsupported claims.

---

## 2. Key Capabilities

- Natural-language property query parsing via Gemini Flash (`google-genai`) with schema repair retry and regex/heuristic deterministic fallback.
- Parameterized SQL hard filtering (`filtering_service.py`) with a transparent 4-step relaxation ladder (`max_metro_distance_m` -> `bedrooms` -> `property_type` -> `communities`; `budget_max` immutable).
- Explainable M8 hybrid ranking combining 6 normalized signals (`semantic`, `budget`, `metro`, `yield`, `lifestyle`, `personalization`) with dynamic active-component renormalization.
- Anonymous UUID session management (zero login friction), reaction-only 384-D user preference vectors (`like`/`dislike` update profile; `save`/`unsave` shortlist only), and 100% disliked exclusion in personalized recommendations.
- Side-by-side comparison matrix for 2–4 listings with deterministic winners (`best_value`, `best_yield`, `closest_to_metro`, `quietest`).
- Multi-turn conversational assistant (`/assistant`) with reference resolution (`"first one"`, `"second one"`), clickable `[S1]` source inspection drawer, injection filtering, and fallback safety.
- Interactive portfolio analytics (`/about`) with lazy-loaded Plotly charts across 150 properties and 10 Dubai communities.

---

## 3. System Architecture

```mermaid
flowchart TD
    UI[React 19 + TypeScript + Tailwind SPA] --> API[FastAPI /api]

    API --> Pref[Preference Extractor\nGemini + Deterministic Fallback]
    Pref --> Filter[SQLite Hard Filter\n& Relaxation Ladder]
    Pref --> PropFAISS[Property FAISS\nproperty.faiss - 150x384]

    Filter --> Ranker[M8 Hybrid Ranker\nWeights + Personalization <= 0.10]
    PropFAISS --> Ranker
    Ranker --> API

    API --> RAGFAISS[Chunk FAISS\nchunk.faiss - 372x384]
    RAGFAISS --> Pack[M19 Context Builder\nToken Budget + S1..Sn]
    Pack --> Gen[M20 Grounded Generator\nSlot Templates + Fallback]
    Gen --> Guard[M21 Grounding Guard\nCitation, Numeric & Injection Checks]
    Guard --> API
```

Full architectural documentation is available in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## 4. Technology Stack

- **Backend**: Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2.0, SQLite, Uvicorn
- **AI & Retrieval**: Google Gemini API (`google-genai`, `gemini-2.5-flash`), Sentence Transformers (`sentence-transformers/all-MiniLM-L6-v2`, 384-D L2-normalized), FAISS (`faiss-cpu` `IndexFlatIP`), NumPy, Pandas
- **Frontend**: React 19, Vite 6, TypeScript 5.7, Tailwind CSS v4, TanStack Query v5, React Router v7, Axios, Lucide Icons, Plotly (`plotly.js-dist-min`)
- **Testing & Evaluation**: `pytest`, `httpx`, `vitest`, `jsdom`, `@testing-library/react`, `@testing-library/user-event`

---

## 5. Dual Retrieval System

| Property Retrieval (`property.faiss`) | RAG Evidence Retrieval (`chunk.faiss`) |
|---|---|
| Indexes **150** property lifestyle documents | Indexes **372** scoped KB chunks (`property_facts`, `property_story`, `area_guide`, `kb_method`) |
| Excludes raw numbers (`price_aed`, `bedrooms`, `yield`) so embeddings stay strictly qualitative | Preserves structured facts (`#facts`), stories (`#story`), area guides (`#lifestyle..investment`), and methodology docs (`kb:*`) |
| Intersects SQL survivor IDs with cosine similarity before M8 ranking | Enforces metadata scopes (`property_ids`, `communities`, `source_types`), mandatory fact inclusion, and token budgets |
| **Never modified by RAG runs** | **Never alters recommendation scores or ranking order** |

---

## 6. Project Structure

```text
PropMatch AI/
├── backend/
│   ├── app/
│   │   ├── ai/
│   │   │   ├── embeddings/      # Encoder, semantic document builder, property.faiss manager
│   │   │   ├── extraction/      # Gemini extractor, validator, fallback parser
│   │   │   ├── rag/             # KB builder, chunk.faiss manager, retriever, guard, pipeline
│   │   │   ├── ranking/         # M8 hybrid ranker, explanation service, M12 personalization
│   │   │   └── retrieval/       # PropertyFaissRetriever + singleton cache
│   │   ├── api/routes/          # Health, properties, communities, search, feedback, assistant, rag
│   │   ├── core/                # Pydantic Settings, logging, global AppException handlers
│   │   ├── db/                  # SQLAlchemy session, init_db, base
│   │   ├── models/              # Property, User, Search, Feedback, Chunk, AssistantTurn, DatasetMetadata
│   │   ├── schemas/             # Pydantic v2 request/response contracts
│   │   ├── services/            # Candidate search, hybrid search, filtering, comparison, assistant
│   │   └── main.py              # FastAPI app factory, CORS, lifespan hooks
│   ├── tests/                   # 54 backend tests (unit, integration, RAG, edge cases & errors)
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/          # Search bar, cards, score breakdown, comparison matrix, chat & drawer, Plotly charts
│   │   ├── context/             # SessionContext (anonymous UUID, shortlist, search & assistant history)
│   │   ├── hooks/               # Health check & feedback mutation hooks
│   │   ├── layouts/             # Responsive navy/gold AppLayout
│   │   ├── pages/               # Discover, PropertyDetails, Compare, Recommendations, Assistant, About
│   │   ├── services/            # Typed Axios service modules
│   │   ├── test/                # Vitest + Testing Library unit & integration tests (8 tests)
│   │   └── types/               # Strict TypeScript interfaces matching Pydantic schemas
│   ├── package.json
│   └── vitest.config.ts
├── data/
│   ├── knowledge/               # 10 Dubai community guides, 12 methodology docs, eval_dataset.json, rec_eval_dataset.json
│   ├── processed/               # Generated properties JSON, eval reports, user_vectors/
│   └── indexes/                 # property.faiss, chunk.faiss, ID maps, manifests
├── scripts/                     # Data generation, seeding, index builders, offline rec & RAG evaluators
└── docs/                        # BLUEPRINT, RANKING_METHODOLOGY, ARCHITECTURE, DEMO_SCRIPT, Evaluation/Perf/Security reports
```

---

## 7. Dataset & Synthetic Data Policy

- **Catalog Size**: 150 curated synthetic properties across 10 Dubai communities (`Arabian Ranches`, `Business Bay`, `Downtown Dubai`, `Dubai Creek Harbour`, `Dubai Hills Estate`, `Dubai Islands`, `Dubai Marina`, `Jumeirah Lake Towers (JLT)`, `Jumeirah Village Circle (JVC)`, `Palm Jumeirah`).
- **Property Mix**: `Studio` (0 BR), `Apartment` (1–4 BR), `Townhouse` (3–4 BR), `Villa` (4–6 BR), priced from `AED 640,000` to `AED 19,135,000`.
- **Knowledge Base**: 372 indexed chunks (`150` `property_facts`, `150` `property_story`, `60` `area_guide` sections across 10 areas, and `12` `kb_method` methodology docs).

---

## 8. Setup & Environment Configuration

1. **Backend Virtual Environment**:
   ```powershell
   cd "c:\Users\Gowtham\Desktop\PropMatch AI\backend"
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
2. **Backend `.env`**:
   Copy `backend/.env.example` to `backend/.env` and optionally set `GEMINI_API_KEY`. When `GEMINI_API_KEY` is blank (`""`), all search extraction and grounded assistant pipelines remain operational via deterministic local fallbacks. Never commit `.env`.
3. **Frontend Dependencies**:
   ```powershell
   cd "c:\Users\Gowtham\Desktop\PropMatch AI\frontend"
   npm install
   ```

---

## 9. Seeding & Index Build Commands

Run from repository root using `.\backend\.venv\Scripts\python.exe`:

```powershell
# 1. Generate synthetic 150-property JSON + seed SQLite (idempotent)
.\backend\.venv\Scripts\python.exe scripts\generate_properties.py
.\backend\.venv\Scripts\python.exe scripts\seed_database.py

# 2. Build qualitative property FAISS index (data/indexes/property.faiss)
.\backend\.venv\Scripts\python.exe scripts\build_property_index.py

# 3. Build RAG knowledge chunks + chunk FAISS index (data/indexes/chunk.faiss)
.\backend\.venv\Scripts\python.exe scripts\build_rag_index.py
```

---

## 10. Running Backend & Frontend

**Start Backend (`http://127.0.0.1:8000`):**
```powershell
cd "c:\Users\Gowtham\Desktop\PropMatch AI\backend"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Start Frontend (`http://localhost:5173`):**
```powershell
cd "c:\Users\Gowtham\Desktop\PropMatch AI\frontend"
npm run dev
```

---

## 11. API Endpoints Reference

All routes mount under `/api`:

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | Service & SQLite connectivity probe (`200` healthy / `503` degraded) |
| `GET` | `/api/properties` | Paginated listing catalog with price, bedroom, type & community filters |
| `GET` | `/api/properties/{property_id}` | Full details for a single property (`404` on unknown ID) |
| `POST` | `/api/properties/compare` | Compare 2–4 properties side by side with winners & verdict |
| `GET` | `/api/communities` | All 10 Dubai communities with property counts |
| `POST` | `/api/preferences/extract` | Extract & validate structured preferences from free-text query |
| `POST` | `/api/search` | Full hybrid search (extraction -> SQL filter -> property FAISS -> M8 rank + reasons) |
| `POST` | `/api/search/candidates` | Retrieval-only candidate endpoint without hybrid ranking |
| `POST` | `/api/users/anonymous` | Register an anonymous UUID session |
| `POST` | `/api/feedback` | Record `like`, `dislike`, `save`, or `unsave` signal (`like`/`dislike` update user vector) |
| `GET` | `/api/recommendations/personalized` | Top-N cold-start or vector-personalized matches excluding disliked IDs |
| `POST` | `/api/assistant/chat` | Multi-turn RAG assistant with scoped retrieval & M21 grounding guard |
| `GET` | `/api/assistant/sources/{chunk_id}` | Fetch exact stored source chunk text for citation drawer |
| `POST` | `/api/rag/inspect` | Development-only retrieval score inspector (disabled when `ENVIRONMENT=production`) |

---

## 12. Hybrid Ranking & Personalization

- **Default Weights**: `semantic=0.30`, `budget=0.25`, `metro=0.15`, `yield=0.10`, `lifestyle=0.12`, `personalization=0.08`.
- **Priority Boost & Renormalization**: Components flagged in `high_priority` receive a `1.35x` boost, inactive preferences are omitted, and active weights renormalize to `1.00`.
- **Personalization Safety**: Reaction vectors (`+1` liked / `-1` disliked) are capped at `<= 0.10` total weight inside `/api/search`; `save`/`unsave` signals never alter taste profiles; disliked listings are excluded `100%` from `/api/recommendations/personalized`. Detailed formulas live in [`docs/RANKING_METHODOLOGY.md`](docs/RANKING_METHODOLOGY.md).

---

## 13. RAG Grounding & Safety Controls

- **Scoped Retrieval**: Filters by `property_ids`, `communities`, and `source_types` with mandatory `property_facts` retention and `RAG_CONTEXT_TOKEN_BUDGET=3000`.
- **Grounding Guard (M21)**: Enforces valid `[Sx]` source IDs, blocks prohibited external real-estate/DLD claims and prompt-injection echoes, replaces DB metric references via deterministic slot resolution (`{{property_id.field}}`), retries once on invalid LLM output, and falls back deterministically or abstains when evidence is missing.

---

## 14. Testing, Evaluation & Performance Summary

| Check / Benchmark | Result | Report |
|---|---|---|
| Backend Test Suite (`pytest -v`) | **54 / 54 passed** (unit, integration, RAG guard, edge cases & 503 failure modes) | `backend/tests/` |
| Frontend Test Suite (`npm test`) | **8 / 8 passed** (Vitest + Testing Library UI, session, drawer, accessibility) | `frontend/src/test/` |
| TypeScript & Production Build (`npm run build`) | **0 errors**, initial JS bundle shrunk **92.17%** (`5,276.93 kB` -> `413.02 kB` via lazy-loading) | [`docs/PERFORMANCE_REPORT.md`](docs/PERFORMANCE_REPORT.md) |
| Offline Recommendation Eval (`evaluate_recommendation.py`) | **NDCG@5: 0.8845**, **NDCG@10: 0.9012**, **Recall@10: 1.00**, **MRR: 0.9048**, **Filter & Stability: 1.00**, **Disliked Exclusion: 100%** | [`docs/RECOMMENDATION_EVALUATION.md`](docs/RECOMMENDATION_EVALUATION.md) |
| Offline RAG Eval (`evaluate_rag.py`, 22 cases / 12 categories) | **Recall@K: 0.9524**, **Citation Validity: 1.00**, **Numeric Grounding: 1.00**, **Abstention Accuracy: 1.00**, **Guard Pass: 1.00** | [`docs/RAG_EVALUATION.md`](docs/RAG_EVALUATION.md) |

Re-run offline evaluations anytime:
```powershell
.\backend\.venv\Scripts\python.exe scripts\evaluate_recommendation.py
.\backend\.venv\Scripts\python.exe scripts\evaluate_rag.py
```

---

## 15. Security & Audit Highlights

- Zero hardcoded secrets (`GEMINI_API_KEY` has `repr=False`; `.env` is gitignored).
- Parameterized SQLAlchemy ORM queries only; zero `dangerouslySetInnerHTML`, `innerHTML`, or `eval(` sinks.
- Tightened CORS policy (`GET`, `POST`, `OPTIONS`) and path-traversal-safe user vector cache validation.
- Clean `pip check` and `npm audit` (**0 vulnerabilities**). Full findings in [`docs/SECURITY_AUDIT.md`](docs/SECURITY_AUDIT.md).

---

## 16. Frontend Features & UX

- **Navy & Gold Editorial Theme**: Warm off-white property cards over a deep navy workspace, built with full desktop + mobile responsiveness (`Toggle navigation menu`, ARIA labels, keyboard-friendly controls).
- **Pages**:
  - `/` (`DiscoverPage`): Natural-language prompt bar, example chips, extraction summary, ranked cards with expandable weight breakdown bars.
  - `/properties/:propertyId`: Full specs, investment yield & service-charge breakdown, explanation reasons/cautions, feedback + Ask AI deep-link.
  - `/compare`: 2–4 listing comparison matrix with category winner highlights.
  - `/recommendations`: Cold-start vs. personalized matches + excluded-disliked feedback awareness.
  - `/assistant`: Conversational assistant with `[S1]` clickable citation chips opening `SourceDrawer`.
  - `/about`: Lazy-loaded Plotly market & yield analytics across the 150-property synthetic portfolio.

---

## 17. Known Limitations & Implemented Scope Boundaries

- **Synthetic Inventory & Investment Figures**: All properties, rents, yields, and community profiles are synthetic demo data.
- **Standalone History / Analytics Endpoints**: `searches` are persisted in SQLite on `/api/search`, and `/about` aggregates listings via `GET /api/properties`; dedicated `/api/searches/history` or `/api/analytics` endpoints are intentionally out of scope for v1.0.
- **No User Auth / Quota Throttling**: Anonymous UUID sessions minimize friction for demo exploration; production deployment should add reverse-proxy/API rate limiting on LLM routes.
- **Cold Encoder First-Request Latency**: First process-wide semantic encode takes ~18.9 s to load `all-MiniLM-L6-v2` into memory before subsequent queries drop to ~50–73 ms (`PERFORMANCE_REPORT.md`).

---

## 18. Portfolio Documentation Index

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — End-to-end architecture, schema & dual-index design
- [`docs/BLUEPRINT.md`](docs/BLUEPRINT.md) — Original finalized technical specification
- [`docs/RANKING_METHODOLOGY.md`](docs/RANKING_METHODOLOGY.md) — Mathematical M8/M9/M12 ranking formulas
- [`docs/RECOMMENDATION_EVALUATION.md`](docs/RECOMMENDATION_EVALUATION.md) — 16-scenario IR & personalization evaluation
- [`docs/RAG_EVALUATION.md`](docs/RAG_EVALUATION.md) — 22-case, 12-category RAG grounding evaluation
- [`docs/PERFORMANCE_REPORT.md`](docs/PERFORMANCE_REPORT.md) — Measured before/after backend & frontend optimization report
- [`docs/SECURITY_AUDIT.md`](docs/SECURITY_AUDIT.md) — Security audit, hardened controls & residual risks
- [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md) — Step-by-step live demo & interview talking points
