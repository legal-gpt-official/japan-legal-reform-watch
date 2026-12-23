#!/usr/bin/env python3
"""Bounded, opt-in extraction of official Japanese source text for AI summaries.

This is NOT a legal verification engine. It preserves traceable excerpts from
official HTTPS pages and selected PDF attachments; missing/undecodable sources
are not filled in by inference. Feed URLs are untrusted even when read from
the repository: network requests are restricted to public-sector domains,
redirects are checked at each hop, and response sizes and pages are capped.

The evidence cache is separate from immutable raw ingestion records. A content
hash change triggers regeneration only for successfully enriched items.
"""
from __future__ import annotations

import argparse
import io
import json
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
RAW_PATH = ROOT / "data" / "raw_items.json"
PUBLIC_PATH = ROOT / "docs" / "data" / "legal_updates.json"
CACHE_PATH = ROOT / "data" / "official_source_evidence.json"

MAX_HTML_BYTES = 1_500_000
MAX_PDF_BYTES = 4_000_000
MAX_CAA_ORDER_PDF_BYTES = 17_000_000  # enforcement PDFs (e.g., 14.7 MB) are often larger
MAX_TOTAL_CHARS = 4500
MAX_HTML_CHARS = 2300
MAX_PDF_CHARS = 2400
MAX_PDF_PAGES = 8
MAX_PDF_LINKS = 2
MIN_DOCUMENT_CHARS = 180
DEFAULT_LIMIT = 12
EXTRACTION_VERSION = 4  # page-aware PDF excerpts preserve operative provisions beyond covers
NEGATIVE_RETRY_HOURS = 72  # blocked/empty pages must not starve the queue

# No HTTP or arbitrary internet hosts, even if introduced by a compromised feed.
OFFICIAL_SUFFIXES = (
    "go.jp", "lg.jp", "courts.go.jp", "shugiin.go.jp", "sangiin.go.jp",
    "jpx.co.jp", "jsda.or.jp",
)
PDF_LABEL = re.compile(
    r"概要|新旧対照|案文|命令書|別紙|本文|改正内容|政令案|省令案|資料|要綱|報道発表|PDF",
    re.IGNORECASE,
)
SQUEEZE = re.compile(r"\s+")


def safe_official_url(value: str) -> bool:
    """Permit only HTTPS URLs on explicitly public-sector domain families."""
    if not isinstance(value, str) or len(value) > 2048:
        return False
    try:
        u = urlsplit(value)
        host = (u.hostname or "").lower().rstrip(".")
        return bool(
            u.scheme == "https"
            and u.port in (None, 443)
            and not u.username and not u.password
            and host
            and all(ch not in host for ch in ("%", "\\", " "))
            and any(host == suffix or host.endswith("." + suffix) for suffix in OFFICIAL_SUFFIXES)
        )
    except ValueError:
        return False


def is_pdf_attachment_url(url: str) -> bool:
    """Treat official e-Gov /pcm/download?seqNo=... as a PDF link.

    e-Gov serves real public-comment PDFs without a '.pdf' suffix. Requiring
    that extension made the collector miss the actual draft and before/after
    tables, even when the HTML summary listed those attachments.
    """
    if not safe_official_url(url):
        return False
    u = urlsplit(url)
    if u.path.lower().endswith(".pdf"):
        return True
    return (
        (u.hostname or "").lower() == "public-comment.e-gov.go.jp"
        and u.path.rstrip("/").lower() == "/pcm/download"
        and bool(re.search(r"(?:^|&)seqno=\d+(?:&|$)", u.query, re.I))
    )


def pdf_fetch_limit(url: str) -> int:
    """Use a bounded higher cap only for Consumer Affairs enforcement PDFs."""
    u = urlsplit(url)
    if (safe_official_url(url)
            and (u.hostname or "").lower().endswith(".caa.go.jp")
            and re.search(r"/notice/assets/representation_[^/]+\.pdf$", u.path, re.I)):
        return MAX_CAA_ORDER_PDF_BYTES
    return MAX_PDF_BYTES


def fetch_bounded(url: str, limit: int) -> tuple[bytes, str, str]:
    """Read a response, validating each redirect and never buffering unbounded data."""
    if not safe_official_url(url):
        raise ValueError("non-official source URL")
    current = url
    for _ in range(4):
        if not safe_official_url(current):
            raise ValueError("redirect to non-official URL")
        with requests.get(
            current,
            timeout=(5, 12),
            allow_redirects=False,
            stream=True,
            headers={"User-Agent": "JapanLegalReformWatch/1.0 (official-source excerpts)"},
        ) as response:
            if response.status_code in (301, 302, 303, 307, 308):
                location = response.headers.get("Location", "")
                if not location:
                    raise ValueError("redirect without location")
                current = urljoin(current, location)
                continue
            response.raise_for_status()
            if int(response.headers.get("Content-Length", "0") or "0") > limit:
                raise ValueError("source document over size limit")
            body = bytearray()
            for chunk in response.iter_content(chunk_size=32_768):
                body.extend(chunk)
                if len(body) > limit:
                    raise ValueError("source document over size limit")
            return bytes(body), response.headers.get("Content-Type", "").lower(), current
    raise ValueError("too many redirects")


