"""
orf_peptide.py — ORF & Peptide database adapter (v4)

Databases covered:
  NCBI ORF Finder, PeptideAtlas, IEDB, APD3, dbAMP, PepBDB, SAPdb, CAMP, ConoServer
"""

from __future__ import annotations
import re
import time
import logging
from typing import Any, Dict, List, Optional

from ..db_query_engine import http_get, http_post

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Helper — engine parameter kept for backward compat but ignored (uses http_get)
# ─────────────────────────────────────────────────────────────────────────────

def _safe_get(engine, url: str, **kwargs) -> Optional[Any]:
    """Use http_get directly (engine param ignored for backward compat)."""
    try:
        return http_get(url, **kwargs)
    except Exception as exc:
        logger.warning("GET %s failed: %s", url, exc)
        return None


def _safe_post(engine, url: str, **kwargs) -> Optional[Any]:
    try:
        return http_post(url, **kwargs)
    except Exception as exc:
        logger.warning("POST %s failed: %s", url, exc)
        return None


# ─────────────────────────────────────────────────────────────────────────────
# 1. NCBI ORF Finder  (via NCBI E-utilities + ORF Finder CGI)
# ─────────────────────────────────────────────────────────────────────────────

def query_ncbi_orf(engine, gene: str) -> Dict:
    """
    Retrieve ORF information for a gene via NCBI.
    Uses E-utilities to fetch the mRNA sequence, then calls the ORF Finder API.
    """
    result: Dict[str, Any] = {"gene": gene, "source": "NCBI_ORF_Finder", "orfs": []}

    # Step 1: fetch RefSeq mRNA accession
    esearch_url = (
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
        f"?db=nuccore&term={gene}[Gene+Name]+AND+Homo+sapiens[Organism]"
        "+AND+mRNA[Filter]&retmax=1&retmode=json"
    )
    data = _safe_get(engine, esearch_url)
    if not data:
        return result

    ids = data.get("esearchresult", {}).get("idlist", [])
    if not ids:
        return result

    nuc_id = ids[0]

    # Step 2: fetch FASTA sequence
    efetch_url = (
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
        f"?db=nuccore&id={nuc_id}&rettype=fasta&retmode=text"
    )
    fasta_text = _safe_get(engine, efetch_url, return_text=True)
    if not fasta_text:
        return result

    lines = fasta_text.strip().split("\n")
    header = lines[0] if lines else ""
    seq = "".join(lines[1:]).upper()

    result["accession"] = nuc_id
    result["header"] = header
    result["sequence_length"] = len(seq)

    # Step 3: simple in-process ORF detection (ATG … stop codon)
    stop_codons = {"TAA", "TAG", "TGA"}
    orfs = []
    for frame in range(3):
        i = frame
        while i + 3 <= len(seq):
            codon = seq[i:i+3]
            if codon == "ATG":
                # scan for stop
                j = i + 3
                while j + 3 <= len(seq):
                    sc = seq[j:j+3]
                    if sc in stop_codons:
                        orf_len = j + 3 - i
                        if orf_len >= 100:  # ≥100 nt = ≥33 aa
                            orfs.append({
                                "frame": frame + 1,
                                "start": i + 1,
                                "end": j + 3,
                                "length_nt": orf_len,
                                "length_aa": (orf_len - 3) // 3,
                                "sequence": seq[i:j+3],
                            })
                        break
                    j += 3
            i += 3

    # Sort by length descending, keep top 10
    orfs.sort(key=lambda x: x["length_nt"], reverse=True)
    result["orfs"] = orfs[:10]
    result["orf_count"] = len(orfs)
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 2. PeptideAtlas
# ─────────────────────────────────────────────────────────────────────────────

def query_peptide_atlas(engine, gene: str) -> Dict:
    """Query PeptideAtlas REST API for detected peptides of a gene."""
    result: Dict[str, Any] = {"gene": gene, "source": "PeptideAtlas", "peptides": []}

    url = (
        "https://peptideatlas.org/api/peptideatlas/1.0/GetProteins"
        f"?gene_name={gene}&organism_name=Human&format=json"
    )
    data = _safe_get(engine, url)
    if not data:
        return result

    proteins = data.get("proteins", [])
    for prot in proteins[:5]:
        entry = {
            "protein_accession": prot.get("protein_accession", ""),
            "protein_name": prot.get("protein_name", ""),
            "n_observations": prot.get("n_observations", 0),
            "n_distinct_peptides": prot.get("n_distinct_peptides", 0),
            "presence_level": prot.get("presence_level", ""),
        }
        result["peptides"].append(entry)

    result["protein_count"] = len(proteins)
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 3. IEDB — Immune Epitope Database
# ─────────────────────────────────────────────────────────────────────────────

