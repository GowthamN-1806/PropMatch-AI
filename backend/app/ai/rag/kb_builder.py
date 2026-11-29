"""M16: Knowledge Base Builder for PropMatch AI RAG pipeline.

Builds deterministic property fact sheets, 70-100 word lifestyle stories,
community area guides (data/knowledge/areas/), and methodology chunks
(data/knowledge/kb/), splits chunks > 220 words on sentence boundaries, and
seeds SQLite Chunk rows idempotently.
"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.chunk import Chunk
from app.models.dataset_metadata import DatasetMetadata
from app.models.property import Property

DEMO_DISCLAIMER = "Demo knowledge base – not official property or investment guidance."
MAX_CHUNK_WORDS = 220

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class DraftChunk:
    """Intermediate chunk representation prior to SQLite upsert."""

    chunk_id: str
    source_type: str
    source_id: str
    title: str
    content: str
    property_id: str | None
    community: str | None
    token_estimate: int
    content_hash: str
    dataset_version: str


@dataclass(frozen=True)
class KBBuildResult:
    """Summary of an idempotent knowledge-base build/seed run."""

    total_chunks: int
    inserted: int
    updated: int
    deleted: int
    counts_by_type: dict[str, int]
    dataset_version: str


def estimate_tokens(text: str) -> int:
    """Deterministic token estimate (~1.33 tokens per whitespace-delimited word)."""
    words = len(text.split())
    return max(1, int(math.ceil(words * 1.33)))


def compute_content_hash(content: str) -> str:
    """Compute SHA-256 hash for chunk content."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def split_text_on_sentences(text: str, max_words: int = MAX_CHUNK_WORDS) -> list[str]:
    """Split text exceeding max_words along sentence boundaries."""
    cleaned = " ".join(text.split())
    words = cleaned.split()
    if len(words) <= max_words:
        return [cleaned]

    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(cleaned) if s.strip()]
    if len(sentences) <= 1:
        # Fallback word-window split only if a single sentence has no punctuation.
        return [
            " ".join(words[i : i + max_words])
            for i in range(0, len(words), max_words)
        ]

    parts: list[str] = []
    current_sentences: list[str] = []
    current_word_count = 0

    for sentence in sentences:
        s_words = len(sentence.split())
        if current_sentences and current_word_count + s_words > max_words:
            parts.append(" ".join(current_sentences))
            current_sentences = [sentence]
            current_word_count = s_words
        else:
            current_sentences.append(sentence)
            current_word_count += s_words

    if current_sentences:
        parts.append(" ".join(current_sentences))
    return parts


def _make_split_chunks(
    base_chunk_id: str,
    source_type: str,
    source_id: str,
    title: str,
    content: str,
    property_id: str | None,
    community: str | None,
    dataset_version: str,
) -> list[DraftChunk]:
    parts = split_text_on_sentences(content, max_words=MAX_CHUNK_WORDS)
    drafts: list[DraftChunk] = []
    for idx, part_text in enumerate(parts, start=1):
        cid = base_chunk_id if len(parts) == 1 else f"{base_chunk_id}#part{idx}"
        part_title = title if len(parts) == 1 else f"{title} (Part {idx})"
        drafts.append(
            DraftChunk(
                chunk_id=cid,
                source_type=source_type,
                source_id=source_id,
                title=part_title,
                content=part_text,
                property_id=property_id,
                community=community,
                token_estimate=estimate_tokens(part_text),
                content_hash=compute_content_hash(part_text),
                dataset_version=dataset_version,
            )
        )
    return drafts


def _format_lease_phrase(prop: Property) -> str:
    lease_label = (prop.lease_duration_type or "standard").replace("_", "-")
    if prop.minimum_lease_months is not None and prop.maximum_lease_months is not None:
        return f"{lease_label} lease ({prop.minimum_lease_months} to {prop.maximum_lease_months} months)"
    return f"{lease_label} lease"