def normalize_text(value: str) -> str:
    return SQUEEZE.sub(" ", value or "").strip()


def html_documents(data: bytes, url: str) -> tuple[str, list[str]]:
    """Prefer article/main text to navigation; choose at most two labeled PDFs."""
    soup = BeautifulSoup(data, "html.parser")
    # Official portals often put enormous navigation link lists INSIDE <main>.
    # They used to fill the 2,300-character budget before the substantive
    # announcement, causing AI to summarize a menu rather than a legal change.
    for node in soup.select(
        "script, style, nav, footer, header, aside, form, noscript, iframe, "
        "[role='navigation'], [aria-label='breadcrumb'], "
        ".breadcrumb, .breadcrumbs, .pankuzu, .global-nav, .gnav, "
        "#gnav, #global-nav, #header, #footer"
    ):
        node.decompose()
    root = (
        soup.select_one("main, [role='main'], article, #main, #contents, #content, #mainContents, .main-content")
        or soup.body
    )
    if root is None:
        return "", []

    lines: list[str] = []
    last = ""
    for tag in root.select("h1, h2, h3, h4, p, li, dt, dd, th, td"):
        # Skip text already represented by a child list/table element.
        if tag.name in ("li", "p") and tag.find(("li", "p")):
            continue
        # Lists of navigation links are not explanatory primary-source text.
        # Count descendant anchors, not merely whether there is any inline
        # reference: a substantive paragraph may link to an Act or an annex.
        anchors = tag.find_all("a")
        if anchors:
            linked = sum(len(normalize_text(a.get_text(" ", strip=True))) for a in anchors)
            plain = len(normalize_text(tag.get_text(" ", strip=True)))
            if len(anchors) >= 2 and (not plain or linked / plain >= 0.65):
                continue
            if tag.name in ("li", "dt", "dd") and len(anchors) == 1 and linked >= 0.9 * max(plain, 1):
                continue
        value = normalize_text(tag.get_text(" ", strip=True))
        if 10 <= len(value) <= 1800 and value != last:
            lines.append(value)
            last = value
    text = normalize_text(" ".join(lines))
    pdfs: list[tuple[int, int, str]] = []
    for position, link in enumerate(root.select("a[href]")):
        href = str(link.get("href") or "")
        full = urljoin(url, href)
        if not is_pdf_attachment_url(full):
            continue
        label = normalize_text(link.get_text(" ", strip=True))
        if not PDF_LABEL.search(label):
            continue
        # A short overview and a before/after table generally reveal more
        # concrete legal changes than procedural submission instructions.
        score = (
            10 if re.search(r"概要|命令書|改正内容", label) else
            8 if re.search(r"新旧対照", label) else
            7 if re.search(r"案文|本文|要綱", label) else 1
        )
        pdfs.append((score, position, full))
    selected: list[str] = []
    for _, _, link in sorted(pdfs, key=lambda entry: (-entry[0], entry[1])):
        if link not in selected:
            selected.append(link)
        if len(selected) >= MAX_PDF_LINKS:
            break
    return text[:MAX_HTML_CHARS], selected


# Legal attachments often start with a cover and long table of contents.
# Blindly truncating the first 2,400 characters loses the operative amendment.
# Work only with extracted text; these are not verified clause comparisons.
PDF_SUBSTANCE_CUES = (
    "改正概要", "改正の概要", "主な改正", "改正内容", "改正点",
    "適用対象", "適用範囲", "施行期日", "施行日", "経過措置",
    "新設", "義務付け", "届出", "許可", "認可", "基準", "要件",
)
PDF_CLAUSE_CUE = re.compile(r"第[0-9０-９一二三四五六七八九十百千]+条")


