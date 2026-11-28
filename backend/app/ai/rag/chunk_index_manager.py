"""M17: Separate RAG chunk FAISS index builder and staleness manager.

Strictly isolated from property.faiss and property_embeddings.npy.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import faiss
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.embeddings.embedding_service import (
    TextEncoderProtocol,
    _ensure_normalized_float32,
    get_default_encoder,
)
from app.ai.embeddings.index_manager import compute_db_properties_hash
from app.ai.rag.kb_builder import build_and_seed_knowledge_base
from app.core.config import Settings, get_settings
from app.models.chunk import Chunk


@dataclass(frozen=True)
class ChunkIndexStatus:
    """Freshness and integrity status for chunk.faiss and manifest."""

    is_ready: bool
    is_stale: bool
    reason: str | None
    expected_chunk_count: int
    indexed_chunk_count: int | None
    expected_kb_hash: str
    indexed_kb_hash: str | None


@dataclass(frozen=True)
class ChunkIndexBuildResult:
    """Summary returned after building chunk.faiss."""

    chunk_count: int
    dimension: int
    dataset_hash: str
    kb_content_hash: str
    built_at: str
    faiss_path: Path
    chunk_ids_path: Path
    manifest_path: Path


def compute_kb_content_hash(chunks: list[Chunk]) -> str:
    """Compute canonical SHA-256 hash across ordered knowledge chunks."""
    canonical = json.dumps(
        [
            {
                "chunk_id": c.chunk_id,
                "source_type": c.source_type,
                "content_hash": c.content_hash,
                "dataset_version": c.dataset_version,
            }
            for c in chunks
        ],
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def check_chunk_index_status(
    db: Session,
    settings: Settings | None = None,
) -> ChunkIndexStatus:
    """Check whether chunk.faiss, chunk_ids.json, and manifest exist and match SQLite chunks."""
    cfg = settings or get_settings()
    chunks = list(db.scalars(select(Chunk).order_by(Chunk.chunk_id.asc())).all())
    expected_count = len(chunks)
    expected_kb_hash = compute_kb_content_hash(chunks)
    expected_dataset_hash, _ = compute_db_properties_hash(db)

    faiss_path = cfg.chunk_faiss_path
    ids_path = cfg.chunk_ids_path
    manifest_path = cfg.chunk_manifest_path

    if not (faiss_path.exists() and ids_path.exists() and manifest_path.exists()):
        return ChunkIndexStatus(
            is_ready=False,
            is_stale=True,
            reason="One or more RAG chunk index artifacts are missing.",
            expected_chunk_count=expected_count,
            indexed_chunk_count=None,
            expected_kb_hash=expected_kb_hash,
            indexed_kb_hash=None,
        )

    try:
        chunk_ids: list[str] = json.loads(ids_path.read_text(encoding="utf-8"))
        manifest: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
        index = faiss.read_index(str(faiss_path))
    except Exception as exc:
        return ChunkIndexStatus(
            is_ready=False,
            is_stale=True,
            reason=f"Failed to load RAG chunk index artifacts: {exc}",
            expected_chunk_count=expected_count,
            indexed_chunk_count=None,
            expected_kb_hash=expected_kb_hash,
            indexed_kb_hash=None,
        )

    indexed_kb_hash = manifest.get("kb_content_hash")
    indexed_dataset_hash = manifest.get("dataset_hash")
    dimension = manifest.get("dimension")

    if dimension != cfg.EMBEDDING_DIMENSION or index.d != cfg.EMBEDDING_DIMENSION:
        return ChunkIndexStatus(
            is_ready=False,
            is_stale=True,
            reason="Chunk FAISS index dimension mismatch.",
            expected_chunk_count=expected_count,
            indexed_chunk_count=len(chunk_ids),
            expected_kb_hash=expected_kb_hash,
            indexed_kb_hash=indexed_kb_hash,
        )

    if len(chunk_ids) != expected_count or index.ntotal != expected_count:
        return ChunkIndexStatus(
            is_ready=False,
            is_stale=True,
            reason=f"Chunk index count ({len(chunk_ids)}) differs from DB chunks ({expected_count}).",
            expected_chunk_count=expected_count,
            indexed_chunk_count=len(chunk_ids),
            expected_kb_hash=expected_kb_hash,
            indexed_kb_hash=indexed_kb_hash,
        )

    if indexed_kb_hash != expected_kb_hash or indexed_dataset_hash != expected_dataset_hash:
        return ChunkIndexStatus(
            is_ready=False,
            is_stale=True,
            reason="Knowledge-base or dataset hash changed since chunk index build.",
            expected_chunk_count=expected_count,
            indexed_chunk_count=len(chunk_ids),
            expected_kb_hash=expected_kb_hash,
            indexed_kb_hash=indexed_kb_hash,
        )

    return ChunkIndexStatus(
        is_ready=True,
        is_stale=False,
        reason=None,
        expected_chunk_count=expected_count,
        indexed_chunk_count=len(chunk_ids),
        expected_kb_hash=expected_kb_hash,
        indexed_kb_hash=indexed_kb_hash,
    )


def build_rag_chunk_index(
    db: Session,
    force: bool = False,
    rebuild_kb: bool = False,
    encoder: TextEncoderProtocol | None = None,
    settings: Settings | None = None,
) -> ChunkIndexBuildResult:
    """Build normalized 384-dim chunk embeddings and write chunk.faiss + manifest."""
    cfg = settings or get_settings()

    if rebuild_kb:
        build_and_seed_knowledge_base(db=db, settings=cfg)
    else:
        existing_count = len(list(db.scalars(select(Chunk.chunk_id)).all()))
        if existing_count == 0:
            build_and_seed_knowledge_base(db=db, settings=cfg)

    status_info = check_chunk_index_status(db, settings=cfg)
    if not force and status_info.is_ready:
        manifest = json.loads(cfg.chunk_manifest_path.read_text(encoding="utf-8"))
        return ChunkIndexBuildResult(
            chunk_count=int(manifest["chunk_count"]),
            dimension=int(manifest["dimension"]),
            dataset_hash=str(manifest["dataset_hash"]),
            kb_content_hash=str(manifest["kb_content_hash"]),
            built_at=str(manifest["built_at"]),
            faiss_path=cfg.chunk_faiss_path,
            chunk_ids_path=cfg.chunk_ids_path,
            manifest_path=cfg.chunk_manifest_path,
        )

    chunks = list(db.scalars(select(Chunk).order_by(Chunk.chunk_id.asc())).all())
    if not chunks:
        raise RuntimeError("Cannot build chunk.faiss: knowledge base has 0 chunks.")

    dataset_hash, _ = compute_db_properties_hash(db)
    kb_hash = compute_kb_content_hash(chunks)
    chunk_ids = [chunk.chunk_id for chunk in chunks]
    texts = [f"{chunk.title}. {chunk.content}" for chunk in chunks]

    active_encoder = encoder or get_default_encoder()
    vectors = active_encoder.encode(texts, batch_size=cfg.EMBEDDING_BATCH_SIZE)
    embeddings = _ensure_normalized_float32(vectors)

    if embeddings.shape != (len(chunks), cfg.EMBEDDING_DIMENSION):
        raise RuntimeError(
            f"Unexpected chunk embedding shape {embeddings.shape}; "
            f"expected ({len(chunks)}, {cfg.EMBEDDING_DIMENSION})."
        )

    index = faiss.IndexFlatIP(cfg.EMBEDDING_DIMENSION)
    index.add(embeddings)

    built_at = datetime.now(timezone.utc).isoformat()
    cfg.INDEX_DIR.mkdir(parents=True, exist_ok=True)
    faiss.write_index(index, str(cfg.chunk_faiss_path))

    cfg.chunk_ids_path.write_text(
        json.dumps(chunk_ids, indent=2) + "\n",
        encoding="utf-8",
    )

    manifest_payload = {
        "embedding_model": cfg.EMBEDDING_MODEL_NAME,
        "dimension": cfg.EMBEDDING_DIMENSION,
        "chunk_count": len(chunk_ids),
        "dataset_hash": dataset_hash,
        "kb_content_hash": kb_hash,
        "built_at": built_at,
    }
    cfg.chunk_manifest_path.write_text(
        json.dumps(manifest_payload, indent=2) + "\n",
        encoding="utf-8",
    )

    return ChunkIndexBuildResult(
        chunk_count=len(chunk_ids),
        dimension=cfg.EMBEDDING_DIMENSION,
        dataset_hash=dataset_hash,
        kb_content_hash=kb_hash,
        built_at=built_at,
        faiss_path=cfg.chunk_faiss_path,
        chunk_ids_path=cfg.chunk_ids_path,
        manifest_path=cfg.chunk_manifest_path,
    )