def build_property_facts_content(prop: Property) -> str:
    """Build deterministic fact sheet strictly from SQLite Property fields (Buy or Rent)."""
    facilities_str = ", ".join(prop.nearby_facilities) if prop.nearby_facilities else "None listed"
    bedroom_label = "0 (Studio)" if prop.bedrooms == 0 else str(prop.bedrooms)

    if prop.listing_purpose == "rent":
        monthly_label = f"AED {prop.monthly_rent:,}" if prop.monthly_rent is not None else "Not specified"
        annual_label = f"AED {prop.annual_rent:,}" if prop.annual_rent is not None else "Not specified"
        lease_type = prop.lease_duration_type or "Not specified"
        min_mo = str(prop.minimum_lease_months) if prop.minimum_lease_months is not None else "Not specified"
        max_mo = str(prop.maximum_lease_months) if prop.maximum_lease_months is not None else "Not specified"
        furnishing = prop.furnishing_status or "Not specified"
        payment = prop.payment_frequency or "Not specified"
        return (
            f"{DEMO_DISCLAIMER} "
            f"Fact Sheet for {prop.id} ({prop.title}): "
            f"Listing Purpose: rent. "
            f"Community: {prop.community}. Location: {prop.location}. "
            f"Property Type: {prop.property_type}. Bedrooms: {bedroom_label}. "
            f"Bathrooms: {prop.bathrooms}. Monthly Rent: {monthly_label}. "
            f"Annual Rent: {annual_label}. "
            f"Lease Duration Type: {lease_type}. "
            f"Minimum Lease Months: {min_mo}. Maximum Lease Months: {max_mo}. "
            f"Furnishing Status: {furnishing}. Payment Frequency: {payment}. "
            f"Size: {prop.size_sqft:,} sq ft. "
            f"Metro Distance: {prop.metro_distance_m:,}m. "
            f"Ambient Noise Level: {prop.noise_level}. "
            f"Nearby Facilities: {facilities_str}. "
            f"Demo Data Flag: {str(prop.is_demo_data).lower()}."
        )

    return (
        f"{DEMO_DISCLAIMER} "
        f"Fact Sheet for {prop.id} ({prop.title}): "
        f"Community: {prop.community}. Location: {prop.location}. "
        f"Property Type: {prop.property_type}. Bedrooms: {bedroom_label}. "
        f"Bathrooms: {prop.bathrooms}. Price: AED {prop.price_aed:,}. "
        f"Size: {prop.size_sqft:,} sq ft. "
        f"Metro Distance: {prop.metro_distance_m:,}m. "
        f"Estimated Annual Rent: AED {prop.estimated_annual_rent:,}. "
        f"Gross Rental Yield: {prop.rental_yield:.2f}%. "
        f"Annual Service Charge: AED {prop.service_charge:,.2f}. "
        f"Investment Category: {prop.investment_category}. "
        f"Ambient Noise Level: {prop.noise_level}. "
        f"Nearby Facilities: {facilities_str}. "
        f"Demo Data Flag: {str(prop.is_demo_data).lower()}."
    )


