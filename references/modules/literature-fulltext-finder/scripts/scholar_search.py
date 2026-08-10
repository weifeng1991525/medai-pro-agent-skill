#!/usr/bin/env python3
"""
Legal academic literature search and open-access full-text retrieval.

Data sources (all verified working on Phylo sandbox):
- OpenAlex: metadata search, type filtering (article vs review), OA filtering
- Unpaywall: OA PDF URL location (requires real email)
- PMC: legal HTML/PDF full text via PMCID
- NCBI E-utilities: PMID -> DOI/PMCID resolution

Design principles:
- Compliance-first: Sci-Hub disabled by default, opt-in via --scihub
- Type filtering: exclude reviews by default, prioritize experimental papers
- Fast: concurrent candidate URL attempts, first valid PDF wins
- Portable: Linux/bash, no Windows paths, no external skill dependencies
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

# --- Configuration ---------------------------------------------------------

BASE = "https://api.openalex.org"
UNPAYWALL = "https://api.unpaywall.org/v2"
PMC_BASE = "https://pmc.ncbi.nlm.nih.gov/articles"
PUBMED_EFETCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
PUBMED_ESUMMARY = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
SCI_HUB = "https://sci-hub.se"

# Real email required by Unpaywall; allow env override
MAILTO = os.environ.get("OPENALEX_MAILTO", "biomni@phylo.com")

DEFAULT_TIMEOUT = 20
DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "application/json,text/html,application/xhtml+xml,"
        "application/xml;q=0.9,*/*;q=0.8"
    ),
}

# Hosts known to cookie-gate PDFs -> prefer PMC first
COOKIE_GATED_PDF_HOSTS = {"aacrjournals.org"}

# HTML markers indicating anti-bot / JS-gate / missing-object pages
BLOCKED_HTML_MARKERS = (
    "just a moment",
    "enable javascript and cookies",
    "cloudflare",
    "__cf_chl",
    "recaptcha",
    "preparing to download",
    "pmc.pow.init",
    "object not found",
)

# OpenAlex type values considered "experimental/original research"
EXPERIMENTAL_TYPES = {
    "article",
    "book-chapter",
    "dataset",
    "clinical-trial",
    "preprint",
}

# OpenAlex type values considered "non-experimental" (reviews, editorials, etc.)
NON_EXPERIMENTAL_TYPES = {
    "review",
    "editorial",
    "letter",
    "comment",
    "erratum",
    "correction",
    "paratext",
    "report",
}

# Title keywords suggesting a review (fallback when OpenAlex type is unreliable)
REVIEW_TITLE_KEYWORDS = (
    "systematic review",
    "meta-analysis",
    "meta analysis",
    "narrative review",
    "scoping review",
    "a review of",
    "review of",
    "overview of",
    "advances in",
    "progress in",
    "current status",
    "state of the art",
    "recent advances",
    "emerging role",
    "role of",
)

# Title keywords suggesting original experimental work
EXPERIMENT_TITLE_KEYWORDS = (
    "we found",
    "we show",
    "we report",
    "we demonstrate",
    "results show",
    "our results",
    "n=",
    "p <",
    "p<",
    "p =",
    "in vivo",
    "in vitro",
    "knockout",
    "overexpression",
    "silencing",
    "inhibition of",
    "treatment with",
    "patients with",
    "cohort",
    "randomized",
    "trial",
)

# In-memory + on-disk download cache
_DOWNLOAD_CACHE: set[str] = set()
_CACHE_FILE: Path | None = None


# --- HTTP helpers ----------------------------------------------------------


def _session() -> requests.Session:
    """Return a requests Session with connection pooling and default headers."""
    sess = requests.Session()
    sess.headers.update(DEFAULT_HEADERS)
    adapter = requests.adapters.HTTPAdapter(
        pool_connections=10, pool_maxsize=20, max_retries=2
    )
    sess.mount("https://", adapter)
    sess.mount("http://", adapter)
    return sess


def _load_download_cache(cache_path: str | Path | None = None) -> None:
    """Load previously downloaded DOI cache from disk."""
    global _DOWNLOAD_CACHE, _CACHE_FILE
    if cache_path:
        _CACHE_FILE = Path(cache_path)
    elif _CACHE_FILE is None:
        _CACHE_FILE = Path(os.getcwd()) / ".download_cache.json"
    if _CACHE_FILE.exists():
        try:
            data = json.loads(_CACHE_FILE.read_text(encoding="utf-8"))
            _DOWNLOAD_CACHE = set(data.get("downloaded_dois", []))
        except (json.JSONDecodeError, OSError):
            _DOWNLOAD_CACHE = set()


def _save_download_cache() -> None:
    """Persist download cache to disk."""
    if _CACHE_FILE is None:
        return
    try:
        _CACHE_FILE.write_text(
            json.dumps(
                {"downloaded_dois": sorted(_DOWNLOAD_CACHE)}, ensure_ascii=False
            ),
            encoding="utf-8",
        )
    except OSError:
        pass


def _get(
    url: str, params: dict[str, Any] | None = None, timeout: int = DEFAULT_TIMEOUT
) -> dict[str, Any] | None:
    params = dict(params or {})
    params["mailto"] = MAILTO
    sess = _session()
    for attempt in range(3):
        try:
            response = sess.get(url, params=params, timeout=timeout)
            if response.status_code == 429:
                time.sleep(2 ** attempt)
                continue
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as exc:
            if attempt == 2:
                print(f"Error: {exc}", file=sys.stderr)
                return None
            time.sleep(1)
    return None


def _head(url: str, timeout: int = 15) -> requests.Response | None:
    sess = _session()
    for attempt in range(2):
        try:
            response = sess.head(url, allow_redirects=True, timeout=timeout)
            if response.status_code >= 400:
                response = sess.get(url, stream=True, allow_redirects=True, timeout=timeout)
            return response
        except requests.exceptions.RequestException:
            if attempt == 1:
                return None
            time.sleep(1)
    return None


# --- Filename / text helpers -----------------------------------------------


def _sanitize_filename(text: str) -> str:
    cleaned = re.sub(r"[^\w\-\. ]+", "_", text, flags=re.ASCII).strip()
    cleaned = re.sub(r"\s+", "_", cleaned)
    return cleaned[:140] or "paper"


def _host(url: str | None) -> str:
    if not url:
        return ""
    return urlparse(url).netloc.lower()


def _prefer_pmc_first(pdf_url: str | None, pmcid: str | None) -> bool:
    if not pdf_url or not pmcid:
        return False
    host = _host(pdf_url)
    return any(host == gated or host.endswith(f".{gated}") for gated in COOKIE_GATED_PDF_HOSTS)


# --- Article type classification -------------------------------------------


def classify_paper_type(
    oa_type: str | None,
    title: str,
    abstract: str | None = None,
) -> tuple[str, float]:
    """
    Classify a paper as 'experimental' or 'non_experimental'.

    Returns (label, confidence). Confidence in [0, 1].

    Strategy:
    1. OpenAlex `type` field is primary signal.
    2. Title keywords are a fallback when type is missing or ambiguous.
    3. Abstract experimental-method keywords boost experimental confidence.
    """
    oa_type = (oa_type or "").lower().strip()
    title_lower = (title or "").lower()
    abstract_lower = (abstract or "").lower()

    # Primary: OpenAlex type
    if oa_type in NON_EXPERIMENTAL_TYPES:
        return "non_experimental", 0.95
    if oa_type in EXPERIMENTAL_TYPES:
        # article is ambiguous (could be a review mislabeled); check title
        review_hits = sum(1 for kw in REVIEW_TITLE_KEYWORDS if kw in title_lower)
        exp_hits = sum(1 for kw in EXPERIMENT_TITLE_KEYWORDS if kw in title_lower or kw in abstract_lower)
        if review_hits >= 2 and exp_hits == 0:
            return "non_experimental", 0.7
        if oa_type == "article" and review_hits == 0:
            return "experimental", 0.85
        return "experimental", 0.75

    # Fallback: title keywords
    review_hits = sum(1 for kw in REVIEW_TITLE_KEYWORDS if kw in title_lower)
    exp_hits = sum(1 for kw in EXPERIMENT_TITLE_KEYWORDS if kw in title_lower or kw in abstract_lower)
    if review_hits >= 2 and exp_hits == 0:
        return "non_experimental", 0.65
    if exp_hits >= 1 and review_hits == 0:
        return "experimental", 0.65
    if review_hits >= 1:
        return "non_experimental", 0.55
    return "experimental", 0.5  # default: assume experimental


def _parse_type_filter(
    exclude_types: str | None, include_types: str | None
) -> tuple[set[str], set[str]]:
    """Parse comma-separated type filter strings into sets."""
    excluded = set()
    included = set()
    if exclude_types:
        excluded = {t.strip().lower() for t in exclude_types.split(",") if t.strip()}
    if include_types:
        included = {t.strip().lower() for t in include_types.split(",") if t.strip()}
    return excluded, included


def _passes_type_filter(
    paper: dict[str, Any],
    excluded: set[str],
    included: set[str],
    use_keyword_fallback: bool = True,
) -> tuple[bool, str, float]:
    """
    Check if a paper passes the type filter.

    Returns (passes, classified_label, confidence).
    """
    oa_type = (paper.get("type") or "").lower()
    title = paper.get("title", "")
    abstract = paper.get("abstract")

    # If include list is specified, paper must match one of them
    if included:
        if oa_type and oa_type in included:
            return True, "experimental", 0.9
        # keyword fallback for include
        if use_keyword_fallback:
            label, conf = classify_paper_type(oa_type, title, abstract)
            if label == "experimental" and "review" not in included:
                return True, label, conf
        return False, "non_experimental", 0.6

    # Exclude list: drop papers whose type or keyword-classified label matches
    if excluded:
        if oa_type and oa_type in excluded:
            return False, "non_experimental", 0.95
        if use_keyword_fallback:
            label, conf = classify_paper_type(oa_type, title, abstract)
            # Map label to type-like tokens for exclusion matching
            label_tokens = {"non_experimental": {"review", "meta-analysis"}, "experimental": set()}
            if label_tokens.get(label, set()) & excluded:
                return False, label, conf
        return True, "experimental", 0.7

    # No filter specified: allow all
    label, conf = classify_paper_type(oa_type, title, abstract)
    return True, label, conf


# --- OpenAlex parsing ------------------------------------------------------


def _parse_abstract(inv: dict[str, list[int]] | None) -> str | None:
    if not inv:
        return None
    try:
        words = [""] * (max(max(pos) for pos in inv.values()) + 1)
        for word, positions in inv.items():
            for pos in positions:
                words[pos] = word
        return " ".join(words).strip()
    except (ValueError, TypeError):
        return None


def _parse_work(work: dict[str, Any]) -> dict[str, Any]:
    primary_location = work.get("primary_location") or {}
    source = primary_location.get("source") or {}
    open_access = work.get("open_access") or {}
    locations = work.get("locations") or []

    authors = []
    for authorship in work.get("authorships", [])[:5]:
        author = authorship.get("author") or {}
        authors.append(author.get("display_name", "Unknown"))

    candidate_urls: list[str] = []
    for location in locations:
        pdf_url = location.get("pdf_url")
        landing_url = location.get("landing_page_url")
        if pdf_url and pdf_url not in candidate_urls:
            candidate_urls.append(pdf_url)
        if landing_url and landing_url not in candidate_urls:
            candidate_urls.append(landing_url)

    if open_access.get("oa_url") and open_access["oa_url"] not in candidate_urls:
        candidate_urls.append(open_access["oa_url"])

    ids = work.get("ids") or {}
    return {
        "title": work.get("display_name", "N/A"),
        "year": work.get("publication_year"),
        "authors": authors,
        "abstract": _parse_abstract(work.get("abstract_inverted_index")),
        "citations": work.get("cited_by_count", 0),
        "doi": (work.get("doi") or "").replace("https://doi.org/", "") or None,
        "open_access": open_access.get("is_oa", False),
        "oa_url": open_access.get("oa_url"),
        "landing_url": primary_location.get("landing_page_url"),
        "source": source.get("display_name"),
        "type": work.get("type"),
        "openalex_id": work.get("id"),
        "pmid": ids.get("pmid", "").replace("https://pubmed.ncbi.nlm.nih.gov/", "") or None,
        "pmcid": ids.get("pmcid", "").replace("https://pmc.ncbi.nlm.nih.gov/articles/", "").strip("/") or None,
        "candidate_urls": candidate_urls,
    }


# --- Search functions ------------------------------------------------------


def search(
    query: str,
    limit: int = 10,
    sort: str = "relevance",
    year_range: str | None = None,
    oa_only: bool = False,
    exclude_types: str | None = "review,meta-analysis",
    include_types: str | None = None,
) -> list[dict[str, Any]]:
    """
    Search OpenAlex by topic, with optional OA and type filtering.

    Type filtering uses OpenAlex `type` field plus title-keyword fallback.
    By default excludes reviews and meta-analyses (prioritizes experimental papers).
    """
    params: dict[str, Any] = {"search": query, "per_page": min(max(limit * 3, limit), 50)}
    filters: list[str] = []
    if sort == "citations":
        params["sort"] = "cited_by_count:desc"
    if year_range:
        filters.append(f"publication_year:{year_range}")
    if oa_only:
        filters.append("open_access.is_oa:true")
    if filters:
        params["filter"] = ",".join(filters)

    data = _get(f"{BASE}/works", params)
    if not data:
        return []

    excluded, included = _parse_type_filter(exclude_types, include_types)
    papers: list[dict[str, Any]] = []
    for work in data.get("results", []):
        paper = _parse_work(work)
        passes, label, conf = _passes_type_filter(paper, excluded, included)
        paper["paper_class"] = label
        paper["type_confidence"] = conf
        if passes:
            papers.append(paper)
        if len(papers) >= limit:
            break
    return papers


def search_author(name: str, limit: int = 5) -> list[dict[str, Any]]:
    data = _get(f"{BASE}/authors", {"search": name, "per_page": 1})
    if not data or not data.get("results"):
        print(f"Author not found: {name}", file=sys.stderr)
        return []
    author = data["results"][0]
    works = _get(
        f"{BASE}/works",
        {
            "filter": f"authorships.author.id:{author['id']}",
            "sort": "cited_by_count:desc",
            "per_page": min(limit, 50),
        },
    )
    if not works:
        return []
    return [_parse_work(work) for work in works.get("results", [])]


def lookup_doi(doi: str) -> dict[str, Any] | None:
    normalized = doi.strip().removeprefix("https://doi.org/")
    data = _get(f"{BASE}/works/https://doi.org/{normalized}")
    if not data:
        return None
    paper = _parse_work(data)
    label, conf = classify_paper_type(paper.get("type"), paper.get("title", ""), paper.get("abstract"))
    paper["paper_class"] = label
    paper["type_confidence"] = conf
    return paper


def get_citations(
    doi: str, direction: str = "cited_by", limit: int = 10
) -> dict[str, list[dict[str, Any]]]:
    normalized = doi.strip().removeprefix("https://doi.org/")
    work = _get(f"{BASE}/works/https://doi.org/{normalized}")
    if not work:
        return {"cited_by": [], "references": []}

    work_id = (work.get("id") or "").split("/")[-1]
    result = {"cited_by": [], "references": []}

    if direction in ("cited_by", "both"):
        cited = _get(
            f"{BASE}/works",
            {"filter": f"cites:{work_id}", "sort": "cited_by_count:desc", "per_page": min(limit, 50)},
        )
        result["cited_by"] = [_parse_work(item) for item in (cited or {}).get("results", [])]

    if direction in ("references", "both"):
        refs = _get(
            f"{BASE}/works",
            {"filter": f"cited_by:{work_id}", "sort": "cited_by_count:desc", "per_page": min(limit, 50)},
        )
        result["references"] = [_parse_work(item) for item in (refs or {}).get("results", [])]

    return result


# --- PMID / PMCID resolution ----------------------------------------------


def _pmcid_via_eutils(pmid: str) -> str | None:
    """Query NCBI ESummary API to find PMCID by PMID."""
    if not pmid:
        return None
    params = {
        "db": "pubmed",
        "id": pmid,
        "retmode": "json",
        "tool": "phylo_literature_fulltext",
        "email": MAILTO,
    }
    try:
        sess = _session()
        resp = sess.get(PUBMED_ESUMMARY, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        uid_info = data.get("result", {}).get(pmid, {})
        pmcid = uid_info.get("pmcid", "") or uid_info.get("pmc", "")
        if pmcid:
            if not pmcid.startswith("PMC"):
                pmcid = f"PMC{pmcid}"
            return pmcid
    except requests.exceptions.RequestException:
        pass
    return None


def _pmid_fetch_record(pmid: str) -> dict[str, Any] | None:
    """Fetch PubMed record by PMID via efetch, return metadata dict."""
    import xml.etree.ElementTree as ET

    params = {
        "db": "pubmed",
        "id": pmid,
        "retmode": "xml",
        "tool": "phylo_literature_fulltext",
        "email": MAILTO,
    }
    try:
        sess = _session()
        response = sess.get(PUBMED_EFETCH, params=params, timeout=30)
        response.raise_for_status()
    except requests.exceptions.RequestException:
        return None

    root = ET.fromstring(response.text)
    article = root.find(".//PubmedArticle")
    if article is None:
        return None

    article_title = article.find(".//ArticleTitle")
    title = "".join(article_title.itertext()).strip() if article_title is not None else ""
    year = (
        (article.findtext(".//PubDate/Year") or "").strip()
        or (article.findtext(".//PubDate/MedlineDate") or "").strip()[:4]
    )
    authors: list[str] = []
    for author in article.findall(".//Author"):
        last_name = (author.findtext("LastName") or "").strip()
        fore_name = (author.findtext("ForeName") or "").strip()
        collective = (author.findtext("CollectiveName") or "").strip()
        if collective:
            authors.append(collective)
        else:
            name = " ".join(part for part in (fore_name, last_name) if part)
            if name:
                authors.append(name)

    doi = ""
    pmcid = ""
    for aid in article.findall(".//ArticleId"):
        id_type = (aid.attrib.get("IdType") or "").lower()
        text = (aid.text or "").strip()
        if id_type == "doi" and text and not doi:
            doi = text
        if id_type in ("pmc", "pmcid") and text and not pmcid:
            pmcid = text if text.startswith("PMC") else f"PMC{text}"

    abstract_parts = []
    for ab in article.findall(".//Abstract/AbstractText"):
        abstract_parts.append("".join(ab.itertext()).strip())
    abstract = " ".join(abstract_parts) or None

    return {
        "pmid": pmid,
        "title": title,
        "year": year,
        "authors": authors,
        "doi": doi or None,
        "pmcid": pmcid or None,
        "abstract": abstract,
        "landing_url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
    }


def _infer_pmcid(paper: dict[str, Any]) -> str | None:
    pmcid = paper.get("pmcid")
    if pmcid:
        return str(pmcid)
    for url in paper.get("candidate_urls", []):
        match = re.search(r"/articles/(PMC\d+)/", str(url), flags=re.IGNORECASE)
        if match:
            return match.group(1).upper()
    return None


def _pmc_article_url(pmcid: str | None) -> str | None:
    if not pmcid:
        return None
    return f"{PMC_BASE}/{pmcid.strip('/')}/"


def _pmc_pdf_url(pmcid: str) -> str | None:
    """Extract PDF URL from a PMC article page."""
    article_url = _pmc_article_url(pmcid)
    if not article_url:
        return None
    try:
        response = requests.get(article_url, timeout=30, headers=DEFAULT_HEADERS)
        response.raise_for_status()
    except requests.exceptions.RequestException:
        return None
    meta_match = re.search(
        r'<meta\s+name="citation_pdf_url"\s+content="([^"]+)"',
        response.text,
        re.IGNORECASE,
    )
    if meta_match:
        return urljoin(article_url, meta_match.group(1))
    link_match = re.search(
        r'href="([^"]*(?:/pdf(?:/|%2F)?|\.pdf)[^"]*)"',
        response.text,
        re.IGNORECASE,
    )
    if link_match:
        return urljoin(article_url, link_match.group(1))
    return None


# --- Unpaywall -------------------------------------------------------------


def _unpaywall_lookup(doi: str | None) -> dict[str, Any] | None:
    if not doi:
        return None
    try:
        sess = _session()
        response = sess.get(f"{UNPAYWALL}/{doi}", params={"email": MAILTO}, timeout=8)
        if response.status_code == 200:
            return response.json()
    except requests.exceptions.RequestException:
        return None
    return None


def deep_read(doi: str) -> dict[str, Any] | None:
    """Enrich a paper with abstract and open-access full-text candidates."""
    paper = lookup_doi(doi)
    if not paper:
        return None

    unpaywall = _unpaywall_lookup(paper.get("doi"))
    if unpaywall:
        best_location = unpaywall.get("best_oa_location") or {}
        pdf_url = best_location.get("url_for_pdf")
        if pdf_url:
            paper["pdf_url"] = pdf_url
        elif best_location.get("url"):
            paper["pdf_url"] = best_location["url"]
        paper["license"] = best_location.get("license")
        paper["host_type"] = best_location.get("host_type")
        paper["oa_status"] = unpaywall.get("oa_status")

    if not paper.get("pdf_url"):
        oa_url = paper.get("oa_url")
        if oa_url and oa_url.lower().endswith(".pdf"):
            paper["pdf_url"] = oa_url

    if not paper.get("pdf_url"):
        for url in paper.get("candidate_urls", []):
            head_response = _head(url)
            if head_response and "pdf" in (
                head_response.headers.get("Content-Type") or ""
            ).lower():
                paper["pdf_url"] = str(head_response.url)
                break

    if not paper.get("pmcid") and paper.get("pmid"):
        pmcid = _pmcid_via_eutils(paper["pmid"])
        if pmcid:
            paper["pmcid"] = pmcid

    return paper


# --- Download validation & execution --------------------------------------


def _looks_like_pdf(path: Path) -> bool:
    try:
        return path.read_bytes().startswith(b"%PDF-")
    except OSError:
        return False


def _looks_like_blocked_html_text(text: str) -> bool:
    lowered = text[:10000].lower()
    return any(marker in lowered for marker in BLOCKED_HTML_MARKERS)


def _looks_like_html(path: Path) -> bool:
    try:
        start = path.read_text(encoding="utf-8", errors="ignore")[:512].lower()
    except OSError:
        return False
    return ("<html" in start or "<!doctype html" in start) and not _looks_like_blocked_html_text(start)


def _classify_download(
    data: bytes, content_type: str = "", final_url: str = ""
) -> tuple[str, str | None]:
    if data.startswith(b"%PDF-"):
        return "pdf", None
    start = data[:20000].decode("utf-8", errors="ignore")
    if _looks_like_blocked_html_text(start):
        return "blocked_html", "site returned an anti-bot, JavaScript, PoW, captcha, or missing-object page"
    if "<html" in start.lower() or "<!doctype html" in start.lower() or "html" in content_type.lower():
        return "html", None
    if len(data) < 50000 and ("pdf" in content_type.lower() or final_url.lower().endswith(".pdf")):
        return "invalid_pdf", "PDF URL did not return a valid PDF header"
    return "unknown", None


def _curl_download(
    url: str, destination: Path, referer: str | None = None, timeout: int = 45
) -> bool:
    curl = shutil.which("curl")
    if not curl:
        return False
    cmd = [
        curl,
        "-L",
        "-A", DEFAULT_HEADERS["User-Agent"],
        "--connect-timeout", "15",
        "--max-time", str(timeout),
        "-o", str(destination),
    ]
    if referer:
        cmd.extend(["-H", f"Referer: {referer}"])
    cmd.append(url)
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    except OSError:
        return False
    return result.returncode == 0 and destination.exists() and destination.stat().st_size > 0


def _download_from_url(
    url: str, sess: requests.Session, timeout: int = 20
) -> tuple[str, bytes] | None:
    """Try to download content from a URL, return (final_url, content) on success."""
    try:
        resp = sess.get(url, stream=True, allow_redirects=True, timeout=timeout)
        resp.raise_for_status()
        data = resp.content
        kind, _ = _classify_download(data, resp.headers.get("Content-Type") or "", str(resp.url))
        if kind in {"pdf", "html"} and len(data) > 10000:
            return (str(resp.url), data)
    except requests.exceptions.RequestException:
        pass
    return None


def _save_downloaded(
    output_dir: Path,
    stem: str,
    metadata: dict[str, Any],
    metadata_path: Path,
    data: bytes,
    final_url: str,
    source: str = "",
) -> dict[str, Any]:
    """Save downloaded content as PDF or HTML and return result dict."""
    kind, reason = _classify_download(data, final_url=final_url)
    if kind == "pdf":
        pdf_path = output_dir / f"{stem}.pdf"
        pdf_path.write_bytes(data)
        return {
            "status": "downloaded_pdf",
            "file": str(pdf_path),
            "metadata": str(metadata_path),
            "source_url": final_url,
            "_method": source,
        }
    if kind == "html":
        html_path = output_dir / f"{stem}.html"
        html_path.write_bytes(data)
        return {
            "status": "downloaded_html",
            "file": str(html_path),
            "metadata": str(metadata_path),
            "source_url": final_url,
            "_method": source,
        }
    return {
        "status": kind,
        "file": None,
        "metadata": str(metadata_path),
        "source_url": final_url,
        "_method": source,
        "error": reason or "downloaded content failed validation",
    }


def _is_downloaded(doi: str, outdir: str | Path) -> bool:
    """Check if a DOI has already been downloaded to a given directory."""
    if doi in _DOWNLOAD_CACHE:
        return True
    out = Path(outdir)
    if not out.exists():
        return False
    doi_clean = doi.lower().replace("doi:", "").strip()
    stem = _sanitize_filename(doi_clean)
    for f in out.iterdir():
        if f.is_file() and stem in f.stem and f.suffix in (".pdf", ".html"):
            return True
    return False


def _is_non_fulltext_url(url: str | None) -> bool:
    """Identify URLs that are landing pages / metadata pages, not full text."""
    if not url:
        return True
    lowered = url.lower()
    # PubMed landing pages are metadata, not full text
    if "pubmed.ncbi.nlm.nih.gov" in lowered:
        return True
    # doi.org is a redirect resolver, not a direct full-text source
    if lowered.startswith("https://doi.org/") or lowered.startswith("http://doi.org/"):
        return True
    # DOAJ article pages are metadata listings, not PDFs
    if "doaj.org/article" in lowered:
        return True
    return False


def _build_download_candidates(paper: dict[str, Any]) -> list[str]:
    """Build ordered list of download candidate URLs (compliance-first).

    Filters out landing pages and metadata pages that are not direct full-text sources.
    """
    pdf_url = paper.get("pdf_url")
    pmc_url = _pmc_article_url(paper.get("pmcid"))
    pmcid = paper.get("pmcid")

    candidates: list[str] = []
    # If publisher is known to cookie-gate, prefer PMC first
    if _prefer_pmc_first(pdf_url, pmcid):
        primary = [pmc_url, pdf_url]
    else:
        primary = [pdf_url, pmc_url]
    for url in primary:
        if url and url not in candidates and not _is_non_fulltext_url(url):
            candidates.append(url)
    for url in [paper.get("oa_url"), paper.get("landing_url"), *paper.get("candidate_urls", [])]:
        if url and url not in candidates and not _is_non_fulltext_url(url):
            candidates.append(url)
    return candidates


def download_fulltext(
    doi: str, outdir: str, allow_scihub: bool = False
) -> dict[str, Any]:
    """
    Download open-access full text for a DOI.

    Compliance-first: tries OA/PMC/publisher URLs. Sci-Hub only if allow_scihub=True.
    Uses concurrent attempts across candidate URLs for speed.
    """
    paper = deep_read(doi)
    if not paper:
        raise RuntimeError("Paper not found")
    paper["pmcid"] = _infer_pmcid(paper)

    output_dir = Path(outdir or os.getcwd()).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    doi_clean = paper.get("doi", "").lower().replace("doi:", "").strip()

    if _is_downloaded(doi_clean, output_dir):
        return {"status": "cached", "file": None, "metadata": None, "source_url": None}

    stem = _sanitize_filename(f"{paper.get('year') or 'na'}_{paper.get('doi') or paper['title']}")
    metadata_path = output_dir / f"{stem}.json"
    metadata_path.write_text(
        json.dumps(paper, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    candidates = _build_download_candidates(paper)
    sess = _session()

    # Phase 1: concurrent attempts on all OA candidates.
    # Collect results in memory, prefer PDF over HTML (PDF is the user's goal).
    # Only write the winning file to disk to avoid duplicate PDF+HTML files.
    pdf_data: tuple[str, bytes] | None = None
    html_data: tuple[str, bytes] | None = None
    if candidates:
        with ThreadPoolExecutor(max_workers=min(4, len(candidates))) as pool:
            futures = {
                pool.submit(_download_from_url, url, sess, 15): url for url in candidates
            }
            for fut in as_completed(futures, timeout=60):
                url = futures[fut]
                try:
                    result = fut.result()
                except Exception:
                    continue
                if result is None:
                    continue
                final_url, data = result
                kind, _ = _classify_download(data, final_url=final_url)
                if kind == "pdf" and pdf_data is None:
                    pdf_data = (final_url, data)
                    # Cancel remaining futures — we have a PDF
                    for f in futures:
                        f.cancel()
                    break
                if kind == "html" and html_data is None:
                    html_data = (final_url, data)

    # Write the winning file: PDF preferred over HTML
    if pdf_data:
        final_url, data = pdf_data
        r = _save_downloaded(output_dir, stem, paper, metadata_path, data, final_url, source="oa")
        _DOWNLOAD_CACHE.add(doi_clean)
        _save_download_cache()
        return r
    if html_data:
        final_url, data = html_data
        r = _save_downloaded(output_dir, stem, paper, metadata_path, data, final_url, source="oa")
        _DOWNLOAD_CACHE.add(doi_clean)
        _save_download_cache()
        return r

    # Phase 2: curl fallback for PDF/PMC URLs
    referer = (
        _pmc_article_url(paper.get("pmcid"))
        or paper.get("landing_url")
        or (f"https://pubmed.ncbi.nlm.nih.gov/{paper['pmid']}/" if paper.get("pmid") else None)
    )
    for candidate in [paper.get("pdf_url"), _pmc_article_url(paper.get("pmcid"))]:
        if not candidate:
            continue
        suffix = ".pdf" if str(candidate).lower().endswith(".pdf") else ".html"
        target = output_dir / f"{stem}{suffix}"
        if not _curl_download(candidate, target, referer=referer):
            continue
        if suffix == ".pdf" and _looks_like_pdf(target):
            _DOWNLOAD_CACHE.add(doi_clean)
            _save_download_cache()
            return {
                "status": "downloaded_pdf",
                "file": str(target),
                "metadata": str(metadata_path),
                "source_url": str(candidate),
            }
        if suffix == ".html" and _looks_like_html(target):
            _DOWNLOAD_CACHE.add(doi_clean)
            _save_download_cache()
            return {
                "status": "downloaded_html",
                "file": str(target),
                "metadata": str(metadata_path),
                "source_url": str(candidate),
            }
        target.unlink(missing_ok=True)

    # Phase 3: Sci-Hub fallback (only if explicitly enabled)
    if allow_scihub and doi_clean:
        scihub_url = f"{SCI_HUB}/{doi_clean}"
        result = _download_from_url(scihub_url, sess, timeout=30)
        if result is not None:
            final_url, data = result
            if len(data) > 50000:
                r = _save_downloaded(
                    output_dir, f"{stem}_scihub", paper, metadata_path, data, final_url, source="scihub"
                )
                if r["status"].startswith("downloaded"):
                    _DOWNLOAD_CACHE.add(doi_clean)
                    _save_download_cache()
                return r

    oa_url = paper.get("oa_url") or paper.get("landing_url")
    if oa_url:
        return {
            "status": "metadata_only",
            "file": None,
            "metadata": str(metadata_path),
            "source_url": oa_url,
        }
    return {
        "status": "not_available",
        "file": None,
        "metadata": str(metadata_path),
        "source_url": None,
    }


# --- Display ---------------------------------------------------------------


def _format_paper(paper: dict[str, Any], idx: int | None = None) -> str:
    prefix = f"{idx}. " if idx else ""
    oa_flag = "OA" if paper.get("open_access") else "PAYWALL"
    year = f"({paper['year']})" if paper.get("year") else ""
    citations = f"[{paper.get('citations', 0)} citations]" if paper.get("citations") else ""
    ptype = paper.get("paper_class", "?")
    authors = ", ".join(paper.get("authors", [])[:3])
    if len(paper.get("authors", [])) > 3:
        authors += " et al."

    lines = [f"{prefix}{oa_flag} [{ptype}] {paper['title']} {year} {citations}".strip()]
    if authors:
        lines.append(f"  Authors: {authors}")
    if paper.get("source"):
        lines.append(f"  Source: {paper['source']}")
    if paper.get("doi"):
        lines.append(f"  DOI: {paper['doi']}")
    if paper.get("oa_url"):
        lines.append(f"  OA URL: {paper['oa_url']}")
    if paper.get("pdf_url"):
        lines.append(f"  PDF URL: {paper['pdf_url']}")
    if paper.get("pmcid"):
        lines.append(f"  PMCID: {paper['pmcid']}")
    if paper.get("abstract"):
        abstract = paper["abstract"][:400] + ("..." if len(paper["abstract"]) > 400 else "")
        lines.append(f"  Abstract: {abstract}")
    return "\n".join(lines)


# --- CLI -------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Academic paper search and OA full-text retrieval"
    )
    parser.add_argument("--json", action="store_true", help="Output JSON")
    sub = parser.add_subparsers(dest="cmd")

    search_parser = sub.add_parser("search", help="Search papers by topic")
    search_parser.add_argument("query")
    search_parser.add_argument("--limit", "-l", type=int, default=10)
    search_parser.add_argument("--sort", choices=["relevance", "citations"], default="relevance")
    search_parser.add_argument("--years", help="Year range, e.g. 2020-2025")
    search_parser.add_argument("--oa", action="store_true", help="Open-access only")
    search_parser.add_argument(
        "--exclude-types",
        default="review,meta-analysis",
        help="Comma-separated OpenAlex types to exclude (default: review,meta-analysis)",
    )
    search_parser.add_argument(
        "--include-types",
        default=None,
        help="Comma-separated OpenAlex types to include (overrides exclude)",
    )
    search_parser.add_argument("--json", action="store_true")

    author_parser = sub.add_parser("author", help="Search by author name")
    author_parser.add_argument("name")
    author_parser.add_argument("--limit", "-l", type=int, default=5)
    author_parser.add_argument("--json", action="store_true")

    doi_parser = sub.add_parser("doi", help="Look up paper by DOI")
    doi_parser.add_argument("doi")
    doi_parser.add_argument("--json", action="store_true")

    citations_parser = sub.add_parser("citations", help="Get citation chain")
    citations_parser.add_argument("doi")
    citations_parser.add_argument("--direction", "-d", choices=["cited_by", "references", "both"], default="cited_by")
    citations_parser.add_argument("--limit", "-l", type=int, default=10)
    citations_parser.add_argument("--json", action="store_true")

    deep_parser = sub.add_parser("deep", help="Get enriched OA full-text info")
    deep_parser.add_argument("doi")
    deep_parser.add_argument("--json", action="store_true")

    download_parser = sub.add_parser("download", help="Download OA PDF or HTML when available")
    download_parser.add_argument("doi")
    download_parser.add_argument("--outdir", default=os.getcwd())
    download_parser.add_argument("--json", action="store_true")
    download_parser.add_argument(
        "--scihub",
        action="store_true",
        help="Enable Sci-Hub fallback (disabled by default for compliance)",
    )
    download_parser.add_argument(
        "--legal-only",
        action="store_true",
        help="Alias for --scihub=False (OA/PMC/publisher only)",
    )

    args = parser.parse_args()
    use_json = getattr(args, "json", False)

    if args.cmd == "search":
        results = search(
            args.query,
            args.limit,
            args.sort,
            args.years,
            args.oa,
            exclude_types=args.exclude_types,
            include_types=args.include_types,
        )
        if use_json:
            print(json.dumps(results, ensure_ascii=False, indent=2))
        else:
            print(f"Found {len(results)} results for: {args.query}\n")
            for index, paper in enumerate(results, 1):
                print(_format_paper(paper, index))
                print()
        return

    if args.cmd == "author":
        results = search_author(args.name, args.limit)
        if use_json:
            print(json.dumps(results, ensure_ascii=False, indent=2))
        else:
            for index, paper in enumerate(results, 1):
                print(_format_paper(paper, index))
                print()
        return

    if args.cmd == "doi":
        paper = lookup_doi(args.doi)
        if use_json:
            print(json.dumps(paper, ensure_ascii=False, indent=2))
        elif paper:
            print(_format_paper(paper))
        else:
            print("Not found")
        return

    if args.cmd == "citations":
        result = get_citations(args.doi, args.direction, args.limit)
        if use_json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            for label, papers in result.items():
                print(f"{label} ({len(papers)})\n")
                for index, paper in enumerate(papers, 1):
                    print(_format_paper(paper, index))
                    print()
        return

    if args.cmd == "deep":
        paper = deep_read(args.doi)
        if use_json:
            print(json.dumps(paper, ensure_ascii=False, indent=2))
        elif paper:
            print(_format_paper(paper))
        else:
            print("Not found")
        return

    if args.cmd == "download":
        allow_scihub = bool(getattr(args, "scihub", False)) and not bool(getattr(args, "legal_only", False))
        try:
            result = download_fulltext(args.doi, args.outdir, allow_scihub=allow_scihub)
        except Exception as exc:
            result = {
                "status": "not_available",
                "file": None,
                "metadata": None,
                "source_url": f"https://doi.org/{args.doi}",
                "error": str(exc),
            }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    parser.print_help()


if __name__ == "__main__":
    main()
