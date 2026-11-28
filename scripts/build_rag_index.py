"""Reproducible script to build knowledge-base chunks and separate chunk.faiss index."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ai.rag.chunk_index_manager import (
    build_rag_chunk_index,
    check_chunk_index_status,
)
from app.ai.rag.kb_builder import build_and_seed_knowledge_base
from app.db.init_db import init_db
from app.db.session import SessionLocal, engine


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build PropMatch AI knowledge-base chunks and separate chunk.faiss index."
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force rebuild of chunk.faiss even if existing manifest matches KB hash.",
    )
    args = parser.parse_args()

    init_db(engine)
    with SessionLocal() as db:
        kb_res = build_and_seed_knowledge_base(db=db)
        print(
            f"Knowledge Base seeded: total_chunks={kb_res.total_chunks}, "
            f"inserted={kb_res.inserted}, updated={kb_res.updated}, deleted={kb_res.deleted}, "
            f"counts_by_type={kb_res.counts_by_type}"
        )

        status_before = check_chunk_index_status(db)
        if not args.force and status_before.is_ready:
            print(
                f"RAG chunk index already up-to-date: count={status_before.indexed_chunk_count}, "
                f"kb_hash={status_before.expected_kb_hash}"
            )
            return

        idx_res = build_rag_chunk_index(db=db, force=args.force, rebuild_kb=False)
        print(
            f"Built RAG chunk.faiss index: chunk_count={idx_res.chunk_count}, "
            f"dimension={idx_res.dimension}, dataset_hash={idx_res.dataset_hash}, "
            f"kb_content_hash={idx_res.kb_content_hash}\n"
            f"  faiss    -> {idx_res.faiss_path}\n"
            f"  ids      -> {idx_res.chunk_ids_path}\n"
            f"  manifest -> {idx_res.manifest_path}"
        )


if __name__ == "__main__":
    main()
