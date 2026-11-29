# Performance & Optimization Report — PropMatch AI

## 1. Optimization Objectives

PropMatch AI combines two FAISS indexes (`property.faiss` for 150 property vectors and `chunk.faiss` for 372 RAG knowledge chunks), a local Sentence Transformer (`sentence-transformers/all-MiniLM-L6-v2`), SQLite/SQLAlchemy 2.0, and a React + Vite + Tailwind + Plotly frontend. Before Phase 7 optimization, two clear bottlenecks existed:

1. **Frontend Initial Bundle Bloat**: `AboutPage` imported `plotly.js-dist-min` statically from the root router (`frontend/src/App.tsx`), bundling ~4.8 MB of charting JS into the landing page (`DiscoverPage`) initial payload.
2. **Repeated Backend Index & Generator Instantiation**: Calling `execute_hybrid_search`, `search_candidates`, `run_grounded_rag`, or `/api/rag/*` instantiated fresh `PropertyFaissRetriever`, `RagChunkRetriever`, and `GroundedAnswerGenerator` objects per call instead of reusing cached singletons via `@lru_cache`.

---

## 2. Measured Baseline vs. Optimized Metrics

### 2.1 Frontend Production Bundle (`npm run build`: `tsc -b && vite build`)

Measured on `frontend/` using Vite 6.4.6 (`vite build`):

| Asset / Metric | Baseline (Before Lazy-Loading) | Optimized (After `React.lazy`) | Change |
|---|---:|---:|---|
| Initial JS chunk (`index-*.js`) | **5,276.93 kB** (gzip `1,637.67 kB`) | **413.02 kB** (gzip `132.84 kB`) | **-92.17%** raw (`-91.89%` gzip) |
| Initial CSS (`index-*.css`) | `39.44 kB` (gzip `7.05 kB`) | `39.88 kB` (gzip `7.11 kB`) | Negligible (`+0.44 kB` for fallback container utilities) |
| Lazy route chunk: `AboutPage-*.js` (Plotly) | Bundled inline in `index.js` | `4,798.87 kB` (gzip `1,489.79 kB`) | Deferred until `/about` visit |
| Lazy route chunk: `AssistantPage-*.js` | Bundled inline in `index.js` | `15.77 kB` (gzip `4.97 kB`) | Deferred until `/assistant` visit |
| Lazy route chunk: `PropertyDetailsPage-*.js` | Bundled inline in `index.js` | `10.28 kB` (gzip `2.66 kB`) | Deferred until `/properties/:id` visit |
| Lazy route chunk: `ComparePage-*.js` | Bundled inline in `index.js` | `9.44 kB` (gzip `2.87 kB`) | Deferred until `/compare` visit |
| Lazy route chunk: `RecommendationsPage-*.js` | Bundled inline in `index.js` | `3.82 kB` (gzip `1.62 kB`) | Deferred until `/recommendations` visit |

### 2.2 Backend In-Process Latency (`GEMINI_API_KEY=""` Deterministic Path)

Measured locally on Windows using `.\backend\.venv\Scripts\python.exe` against the 150-property SQLite + FAISS store (isolating local CPU, SQLite, Sentence Transformer, and FAISS latency without external Gemini network variance):

| Operation | Baseline (Before Caching) | Optimized (Singleton Caches) | Delta / Observation |
|---|---:|---:|---|
| Cold first `execute_hybrid_search` (loads encoder + `property.faiss`) | `19,822.28 ms` | `18,937.89 ms` | Dominated by initial `all-MiniLM-L6-v2` model load + HF Hub check (~18.9 s) |
| Warm subsequent `execute_hybrid_search` | `49.76 ms` | `53.63 ms` | ~50 ms consistent sub-100 ms local search |
| First `handle_assistant_chat` after search (reused encoder, loaded `chunk.faiss` + generator) | `164.28 ms` | `73.02 ms` | **-55.55%** faster (`-91.26 ms`) via cached `RagChunkRetriever` & `GroundedAnswerGenerator` |
| Warm subsequent `handle_assistant_chat` | `64.13 ms` | `63.52 ms` | ~64 ms consistent local RAG turn |

---

## 3. Changes Implemented

1. **Backend Singleton Retriever & Generator Caches**:
   - `backend/app/ai/retrieval/faiss_retriever.py`: added `@lru_cache(maxsize=1)` `get_default_property_retriever()`.
   - `backend/app/services/hybrid_search_service.py` & `backend/app/services/candidate_search_service.py`: reuse `get_default_property_retriever()` when no custom `settings` override is supplied.
   - `backend/app/ai/rag/rag_retriever.py`: added `@lru_cache(maxsize=1)` `get_default_rag_retriever()`.
   - `backend/app/ai/rag/grounded_generator.py`: added `@lru_cache(maxsize=1)` `get_default_grounded_generator()`.
   - `backend/app/ai/rag/rag_pipeline.py` & `backend/app/api/routes/rag.py`: reuse the cached RAG retriever and generator when running on default settings.
   - Isolated unit tests that inject temporary `Settings` paths or mock `encoder` / `llm_client` instances bypass singletons automatically so test isolation stays intact.

2. **Frontend Route Code-Splitting**:
   - `frontend/src/App.tsx`: keeps `DiscoverPage` eager for immediate first paint and converts `AboutPage`, `AssistantPage`, `ComparePage`, `PropertyDetailsPage`, and `RecommendationsPage` to `React.lazy(...)` behind a `<Suspense fallback={<RouteLoadingFallback />}>` boundary.

3. **Unchanged Correctness Guarantees**:
   - No changes were made to ranking weights, SQL hard filters, `property.faiss` vs `chunk.faiss` separation, precomputed property vectors (only query text is encoded at search time), or RAG numeric/citation grounding guards.

---

## 4. Remaining Bottlenecks & Future Opportunities

- **Cold Encoder Startup (~18.9 s)**: On process cold start, importing and loading `sentence-transformers/all-MiniLM-L6-v2` performs an unauthenticated Hugging Face Hub metadata check before reading the local cache. A production deployment should pre-warm `get_default_encoder()` inside FastAPI `lifespan` or configure `HF_HUB_OFFLINE=1` with baked model weights in the container image.
- **SQLite Chunk Metadata Scan (~1–2 ms)**: `RagChunkRetriever.retrieve` queries the 372 `chunks` rows per query; at 372 chunks this is ~1–2 ms, so keeping SQLite as source-of-truth avoids stale in-memory metadata while staying fast. If the KB scales past ~10,000 chunks, switching to `WHERE chunk_id IN (...)` post-FAISS ID lookup (preserving scoped pre-filtering via an index on `property_id`, `community`, `source_type`) will keep latency flat.
- **Live Gemini Latency**: When `GEMINI_API_KEY` is configured, end-to-end `/api/search` and `/api/assistant/chat` latency is bounded primarily by external Gemini API round-trip times (plus up to 1 repair retry in `GroundedAnswerGenerator` if an LLM output violates grounding rules).
