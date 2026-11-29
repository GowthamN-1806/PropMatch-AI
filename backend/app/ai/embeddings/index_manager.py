"""M5: Embedding & FAISS index lifecycle manager with dataset-hash staleness detection."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import faiss
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.embeddings.document_builder import build_property_semantic_document
from app.ai.embeddings.embedding_service import (
    TextEncoderProtocol,
    _ensure_normalized_float32,
    get_default_encoder,
)
from app.core.config import Settings, get_settings
from app.models.dataset_metadata import DatasetMetadata
from app.models.property import Property


@dataclass(frozen=True)
class IndexStatus:
    """Diagnostics for on-disk embeddings and FAISS index freshness."""

    is_ready: bool
    is_stale: bool
    reason: str | None
    expected_count: int
    indexed_count: int | None
    expected_dataset_hash: str
    indexed_dataset_hash: str | None


@dataclass(frozen=True)
class IndexBuildResult:
    """Summary returned after building property embeddings and FAISS index."""

    count: int
    dimension: int
    dataset_hash: str
    embeddings_path: Path
    id_map_path: Path
    faiss_path: Path


def compute_db_properties_hash(db: Session) -> tuple[str, int]:
    """Resolve the authoritative dataset hash across all Buy & Rent listings in SQLite."""
    properties = list(db.scalars(select(Property).order_by(Property.id.asc())).all())
    count = len(properties)

    has_rentals = any(p.listing_purpose != "buy" for p in properties)
    meta = db.get(DatasetMetadata, "dubai_properties_demo")
    if not has_rentals and meta is not None and meta.record_count == count and meta.sha256_hash:
        return meta.sha256_hash, count

    canonical = json.dumps(
        [
            {
                "id": p.id,
                "listing_purpose": p.listing_purpose,
                "community": p.community,
                "property_type": p.property_type,
                "noise_level": p.noise_level,
                "nearby_facilities": p.nearby_facilities,
                "lifestyle_description": p.lifestyle_description,
                "investment_category": p.investment_category,
                "lease_duration_type": p.lease_duration_type,
                "furnishing_status": p.furnishing_status,
                "payment_frequency": p.payment_frequency,
            }
            for p in properties
        ],
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest(), count


def check_index_status(
    db: Session,
    settings: Settings | None = None,
) -> IndexStatus:
    """Inspect on-disk embeddings/FAISS artifacts and detect missing or stale indexes."""
    cfg = settings or get_settings()
    expected_hash, expected_count = compute_db_properties_hash(db)

    emb_path = cfg.property_embeddings_path
    map_path = cfg.property_id_map_path
    faiss_path = cfg.property_faiss_path

    if not (emb_path.exists() and map_path.exists() and faiss_path.exists()):
        return IndexStatus(
            is_ready=False,
            is_stale=True,
            reason="One or more property index artifacts are missing.",
            expected_count=expected_count,
            indexed_count=None,
            expected_dataset_hash=expected_hash,
            indexed_dataset_hash=None,
        )

    try:
        id_map_payload: dict[str, Any] = json.loads(map_path.read_text(encoding="utf-8"))
        indexed_ids = id_map_payload.get("property_ids", [])
        indexed_hash = id_map_payload.get("dataset_hash")
        dimension = id_map_payload.get("dimension")
        embeddings = np.load(emb_path)
        index = faiss.read_index(str(faiss_path))
    except Exception as exc:
        return IndexStatus(
            is_ready=False,
            is_stale=True,
            reason=f"Failed to read index artifacts: {exc}",
            expected_count=expected_count,
            indexed_count=None,
            expected_dataset_hash=expected_hash,
            indexed_dataset_hash=None,
        )

    if dimension != cfg.EMBEDDING_DIMENSION or index.d != cfg.EMBEDDING_DIMENSION:
        return IndexStatus(
            is_ready=False,
            is_stale=True,
            reason="Embedding dimension mismatch.",
            expected_count=expected_count,
            indexed_count=len(indexed_ids),
            expected_dataset_hash=expected_hash,
            indexed_dataset_hash=indexed_hash,
        )

    if len(indexed_ids) != expected_count or embeddings.shape != (expected_count, cfg.EMBEDDING_DIMENSION) or index.ntotal != expected_count:
        return IndexStatus(
            is_ready=False,
            is_stale=True,
            reason=f"Indexed vector count ({len(indexed_ids)}) does not match database count ({expected_count}).",
            expected_count=expected_count,
            indexed_count=len(indexed_ids),
            expected_dataset_hash=expected_hash,
            indexed_dataset_hash=indexed_hash,
        )

    if indexed_hash != expected_hash:
        return IndexStatus(
            is_ready=False,
            is_stale=True,
            reason="Dataset hash changed since embeddings were generated.",
            expected_count=expected_count,
            indexed_count=len(indexed_ids),
            expected_dataset_hash=expected_hash,
            indexed_dataset_hash=indexed_hash,
        )

    return IndexStatus(
        is_ready=True,
        is_stale=False,
        reason=None,
        expected_count=expected_count,
        indexed_count=len(indexed_ids),
        expected_dataset_hash=expected_hash,
        indexed_dataset_hash=indexed_hash,
    )


def build_property_embeddings_and_index(
    db: Session,
    force: bool = False,
    encoder: TextEncoderProtocol | None = None,
    settings: Settings | None = None,
) -> IndexBuildResult:
    """Generate 384-dim normalized float32 embeddings and build faiss.IndexFlatIP."""
    cfg = settings or get_settings()
    status_info = check_index_status(db, settings=cfg)

    if not force and status_info.is_ready:
        return IndexBuildResult(
            count=status_info.expected_count,
            dimension=cfg.EMBEDDING_DIMENSION,
            dataset_hash=status_info.expected_dataset_hash,
            embeddings_path=cfg.property_embeddings_path,
            id_map_path=cfg.property_id_map_path,
            faiss_path=cfg.property_faiss_path,
        )

    properties = list(db.scalars(select(Property).order_by(Property.id.asc())).all())
    if not properties:
        raise RuntimeError("Cannot build property embeddings: database has 0 properties.")

    dataset_hash, _ = compute_db_properties_hash(db)
    documents = [build_property_semantic_document(prop) for prop in properties]
    property_ids = [prop.id for prop in properties]

    active_encoder = encoder or get_default_encoder()
    raw_vectors = active_encoder.encode(
        documents,
        batch_size=cfg.EMBEDDING_BATCH_SIZE,
    )
    embeddings = _ensure_normalized_float32(raw_vectors)

    if embeddings.shape != (len(properties), cfg.EMBEDDING_DIMENSION):
        raise RuntimeError(
            f"Unexpected embeddings shape {embeddings.shape}; "
            f"expected ({len(properties)}, {cfg.EMBEDDING_DIMENSION})."
        )

    index = faiss.IndexFlatIP(cfg.EMBEDDING_DIMENSION)
    index.add(embeddings)

    cfg.INDEX_DIR.mkdir(parents=True, exist_ok=True)
    np.save(cfg.property_embeddings_path, embeddings)

    id_map_payload = {
        "dataset_hash": dataset_hash,
        "embedding_model": cfg.EMBEDDING_MODEL_NAME,
        "dimension": cfg.EMBEDDING_DIMENSION,
        "count": len(property_ids),
        "property_ids": property_ids,
    }
    cfg.property_id_map_path.write_text(
        json.dumps(id_map_payload, indent=2) + "\n",
        encoding="utf-8",
    )
    faiss.write_index(index, str(cfg.property_faiss_path))

    return IndexBuildResult(
        count=len(property_ids),
        dimension=cfg.EMBEDDING_DIMENSION,
        dataset_hash=dataset_hash,
        embeddings_path=cfg.property_embeddings_path,
        id_map_path=cfg.property_id_map_path,
        faiss_path=cfg.property_faiss_path,
    )
