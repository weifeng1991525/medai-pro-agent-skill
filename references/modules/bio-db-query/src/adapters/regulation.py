"""
regulation.py – Adapters for JASPAR, ENCODE, promoter/TF binding analysis,
                miRNA (miRDB, miRTarBase, TargetScan, miRBase),
                methylation (UCSC CpG, ENCODE WGBS)
"""
import re
import io
import gzip
import logging
import urllib.request
from typing import Dict, List, Optional, Tuple
from ..db_query_engine import http_get, http_post, make_result

logger = logging.getLogger("adapter.regulation")

JASPAR_BASE  = "https://jaspar.elixir.no/api/v1"
ENCODE_BASE  = "https://www.encodeproject.org"
UCSC_BASE    = "https://api.genome.ucsc.edu"


# ── JASPAR ────────────────────────────────────────────────────────────────────
def jaspar_search_tf(tf_name: str) -> Dict:
    """Search JASPAR for a transcription factor's binding motif."""
    params = {
        "name": tf_name,
        "collection": "CORE",
        "species": 9606,
        "format": "json",
        "page_size": 5,
    }
    data = http_get(f"{JASPAR_BASE}/matrix/", params=params, db_key="jaspar")
    if not data:
        return make_result("jaspar", tf_name, None, "error", "JASPAR request failed")

    results = data.get("results", data if isinstance(data, list) else [])
    if not results:
        return make_result("jaspar", tf_name, None, "not_found", f"No motif for {tf_name}")

    motifs = []
    for m in results[:5]:
        motifs.append({
            "matrix_id": m.get("matrix_id", ""),
            "name": m.get("name", ""),
            "collection": m.get("collection", ""),
            "tf_class": m.get("class", []),
            "tf_family": m.get("family", []),
            "species": [s.get("name", "") for s in m.get("species", [])],
            "consensus": m.get("consensus", ""),
            "logo_url": f"https://jaspar.elixir.no/static/logos/all/svg/{m.get('matrix_id','')}.svg",
        })
    return make_result("jaspar", tf_name, {"motifs": motifs}, "ok")


def jaspar_get_matrix(matrix_id: str) -> Dict:
    """Fetch full PWM for a JASPAR matrix ID."""
    data = http_get(f"{JASPAR_BASE}/matrix/{matrix_id}/", db_key="jaspar")
    if not data:
        return make_result("jaspar_matrix", matrix_id, None, "error", "Not found")

    pfm = data.get("pfm", {})
    return make_result("jaspar_matrix", matrix_id, {
        "matrix_id": matrix_id,
        "name": data.get("name", ""),
        "pfm": pfm,  # {"A":[...], "C":[...], "G":[...], "T":[...]}
        "consensus": data.get("consensus", ""),
        "length": len(pfm.get("A", [])),
    }, "ok")


def scan_promoter_for_tf_sites(promoter_seq: str,
                                 tf_list: List[str],
                                 threshold: float = 0.8) -> Dict:
    """
    Scan a promoter sequence for TF binding sites using JASPAR PWMs.
    Uses Biopython motifs for local scanning (no external API call).
    threshold: relative score threshold (0-1), 0.8 = 80% of max score
    """
    try:
        from Bio import motifs as bio_motifs
        from Bio.Seq import Seq
    except ImportError:
        return make_result("promoter_scan", "local", None, "error",
                           "biopython not installed: pip install biopython")

    all_sites = {}
    for tf in tf_list:
        jaspar_result = jaspar_search_tf(tf)
        if jaspar_result["status"] != "ok":
            continue
        motif_list = jaspar_result["data"].get("motifs", [])
        if not motif_list:
            continue

        matrix_id = motif_list[0]["matrix_id"]
        matrix_result = jaspar_get_matrix(matrix_id)
        if matrix_result["status"] != "ok":
            continue

        pfm_data = matrix_result["data"]["pfm"]
        if not pfm_data:
            continue

        try:
            counts = {base: pfm_data[base] for base in "ACGT" if base in pfm_data}
            m = bio_motifs.Motif(counts=counts)
            m.pseudocounts = 0.5
            pssm = m.pssm
            seq_obj = Seq(promoter_seq.upper())
            sites = []
            for pos, score in pssm.search(seq_obj, threshold=threshold):
                sites.append({"position": pos, "score": round(score, 3)})
            if sites:
                all_sites[tf] = {"matrix_id": matrix_id, "sites": sites[:20]}
        except Exception as e:
            logger.warning(f"Motif scan failed for {tf}: {e}")

    return make_result("promoter_scan", "local", {
        "n_tfs_with_sites": len(all_sites),
        "tf_binding_sites": all_sites,
        "threshold": threshold,
        "promoter_length": len(promoter_seq),
    }, "ok")