def select_pdf_page_excerpts(pages: list[str], limit: int = MAX_PDF_CHARS) -> str:
    """Keep the overview plus selected substantive pages, with page provenance.

    A page-level score is a *selection heuristic*, not evidence that a new
    requirement exists. It never rewrites text or assigns old/new columns.
    Short documents are left intact; the longer ones are explicitly excerpts.
    """
    cleaned = [(index + 1, normalize_text(value)) for index, value in enumerate(pages)
               if normalize_text(value)]
    if not cleaned:
        return ""
    full = normalize_text(" ".join(value for _, value in cleaned))
    if len(full) <= limit:
        return full

    def score(value: str) -> int:
        count = sum(3 if cue in value else 0 for cue in PDF_SUBSTANCE_CUES)
        count += min(4, len(PDF_CLAUSE_CUE.findall(value)))
        if "目次" in value[:100]:
            count -= 8
        return count

    first = cleaned[0]
    # Prefer two later pages with actual operative detail, not the table of
    # contents, while preserving their original order in the final excerpt.
    later = sorted(cleaned[1:], key=lambda pair: (-score(pair[1]), pair[0]))
    chosen = [first] + sorted(later[:2], key=lambda pair: pair[0])
    result = []
    remaining = limit
    for pos, (page_no, body) in enumerate(chosen):
        marker = f"[PDF page {page_no}; excerpt] "
        # Reserve space for later pages instead of spending the entire budget
        # on the opening page's cover, background, or table of contents.
        reserved = sum(min(600, len(page)) + 25 for _, page in chosen[pos + 1:])
        take = min(len(body), max(0, remaining - len(marker) - reserved))
        if take < 100:
            continue
        part = marker + body[:take]
        result.append(part)
        remaining -= len(part) + 1
    return " ".join(result)[:limit]


def pdf_text(data: bytes) -> str:
    if not data.startswith(b"%PDF"):
        return ""
    reader = PdfReader(io.BytesIO(data), strict=False)
    if reader.is_encrypted:
        return ""
    pages = [reader.pages[index].extract_text() or ""
             for index in range(min(len(reader.pages), MAX_PDF_PAGES))]
    return select_pdf_page_excerpts(pages)


def related_to_title(title: str, documents: list[dict]) -> bool:
    """Reject apparent indexes/menus whose excerpt cannot be tied to this item.

    This is only a conservative relevance filter, NOT legal fact verification.
    Check normalized contiguous n-grams instead of fuzzy semantic guesses.
    """
    title = re.sub(r"[^\w]+", "", unicodedata.normalize("NFKC", title or "")).lower()
    combined = re.sub(r"[^\w]+", "", unicodedata.normalize(
        "NFKC", " ".join(d.get("excerpt", "") for d in documents))).lower()
    if not title or not combined:
        return False
    if len(title) < 9:
        return title in combined
    width = 7 if len(title) >= 18 else 5
    ngrams = {title[i:i + width] for i in range(len(title) - width + 1)}
    return sum(gram in combined for gram in ngrams) >= min(3, len(ngrams))


def gather(url: str, *, fetch=None) -> list[dict]:
    """Return only bounded, substantive extracted excerpts with their exact URLs."""
    if fetch is None:
        fetch = fetch_bounded
    data, mime, final_url = fetch(
        url, pdf_fetch_limit(url) if is_pdf_attachment_url(url) else MAX_HTML_BYTES
    )
    documents: list[dict] = []
    pdf_urls: list[str] = []
    if data.startswith(b"%PDF"):
        excerpt = pdf_text(data)
        if len(excerpt) >= MIN_DOCUMENT_CHARS:
            documents.append({"url": final_url, "format": "pdf", "excerpt": excerpt})
    elif "html" in mime or data.lstrip().startswith((b"<!DOCTYPE", b"<html", b"<?xml")):
        excerpt, pdf_urls = html_documents(data, final_url)
        if len(excerpt) >= MIN_DOCUMENT_CHARS:
            documents.append({"url": final_url, "format": "html", "excerpt": excerpt})
    for pdf_url in pdf_urls:
        if sum(len(d["excerpt"]) for d in documents) >= MAX_TOTAL_CHARS:
            break
        try:
            pdf, _, pdf_final_url = fetch(pdf_url, pdf_fetch_limit(pdf_url))
            excerpt = pdf_text(pdf)
            if len(excerpt) >= MIN_DOCUMENT_CHARS:
                documents.append({"url": pdf_final_url, "format": "pdf", "excerpt": excerpt})
        except (requests.RequestException, ValueError, OSError, Exception) as exc:
            # Malformed or scanned attachments are optional; never infer content.
            print(f"attachment skipped ({type(exc).__name__})")
    remaining = MAX_TOTAL_CHARS
    result = []
    for entry in documents:
        excerpt = entry["excerpt"][:remaining]
        if len(excerpt) >= MIN_DOCUMENT_CHARS:
            result.append({**entry, "excerpt": excerpt})
            remaining -= len(excerpt)
    return result


def read_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def eligible_cached(raw: dict, record: dict | None) -> bool:
    return bool(
        isinstance(record, dict)
        and record.get("source_url") == raw.get("source_url")
        and record.get("extraction_version") == EXTRACTION_VERSION
        and record.get("raw_hash") == raw.get("raw_content_hash")
        and isinstance(record.get("documents"), list)
        and record["documents"]
    )


