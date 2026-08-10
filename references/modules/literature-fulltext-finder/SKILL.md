---
name: literature-fulltext-finder
description: "检索学术文献元数据并快速下载开放获取全文 PDF。支持按主题/DOI/PMID 检索，按文章类型过滤（默认排除综述、优先实验类），并发快速下载合法 OA 全文。用于：文献全文下载、PDF下载、全文检索、DOI下载、PMID下载、OpenAlex、Unpaywall、PMC、开放获取、OA文献、实验类文献、排除综述、批量下载文献、fulltext、download PDF。触发词：文献全文下载、PDF下载、全文检索、DOI下载、PMID下载、开放获取、OA文献、实验类文献、排除综述、批量下载文献、fulltext、download PDF。"
---

# Literature Fulltext Finder

Use this skill for fast, compliance-first academic literature discovery and open-access full-text retrieval. It is appropriate when the user needs topic-based paper search, DOI/PMID lookup, abstract inspection, open-access full-text links, or batch download of available full text.

## Scope

- **Does**: search by topic/DOI/PMID, filter by article type (exclude reviews by default, prioritize experimental papers), download legally-available OA full-text PDF/HTML, output traceable manifests and summary tables.
- **Does NOT**: write literature reviews or synthesis (use the `literature-review` system skill instead), manage citations, generate DOCX reports, or download from CNKI (browser automation removed for Linux portability).

## Boundaries & Compliance

- Uses public scholarly metadata and legal access paths: OpenAlex, Unpaywall, PubMed/PMC, and publisher OA URLs.
- **Sci-Hub is disabled by default** for copyright compliance. Use `--scihub` to explicitly enable it as a last-resort fallback; users are responsible for verifying compliance with applicable copyright law in their jurisdiction.
- Download priority (compliance-first): (1) Unpaywall OA PDF, (2) PubMed Central (PMC) via PMCID, (3) publisher direct OA URL, (4) other OA copies, (5) Sci-Hub only if `--scihub` is set.

## Data Sources (all verified working on Phylo sandbox)

| Source | API | Use |
|---|---|---|
| OpenAlex | `api.openalex.org/works` | Metadata search, `type` field (article vs review), `open_access.is_oa` filter |
| Unpaywall | `api.unpaywall.org/v2/{doi}` | OA PDF URL location (requires real email) |
| PMC | `pmc.ncbi.nlm.nih.gov/articles/{pmcid}` | Legal HTML/PDF full text |
| NCBI E-utilities | `eutils.ncbi.nlm.nih.gov` | PMID → DOI/PMCID resolution |

## Article Type Filtering (key feature)

This skill prioritizes **experimental/original research papers** and excludes reviews by default — addressing the common need to download experimental literature rather than reviews when only a research direction is given.

- **OpenAlex `type` field** is the primary signal: `article`/`book-chapter`/`dataset`/`clinical-trial`/`preprint` are experimental; `review`/`editorial`/`letter`/`comment`/`erratum` are non-experimental.
- **Title-keyword fallback** when `type` is ambiguous: titles containing "systematic review", "meta-analysis", "review of", "overview of", "advances in", etc. are classified as reviews; titles with "we show", "n=", "p <", "in vivo", "knockout", "patients with" are classified as experimental.
- **Default**: `--exclude-types review,meta-analysis` (excludes reviews and meta-analyses).
- **Configurable**: `--include-types article,clinical-trial` or `--exclude-types review,editorial,letter,comment`.

## Quick Start

### Search by topic (excludes reviews by default)

```bash
python scripts/scholar_search.py search "sepsis macrophage pyroptosis" --limit 10 --oa
```

### Search with custom type filter

```bash
python scripts/scholar_search.py search "ferroptosis cancer" --limit 20 --exclude-types review,meta-analysis,editorial --years 2020-2025
```

### Deep lookup for one DOI

```bash
python scripts/scholar_search.py deep "10.1038/s41586-021-03819-2"
```

### Download open-access full text for one DOI

```bash
python scripts/scholar_search.py download "10.1038/s41419-018-0538-5" --outdir /workspace/downloads
```

### Batch download by DOI, PMID, and query (concurrent, with summary table)

```bash
python scripts/batch_fulltext.py \
  --doi "10.1038/s41419-018-0538-5" \
  --pmid "34641966" \
  --query "sepsis macrophage pyroptosis" \
  --query "ferroptosis cancer immunotherapy" \
  --max-results 10 \
  --exclude-types review,meta-analysis \
  --max-workers 4 \
  --outdir /workspace/batch_downloads
```

### Batch from files

```bash
python scripts/batch_fulltext.py \
  --doi-file dois.txt \
  --pmid-file pmids.txt \
  --query-file queries.txt \
  --max-workers 4 \
  --outdir /workspace/batch_downloads
```

### Legal/OA-only batch (no Sci-Hub, fastest OA triage)

```bash
python scripts/batch_fulltext.py \
  --query "diabetic nephropathy podocyte apoptosis" \
  --max-results 20 \
  --oa \
  --legal-only \
  --max-workers 4 \
  --outdir /workspace/downloads
```

## Speed and Validation Safeguards

