# PropMatch AI — Backend

FastAPI + Pydantic v2 + SQLAlchemy 2.0 + SQLite backend service.

## Setup

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

## Run Development Server

```powershell
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Verify Health Endpoint

```powershell
curl http://localhost:8000/api/health
```

Expected JSON:

```json
{
  "status": "healthy",
  "application": "PropMatch AI",
  "version": "1.0.0"
}
```

## Run Tests

```powershell
pytest -v
```