def build_property_story_content(prop: Property) -> str:
    """Build a 70-100 word lifestyle narrative using only stored property fields."""
    facilities = list(prop.nearby_facilities or [])
    facilities_phrase = (
        ", ".join(facilities[:3])
        if facilities
        else "essential neighborhood amenities"
    )
    metro_phrase = (
        "easy walking access to nearby metro transit"
        if prop.metro_distance_m <= 1000
        else "direct road connectivity to surrounding districts"
    )
    if prop.listing_purpose == "rent":
        furnishing_label = (prop.furnishing_status or "listed").replace("_", "-")
        payment_label = (prop.payment_frequency or "scheduled").replace("_", "-")
        lease_phrase = _format_lease_phrase(prop)
        story = (
            f"{DEMO_DISCLAIMER} "
            f"Set within {prop.location}, this {furnishing_label} rental {prop.property_type.lower()} offers a "
            f"{prop.noise_level.lower()} residential atmosphere with {lease_phrase} and {payment_label} payment terms. "
            f"{prop.lifestyle_description} "
            f"Tenants benefit from {metro_phrase} alongside access to {facilities_phrase}."
        )
    else:
        category_label = (prop.investment_category or "balanced").lower()
        story = (
            f"{DEMO_DISCLAIMER} "
            f"Set within {prop.location}, this {prop.property_type.lower()} offers a "
            f"{prop.noise_level.lower()} residential atmosphere tailored to {category_label} priorities. "
            f"{prop.lifestyle_description} "
            f"Residents benefit from {metro_phrase} alongside everyday access to {facilities_phrase}. "
            f"Within {prop.community}, the setting pairs practical daily comfort with consistent neighborhood character across this synthetic demonstration listing."
        )
    # Trim cleanly on sentence boundary if > 100 words, falling back to word cap only if needed.
    words = story.split()
    if len(words) > 100:
        sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(story) if s.strip()]
        kept: list[str] = []
        total_w = 0
        for sentence in sentences:
            sw = len(sentence.split())
            if kept and total_w + sw > 100:
                break
            kept.append(sentence)
            total_w += sw
        trimmed = " ".join(kept)
        if len(trimmed.split()) > 100:
            trimmed = " ".join(words[:98]).rstrip(" ,;") + "."
        story = trimmed
    return story


def parse_area_guide_file(
    file_path: Path,
    dataset_version: str,
) -> list[DraftChunk]:
    """Parse a community area guide markdown file into stable section chunks."""
    lines = file_path.read_text(encoding="utf-8").splitlines()
    community_name: str | None = None
    slug: str | None = None

    sections: list[tuple[str, str, list[str]]] = []
    current_section: tuple[str, str, list[str]] | None = None

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("community:") and current_section is None:
            community_name = stripped.split(":", 1)[1].strip()
        elif stripped.startswith("slug:") and current_section is None:
            slug = stripped.split(":", 1)[1].strip()
        elif stripped.startswith("## "):
            if current_section is not None:
                sections.append(current_section)
            header = stripped[3:].strip()
            if "|" in header:
                sec_slug, sec_title = [part.strip() for part in header.split("|", 1)]
            else:
                sec_slug = re.sub(r"[^a-z0-9]+", "-", header.lower()).strip("-")
                sec_title = header
            current_section = (sec_slug, sec_title, [])
        elif current_section is not None:
            current_section[2].append(line)

    if current_section is not None:
        sections.append(current_section)

    area_slug = slug or file_path.stem
    drafts: list[DraftChunk] = []
    for sec_slug, sec_title, body_lines in sections:
        body = " ".join(" ".join(body_lines).split())
        if not body:
            continue
        source_id = f"area:{area_slug}#{sec_slug}"
        drafts.extend(
            _make_split_chunks(
                base_chunk_id=source_id,
                source_type="area_guide",
                source_id=source_id,
                title=sec_title,
                content=body,
                property_id=None,
                community=community_name,
                dataset_version=dataset_version,
            )
        )
    return drafts


def parse_kb_method_file(
    file_path: Path,
    dataset_version: str,
) -> list[DraftChunk]:
    """Parse a methodology markdown file into kb_method chunk(s)."""
    lines = file_path.read_text(encoding="utf-8").splitlines()
    title = file_path.stem.replace("-", " ").title()
    body_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("# ") and not body_lines:
            title = stripped[2:].strip()
        else:
            body_lines.append(line)

    body = " ".join(" ".join(body_lines).split())
    source_id = f"kb:{file_path.stem}"
    return _make_split_chunks(
        base_chunk_id=source_id,
        source_type="kb_method",
        source_id=source_id,
        title=title,
        content=body,
        property_id=None,
        community=None,
        dataset_version=dataset_version,
    )