def query_iedb(engine, gene: str) -> Dict:
    """Query IEDB for T-cell and B-cell epitopes associated with a gene."""
    result: Dict[str, Any] = {"gene": gene, "source": "IEDB", "epitopes": []}

    url = (
        "https://query.iedb.org/tcell_search"
        f"?antigen_name={gene}&host_organism_name=Homo+sapiens"
        "&format=json&rows=20"
    )
    data = _safe_get(engine, url)
    if not data:
        # Fallback: B-cell endpoint
        url2 = (
            "https://query.iedb.org/bcell_search"
            f"?antigen_name={gene}&host_organism_name=Homo+sapiens"
            "&format=json&rows=20"
        )
        data = _safe_get(engine, url2)

    if not data:
        return result

    epitopes_raw = data.get("results", data.get("epitopes", []))
    for ep in epitopes_raw[:20]:
        result["epitopes"].append({
            "epitope_id": ep.get("epitope_id", ep.get("id", "")),
            "linear_sequence": ep.get("linear_sequence", ep.get("sequence", "")),
            "mhc_allele": ep.get("mhc_allele", ""),
            "assay_type": ep.get("assay_type", ""),
            "response": ep.get("qualitative_measure", ""),
        })

    result["epitope_count"] = len(result["epitopes"])
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 4. APD3 — Antimicrobial Peptide Database
# ─────────────────────────────────────────────────────────────────────────────

def query_apd3(engine, gene: str) -> Dict:
    """
    Query APD3 for antimicrobial peptides related to a gene/protein name.
    APD3 does not have a formal REST API; we use the search CGI endpoint.
    """
    result: Dict[str, Any] = {"gene": gene, "source": "APD3", "peptides": []}

    url = f"https://aps.unmc.edu/AP/main.php?query={gene}&action=search"
    text = _safe_get(engine, url, return_text=True)
    if not text:
        return result

    # Parse simple table rows from HTML
    rows = re.findall(r"APD\d+.*?(?=APD\d+|$)", text, re.DOTALL)
    for row in rows[:10]:
        apd_id = re.search(r"(APD\d+)", row)
        name = re.search(r"Name[:\s]+([^\n<]+)", row)
        seq = re.search(r"Sequence[:\s]+([A-Z]{4,})", row)
        result["peptides"].append({
            "apd_id": apd_id.group(1) if apd_id else "",
            "name": name.group(1).strip() if name else "",
            "sequence": seq.group(1) if seq else "",
        })

    result["peptide_count"] = len(result["peptides"])
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 5. dbAMP — Database of Antimicrobial Peptides
# ─────────────────────────────────────────────────────────────────────────────

def query_dbamp(engine, gene: str) -> Dict:
    """Query dbAMP for antimicrobial peptides."""
    result: Dict[str, Any] = {"gene": gene, "source": "dbAMP", "peptides": []}

    url = f"https://dbamp.cmdm.tw/api/search?query={gene}&format=json"
    data = _safe_get(engine, url)
    if not data:
        return result

    entries = data.get("data", data.get("results", []))
    for entry in entries[:15]:
        result["peptides"].append({
            "dbamp_id": entry.get("dbamp_id", entry.get("id", "")),
            "name": entry.get("name", ""),
            "sequence": entry.get("sequence", ""),
            "activity": entry.get("activity", ""),
            "organism": entry.get("organism", ""),
            "length": entry.get("length", 0),
        })

    result["peptide_count"] = len(result["peptides"])
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 6. PepBDB — Peptide–Protein Binding Database
# ─────────────────────────────────────────────────────────────────────────────

