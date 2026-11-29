"""Idempotent production/local bootstrap for seeding the 300 demo properties when SQLite is empty."""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core.config import DATA_DIR, get_settings
from app.core.logging import get_logger
from app.db.session import SessionLocal
from app.models.property import Property

logger = get_logger(__name__)


def _load_json_list(path: Path) -> list[dict]:
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, list) else []


def ensure_demo_inventory_seeded() -> int:
    """Seed Buy (150) and Rent (150) demo properties idempotently if empty."""
    raw_dir = DATA_DIR / "raw"
    buy_path = raw_dir / "dubai_properties_demo.json"
    rent_path = raw_dir / "dubai_rentals_demo.json"

    with SessionLocal() as db:
        existing_count = db.scalar(select(func.count(Property.id))) or 0
        if existing_count > 0:
            return int(existing_count)

        records = _load_json_list(buy_path) + _load_json_list(rent_path)
        if not records:
            logger.warning("No demo property JSON files found in %s; skipping auto-seed.", raw_dir)
            return 0

        existing_ids = set(db.scalars(select(Property.id)).all())
        inserted = 0
        for item in records:
            pid = item.get("id")
            if pid and pid not in existing_ids:
                db.add(Property(**item))
                existing_ids.add(pid)
                inserted += 1
        try:
            db.commit()
            logger.info("Auto-seeded %d demo Buy/Rent properties.", inserted)
            return inserted
        except IntegrityError:
            db.rollback()
            return int(db.scalar(select(func.count(Property.id))) or 0)


def ensure_indexes_ready() -> None:
    """Build property.faiss and chunk.faiss if missing on fresh deployment."""
    cfg = get_settings()
    if not (cfg.property_faiss_path.exists() and cfg.property_id_map_path.exists()):
        from app.ai.embeddings.embedding_service import get_default_encoder
        from app.ai.embeddings.index_manager import build_property_index

        with SessionLocal() as db:
            build_property_index(db=db, force=True, encoder=get_default_encoder(), settings=cfg)
        logger.info("Built missing property FAISS index.")

    if not (cfg.chunk_faiss_path.exists() and cfg.chunk_ids_path.exists() and cfg.chunk_manifest_path.exists()):
        from app.ai.embeddings.embedding_service import get_default_encoder
        from app.ai.rag.chunk_index_manager import build_rag_chunk_index

        with SessionLocal() as db:
            build_rag_chunk_index(db=db, force=True, rebuild_kb=True, encoder=get_default_encoder(), settings=cfg)
        logger.info("Built missing RAG chunk FAISS index.")