def generate_all_kb_drafts(
    db: Session,
    settings: Settings | None = None,
) -> tuple[list[DraftChunk], str]:
    """Generate all property, area guide, and methodology draft chunks."""
    cfg = settings or get_settings()
    meta = db.get(DatasetMetadata, "dubai_properties_demo")
    dataset_version = meta.version if meta is not None else "1.0.0"

    properties = list(db.scalars(select(Property).order_by(Property.id.asc())).all())
    drafts: list[DraftChunk] = []

    for prop in properties:
        facts_id = f"prop:{prop.id}#facts"
        facts_content = build_property_facts_content(prop)
        drafts.extend(
            _make_split_chunks(
                base_chunk_id=facts_id,
                source_type="property_facts",
                source_id=facts_id,
                title=f"{prop.title} — Fact Sheet",
                content=facts_content,
                property_id=prop.id,
                community=prop.community,
                dataset_version=dataset_version,
            )
        )

        story_id = f"prop:{prop.id}#story"
        story_content = build_property_story_content(prop)
        drafts.extend(
            _make_split_chunks(
                base_chunk_id=story_id,
                source_type="property_story",
                source_id=story_id,
                title=f"{prop.title} — Lifestyle Story",
                content=story_content,
                property_id=prop.id,
                community=prop.community,
                dataset_version=dataset_version,
            )
        )

    areas_dir = cfg.KNOWLEDGE_DIR / "areas"
    if areas_dir.exists():
        for area_file in sorted(areas_dir.glob("*.md")):
            drafts.extend(parse_area_guide_file(area_file, dataset_version))

    kb_dir = cfg.KNOWLEDGE_DIR / "kb"
    if kb_dir.exists():
        for kb_file in sorted(kb_dir.glob("*.md")):
            drafts.extend(parse_kb_method_file(kb_file, dataset_version))

    return drafts, dataset_version


def build_and_seed_knowledge_base(
    db: Session,
    settings: Settings | None = None,
) -> KBBuildResult:
    """Idempotently build and upsert all knowledge-base chunks in SQLite."""
    drafts, dataset_version = generate_all_kb_drafts(db=db, settings=settings)

    existing_rows = {
        row.chunk_id: row
        for row in db.scalars(select(Chunk)).all()
    }
    desired_ids = {draft.chunk_id for draft in drafts}

    inserted = 0
    updated = 0
    deleted = 0

    for old_id, old_row in existing_rows.items():
        if old_id not in desired_ids:
            db.delete(old_row)
            deleted += 1

    for draft in drafts:
        existing = existing_rows.get(draft.chunk_id)
        if existing is None:
            db.add(
                Chunk(
                    chunk_id=draft.chunk_id,
                    source_type=draft.source_type,
                    source_id=draft.source_id,
                    title=draft.title,
                    content=draft.content,
                    property_id=draft.property_id,
                    community=draft.community,
                    token_estimate=draft.token_estimate,
                    content_hash=draft.content_hash,
                    dataset_version=draft.dataset_version,
                )
            )
            inserted += 1
        elif (
            existing.content_hash != draft.content_hash
            or existing.dataset_version != draft.dataset_version
            or existing.title != draft.title
        ):
            existing.source_type = draft.source_type
            existing.source_id = draft.source_id
            existing.title = draft.title
            existing.content = draft.content
            existing.property_id = draft.property_id
            existing.community = draft.community
            existing.token_estimate = draft.token_estimate
            existing.content_hash = draft.content_hash
            existing.dataset_version = draft.dataset_version
            updated += 1

    db.commit()

    count_rows = db.execute(
        select(Chunk.source_type, func.count(Chunk.chunk_id)).group_by(Chunk.source_type)
    ).all()
    counts_by_type = {str(st): int(cnt) for st, cnt in count_rows}
    total = sum(counts_by_type.values())

    return KBBuildResult(
        total_chunks=total,
        inserted=inserted,
        updated=updated,
        deleted=deleted,
        counts_by_type=counts_by_type,
        dataset_version=dataset_version,
    )
