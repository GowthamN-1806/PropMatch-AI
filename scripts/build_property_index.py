"""Reproducible script to generate 384-dim property embeddings and FAISS IndexFlatIP."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ai.embeddings.index_manager import (
    build_property_embeddings_and_index,
    check_index_status,
)
from app.db.init_db import init_db
from app.db.session import SessionLocal, engine


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build normalized 384-dim property embeddings and FAISS IndexFlatIP."
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Rebuild embeddings and FAISS index even if existing artifacts match dataset hash.",
    )
    args = parser.parse_args()

    init_db(engine)
    with SessionLocal() as db:
        status_before = check_index_status(db)
        if not args.force and status_before.is_ready:
            print(
                f"Property index already up-to-date: count={status_before.indexed_count}, "
                f"dataset_hash={status_before.expected_dataset_hash}"
            )
            return

        result = build_property_embeddings_and_index(db=db, force=args.force)
        print(
            f"Built property embeddings & FAISS index: count={result.count}, "
            f"dimension={result.dimension}, dataset_hash={result.dataset_hash}\n"
            f"  embeddings -> {result.embeddings_path}\n"
            f"  id_map     -> {result.id_map_path}\n"
            f"  faiss      -> {result.faiss_path}"
        )


if __name__ == "__main__":
    main()
