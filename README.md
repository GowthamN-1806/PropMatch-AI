# PropMatch AI

AI-Powered Hybrid Property Discovery & Recommendation Engine.

## Overview

PropMatch AI is a full-stack monorepo combining a FastAPI + SQLAlchemy 2.0 backend with a React + TypeScript + Tailwind CSS frontend. It is architected to support hybrid property search and recommendations in upcoming phases (structured LLM constraint extraction with Gemini, semantic embeddings with `all-MiniLM-L6-v2`, vector retrieval with FAISS `IndexFlatIP`, and hybrid ranking).

## Repository Structure

```text
PropMatch-AI/
├── backend/       # FastAPI application, Pydantic v2 settings, SQLAlchemy 2.0 + SQLite
├── frontend/      # React + Vite + TypeScript + Tailwind CSS + TanStack Query + Axios
├── data/          # Raw, processed, and vector index storage (future phases)
├── docs/          # Architecture blueprint and engineering documentation
└── scripts/       # Utility and pipeline scripts (future phases)
```

## Quick Start

### 1. Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Verify health endpoint: `GET http://localhost:8000/api/health`

### 2. Frontend

```powershell
cd frontend
npm install
copy .env.example .env
npm run dev
```

Open `http://localhost:5173` in your browser.

## Current Phase

**Phase 1 — Foundation**: Modular project scaffolding, FastAPI + SQLite core, health check endpoint, global exception handling, and React + Vite + TypeScript application shell connected to the live backend.