def recently_failed(raw: dict, record: dict | None) -> bool:
    """Do not spend every day's quota retrying the same blocked official pages."""
    if not isinstance(record, dict) or not record.get("status") in ("no_evidence", "error"):
        return False
    if record.get("extraction_version") != EXTRACTION_VERSION:
        return False
    if record.get("source_url") != raw.get("source_url") or record.get("raw_hash") != raw.get("raw_content_hash"):
        return False
    try:
        previous = datetime.fromisoformat(record["checked_at"])
        return previous.tzinfo is not None and datetime.now(timezone.utc) - previous < timedelta(hours=NEGATIVE_RETRY_HOURS)
    except (KeyError, ValueError, TypeError):
        return False


def diversify_sources(candidates: list[dict], *, per_source: int = 2, window: int = 80) -> list[dict]:
    """Ensure a burst of parliamentary procedural records does not use all fetches.

    Apply the source cap to a recent candidate window, then revisit the deferred
    candidates. No record is discarded. Keep a bounded window so very old items
    from unrelated feeds cannot displace the newest news indefinitely.
    """
    promoted, deferred = [], []
    source_counts: dict[str, int] = {}
    for item in candidates[:window]:
        source = str(item.get("source_name") or "")
        if source_counts.get(source, 0) < per_source:
            promoted.append(item)
            source_counts[source] = source_counts.get(source, 0) + 1
        else:
            deferred.append(item)
    return promoted + deferred + candidates[window:]


def collect(limit: int, item_ids: set[str] | None = None, dry_run: bool = False) -> dict:
    """Enrich bounded public items. Existing successful evidence is reused."""
    raw = {r["id"]: r for r in read_json(RAW_PATH, []) if isinstance(r, dict) and r.get("id")}
    items = read_json(PUBLIC_PATH, [])
    cache = read_json(CACHE_PATH, {})
    if not isinstance(cache, dict):
        raise ValueError("evidence cache is not a JSON object")
    # Recent first. Item ids explicitly supplied for controlled backfills win.
    selected = [i for i in items if isinstance(i, dict) and i.get("id") in raw]
    selected.sort(key=lambda i: (i.get("published_at") or i.get("first_seen_at") or "", i.get("relevance_score") or 0), reverse=True)
    if item_ids:
        selected = [i for i in selected if i.get("id") in item_ids]
    counts = {"attempted": 0, "enriched": 0, "cached": 0, "negatively_cached": 0,
              "no_evidence": 0, "errors": 0}
    pending = []
    for item in selected:
        record = raw[item["id"]]
        url = record.get("source_url", "")
        # An unchanged full-law page or a Parliament-wide bill index is not
        # evidence of what changed in this particular event.
        if record.get("source_type") == "law_api" or urlsplit(url).path.endswith("/menu.htm"):
            continue
        if not safe_official_url(url):
            continue
        if eligible_cached(record, cache.get(item["id"])):
            counts["cached"] += 1
            continue
        if recently_failed(record, cache.get(item["id"])):
            counts["negatively_cached"] += 1
            continue
        pending.append(item)

    changed = False
    for item in diversify_sources(pending):
        if counts["attempted"] >= limit:
            break
        record = raw[item["id"]]
        url = record.get("source_url", "")
        counts["attempted"] += 1
        try:
            docs = gather(url)
            if not docs or not related_to_title(item.get("title_ja", ""), docs):
                counts["no_evidence"] += 1
                if not dry_run:
                    cache[item["id"]] = {
                        "source_url": url, "raw_hash": record.get("raw_content_hash", ""),
                        "documents": [], "status": "no_evidence",
                        "extraction_version": EXTRACTION_VERSION,
                        "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    }
                    changed = True
                continue
            counts["enriched"] += 1
            if not dry_run:
                cache[item["id"]] = {
                    "source_url": url,
                    "raw_hash": record.get("raw_content_hash", ""),
                    "documents": docs,
                    "extraction_version": EXTRACTION_VERSION,
                    "extracted_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                }
                changed = True
        except (requests.RequestException, ValueError, OSError) as exc:
            counts["errors"] += 1
            print(f"source {item['id']} skipped ({type(exc).__name__})")
            if not dry_run:
                cache[item["id"]] = {
                    "source_url": url, "raw_hash": record.get("raw_content_hash", ""),
                    "documents": [], "status": "error",
                    "extraction_version": EXTRACTION_VERSION,
                    "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                }
                changed = True
    if not dry_run and changed:
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        temp = CACHE_PATH.with_suffix(".tmp")
        temp.write_text(json.dumps(cache, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temp.replace(CACHE_PATH)
    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    parser.add_argument("--id", action="append", default=[], help="Restrict to an item id; repeatable")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if not 0 <= args.limit <= 100:
        parser.error("--limit must be between 0 and 100")
    print(json.dumps(collect(args.limit, set(args.id) or None, args.dry_run), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
