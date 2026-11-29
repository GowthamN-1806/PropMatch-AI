# Security & Trust-Boundary Audit — PropMatch AI

## 1. Audit Scope & Verification Methods

This security audit covers the entire PropMatch AI monorepo (`backend/app`, `backend/tests`, `frontend/src`, `scripts`, `docs`, `data`, `.gitignore`, `.env.example`) using static pattern scanning, code inspection, runtime configuration checks, `pip check`, and `npm audit`.

---

## 2. Findings & Mitigations Summary

| Area | Severity / Status | Evidence & Finding | Control / Remediation |
|---|---|---|---|
| **API Keys & Secrets Hygiene** | **Pass (Verified)** | `Settings.GEMINI_API_KEY` uses `repr=False`; `backend/.env` is excluded by `.gitignore`. Automated regex scan across `backend/app`, `backend/tests`, `frontend/src`, `scripts`, and `docs` found **0 hardcoded keys** (`AIza...`). `.env.example` contains `GEMINI_API_KEY=""`. | Key stays exclusively in server memory; never serialized to logs, API responses, or `frontend/`. |
| **CORS Policy** | **Low -> Remediated** | `backend/app/main.py` previously specified `allow_methods=["*"]` and `allow_headers=["*"]` alongside `allow_credentials=True` and restricted `CORS_ORIGINS=["http://localhost:5173","http://127.0.0.1:5173"]`. | Tightened to explicit least-privilege `allow_methods=["GET", "POST", "OPTIONS"]` and `allow_headers=["Content-Type", "Accept"]`. |
| **Input Validation** | **Pass (Verified)** | All POST/GET endpoints validate inputs with Pydantic v2 (`min_length`, `max_length`, `ge`, `le`, `Literal` enums) and FastAPI `Query` constraints. | Invalid inputs return structured HTTP `422` `VALIDATION_ERROR` payloads (`test_edge_cases_and_errors.py`). |
| **SQL Injection Resistance** | **Pass (Verified)** | All SQLite access in `backend/app` uses SQLAlchemy 2.0 ORM expressions (`select(...)`, bound `.where(...)`) except a static probe `SELECT 1` in `session.py`. Zero string-formatted SQL queries exist. | Parameterized ORM bindings verified across search filters, feedback, properties, and chunks. |
| **XSS & Frontend Output Safety** | **Pass (Verified)** | Automated scan of `frontend/src` confirmed **0** uses of `dangerouslySetInnerHTML`, `innerHTML`, or `eval(`. React auto-escapes JSX text nodes, including citation snippets and user messages. | All assistant outputs and evidence drawer chunks render safely as escaped React text nodes. |
| **Prompt Injection & RAG Boundaries** | **Pass (Verified)** | `grounded_generator.py` and `grounding_guard.py` isolate user text from system grounding instructions, reject unmapped `[Sx]` citations, strip SQL/system override injection strings, block prohibited external source claims, and render numeric metrics exclusively from DB slot templates (`{{id.field}}`). | Verified in `tests/test_rag_guard_assistant_and_eval.py` and `scripts/evaluate_rag.py` (`eval-06`, `eval-22`). |
| **Error Handling & Stacktrace Exposure** | **Pass (Verified)** | `app/core/exceptions.py` registers global handlers for `AppException`, `StarletteHTTPException`, `RequestValidationError`, and uncaught `Exception` (returning generic `INTERNAL_SERVER_ERROR` without tracebacks). | Verified in `test_edge_cases_and_errors.py` across 404/422/503 responses. |
| **File Path Safety** | **Low -> Remediated** | File paths derive from server `Settings` (`INDEX_DIR`, `KNOWLEDGE_DIR`). `_user_vector_cache_path()` in `personalization_service.py` previously interpolated `user_id` directly into `{user_id}.json`. | Added strict `[A-Za-z0-9_-]{1,64}` filename validation and `resolved.parent == base_dir` containment check in `_user_vector_cache_path()`. |
| **Anonymous Session & Inspector Guards** | **Pass (Verified)** | `feedback_service.py` validates UUID format (`422 INVALID_UUID`) before DB writes. `rag.py` inspector endpoints enforce production guard (`ENABLE_RAG_INSPECTOR` disabled when `ENVIRONMENT=production`). | Anonymous sessions carry zero PII, passwords, or auth tokens. |
| **Dependency Health** | **Pass (Verified)** | `pip check` reported **0 broken requirements**. `npm audit` reported **0 vulnerabilities** (`0 info / low / moderate / high / critical`) across 264+ packages. | Re-verify after any future package upgrades. |

---

## 3. Remaining Residual Risks (Portfolio & Deployment Notes)

- **No Authentication / Rate Limiting**: By design, PropMatch AI uses anonymous browser UUIDs for portfolio usability. In a public multi-tenant deployment, add IP/session rate limiting (e.g., SlowAPI / API gateway throttling) on LLM-backed endpoints (`/api/search`, `/api/assistant/chat`) to protect Gemini quota.
- **SQLite Single-Node Storage**: Suitable for demonstration scale (150 listings, 372 chunks). Production traffic should migrate `DATABASE_URL` to managed PostgreSQL and store user preference vectors inside the database rather than local JSON files.
- **Demo Inspector Toggle**: Keep `ENABLE_RAG_INSPECTOR=false` when `ENVIRONMENT="production"` (already enforced by route guard in `backend/app/api/routes/rag.py`).
