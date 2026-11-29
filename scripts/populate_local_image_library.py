"""Download a curated local library of 24 Dubai-appropriate real estate photos and map all 300 DB records."""

from __future__ import annotations

import shutil
import sqlite3
import urllib.request
import zlib
from pathlib import Path

PUBLIC_IMG_DIR = Path("frontend/public/images/properties")
DB_PATH = Path("backend/propmatch.db")
BACKUP_PATH = Path("backend/propmatch.db.pre_stage8_images_backup")

IMAGE_POOLS: dict[str, list[tuple[str, str]]] = {
    "Apartment": [
        ("apt-1.jpg", "https://images.unsplash.com/photo-1545324418-cc1a3fa10c00?auto=format&fit=crop&w=1000&q=80"),
        ("apt-2.jpg", "https://images.unsplash.com/photo-1512917774080-9991f1c4c750?auto=format&fit=crop&w=1000&q=80"),
        ("apt-3.jpg", "https://images.unsplash.com/photo-1522708323590-d24dbb6b0267?auto=format&fit=crop&w=1000&q=80"),
        ("apt-4.jpg", "https://images.unsplash.com/photo-1560448204-e02f11c3d0e2?auto=format&fit=crop&w=1000&q=80"),
        ("apt-5.jpg", "https://images.unsplash.com/photo-1600607687939-ce8a6c25118c?auto=format&fit=crop&w=1000&q=80"),
        ("apt-6.jpg", "https://images.unsplash.com/photo-1515263487990-61b07816b324?auto=format&fit=crop&w=1000&q=80"),
    ],
    "Studio": [
        ("studio-1.jpg", "https://images.unsplash.com/photo-1502672260266-1c1ef2d93688?auto=format&fit=crop&w=1000&q=80"),
        ("studio-2.jpg", "https://images.unsplash.com/photo-1536376072261-38c75010e6c9?auto=format&fit=crop&w=1000&q=80"),
        ("studio-3.jpg", "https://images.unsplash.com/photo-1493809842364-78817add7ffb?auto=format&fit=crop&w=1000&q=80"),
        ("studio-4.jpg", "https://images.unsplash.com/photo-1554995207-c18c203602cb?auto=format&fit=crop&w=1000&q=80"),
        ("studio-5.jpg", "https://images.unsplash.com/photo-1522771739844-6a9f6d5f14af?auto=format&fit=crop&w=1000&q=80"),
        ("studio-6.jpg", "https://images.unsplash.com/photo-1618221195710-dd6b41faaea6?auto=format&fit=crop&w=1000&q=80"),
    ],
    "Townhouse": [
        ("townhouse-1.jpg", "https://images.unsplash.com/photo-1600585154340-be6161a56a0c?auto=format&fit=crop&w=1000&q=80"),
        ("townhouse-2.jpg", "https://images.unsplash.com/photo-1600565193348-f74bd3c7ccdf?auto=format&fit=crop&w=1000&q=80"),
        ("townhouse-3.jpg", "https://images.unsplash.com/photo-1600573472591-ee6b68d14c68?auto=format&fit=crop&w=1000&q=80"),
        ("townhouse-4.jpg", "https://images.unsplash.com/photo-1600607687920-4e2a09cf159d?auto=format&fit=crop&w=1000&q=80"),
        ("townhouse-5.jpg", "https://images.unsplash.com/photo-1600047509807-ba8f99d2cdde?auto=format&fit=crop&w=1000&q=80"),
        ("townhouse-6.jpg", "https://images.unsplash.com/photo-1600585154526-990dced4db0d?auto=format&fit=crop&w=1000&q=80"),
    ],
    "Villa": [
        ("villa-1.jpg", "https://images.unsplash.com/photo-1580587771525-78b9dba3b914?auto=format&fit=crop&w=1000&q=80"),
        ("villa-2.jpg", "https://images.unsplash.com/photo-1613490493576-7fde63acd811?auto=format&fit=crop&w=1000&q=80"),
        ("villa-3.jpg", "https://images.unsplash.com/photo-1600596542815-ffad4c1539a9?auto=format&fit=crop&w=1000&q=80"),
        ("villa-4.jpg", "https://images.unsplash.com/photo-1600585152220-90363fe7e115?auto=format&fit=crop&w=1000&q=80"),
        ("villa-5.jpg", "https://images.unsplash.com/photo-1613977257363-707ba9348227?auto=format&fit=crop&w=1000&q=80"),
        ("villa-6.jpg", "https://images.unsplash.com/photo-1582268611958-ebfd161ef9cf?auto=format&fit=crop&w=1000&q=80"),
    ],
}


def download_local_library() -> None:
    PUBLIC_IMG_DIR.mkdir(parents=True, exist_ok=True)
    for ptype, items in IMAGE_POOLS.items():
        for filename, url in items:
            dest = PUBLIC_IMG_DIR / filename
            if dest.exists() and dest.stat().st_size > 10_000:
                continue
            req = urllib.request.Request(url, headers={"User-Agent": "PropMatchAI/1.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                dest.write_bytes(resp.read())
            print(f"Downloaded {ptype}: {dest.name} ({dest.stat().st_size} bytes)")


def populate_all_300_properties() -> None:
    shutil.copy2(DB_PATH, BACKUP_PATH)
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT id, property_type, property_image FROM properties ORDER BY id")
        rows = cursor.fetchall()
        assert len(rows) == 300, f"Expected 300 rows, found {len(rows)}"

        updated = 0
        for prop_id, prop_type, existing_img in rows:
            pool = IMAGE_POOLS.get(prop_type, IMAGE_POOLS["Apartment"])
            idx = zlib.crc32(prop_id.encode("utf-8")) % len(pool)
            local_url = f"/images/properties/{pool[idx][0]}"
            cursor.execute(
                "UPDATE properties SET property_image = ? WHERE id = ?",
                (local_url, prop_id),
            )
            updated += 1

        conn.commit()
        cursor.execute("SELECT COUNT(*), COUNT(property_image) FROM properties")
        total, with_img = cursor.fetchone()
        cursor.execute("PRAGMA integrity_check")
        integrity = cursor.fetchall()
        cursor.execute("PRAGMA foreign_key_check")
        fk_errors = cursor.fetchall()

        print(f"Updated {updated} records -> Total: {total}, With Image: {with_img}")
        print(f"Integrity: {integrity}, FK errors: {fk_errors}")
        assert total == 300 and with_img == 300
        assert integrity == [("ok",)] and fk_errors == []
    finally:
        conn.close()


if __name__ == "__main__":
    download_local_library()
    populate_all_300_properties()