1. **Concurrent candidate attempts**: single-DOI download tries all OA candidate URLs in parallel (up to 4 workers); the first valid PDF (`%PDF-` header + >50KB) wins, the rest are cancelled.
2. **Batch concurrency**: `--max-workers` (default 4) parallelizes across multiple DOIs/PMIDs.
3. **Search-stage OA pre-filter**: use `--oa` to narrow to papers with accessible full text before downloading, avoiding wasted time on paywalled papers.
4. **PDF validation**: a file is accepted as PDF only when it starts with `%PDF-` and exceeds 50KB. Cloudflare "just a moment", reCAPTCHA, PMC "preparing to download", and NCBI "object not found" pages are detected and rejected as failed downloads.
5. **Download cache**: same DOI/PMID is not re-downloaded across runs (in-memory + `.download_cache.json` on disk).
6. **Anti-bot handling**: for Wiley, Cell Press, and new PMC pages, if CLI download returns a JavaScript gate, the status is recorded in the manifest rather than retrying the same URL repeatedly.

## Outputs

For each download attempt:
- **PDF/HTML file**: `{outdir}/{year}_{doi}_{title}.pdf` (or `.html`)
- **Metadata sidecar**: `{outdir}/{stem}.json` (title, authors, year, DOI, OA status, source URL, paper class)

For batch runs:
- **JSON manifest**: `{outdir}/{prefix}_manifest_{timestamp}.json` — full status for every item (DOI, OA status, file path, paper class, blocked reason)
- **Markdown summary**: `{outdir}/{prefix}_summary_{timestamp}.md` — grouped table: downloaded experimental papers, downloaded non-experimental papers, failed/not-available items

## Main Commands

### `scripts/scholar_search.py`

Core literature retrieval entry point. Subcommands:

- `search`: topic search with OA filtering, year range, and article-type filtering
- `author`: author-centric lookup
- `doi`: exact DOI lookup
- `citations`: forward/backward citation expansion
- `deep`: enrich one paper with abstract and open-access full-text candidates
- `download`: download open-access PDF or HTML full text to a local directory

Key options:
- `--oa`: open-access only (recommended for download-focused tasks)
- `--years 2020-2025`: publication year filter
- `--exclude-types review,meta-analysis`: exclude these OpenAlex types (default)
- `--include-types article,clinical-trial`: include only these types (overrides exclude)
- `--json`: structured machine-readable output
- `--outdir <path>`: download destination
- `--scihub`: enable Sci-Hub fallback (disabled by default)
- `--legal-only`: force OA/PMC/publisher only (no Sci-Hub)

### `scripts/batch_fulltext.py`

Batch entry point for multiple DOIs, PMIDs, and queries. Capabilities:
- DOI batch deep lookup and full-text download
- PMID batch resolution through PubMed, DOI/PMC fallback, and download
- Topic query batch retrieval (OpenAlex with type filter) followed by per-article download
- Unified manifest + Markdown summary output

Key options:
- `--doi` / `--doi-file`: DOI inputs (repeatable flag or file)
- `--pmid` / `--pmid-file`: PMID inputs
- `--query` / `--query-file`: topic query inputs
- `--max-results <n>`: max results per query (default 10)
- `--start-year` / `--end-year`: year range
- `--oa`: OA results only
- `--exclude-types` / `--include-types`: article type filter
- `--max-workers <n>`: parallel download threads (default 4)
- `--scihub`: enable Sci-Hub fallback (disabled by default)
- `--legal-only`: OA/PMC/publisher only
- `--outdir <path>`: output directory
- `--prefix <name>`: manifest/summary filename prefix

## Recommended Workflow

### Fast Path (when user wants full-text PDFs quickly)

1. **Have DOIs**: use `batch_fulltext.py --doi ... --max-workers 4` → parallel download.
2. **Have PMIDs**: use `batch_fulltext.py --pmid ... --max-workers 4` → resolve + download.
3. **Only a research direction**: use `batch_fulltext.py --query "..." --max-results 20 --oa --exclude-types review,meta-analysis` → search OA experimental papers, then download.
4. **Single DOI**: use `scholar_search.py download <doi> --outdir ...` → concurrent OA candidate attempts.

### Detailed Path (when filtering content matters)

1. Run `search` with `--oa` and `--exclude-types review,meta-analysis` to narrow to OA experimental papers.
2. Run `deep` on promising DOIs to inspect abstract, citation count, landing page, and candidate PDF URL.
3. Run `download` to save the PDF or HTML full text.
4. Run `citations` to expand backward or forward from a key paper.
5. For synthesis with formal citations, pass the retrieved set to the `literature-review` system skill.

## Operational Notes

- `requests` and `curl` are required (both available on Phylo sandbox by default).
- Unpaywall requires a real email; the default `biomni@phylo.com` works. Override with `OPENALEX_MAILTO` env var.
- If a paper has a PMCID, PMC HTML is the fastest legal fallback when the publisher PDF is blocked or cookie-gated.
- For large workflows, prefer `--json` output and save results for downstream processing.
- All outputs (PDFs, manifests, summaries) are written under the requested `--outdir`.

## Example User Requests

- "全网查这个方向近五年的开放获取全文，并把 PDF 下载下来"
- "给我查这个 DOI 有没有全文 PDF"
- "按作者检索并把能下载的全文都列出来"
- "围绕这篇核心文献追踪引用链，再找可下载全文"
- "把这批 DOI 和 PMID 的全文尽可能都下载到本地"
- "查这个方向的实验类文献，不要综述，把能下载的 PDF 都下下来"
- "批量检索 PubMed，把能合法拿到的全文都下载下来"
- "find experimental papers on ferroptosis in cancer, download the OA PDFs, skip reviews"
