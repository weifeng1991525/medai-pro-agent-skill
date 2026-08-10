"""
ptm_rnamod.py – Adapters for PTM (PhosphoSitePlus, dbPTM) and
                RNA modifications (RMBase, m6A-Atlas)
"""
import os
import logging
from typing import Dict, List, Optional
from ..db_query_engine import http_get, make_result

logger = logging.getLogger("adapter.ptm_rnamod")

DBPTM_BASE = "https://dbptm.mbc.nctu.edu.tw"
RMBASE_BASE = "https://rmbase.sysu.edu.cn/rmbase3"


# ── PhosphoSitePlus (local file based) ───────────────────────────────────────
PSP_DATASETS = {
    "phosphorylation": "Phosphorylation_site_dataset",
    "ubiquitination":  "Ubiquitination_site_dataset",
    "acetylation":     "Acetylation_site_dataset",
    "methylation":     "Methylation_site_dataset",
}

def phosphositeplus_get_ptm(gene_symbol: str,
                              local_dir: Optional[str] = None,
                              ptm_types: Optional[List[str]] = None) -> Dict:
    """
    Get PTM sites from PhosphoSitePlus local dataset files.
    Download from: https://www.phosphosite.org/staticDownloads
    local_dir: directory containing the downloaded .gz files
    ptm_types: list of PTM types to include (default: all)
    """
    if ptm_types is None:
        ptm_types = list(PSP_DATASETS.keys())

    if not local_dir or not os.path.isdir(local_dir):
        return make_result("phosphositeplus", gene_symbol, {
            "note": "PhosphoSitePlus requires local dataset files (free academic registration)",
            "download_url": "https://www.phosphosite.org/staticDownloads",
            "files_needed": [f"{v}.gz" for v in PSP_DATASETS.values()],
            "usage": "Pass local_dir='/path/to/psp_downloads/'",
        }, "guidance")

    import gzip
    all_sites = []
    for ptm_type in ptm_types:
        fname = PSP_DATASETS.get(ptm_type)
        if not fname:
            continue
        # Try .gz and plain text
        for ext in [".gz", ""]:
            fpath = os.path.join(local_dir, fname + ext)
            if not os.path.exists(fpath):
                continue
            try:
                opener = gzip.open if ext == ".gz" else open
                with opener(fpath, "rt", encoding="utf-8", errors="ignore") as f:
                    # Skip header lines (start with #)
                    lines = [l for l in f if not l.startswith("#")]
                # Find header
                header = None
                data_lines = []
                for line in lines:
                    if header is None and "\t" in line:
                        header = line.strip().split("\t")
                    elif header:
                        data_lines.append(line.strip().split("\t"))

                if not header:
                    continue

                gene_col = next((i for i, h in enumerate(header)
                                  if h.upper() in ["GENE", "GENE_ID", "PROTEIN"]), None)
                org_col  = next((i for i, h in enumerate(header)
                                  if "ORGANISM" in h.upper()), None)
                site_col = next((i for i, h in enumerate(header)
                                  if "MOD_RSD" in h.upper() or "SITE" in h.upper()), None)
                cst_col  = next((i for i, h in enumerate(header)
                                  if "CST_CURATION" in h.upper()), None)

                for row in data_lines:
                    if len(row) <= max(filter(None, [gene_col, org_col, site_col])):
                        continue
                    gene = row[gene_col] if gene_col is not None else ""
                    org  = row[org_col]  if org_col  is not None else ""
                    if gene.upper() != gene_symbol.upper():
                        continue
                    if org and "human" not in org.lower():
                        continue
                    site = row[site_col] if site_col is not None else ""
                    cst  = row[cst_col]  if cst_col  is not None else ""
                    all_sites.append({
                        "gene": gene,
                        "ptm_type": ptm_type,
                        "site": site,
                        "cst_curated": cst == "X",
                    })
                break  # found file, stop trying extensions
            except Exception as e:
                logger.warning(f"PSP parse error for {fname}: {e}")

    # Deduplicate
    seen = set()
    unique_sites = []
    for s in all_sites:
        key = (s["ptm_type"], s["site"])
        if key not in seen:
            seen.add(key)
            unique_sites.append(s)

    return make_result("phosphositeplus", gene_symbol, {
        "gene": gene_symbol,
        "n_ptm_sites": len(unique_sites),
        "ptm_sites": unique_sites,
        "ptm_type_counts": {t: sum(1 for s in unique_sites if s["ptm_type"] == t)
                             for t in ptm_types},
    }, "ok")


