"""Transactional and personalized email delivery via Resend with responsive templates, unsubscribe signing, rate limits, and idempotency."""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.customer import CustomerAccount, EmailLog
from app.models.property import Property

logger = logging.getLogger(__name__)

RESEND_EMAILS_URL = "https://api.resend.com/emails"


@dataclass
class RenderedEmail:
    subject: str
    html_body: str
    text_body: str


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def generate_unsubscribe_token(customer_id: str, scope: str = "marketing", settings: Settings | None = None) -> str:
    """Create a tamper-evident HMAC-SHA256 unsubscribe token."""
    cfg = settings or get_settings()
    payload = f"{customer_id}:{scope}".encode("utf-8")
    sig = hmac.new(cfg.AUTH_SECRET_KEY.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    raw = f"{customer_id}:{scope}:{sig}".encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def verify_unsubscribe_token(token: str, settings: Settings | None = None) -> tuple[str, str] | None:
    """Verify an HMAC-signed unsubscribe token and return (customer_id, scope) or None."""
    cfg = settings or get_settings()
    try:
        padded = token + "=" * (-len(token) % 4)
        decoded = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
        parts = decoded.split(":")
        if len(parts) != 3:
            return None
        customer_id, scope, sig = parts
        expected = hmac.new(
            cfg.AUTH_SECRET_KEY.encode("utf-8"),
            f"{customer_id}:{scope}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        return customer_id, scope
    except Exception:
        return None


def _wrap_html_layout(
    *,
    eyebrow: str,
    heading: str,
    intro: str,
    body_html: str,
    unsubscribe_url: str | None = None,
    preferences_url: str | None = None,
) -> str:
    footer_links = []
    if preferences_url:
        footer_links.append(f'<a href="{html.escape(preferences_url)}" style="color:#103F36;text-decoration:underline;">Manage email preferences</a>')
    if unsubscribe_url:
        footer_links.append(f'<a href="{html.escape(unsubscribe_url)}" style="color:#8F3B1B;text-decoration:underline;">Unsubscribe</a>')
    footer_html = " &nbsp;·&nbsp; ".join(footer_links) if footer_links else "Essential account notification from PropMatch AI"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1.0" />
  <title>{html.escape(heading)}</title>
</head>
<body style="margin:0;padding:0;background-color:#F4EFE5;font-family:'Inter',-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;color:#171717;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background-color:#F4EFE5;padding:32px 16px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:620px;background-color:#FFFCF6;border:1px solid #E5DCCB;border-radius:16px;overflow:hidden;">
          <tr>
            <td style="padding:28px 32px 20px;border-bottom:1px solid #EDE5D7;">
              <div style="font-size:11px;letter-spacing:0.14em;text-transform:uppercase;color:#C65B32;font-weight:700;">{html.escape(eyebrow)}</div>
              <h1 style="margin:8px 0 0;font-family:'Playfair Display',Georgia,serif;font-size:26px;line-height:1.25;color:#103F36;font-weight:600;">{html.escape(heading)}</h1>
              <p style="margin:10px 0 0;font-size:15px;line-height:1.6;color:#4B4B4B;">{html.escape(intro)}</p>
            </td>
          </tr>
          <tr>
            <td style="padding:24px 32px;">
              {body_html}
            </td>
          </tr>
          <tr>
            <td style="padding:20px 32px;background-color:#F8F4EC;border-top:1px solid #EDE5D7;font-size:12px;line-height:1.6;color:#6B655D;">
              <div>PropMatch AI — Dubai Real Estate Advisory</div>
              <div style="margin-top:6px;">{footer_html}</div>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def _format_property_price(prop: Property) -> str:
    if prop.listing_purpose == "rent":
        if prop.annual_rent:
            return f"AED {prop.annual_rent:,.0f} / year"
        if prop.monthly_rent:
            return f"AED {prop.monthly_rent:,.0f} / month"
        return "Rent on request"
    return f"AED {prop.price_aed:,.0f}" if prop.price_aed else "Price on request"


def _render_property_cards_html(properties: list[Property], base_url: str) -> str:
    if not properties:
        return '<p style="font-size:14px;color:#5A554E;">No matching properties were available right now.</p>'
    cards: list[str] = []
    for p in properties:
        detail_url = f"{base_url.rstrip('/')}/properties/{p.id}"
        purpose_label = "Rent" if p.listing_purpose == "rent" else "Buy"
        price_str = _format_property_price(p)
        specs = f"{p.bedrooms} Bed · {p.bathrooms} Bath · {p.size_sqft:,} sq ft"
        if p.listing_purpose == "rent" and p.furnishing_status:
            specs += f" · {p.furnishing_status.title()}"
        cards.append(
            f"""<div style="border:1px solid #E5DCCB;border-radius:12px;padding:16px 18px;margin-bottom:14px;background-color:#FFFFFF;">
  <div style="font-size:11px;text-transform:uppercase;letter-spacing:0.1em;color:#C65B32;font-weight:700;">{html.escape(purpose_label)} · {html.escape(p.community)}</div>
  <div style="margin-top:4px;font-family:'Playfair Display',Georgia,serif;font-size:18px;color:#103F36;font-weight:600;">{html.escape(p.title)}</div>
  <div style="margin-top:6px;font-size:15px;font-weight:700;color:#171717;">{html.escape(price_str)}</div>
  <div style="margin-top:4px;font-size:13px;color:#5A554E;">{html.escape(specs)}</div>
  <div style="margin-top:12px;">
    <a href="{html.escape(detail_url)}" style="display:inline-block;padding:8px 14px;background-color:#103F36;color:#FFFCF6;text-decoration:none;border-radius:999px;font-size:13px;font-weight:600;">View Residence</a>
  </div>
</div>"""
        )
    return "\n".join(cards)


def render_magic_link_email(*, magic_link_url: str, ttl_minutes: int) -> RenderedEmail:
    body_html = f"""
<p style="margin:0 0 18px;font-size:15px;line-height:1.6;color:#2E2E2E;">
  Use the secure one-time button below to verify your email address and sign in to your PropMatch AI account. This link expires in {ttl_minutes} minutes.
</p>
<div style="margin:24px 0;">
  <a href="{html.escape(magic_link_url)}" style="display:inline-block;padding:13px 26px;background-color:#103F36;color:#FFFCF6;text-decoration:none;border-radius:999px;font-size:15px;font-weight:600;">Verify &amp; Sign In to PropMatch AI</a>
</div>
<p style="margin:16px 0 0;font-size:13px;line-height:1.5;color:#6B655D;">
  If you did not request this sign-in link, you can safely ignore this email.
</p>
"""
    html_body = _wrap_html_layout(
        eyebrow="Secure Passwordless Sign-In",
        heading="Sign in to PropMatch AI",
        intro="One-click verification to access your saved Dubai residences, comparisons, and personalized alerts.",
        body_html=body_html,
    )
    text_body = (
        "Sign in to PropMatch AI\n\n"
        f"Verify your email and sign in (expires in {ttl_minutes} minutes):\n{magic_link_url}\n\n"
        "If you did not request this link, you can safely ignore this message."
    )
    return RenderedEmail(subject="Your PropMatch AI sign-in link", html_body=html_body, text_body=text_body)


def render_welcome_email(*, customer: CustomerAccount, base_url: str, unsubscribe_url: str, preferences_url: str) -> RenderedEmail:
    greeting = f"Welcome, {customer.display_name}" if customer.display_name else "Welcome to PropMatch AI"
    discover_url = f"{base_url.rstrip('/')}/discover"
    account_url = f"{base_url.rstrip('/')}/account"
    body_html = f"""
<p style="margin:0 0 14px;font-size:15px;line-height:1.6;color:#2E2E2E;">
  Your email address is now verified. Your saved residences, Buy &amp; Rent search preferences, and AI property consultation summaries are synced to your account.
</p>
<ul style="margin:0 0 20px;padding-left:20px;font-size:14px;line-height:1.7;color:#3E3A35;">
  <li>Save and compare Buy or Rent residences across Dubai communities.</li>
  <li>Receive personalized property matches tailored to your budget and preferences.</li>
  <li>Email yourself grounded AI property or consultation summaries anytime.</li>
</ul>
<div>
  <a href="{html.escape(discover_url)}" style="display:inline-block;padding:12px 22px;background-color:#103F36;color:#FFFCF6;text-decoration:none;border-radius:999px;font-size:14px;font-weight:600;margin-right:10px;">Explore Residences</a>
  <a href="{html.escape(account_url)}" style="display:inline-block;padding:12px 20px;border:1px solid #103F36;color:#103F36;text-decoration:none;border-radius:999px;font-size:14px;font-weight:600;">Customize Preferences</a>
</div>
"""
    html_body = _wrap_html_layout(
        eyebrow="Account Verified",
        heading=greeting,
        intro="Curated Dubai properties and transparent AI advisory, tailored to your search.",
        body_html=body_html,
        unsubscribe_url=unsubscribe_url,
        preferences_url=preferences_url,
    )
    text_body = (
        f"{greeting}\n\n"
        "Your PropMatch AI account is verified.\n"
        f"Explore residences: {discover_url}\n"
        f"Manage preferences: {account_url}\n"
        f"Unsubscribe from marketing emails: {unsubscribe_url}"
    )
    return RenderedEmail(subject="Welcome to PropMatch AI — Your account is verified", html_body=html_body, text_body=text_body)


def render_recommendations_email(
    *,
    customer: CustomerAccount,
    properties: list[Property],
    purpose_label: str,
    base_url: str,
    unsubscribe_url: str,
    preferences_url: str,
) -> RenderedEmail:
    cards_html = _render_property_cards_html(properties, base_url)
    html_body = _wrap_html_layout(
        eyebrow=f"Personalized {purpose_label} Selection",
        heading=f"Curated Dubai {purpose_label} Matches",
        intro="Selected from our verified Dubai inventory based on your saved residences and preferences.",
        body_html=cards_html,
        unsubscribe_url=unsubscribe_url,
        preferences_url=preferences_url,
    )
    lines = [f"Curated Dubai {purpose_label} Matches\n"]
    for p in properties:
        lines.append(f"- {p.title} ({p.community}) — {_format_property_price(p)} — {base_url.rstrip('/')}/properties/{p.id}")
    lines.append(f"\nManage preferences: {preferences_url}\nUnsubscribe: {unsubscribe_url}")
    return RenderedEmail(subject=f"Your curated Dubai {purpose_label.lower()} matches from PropMatch AI", html_body=html_body, text_body="\n".join(lines))


def render_saved_search_email(
    *,
    query: str,
    properties: list[Property],
    base_url: str,
    unsubscribe_url: str,
    preferences_url: str,
) -> RenderedEmail:
    cards_html = _render_property_cards_html(properties, base_url)
    intro = f'Latest matches for your saved search: "{query}".'
    html_body = _wrap_html_layout(
        eyebrow="Saved Search Update",
        heading="New Matches for Your Search",
        intro=intro,
        body_html=cards_html,
        unsubscribe_url=unsubscribe_url,
        preferences_url=preferences_url,
    )
    lines = [f"Saved Search Update: {query}\n"]
    for p in properties:
        lines.append(f"- {p.title} ({p.community}) — {_format_property_price(p)} — {base_url.rstrip('/')}/properties/{p.id}")
    lines.append(f"\nUnsubscribe: {unsubscribe_url}")
    return RenderedEmail(subject=f"Saved search update: {query[:60]}", html_body=html_body, text_body="\n".join(lines))


def render_property_summary_email(
    *,
    prop: Property,
    notes: str | None,
    base_url: str,
    unsubscribe_url: str,
    preferences_url: str,
) -> RenderedEmail:
    detail_url = f"{base_url.rstrip('/')}/properties/{prop.id}"
    price_str = _format_property_price(prop)
    facilities = ", ".join(prop.nearby_facilities[:8]) if isinstance(prop.nearby_facilities, list) and prop.nearby_facilities else "Standard building amenities"
    notes_html = (
        f'<div style="margin-top:14px;padding:12px 14px;background-color:#F8F4EC;border-left:3px solid #C65B32;font-size:14px;color:#2E2E2E;"><strong>Your Note:</strong> {html.escape(notes)}</div>'
        if notes
        else ""
    )
    body_html = f"""
<div style="border:1px solid #E5DCCB;border-radius:12px;padding:18px;background-color:#FFFFFF;">
  <div style="font-size:12px;text-transform:uppercase;letter-spacing:0.1em;color:#C65B32;font-weight:700;">{html.escape(prop.listing_purpose.upper())} · {html.escape(prop.community)}</div>
  <h2 style="margin:6px 0 8px;font-family:'Playfair Display',Georgia,serif;font-size:21px;color:#103F36;">{html.escape(prop.title)}</h2>
  <div style="font-size:17px;font-weight:700;color:#171717;margin-bottom:8px;">{html.escape(price_str)}</div>
  <div style="font-size:14px;color:#4B4B4B;line-height:1.6;">
    <strong>Specs:</strong> {prop.bedrooms} Bed · {prop.bathrooms} Bath · {prop.size_sqft:,} sq ft · {html.escape(prop.property_type)}<br/>
    <strong>Nearby:</strong> {html.escape(facilities)}
  </div>
  <p style="margin:12px 0 0;font-size:14px;line-height:1.6;color:#3E3A35;">{html.escape((prop.lifestyle_description or "")[:500])}</p>
  {notes_html}
  <div style="margin-top:16px;">
    <a href="{html.escape(detail_url)}" style="display:inline-block;padding:10px 20px;background-color:#103F36;color:#FFFCF6;text-decoration:none;border-radius:999px;font-size:14px;font-weight:600;">Open Full Property Dossier</a>
  </div>
</div>
"""
    html_body = _wrap_html_layout(
        eyebrow="Requested Property Dossier",
        heading=prop.title,
        intro="Your requested property summary from PropMatch AI.",
        body_html=body_html,
        unsubscribe_url=unsubscribe_url,
        preferences_url=preferences_url,
    )
    text_body = (
        f"Property Summary: {prop.title}\n"
        f"Community: {prop.community} | Price: {price_str}\n"
        f"Specs: {prop.bedrooms} Bed, {prop.bathrooms} Bath, {prop.size_sqft:,} sq ft\n"
        f"Link: {detail_url}\n"
    )
    return RenderedEmail(subject=f"Property summary: {prop.title[:70]}", html_body=html_body, text_body=text_body)


def render_conversation_summary_email(
    *,
    title: str,
    turns: list[dict[str, str]],
    properties: list[Property],
    base_url: str,
    unsubscribe_url: str,
    preferences_url: str,
) -> RenderedEmail:
    turn_blocks = []
    for t in turns[-12:]:
        role_label = "You" if t.get("role") == "user" else "PropMatch AI Advisor"
        bg = "#F8F4EC" if t.get("role") == "user" else "#FFFFFF"
        turn_blocks.append(
            f'<div style="padding:12px 14px;margin-bottom:10px;border:1px solid #E5DCCB;border-radius:10px;background-color:{bg};">'
            f'<div style="font-size:11px;text-transform:uppercase;letter-spacing:0.08em;color:#103F36;font-weight:700;margin-bottom:4px;">{html.escape(role_label)}</div>'
            f'<div style="font-size:14px;line-height:1.55;color:#2E2E2E;">{html.escape(t.get("content", "")[:1200])}</div>'
            f"</div>"
        )
    cards_html = _render_property_cards_html(properties, base_url) if properties else ""
    body_html = "".join(turn_blocks) + (f'<h3 style="margin:20px 0 10px;font-family:\'Playfair Display\',Georgia,serif;color:#103F36;">Referenced Residences</h3>{cards_html}' if cards_html else "")
    html_body = _wrap_html_layout(
        eyebrow="AI Advisory Transcript",
        heading=title,
        intro="A summary of your PropMatch AI property consultation.",
        body_html=body_html,
        unsubscribe_url=unsubscribe_url,
        preferences_url=preferences_url,
    )
    text_lines = [title, ""]
    for t in turns[-12:]:
        text_lines.append(f"[{t.get('role', 'assistant').upper()}] {t.get('content', '')[:600]}")
    return RenderedEmail(subject=f"Consultation summary: {title[:70]}", html_body=html_body, text_body="\n".join(text_lines))


def check_email_rate_limit(db: Session, recipient_email: str, settings: Settings | None = None) -> bool:
    """Return True if recipient is within hourly email rate limit."""
    cfg = settings or get_settings()
    one_hour_ago = _utcnow() - timedelta(hours=1)
    count = db.scalar(
        select(func.count(EmailLog.id)).where(
            EmailLog.recipient_email == recipient_email.lower(),
            EmailLog.created_at >= one_hour_ago,
            EmailLog.status.in_(["sent", "dry_run"]),
        )
    ) or 0
    return int(count) < cfg.EMAIL_RATE_LIMIT_PER_HOUR


def send_email(
    *,
    db: Session,
    recipient_email: str,
    email_type: str,
    rendered: RenderedEmail,
    customer_id: str | None = None,
    idempotency_key: str | None = None,
    settings: Settings | None = None,
    skip_rate_limit: bool = False,
) -> EmailLog:
    """Send email via Resend REST API, with idempotency, rate limiting, dry_run handling, and audit logging."""
    cfg = settings or get_settings()
    normalized_email = recipient_email.strip().lower()

    if idempotency_key:
        existing = db.scalar(select(EmailLog).where(EmailLog.idempotency_key == idempotency_key))
        if existing is not None:
            return existing

    if not skip_rate_limit and not check_email_rate_limit(db, normalized_email, cfg):
        log_entry = EmailLog(
            customer_id=customer_id,
            recipient_email=normalized_email,
            email_type=email_type,
            subject=rendered.subject[:240],
            status="suppressed",
            provider="resend",
            idempotency_key=idempotency_key,
            error_message="Hourly email rate limit reached.",
        )
        db.add(log_entry)
        db.commit()
        db.refresh(log_entry)
        return log_entry

    if not cfg.has_resend_api_key:
        logger.info("Resend API key not configured; recording dry_run for email_type=%s", email_type)
        log_entry = EmailLog(
            customer_id=customer_id,
            recipient_email=normalized_email,
            email_type=email_type,
            subject=rendered.subject[:240],
            status="dry_run",
            provider="resend",
            idempotency_key=idempotency_key,
            error_message="RESEND_API_KEY is not configured; live delivery skipped.",
        )
        db.add(log_entry)
        db.commit()
        db.refresh(log_entry)
        return log_entry

    headers: dict[str, str] = {
        "Authorization": f"Bearer {cfg.RESEND_API_KEY.strip()}",
        "Content-Type": "application/json",
    }
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key

    payload: dict[str, Any] = {
        "from": cfg.RESEND_FROM_EMAIL,
        "to": [normalized_email],
        "subject": rendered.subject,
        "html": rendered.html_body,
        "text": rendered.text_body,
    }

    status = "failed"
    provider_message_id: str | None = None
    error_message: str | None = None

    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(RESEND_EMAILS_URL, headers=headers, json=payload)
        if 200 <= resp.status_code < 300:
            data = resp.json()
            status = "sent"
            provider_message_id = str(data.get("id") or "") or None
        else:
            error_message = f"Resend API error ({resp.status_code})"
            logger.warning("Resend delivery failed for email_type=%s status=%s", email_type, resp.status_code)
    except Exception as exc:
        error_message = f"Email transport error: {type(exc).__name__}"
        logger.warning("Resend transport exception for email_type=%s: %s", email_type, type(exc).__name__)

    log_entry = EmailLog(
        customer_id=customer_id,
        recipient_email=normalized_email,
        email_type=email_type,
        subject=rendered.subject[:240],
        status=status,
        provider="resend",
        provider_message_id=provider_message_id,
        idempotency_key=idempotency_key,
        error_message=error_message,
    )
    db.add(log_entry)
    db.commit()
    db.refresh(log_entry)
    return log_entry
