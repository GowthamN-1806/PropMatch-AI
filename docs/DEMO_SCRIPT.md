# Portfolio Walkthrough & Demo Script — PropMatch AI

Use this 5-minute live walkthrough script for interviews, portfolio reviews, and recorded product demos.

---

## 1. Pre-Demo Startup Checklist

Start the backend and frontend in two separate terminals:

**Terminal 1 — Backend (FastAPI + Uvicorn):**
```powershell
cd "c:\Users\Gowtham\Desktop\PropMatch AI\backend"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 — Frontend (Vite Dev Server):**
```powershell
cd "c:\Users\Gowtham\Desktop\PropMatch AI\frontend"
npm run dev
```

Confirm API health shows green (`API Online`) in the top navigation bar at `http://localhost:5173`.

---

## 2. Live 5-Minute Demo Flow

### Step 1: Natural-Language Hybrid Search (`/` — Discover Page)
- **Action**: Enter `"Quiet 1 bedroom apartment in Dubai Marina under 2.5M near metro"` and click **Search Properties**.
- **What to Highlight**:
  - Gemini (or deterministic fallback if `GEMINI_API_KEY` is blank) extracts structured JSON filters (`Dubai Marina`, `1 BR`, `<= AED 2.5M`, metro proximity) shown in the extraction summary bar.
  - SQL hard filters run first (never relaxing `budget_max`), then FAISS cosine similarity + M8 hybrid scoring rank top matches with transparent percentage breakdowns and plain-language reasons/cautions.

### Step 2: Explainable Scoring & Property Details (`/properties/pm-dxb-008`)
- **Action**: Click **View Details** on the top match (`pm-dxb-008`).
- **What to Highlight**:
  - Component score bars showing exact normalized `[0..1]` scores and renormalized weights for semantic, budget, metro, rental yield, and lifestyle fit.
  - Synthetic Data disclaimer (`Demo` badge) noting illustrative rent, service charge, and yield assumptions.

### Step 3: Side-by-Side Property Comparison (`/compare`)
- **Action**: Click **Compare** on 2–3 properties (`pm-dxb-008`, `pm-dxb-006`, plus another Marina or JLT listing) and navigate to **Compare**.
- **What to Highlight**:
  - Structured matrix highlighting deterministic category winners (**Best Value**, **Best Yield**, **Closest to Metro**, **Quietest**) and comparison verdict, with UI + backend validation enforcing a 2–4 property range.

### Step 4: Feedback & Vector Personalization (`/recommendations`)
- **Action**: Click **Like** on two Dubai Marina apartments and **Dislike** on one villa listing, then open **My Recommendations**.
- **What to Highlight**:
  - Cold-start vs. warm transition: reaction signals (`like`/`dislike`) update the anonymous 384-D preference vector stored per UUID, `save`/`unsave` shortlist bookmarks remain isolated, and disliked listings are strictly excluded (`100%` exclusion rate verified).
  - Personalization weight in hybrid search stays capped at `<= 0.10` (`10%`) so user tastes refine ranking without overriding explicit budget/bedroom constraints.

### Step 5: Evidence-Grounded AI Assistant & Citation Drawer (`/assistant`)
- **Action**: Ask:
  1. `"What is the price, metro distance, and rental yield of pm-dxb-008?"` -> Click `[S1]` chip to open the **Source Inspection Drawer** showing verbatim chunk text from SQLite (`prop:pm-dxb-008#facts`).
  2. `"What was Dubai Marina's DLD transaction volume in 2026 or the seller's mortgage rate?"` -> Demonstrates safe **Abstention** (`Abstained (Insufficient Evidence)`) instead of fabricating numbers.
  3. Open `/about` -> Shows interactive Plotly portfolio charts across all 150 synthetic listings and 10 communities (lazy-loaded on demand to keep landing bundle under 420 kB).

---

## 3. Concise Engineering Talking Points

- *"Why two FAISS indexes?"* — Searching listings vs. retrieving verifiable evidence require different chunking, scoping, and failure guarantees; keeping `property.faiss` (150 listings) separate from `chunk.faiss` (372 prose/fact chunks) guarantees RAG context never leaks into recommendation ranking math.
- *"How do you prevent LLM numeric hallucinations?"* — The grounded generator requests DB field slot tags (`{{property_id.field}}`), and the M21 guard validates citations, blocks ungrounded numbers and injection strings, and falls back deterministically if the LLM fails.
- *"How did you verify quality?"* — 54 backend pytest tests, 8 Vitest frontend tests, reproducible 16-scenario recommendation eval (`NDCG@10 = 0.9012`, `MRR = 0.9048`), 22-case 12-category RAG eval (`100%` citation validity & numeric grounding), and `92.17%` initial bundle reduction via route code-splitting.
