# System Architecture — PropMatch AI

## 1. Architectural Principles

PropMatch AI is a hybrid real-estate discovery, explainable recommendation, and evidence-grounded conversational assistant built as a clean monorepo (`backend/`, `frontend/`, `data/`, `scripts/`, `docs/`). Core design boundaries:

1. **Strict Separation of Property Search vs. RAG Evidence Retrieval**:
   - **Property Recommendation Pipeline** uses 150 property vectors in `data/indexes/property.faiss` intersected with deterministic SQLite hard filters and scored via the M8 Hybrid Ranking Engine.
   - **RAG Evidence Pipeline** uses 372 curated knowledge chunks in `data/indexes/chunk.faiss` (`property_facts`, `property_story`, `area_guide`, `kb_method`) for scoped evidence retrieval, slot-based generation, and strict citation/numeric verification.
   - The two FAISS indexes are **never** merged, and conversational RAG never alters property recommendation scores or ordering.
2. **Deterministic Mathematical & SQL Guarantees**:
   - Hard constraints (`budget_max` invariance, bedrooms, property type, community, must-have transit cutoff) run via parameterized SQLAlchemy queries before ranking.
   - Qualitative embeddings exclude structured numeric attributes (`price_aed`, `bedrooms`, `rental_yield`) so semantic similarity complements—never double-counts—budget, metro, and yield scores.
3. **Resilient AI Degradation**:
   - Gemini (`google-genai` SDK) powers preference extraction and grounded synthesis when configured, with automatic schema validation, one repair retry, and deterministic local fallbacks whenever Gemini is absent, slow, or produces invalid structure.

---

## 2. End-to-End Request Architecture

```mermaid
flowchart LR
    U[React + TypeScript SPA] --> API[FastAPI REST API /api]

    subgraph SearchPipeline [Hybrid Recommendation Pipeline]
        API --> EX[M2-M3 Preference Extraction\nGemini + Regex Fallback]
        EX --> SQL[M7 SQLite Hard Filter\n& Relaxation Ladder]
        EX --> PFS[M6 Property FAISS\nproperty.faiss 150x384]
        SQL --> HR[M8 Hybrid Ranker\nWeights + Personalization Cap <= 0.10]
        PFS --> HR
        HR --> EXP[M9 Deterministic Reasons\n& Cautions]
    end

    subgraph RAGPipeline [Grounded RAG Assistant Pipeline]
        API --> RET[M18 Scoped Chunk FAISS\nchunk.faiss 372x384]
        RET --> CTX[M19 Context Pack Builder\nToken Budget + S1..Sn Map]
        CTX --> GEN[M20 Gemini Synthesis\n+ Deterministic Fallback]
        GEN --> GRD[M21 Grounding Guard\nSlots, Citations & Injection Filter]
    end
```

---

## 3. Data Layer & Persistence (`backend/app/models/`)

Stored in SQLite (`backend/propmatch.db`) managed via SQLAlchemy 2.0:

| Table | Purpose | Key Fields & Constraints |
|---|---|---|
| `properties` | 150 synthetic Dubai real-estate listings (`is_demo_data=True`) | `id` (`pm-dxb-001`..`150`), `community`, `property_type`, `bedrooms`, `price_aed`, `size_sqft`, `metro_distance_m`, `noise_level`, `rental_yield`, `estimated_annual_rent`, `service_charge` |
| `users` | Passwordless anonymous browser sessions | UUID `id`, `created_at`, `last_active_at` |
| `searches` | Recorded user query history & extracted JSON constraints | `id`, `user_id` FK, `raw_query`, `extracted_filters`, `result_count` |
| `feedback` | Like / dislike / save / unsave interactions | Unique constraint across `(user_id, property_id, category)` preventing duplicate reactions or duplicate bookmarks |
| `chunks` | 372 RAG knowledge base chunks | `chunk_id` (`prop:<id>#facts`, `area:<slug>#<sec>`, `kb:<slug>`), `source_type`, `property_id`, `community`, `token_estimate` |
| `assistant_turns` | Multi-turn assistant conversation memory & grounding audit | `session_id`, `user_message`, `intent`, `response_text`, `source_ids`, `relevant_property_ids`, `grounding_metadata` |
| `dataset_metadata` | Portfolio dataset & synthetic disclaimers | `dataset_version`, seed record counts |

User reaction embeddings (384-D L2-normalized vectors from `like` +1 / `dislike` -1) are cached per validated UUID under `data/processed/user_vectors/<user_id>.json`. Bookmark signals (`save` / `unsave`) never alter the preference vector.

---

## 4. Hybrid Ranking & Grounding Controls

### 4.1 M8 Dynamic Component Weighting
Base weights across the 6 normalized `[0, 1]` components:
- `semantic`: `0.30`
- `budget`: `0.25`
- `metro`: `0.15`
- `yield`: `0.10`
- `lifestyle`: `0.12`
- `personalization`: `0.08` (strictly capped at `<= 0.10`)

Only active components for a query are included, high-priority components receive a `1.35x` boost, weights renormalize to `1.00`, and final score drives ordered results and transparent contribution breakdowns (`weighted_contributions`). See `docs/RANKING_METHODOLOGY.md` for full formulas.

### 4.2 M18–M21 Grounding Pipeline
1. **Intent & Reference Resolution (`assistant_service.py`)**: Resolves pronouns/ordinals (`"first one"`, `"second one"`, `"it"`) from `active_property_ids` and prior `assistant_turns`.
2. **Mandatory Fact Anchoring**: Whenever a property ID is scoped, its `#facts` chunk is guaranteed inclusion alongside top cosine matches.
3. **Slot-Rendered Numeric Integrity (`grounding_guard.py`)**: Gemini emits `{{property_id.field}}` placeholders (e.g., `{{pm-dxb-008.price_aed}}`) resolved verbatim against SQLite `Property` rows. Unverified numbers, invalid `[Sx]` labels, prohibited external source claims, and prompt injection patterns trigger one repair retry followed by deterministic template fallback or safe abstention.

---

## 5. Frontend Architecture (`frontend/src/`)

- **React 19 + TypeScript + Vite 6 + Tailwind CSS v4** with **TanStack Query** and **React Router v7**.
- **Lazy Code-Splitting**: `DiscoverPage` loads eagerly; secondary pages (`AboutPage` containing Plotly ~4.8 MB charts, `AssistantPage`, `ComparePage`, `PropertyDetailsPage`, `RecommendationsPage`) load via `React.lazy` inside `<Suspense>`.
- **Client State (`SessionContext.tsx`)**: Manages anonymous `userId` (`localStorage`), `assistantSessionId` (`sessionStorage`), comparison shortlist (2–4 cap), feedback state, and latest search context.