# ── miRNA ─────────────────────────────────────────────────────────────────────
def mirdb_get_targets(gene_symbol: str,
                       score_threshold: int = 80,
                       local_file: Optional[str] = None) -> Dict:
    """
    Get miRNAs targeting a gene from miRDB v6.
    Uses local file if available (recommended for batch analysis).
    local_file: path to miRDB_v6.0_prediction_result.txt (unzipped)
    """
    if local_file and __import__("os").path.exists(local_file):
        results = []
        with open(local_file, "r") as f:
            for line in f:
                parts = line.strip().split("\t")
                if len(parts) >= 3:
                    mirna, gene, score = parts[0], parts[1], parts[2]
                    if gene.upper() == gene_symbol.upper() and int(score) >= score_threshold:
                        results.append({
                            "mirna": mirna,
                            "target_gene": gene,
                            "score": int(score),
                        })
        results.sort(key=lambda x: x["score"], reverse=True)
        return make_result("mirdb", gene_symbol, {
            "n_mirnas": len(results),
            "mirnas": results[:50],
            "score_threshold": score_threshold,
            "source": "local_file",
        }, "ok")

    # Fallback: web scraping not reliable; return guidance
    return make_result("mirdb", gene_symbol, {
        "note": "Download miRDB_v6.0_prediction_result.txt.gz from https://mirdb.org/download.html",
        "download_url": "https://mirdb.org/download/miRDB_v6.0_prediction_result.txt.gz",
        "usage": "Pass local_file='/path/to/miRDB_v6.0_prediction_result.txt' for batch analysis",
        "score_threshold": score_threshold,
    }, "guidance")


def mirtarbase_get_targets(gene_symbol: str,
                            local_file: Optional[str] = None,
                            evidence_filter: str = "Strong") -> Dict:
    """
    Get validated miRNA-target interactions from miRTarBase.
    evidence_filter: 'Strong' (CLIP-seq, Luciferase, Western) or 'All'
    """
    if local_file and __import__("os").path.exists(local_file):
        try:
            import pandas as pd
            df = pd.read_excel(local_file) if local_file.endswith(".xlsx") else pd.read_csv(local_file)
            # Standardize column names
            df.columns = [c.strip() for c in df.columns]
            target_col = next((c for c in df.columns if "target" in c.lower() and "gene" in c.lower()), None)
            mirna_col  = next((c for c in df.columns if "mirna" in c.lower()), None)
            support_col = next((c for c in df.columns if "support" in c.lower()), None)

            if target_col and mirna_col:
                mask = df[target_col].str.upper() == gene_symbol.upper()
                if evidence_filter == "Strong" and support_col:
                    mask &= df[support_col].str.contains("Strong", na=False)
                subset = df[mask]
                records = subset[[mirna_col, target_col]].drop_duplicates().to_dict("records")
                return make_result("mirtarbase", gene_symbol, {
                    "n_mirnas": len(records),
                    "validated_interactions": records[:50],
                    "evidence_filter": evidence_filter,
                    "source": "local_file",
                }, "ok")
        except Exception as e:
            logger.warning(f"miRTarBase local parse error: {e}")

    return make_result("mirtarbase", gene_symbol, {
        "note": "Download MTI file from https://mirtarbase.cuhk.edu.cn/",
        "download_url": "https://mirtarbase.cuhk.edu.cn/~miRTarBase/miRTarBase_2022/cache/download/miRTarBase_MTI.xlsx",
        "usage": "Pass local_file='/path/to/miRTarBase_MTI.xlsx'",
    }, "guidance")


# ── Methylation / CpG ─────────────────────────────────────────────────────────
def ucsc_get_cpg_islands(chrom: str, start: int, end: int) -> Dict:
    """Fetch CpG island annotations from UCSC for a genomic region."""
    params = {
        "genome": "hg38",
        "track": "cpgIslandExt",
        "chrom": chrom,
        "start": start,
        "end": end,
    }
    data = http_get(f"{UCSC_BASE}/getData/track", params=params, db_key="default")
    if not data:
        return make_result("ucsc_cpg", f"{chrom}:{start}-{end}", None, "error", "UCSC request failed")

    islands = data.get("cpgIslandExt", data.get("data", []))
    parsed = []
    for isl in (islands if isinstance(islands, list) else []):
        parsed.append({
            "chrom": isl.get("chrom", chrom),
            "start": isl.get("chromStart", isl.get("start", 0)),
            "end": isl.get("chromEnd", isl.get("end", 0)),
            "name": isl.get("name", ""),
            "cpg_count": isl.get("cpgNum", 0),
            "gc_content": isl.get("perGc", 0),
            "obs_exp_ratio": isl.get("obsExp", 0),
        })

    return make_result("ucsc_cpg", f"{chrom}:{start}-{end}", {
        "n_cpg_islands": len(parsed),
        "cpg_islands": parsed,
        "region": f"{chrom}:{start}-{end}",
    }, "ok")


def ucsc_get_sequence(chrom: str, start: int, end: int,
                       genome: str = "hg38") -> Dict:
    """Fetch genomic sequence from UCSC."""
    params = {"genome": genome, "chrom": chrom, "start": start, "end": end}
    data = http_get(f"{UCSC_BASE}/getData/sequence", params=params, db_key="default")
    if not data:
        return make_result("ucsc_seq", f"{chrom}:{start}-{end}", None, "error", "Failed")
    seq = data.get("dna", "") if isinstance(data, dict) else str(data)
    return make_result("ucsc_seq", f"{chrom}:{start}-{end}", {
        "sequence": seq.upper(),
        "length": len(seq),
        "region": f"{chrom}:{start}-{end}",
        "genome": genome,
    }, "ok")
