#!/usr/bin/env python3
"""
Batch DOI/PMID/query full-text retrieval and download.

Features:
- Batch download by DOI, PMID, or topic query
- Article type filtering (exclude reviews by default, prioritize experimental)
- Concurrent download with --max-workers
- Compliance-first: Sci-Hub disabled by default (--scihub to enable)
- Outputs: PDF/HTML files + JSON manifest + Markdown summary table
- No external skill dependencies (self-contained)
- Linux portable (no Windows paths, no CNKI browser automation)
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sys
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import requests

# Load the scholar_search module from the same scripts/ directory
SCRIPT_DIR = Path(__file__).resolve().parent
SCHOLAR_PATH = SCRIPT_DIR / "scholar_search.py"


def _load_module(module_name: str, path: Path):
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load module from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


SCHOLAR = _load_module("literature_fulltext_scholar", SCHOLAR_PATH)

# Re-export commonly used helpers from scholar_search
_download_fulltext = SCHOLAR.download_fulltext
_pmid_fetch_record = SCHOLAR._pmid_fetch_record
_pmc_pdf_url = SCHOLAR._pmc_pdf_url
_classify_download = SCHOLAR._classify_download
_sanitize_filename = SCHOLAR._sanitize_filename
_classify_paper_type = SCHOLAR.classify_paper_type
_search = SCHOLAR.search
_unpaywall_lookup = SCHOLAR._unpaywall_lookup
_pmcid_via_eutils = SCHOLAR._pmcid_via_eutils

USER_AGENT = SCHOLAR.DEFAULT_HEADERS["User-Agent"]
SCI_HUB = SCHOLAR.SCI_HUB

_DOWNLOAD_CACHE: set[str] = set()
_MAX_WORKERS_DEFAULT = 4


# --- Cache helpers ---------------------------------------------------------


def _check_cache(key: str, outdir: Path) -> bool:
    key = key.lower().strip()
    if key in _DOWNLOAD_CACHE:
        return True
    if outdir.exists():
        for f in outdir.iterdir():
            if f.is_file() and f.suffix in (".pdf", ".html") and key in f.stem.lower():
                return True
    return False


def _mark_cached(key: str) -> None:
    _DOWNLOAD_CACHE.add(key.lower().strip())


# --- I/O helpers -----------------------------------------------------------


def _read_lines(values: list[str] | None, file_path: str | None) -> list[str]:
    items = [item.strip() for item in (values or []) if item and item.strip()]
    if file_path:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Input file not found: {path}")
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            text = line.strip()
            if text and not text.startswith("#"):
                items.append(text)
    seen: set[str] = set()
    deduped: list[str] = []
    for item in items:
        if item not in seen:
            deduped.append(item)
            seen.add(item)
    return deduped


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _canonical_key(provider: str, doi: str = "", pmid: str = "", record_id: str = "") -> str:
    if doi:
        return f"doi:{doi.lower()}"
    if pmid:
        return f"pmid:{pmid}"
    return f"{provider}:{record_id}"


# --- Metadata-only result --------------------------------------------------


def _metadata_only(
    outdir: Path,
    stem: str,
    metadata: dict[str, Any],
    source_url: str | None,
    status: str = "metadata_only",
    error: str | None = None,
) -> dict[str, Any]:
    outdir.mkdir(parents=True, exist_ok=True)
    metadata_path = outdir / f"{stem}.json"
    _write_json(metadata_path, metadata)
    result: dict[str, Any] = {
        "status": status,
        "file": None,
        "metadata": str(metadata_path.resolve()),
        "source_url": source_url,
    }
    if error:
        result["error"] = error
    return result


# --- Direct URL download ---------------------------------------------------


def _download_direct_url(
    url: str, outdir: Path, stem: str, metadata: dict[str, Any]
) -> dict[str, Any]:
    outdir.mkdir(parents=True, exist_ok=True)
    metadata_path = outdir / f"{stem}.json"
    _write_json(metadata_path, metadata)

    response = requests.get(
        url,
        timeout=45,
        headers={"User-Agent": USER_AGENT, "Referer": metadata.get("landing_url", url)},
    )
    response.raise_for_status()
    content_type = (response.headers.get("Content-Type") or "").lower()
    final_url = str(response.url)
    data = response.content
    kind, reason = _classify_download(data, content_type, final_url)
    if kind == "pdf":
        file_path = outdir / f"{stem}.pdf"
        file_path.write_bytes(data)
        return {
            "status": "downloaded_pdf",
            "file": str(file_path.resolve()),
            "metadata": str(metadata_path.resolve()),
            "source_url": final_url,
        }
    if kind == "html":
        file_path = outdir / f"{stem}.html"
        file_path.write_bytes(data)
        return {
            "status": "downloaded_html",
            "file": str(file_path.resolve()),
            "metadata": str(metadata_path.resolve()),
            "source_url": final_url,
        }
    return {
        "status": kind,
        "file": None,
        "metadata": str(metadata_path.resolve()),
        "source_url": final_url,
        "error": reason or "downloaded content failed validation",
    }


# --- Sci-Hub fallback (only when --scihub) ---------------------------------


def _try_scihub(doi: str, outdir: Path) -> dict[str, Any] | None:
    if not doi:
        return None
    doi_clean = doi.lower().replace("doi:", "").strip()
    if not doi_clean:
        return None
    scihub_url = f"{SCI_HUB}/{doi_clean}"
    stem = _sanitize_filename(f"scihub_{doi_clean}")
    try:
        response = requests.get(
            scihub_url,
            stream=True,
            allow_redirects=True,
            timeout=60,
            headers={"User-Agent": USER_AGENT},
        )
        response.raise_for_status()
        final_url = str(response.url)
        content_type = (response.headers.get("Content-Type") or "").lower()
        data = response.content
        kind, _ = _classify_download(data, content_type, final_url)
        if kind == "pdf":
            outdir.mkdir(parents=True, exist_ok=True)
            scihub_path = outdir / f"{stem}_scihub.pdf"
            scihub_path.write_bytes(data)
            if scihub_path.stat().st_size > 50000:
                metadata_path = outdir / f"{stem}_scihub.json"
                metadata_path.write_text(
                    json.dumps(
                        {"doi": doi_clean, "source_url": final_url, "method": "scihub"},
                        ensure_ascii=False,
                        indent=2,
                    ),
                    encoding="utf-8",
                )
                return {
                    "status": "downloaded_pdf_scihub",
                    "file": str(scihub_path.resolve()),
                    "metadata": str(metadata_path.resolve()),
                    "source_url": final_url,
                }
            scihub_path.unlink(missing_ok=True)
    except requests.exceptions.RequestException:
        pass
    return None


# --- Per-item processors ---------------------------------------------------


def _process_doi(doi: str, outdir: Path, allow_scihub: bool = False) -> dict[str, Any]:
    """Process a single DOI: deep lookup + download."""
    try:
        result = _download_fulltext(doi, str(outdir), allow_scihub=allow_scihub)
        result["doi"] = doi
        # If OA path failed and scihub enabled, try scihub explicitly
        if allow_scihub and result.get("status") in ("not_available", "metadata_only"):
            scihub_result = _try_scihub(doi, outdir)
            if scihub_result:
                scihub_result["doi"] = doi
                return scihub_result
        return result
    except Exception as exc:
        if allow_scihub:
            scihub_result = _try_scihub(doi, outdir)
            if scihub_result:
                scihub_result["doi"] = doi
                return scihub_result
        return _metadata_only(
            outdir,
            _sanitize_filename(f"doi_{doi}"),
            {"doi": doi},
            f"https://doi.org/{doi}",
            status="not_available",
            error=str(exc),
        )


def download_by_pmid(
    pmid: str,
    outdir: Path,
    email: str = "",
    api_key: str = "",
    allow_scihub: bool = False,
) -> dict[str, Any]:
    """Resolve a PMID to DOI/PMCID and download full text."""
    record = _pmid_fetch_record(pmid)
    if not record:
        return _metadata_only(
            outdir,
            _sanitize_filename(f"pmid_{pmid}"),
            {"pmid": pmid},
            f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            status="not_available",
            error="pmid_not_found",
        )

    # If we have a DOI, prefer the scholar_search download path (richer OA discovery)
    if record.get("doi"):
        result = _process_doi(record["doi"], outdir, allow_scihub=allow_scihub)
        result["pmid"] = pmid
        result["pmcid"] = record.get("pmcid")
        return result

    # No DOI: try PMC directly
    pmcid = record.get("pmcid")
    stem = _sanitize_filename(
        f"{record.get('year') or 'na'}_{pmcid or pmid}_{record.get('title') or 'paper'}"
    )
    if pmcid:
        pdf_url = _pmc_pdf_url(pmcid)
        metadata = dict(record)
        metadata["pdf_url"] = pdf_url
        metadata["source"] = "PMC"
        if pdf_url:
            try:
                result = _download_direct_url(pdf_url, outdir, stem, metadata)
                result["pmid"] = pmid
                result["pmcid"] = pmcid
                return result
            except requests.exceptions.RequestException as exc:
                return _metadata_only(
                    outdir, stem, metadata, pdf_url, status="metadata_only", error=str(exc)
                )
        return _metadata_only(
            outdir, stem, metadata, f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/"
        )

    if allow_scihub and record.get("doi"):
        scihub_result = _try_scihub(record["doi"], outdir)
        if scihub_result:
            scihub_result["pmid"] = pmid
            scihub_result["pmcid"] = record.get("pmcid")
            return scihub_result
    return _metadata_only(
        outdir,
        stem,
        record,
        record.get("landing_url"),
        status="not_available",
        error="no_doi_or_pmcid",
    )


def _process_query(
    query: str,
    args: argparse.Namespace,
    outdir: Path,
    seen: set[str],
) -> list[dict[str, Any]]:
    """Process a topic query: search OpenAlex with type filter, then download each."""
    papers = _search(
        query,
        limit=args.max_results,
        sort="relevance",
        year_range=f"{args.start_year}-{args.end_year}" if args.start_year or args.end_year else None,
        oa_only=args.oa,
        exclude_types=args.exclude_types,
        include_types=args.include_types,
    )

    results: list[dict[str, Any]] = []
    for rank, paper in enumerate(papers, start=1):
        doi = paper.get("doi") or ""
        pmid = paper.get("pmid") or ""
        key = _canonical_key(provider="query", doi=doi, pmid=pmid, record_id=str(rank))
        if key in seen:
            results.append({
                "status": "skipped_duplicate",
                "query": query,
                "rank": rank,
                "doi": doi,
                "pmid": pmid,
                "title": paper.get("title", ""),
                "paper_class": paper.get("paper_class", "?"),
            })
            continue
        seen.add(key)

        if doi:
            item = _process_doi(doi, outdir, allow_scihub=args.scihub)
        elif pmid:
            item = download_by_pmid(
                pmid, outdir, email=args.email, api_key=args.api_key, allow_scihub=args.scihub
            )
        else:
            stem = _sanitize_filename(
                f"{paper.get('year') or 'na'}_{paper.get('title') or 'paper'}"
            )
            item = _metadata_only(
                outdir,
                stem,
                paper,
                paper.get("landing_url") or paper.get("oa_url"),
                status="not_available",
                error="no_doi_or_pmid",
            )

        item.update({
            "query": query,
            "rank": rank,
            "doi": doi,
            "pmid": pmid,
            "title": paper.get("title", ""),
            "paper_class": paper.get("paper_class", "?"),
            "type_confidence": paper.get("type_confidence", 0),
            "open_access": paper.get("open_access", False),
            "citations": paper.get("citations", 0),
        })
        results.append(item)
    return results


# --- Markdown summary table ------------------------------------------------


def _generate_summary_markdown(
    results: list[dict[str, Any]], manifest_path: Path, outdir: Path
) -> Path:
    """Generate a Markdown summary table grouped by status and paper class."""
    summary_path = manifest_path.with_name(manifest_path.stem.replace("manifest", "summary") + ".md")

    downloaded = [r for r in results if str(r.get("status", "")).startswith("downloaded")]
    metadata_only = [r for r in results if r.get("status") == "metadata_only"]
    not_available = [r for r in results if r.get("status") == "not_available"]
    cached = [r for r in results if r.get("status") == "cached"]
    errors = [r for r in results if r.get("status") in ("error", "blocked_html", "invalid_pdf", "unknown")]
    skipped = [r for r in results if r.get("status", "").startswith("skipped")]

    experimental = [r for r in downloaded if r.get("paper_class") == "experimental"]
    non_experimental = [r for r in downloaded if r.get("paper_class") == "non_experimental"]

    lines = [
        f"# Literature Fulltext Download Summary",
        "",
        f"Generated: {datetime.now().isoformat(timespec='seconds')}",
        f"Output directory: `{outdir}`",
        "",
        "## Overview",
        "",
        f"| Category | Count |",
        f"|---|---|",
        f"| Total items | {len(results)} |",
        f"| Downloaded (PDF/HTML) | {len(downloaded)} |",
        f"|   - Experimental papers | {len(experimental)} |",
        f"|   - Non-experimental (reviews etc.) | {len(non_experimental)} |",
        f"| Cached (already downloaded) | {len(cached)} |",
        f"| Metadata only (no OA PDF) | {len(metadata_only)} |",
        f"| Not available | {len(not_available)} |",
        f"| Errors / blocked | {len(errors)} |",
        f"| Skipped duplicates | {len(skipped)} |",
        "",
        "## Downloaded Experimental Papers",
        "",
    ]

    if experimental:
        lines.append("| # | Title | Year | DOI | Citations | File |")
        lines.append("|---|---|---|---|---|---|")
        for i, r in enumerate(experimental, 1):
            title = (r.get("title") or "")[:60]
            doi = r.get("doi") or ""
            cites = r.get("citations", 0)
            file = Path(r.get("file") or "").name if r.get("file") else ""
            lines.append(f"| {i} | {title} | {r.get('year','')} | {doi} | {cites} | {file} |")
    else:
        lines.append("_No experimental papers downloaded._")

    lines.extend(["", "## Downloaded Non-Experimental Papers (reviews etc.)", ""])
    if non_experimental:
        lines.append("| # | Title | Year | DOI | File |")
        lines.append("|---|---|---|---|---|")
        for i, r in enumerate(non_experimental, 1):
            title = (r.get("title") or "")[:60]
            doi = r.get("doi") or ""
            file = Path(r.get("file") or "").name if r.get("file") else ""
            lines.append(f"| {i} | {title} | {r.get('year','')} | {doi} | {file} |")
    else:
        lines.append("_None._")

    lines.extend(["", "## Failed / Not Available", ""])
    failed = metadata_only + not_available + errors
    if failed:
        lines.append("| # | Title | DOI/PMID | Status | Reason |")
        lines.append("|---|---|---|---|---|")
        for i, r in enumerate(failed, 1):
            title = (r.get("title") or r.get("input") or "")[:50]
            ident = r.get("doi") or r.get("pmid") or r.get("input") or ""
            status = r.get("status", "")
            reason = (r.get("error") or "")[:60]
            lines.append(f"| {i} | {title} | {ident} | {status} | {reason} |")
    else:
        lines.append("_None._")

    lines.append("")
    summary_path.write_text("\n".join(lines), encoding="utf-8")
    return summary_path


# --- CLI -------------------------------------------------------------------


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Batch DOI/PMID/query full-text retrieval with type filtering"
    )
    parser.add_argument("--doi", action="append", help="DOI to download; can be repeated")
    parser.add_argument("--doi-file", help="UTF-8 text file containing one DOI per line")
    parser.add_argument("--pmid", action="append", help="PMID to resolve and download; can be repeated")
    parser.add_argument("--pmid-file", help="UTF-8 text file containing one PMID per line")
    parser.add_argument("--query", action="append", help="Topic query (OpenAlex search); can be repeated")
    parser.add_argument("--query-file", help="UTF-8 text file containing one query per line")
    parser.add_argument("--max-results", type=int, default=10, help="Max results per query")
    parser.add_argument("--start-year", type=int, default=None)
    parser.add_argument("--end-year", type=int, default=None)
    parser.add_argument("--oa", action="store_true", help="Open-access results only (faster, higher download rate)")
    parser.add_argument(
        "--exclude-types",
        default="review,meta-analysis",
        help="Comma-separated OpenAlex types to exclude (default: review,meta-analysis)",
    )
    parser.add_argument(
        "--include-types",
        default=None,
        help="Comma-separated OpenAlex types to include (overrides exclude)",
    )
    parser.add_argument("--outdir", default=os.getcwd())
    parser.add_argument("--prefix", default="batch_fulltext")
    parser.add_argument(
        "--max-workers",
        type=int,
        default=_MAX_WORKERS_DEFAULT,
        help=f"Max parallel download threads (default {_MAX_WORKERS_DEFAULT})",
    )
    parser.add_argument(
        "--scihub",
        action="store_true",
        help="Enable Sci-Hub fallback (disabled by default for compliance)",
    )
    parser.add_argument(
        "--legal-only",
        action="store_true",
        help="Alias: force --scihub=False (OA/PMC/publisher only)",
    )
    parser.add_argument("--api-key", default=os.getenv("NCBI_API_KEY", ""))
    parser.add_argument("--email", default=os.getenv("NCBI_EMAIL", "biomni@phylo.com"))
    parser.add_argument("--tool", default="phylo_literature_fulltext_batch")
    parser.add_argument("--timeout", type=int, default=30)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    allow_scihub = bool(args.scihub) and not bool(args.legal_only)

    dois = _read_lines(args.doi, args.doi_file)
    pmids = _read_lines(args.pmid, args.pmid_file)
    queries = _read_lines(args.query, args.query_file)
    if not dois and not pmids and not queries:
        raise SystemExit("Provide at least one DOI, PMID, or query")

    outdir = Path(args.outdir).resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    manifest_path = outdir / f"{args.prefix}_manifest_{timestamp}.json"
    results: list[dict[str, Any]] = []
    seen: set[str] = set()

    max_workers = max(1, args.max_workers)

    # --- DOIs ---
    if dois:
        doi_outdir = outdir / "doi"
        remaining_dois: list[str] = []
        for doi in dois:
            key = _canonical_key(provider="doi", doi=doi)
            if key in seen:
                continue
            seen.add(key)
            remaining_dois.append(doi)

        def _process_doi_wrapper(d: str) -> dict[str, Any]:
            if _check_cache(d, doi_outdir):
                return {"source_type": "doi", "input": d, "provider": "doi", "status": "cached"}
            item = _process_doi(d, doi_outdir, allow_scihub=allow_scihub)
            if str(item.get("status", "")).startswith("downloaded"):
                _mark_cached(d)
            item.update({"source_type": "doi", "input": d, "provider": "doi"})
            return item

        with ThreadPoolExecutor(max_workers=min(max_workers, len(remaining_dois) or 1)) as pool:
            fut_map = {pool.submit(_process_doi_wrapper, d): d for d in remaining_dois}
            for fut in as_completed(fut_map):
                try:
                    results.append(fut.result())
                except Exception as exc:
                    d = fut_map[fut]
                    results.append({
                        "source_type": "doi", "input": d, "provider": "doi",
                        "status": "error", "error": str(exc),
                    })

    # --- PMIDs ---
    if pmids:
        pmid_outdir = outdir / "pmid"
        remaining_pmids: list[str] = []
        for pmid in pmids:
            key = _canonical_key(provider="pmid", pmid=pmid)
            if key in seen:
                continue
            seen.add(key)
            remaining_pmids.append(pmid)

        def _pmid_wrapper(p: str) -> dict[str, Any]:
            if _check_cache(p, pmid_outdir):
                return {"source_type": "pmid", "input": p, "provider": "pmid", "status": "cached"}
            item = download_by_pmid(
                p, pmid_outdir, email=args.email, api_key=args.api_key, allow_scihub=allow_scihub
            )
            if str(item.get("status", "")).startswith("downloaded"):
                _mark_cached(p)
            item.update({"source_type": "pmid", "input": p, "provider": "pmid"})
            return item

        with ThreadPoolExecutor(max_workers=min(max_workers, len(remaining_pmids) or 1)) as pool:
            fut_map = {pool.submit(_pmid_wrapper, p): p for p in remaining_pmids}
            for fut in as_completed(fut_map):
                try:
                    results.append(fut.result())
                except Exception as exc:
                    p = fut_map[fut]
                    results.append({
                        "source_type": "pmid", "input": p, "provider": "pmid",
                        "status": "error", "error": str(exc),
                    })

    # --- Queries (sequential; each query's results are downloaded in parallel via _process_doi) ---
    for query in queries:
        try:
            query_results = _process_query(query, args, outdir / "query", seen)
            for item in query_results:
                item.update({"source_type": "query", "input": query})
            results.extend(query_results)
        except Exception as exc:
            results.append({
                "source_type": "query",
                "input": query,
                "status": "query_failed",
                "error": str(exc),
            })

    # --- Manifest ---
    downloaded_count = sum(1 for r in results if str(r.get("status", "")).startswith("downloaded"))
    experimental_count = sum(1 for r in results if r.get("paper_class") == "experimental" and str(r.get("status", "")).startswith("downloaded"))
    manifest = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "outdir": str(outdir),
        "counts": {
            "total": len(results),
            "downloaded": downloaded_count,
            "experimental_downloaded": experimental_count,
            "cached": sum(1 for r in results if r.get("status") == "cached"),
            "metadata_only": sum(1 for r in results if r.get("status") == "metadata_only"),
            "not_available": sum(1 for r in results if r.get("status") == "not_available"),
            "errors": sum(1 for r in results if r.get("status") in ("error", "blocked_html", "invalid_pdf", "unknown")),
        },
        "config": {
            "max_results": args.max_results,
            "start_year": args.start_year,
            "end_year": args.end_year,
            "oa_only": bool(args.oa),
            "exclude_types": args.exclude_types,
            "include_types": args.include_types,
            "max_workers": max_workers,
            "scihub_enabled": allow_scihub,
        },
        "results": results,
    }
    _write_json(manifest_path, manifest)

    # --- Markdown summary ---
    summary_path = _generate_summary_markdown(results, manifest_path, outdir)

    print(json.dumps({
        "manifest": str(manifest_path),
        "summary": str(summary_path),
        "results": len(results),
        "downloaded": downloaded_count,
        "experimental_downloaded": experimental_count,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
