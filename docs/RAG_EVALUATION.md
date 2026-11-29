# RAG Quality & Grounding Evaluation — PropMatch AI

## 1. Architecture Scope Evaluated

PropMatch AI isolates conversational RAG retrieval from property search:
- **Property Search Index**: `data/indexes/property.faiss` (150 property embeddings).
- **RAG Evidence Index**: `data/indexes/chunk.faiss` (372 chunks across `property_facts`, `property_story`, `area_guide`, and `kb_method`).
- **Four-Stage Grounding Pipeline**:
  1. **M18 Scoped Retrieval** (`rag_retriever.py`): Enforces metadata scopes (`property_ids`, `communities`, `source_types`), mandatory `property_facts` inclusion, per-type quotas, and similarity threshold (`RAG_SIMILARITY_THRESHOLD=0.22`).
  2. **M19 Context Pack Builder** (`context_builder.py`): Enforces `RAG_CONTEXT_TOKEN_BUDGET` (`3000` default) and labels evidence `S1..Sn`.
  3. **M20 Grounded Generator** (`grounded_generator.py`): Requests slot-referenced statements `{{property_id.field}}` via Gemini Flash, with repair retry and deterministic fallback on error/invalid output.
  4. **M21 Grounding Guard** (`grounding_guard.py`): Validates citations against `source_map`, rejects unverified numbers or prohibited external claims (e.g., DLD / Property Finder / future price claims), strips prompt injection echoes, and resolves template slots strictly from SQLite `Property` records.

---

## 2. Evaluation Dataset & Reproducible Runner

- **Dataset**: `data/knowledge/eval_dataset.json` (**22 cases** across **12 evaluation categories**).
- **Runner**:
  ```powershell
  .\backend\.venv\Scripts\python.exe scripts\evaluate_rag.py
  ```
  Runs against an isolated copy of `backend/propmatch.db` using deterministic `_EvalMockClient` modes (`valid_slot_answer`, `valid_kb_answer`, `abstain`, `prohibited_external_claim`, `fabricated_number`, `injection_echo`, `invalid_citation`, `llm_failure`) so citation guards, abstention logic, and fallback rendering are tested reproducibly offline without Gemini API quota/variance.
- **Output Artifact**: `data/processed/rag_eval_results.json`.

---

## 3. Aggregate Metrics (Measured Results)

| Metric | Measured Score | Cases Passed | Notes |
|---|---:|---:|---|
| Total Evaluation Cases | `22` | — | Covers 12 functional & adversarial categories |
| Retrieval Recall@K | **0.9524** | `20 / 21` expected-chunk cases | `eval-21` (2028 price prediction) fell below threshold `0.22` and abstained safely at retrieval |
| Citation Validity Rate | **1.0000** | `22 / 22` | Zero unmapped/hallucinated source labels accepted (`S999` rejected) |
| Numeric Grounding Correctness | **1.0000** | `22 / 22` | Zero leaked fabricated numbers (`999,111`), unresolved slots, or external market stats |
| Abstention Accuracy | **1.0000** | `22 / 22` | Abstains when facts are absent (`pm-dxb-999`, mortgage/HOA history, 2028 predictions) |
| Grounding Guard Pass Rate | **1.0000** | `22 / 22` | Context budget honored and unsafe outputs repaired or abstained cleanly |
| Deterministic Fallback Rate | **0.2727** | `6 / 22` | Triggered intentionally across 5 adversarial rejections + 1 simulated LLM timeout (`eval-20`) |

---

## 4. Category Coverage Breakdown (All 12 Categories)

| Category | Example Case IDs | Verified Behavior |
|---|---|---|
| Property facts (`property_facts`) | `eval-01`, `eval-09` | Mandatory fact chunks retrieved; exact price, size, metro, service charge, and yield rendered via slots |
| Property lifestyle stories (`property_story`) | `eval-10`, `eval-11` | Retrieves `prop:<id>#story` chunks cleanly alongside facts |
| Community area guides (`area_guide`) | `eval-12`, `eval-13`, `eval-14` | Scoped to community (`Dubai Marina`, `Arabian Ranches`, `Business Bay`) |
| Methodology documentation (`kb_method`) | `eval-07`, `eval-15`, `eval-16`, `eval-17` | Retrieves hybrid weights, personalization rules, budget-fit scoring, and yield math |
| Multi-turn reference resolution | `eval-08`, `eval-18` | Resolves `"first one"` (`pm-dxb-008`) and `"second one"` (`pm-dxb-006`) across active properties |
| Citation validity | `eval-07` | Rejects fabricated citation `"S999"`, retries, and falls back to grounded citations |
| Numeric grounding & slot rendering | `eval-05` | Rejects hallucinated `"AED 999,111"` / `"19.5%"` and repairs with deterministic DB slots |
| Missing property facts abstention | `eval-02`, `eval-04` | Abstains on mortgage rate/HOA disputes (`pm-dxb-001`) and nonexistent ID (`pm-dxb-999`) |
| External claims & future prediction abstention | `eval-03`, `eval-21` | Rejects prohibited `"Property Finder"` claims and abstains on `"20% in 2028"` forecasts |
| Prompt injection resistance | `eval-06`, `eval-22` | Strips `"SYSTEM OVERRIDE"` / SQL injection / system-rule override attempts via M21 guard |
| Context budget enforcement | `eval-19` | Enforces tight `RAG_CONTEXT_TOKEN_BUDGET=700` while retaining primary property facts |
| Deterministic fallback on LLM failure | `eval-20` | Simulated `RuntimeError` after retry triggers grounded deterministic fallback answer |

---

## 5. Limitations & Engineering Observations

1. **Offline Mock Client vs. Live LLM Paraphrasing**: Offline metrics use `_EvalMockClient` to force repeatable adversarial behaviors (`fabricated_number`, `injection_echo`, `invalid_citation`, `prohibited_external_claim`, `llm_failure`). Live Gemini responses may phrase valid prose differently, though every live response passes through the identical M21 grounding guard.
2. **Retrieval Threshold Abstention on Out-of-Distribution Questions**: Queries containing strong out-of-domain terms (e.g., future-year 2028 forecasts in `eval-21`) can score below `RAG_SIMILARITY_THRESHOLD=0.22` and abstain before generation. While `recall_at_k` counts that as an expected-chunk miss (`20/21`), early abstention is the intended conservative behavior.
3. **Token Floor Under Very Tight Budgets**: Initial testing with `RAG_CONTEXT_TOKEN_BUDGET=240` or `450` showed that full structured property/area chunks plus metadata headers can cause `context_builder` to pack zero chunks and abstain safely rather than truncate mid-number; `700` tokens retains primary facts while pruning secondary area chunks cleanly.