def query_pepbdb(engine, gene: str) -> Dict:
    """Query PepBDB for peptide–protein binding data."""
    result: Dict[str, Any] = {"gene": gene, "source": "PepBDB", "entries": []}

    url = f"http://huanglab.phys.hust.edu.cn/pepbdb/db/search?query={gene}&format=json"
    data = _safe_get(engine, url)
    if not data:
        return result

    entries = data.get("results", [])
    for e in entries[:10]:
        result["entries"].append({
            "pdb_id": e.get("pdb_id", ""),
            "receptor_chain": e.get("receptor_chain", ""),
            "peptide_chain": e.get("peptide_chain", ""),
            "peptide_length": e.get("peptide_length", 0),
            "resolution": e.get("resolution", ""),
        })

    result["entry_count"] = len(result["entries"])
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 7. SAPdb — Short Antimicrobial Peptides Database
# ─────────────────────────────────────────────────────────────────────────────

def query_sapdb(engine, gene: str) -> Dict:
    """Query SAPdb for short antimicrobial peptides."""
    result: Dict[str, Any] = {"gene": gene, "source": "SAPdb", "peptides": []}

    url = f"https://www.bicnirrh.res.in/sapdb/search.php?query={gene}&format=json"
    data = _safe_get(engine, url)
    if not data:
        return result

    entries = data.get("data", [])
    for e in entries[:10]:
        result["peptides"].append({
            "sap_id": e.get("id", ""),
            "sequence": e.get("sequence", ""),
            "length": e.get("length", 0),
            "activity": e.get("activity", ""),
            "mic": e.get("mic", ""),
        })

    result["peptide_count"] = len(result["peptides"])
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 8. CAMP — Collection of Anti-Microbial Peptides
# ─────────────────────────────────────────────────────────────────────────────

def query_camp(engine, gene: str) -> Dict:
    """Query CAMP (R3) for antimicrobial peptides."""
    result: Dict[str, Any] = {"gene": gene, "source": "CAMP", "peptides": []}

    url = f"http://www.camp3.bicnirrh.res.in/api/search?query={gene}&format=json"
    data = _safe_get(engine, url)
    if not data:
        return result

    entries = data.get("results", [])
    for e in entries[:10]:
        result["peptides"].append({
            "camp_id": e.get("camp_id", ""),
            "name": e.get("name", ""),
            "sequence": e.get("sequence", ""),
            "activity": e.get("activity", ""),
            "hemolytic": e.get("hemolytic", ""),
        })

    result["peptide_count"] = len(result["peptides"])
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 9. ConoServer — Conotoxin Database
# ─────────────────────────────────────────────────────────────────────────────

def query_conoserver(engine, gene: str) -> Dict:
    """Query ConoServer for conotoxin peptides."""
    result: Dict[str, Any] = {"gene": gene, "source": "ConoServer", "toxins": []}

    url = f"https://www.conoserver.org/api/search?query={gene}&format=json"
    data = _safe_get(engine, url)
    if not data:
        return result

    entries = data.get("results", [])
    for e in entries[:10]:
        result["toxins"].append({
            "cono_id": e.get("id", ""),
            "name": e.get("name", ""),
            "sequence": e.get("sequence", ""),
            "superfamily": e.get("superfamily", ""),
            "pharmacology": e.get("pharmacology", ""),
        })

    result["toxin_count"] = len(result["toxins"])
    return result


# ─────────────────────────────────────────────────────────────────────────────
# Unified entry point
# ─────────────────────────────────────────────────────────────────────────────

def query_orf_peptide(engine, gene: str) -> Dict:
    """
    Run all ORF/peptide queries in parallel and return combined results.
    Called by GeneAnalysisPipeline for the 'orf' and 'peptide' modes.
    """
    import concurrent.futures

    tasks = {
        "ncbi_orf":     (query_ncbi_orf,     engine, gene),
        "peptide_atlas":(query_peptide_atlas, engine, gene),
        "iedb":         (query_iedb,          engine, gene),
        "apd3":         (query_apd3,          engine, gene),
        "dbamp":        (query_dbamp,         engine, gene),
        "pepbdb":       (query_pepbdb,        engine, gene),
        "sapdb":        (query_sapdb,         engine, gene),
        "camp":         (query_camp,          engine, gene),
        "conoserver":   (query_conoserver,    engine, gene),
    }

    results: Dict[str, Any] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futures = {
            pool.submit(fn, *args): key
            for key, (fn, *args) in tasks.items()
        }
        for future in concurrent.futures.as_completed(futures):
            key = futures[future]
            try:
                results[key] = future.result()
            except Exception as exc:
                logger.error("orf_peptide[%s] failed: %s", key, exc)
                results[key] = {"error": str(exc)}

    return results