# ── dbPTM ─────────────────────────────────────────────────────────────────────
def dbptm_get_ptm(uniprot_accession: str) -> Dict:
    """Fetch PTM sites from dbPTM by UniProt accession."""
    url = f"{DBPTM_BASE}/api/search"
    params = {"protein": uniprot_accession, "format": "json"}
    data = http_get(url, params=params, db_key="default")

    if not data:
        # Try alternative endpoint
        url2 = f"https://dbptm.mbc.nctu.edu.tw/search_result.php"
        params2 = {"search_type": "protein", "query": uniprot_accession}
        data = http_get(url2, params=params2, db_key="default")

    if not data:
        return make_result("dbptm", uniprot_accession, {
            "note": "dbPTM API may require direct web access",
            "url": f"https://dbptm.mbc.nctu.edu.tw/?search_type=protein&query={uniprot_accession}",
            "download_url": "https://dbptm.mbc.nctu.edu.tw/download/experiment/Homo_sapiens.tgz",
        }, "guidance")

    sites = []
    records = data if isinstance(data, list) else data.get("data", [])
    for rec in records:
        sites.append({
            "position": rec.get("position", rec.get("site", "")),
            "residue": rec.get("residue", ""),
            "ptm_type": rec.get("modification", rec.get("type", "")),
            "evidence": rec.get("evidence", ""),
            "pubmed": rec.get("pubmed_id", ""),
        })

    return make_result("dbptm", uniprot_accession, {
        "uniprot": uniprot_accession,
        "n_sites": len(sites),
        "ptm_sites": sites,
    }, "ok")


# ── RMBase (RNA modifications) ────────────────────────────────────────────────
def rmbase_get_modifications(gene_symbol: str,
                               mod_types: Optional[List[str]] = None) -> Dict:
    """
    Get RNA modification sites from RMBase v3.
    mod_types: e.g. ['m6A', 'm5C', 'm1A', 'Pseudouridine']
    """
    if mod_types is None:
        mod_types = ["m6A", "m5C", "m1A", "Pseudouridine", "A-to-I", "m7G"]

    params = {
        "searchType": "gene",
        "species": "Homo_sapiens",
        "geneName": gene_symbol,
    }
    data = http_get(f"{RMBASE_BASE}/index.php", params=params, db_key="default")

    if not data or (isinstance(data, str) and len(data) < 100):
        return make_result("rmbase", gene_symbol, {
            "note": "RMBase web interface; for bulk data download visit rmbase.sysu.edu.cn",
            "url": f"https://rmbase.sysu.edu.cn/rmbase3/index.php?searchType=gene&species=Homo_sapiens&geneName={gene_symbol}",
            "mod_types_covered": mod_types,
            "best_practice": "Download species-specific files from RMBase download page for local analysis",
        }, "guidance")

    # Parse HTML response for modification data
    import re
    sites = []
    # Extract table data if present
    rows = re.findall(r'<tr[^>]*>(.*?)</tr>', str(data), re.DOTALL)
    for row in rows[1:]:  # skip header
        cells = re.findall(r'<td[^>]*>(.*?)</td>', row, re.DOTALL)
        cells = [re.sub(r'<[^>]+>', '', c).strip() for c in cells]
        if len(cells) >= 4:
            mod_type = cells[0] if cells else ""
            if not mod_types or any(m.lower() in mod_type.lower() for m in mod_types):
                sites.append({
                    "modification": mod_type,
                    "position": cells[1] if len(cells) > 1 else "",
                    "transcript": cells[2] if len(cells) > 2 else "",
                    "evidence": cells[3] if len(cells) > 3 else "",
                })

    return make_result("rmbase", gene_symbol, {
        "gene": gene_symbol,
        "n_sites": len(sites),
        "modification_sites": sites[:50],
        "mod_types_queried": mod_types,
    }, "ok" if sites else "partial")


# ── m6A-Atlas ─────────────────────────────────────────────────────────────────
def m6a_atlas_get(gene_symbol: str) -> Dict:
    """Get m6A modification sites from m6A-Atlas v2."""
    params = {"gene": gene_symbol, "species": "human"}
    data = http_get("https://m6a-atlas.sysu.edu.cn/search",
                    params=params, db_key="default")

    if not data or (isinstance(data, str) and "<html" in data.lower()):
        return make_result("m6a_atlas", gene_symbol, {
            "note": "m6A-Atlas web interface",
            "url": f"https://m6a-atlas.sysu.edu.cn/search?gene={gene_symbol}&species=human",
            "best_practice": "Filter by stoichiometry > 0.1 for high-confidence sites; cross-validate with SRAMP prediction",
            "sramp_url": "https://www.cuilab.cn/sramp",
        }, "guidance")

    return make_result("m6a_atlas", gene_symbol, {"raw": str(data)[:500]}, "partial")
