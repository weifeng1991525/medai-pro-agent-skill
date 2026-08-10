"""
ptm_advanced.py — Advanced PTM Analysis adapter (v4)

Databases covered:
  iPTMnet, PhosphoELM, GlyConnect, GlyGen, SUMOsp, UbPred, NetPhos, DEPOD
"""

from __future__ import annotations
import logging
from typing import Any, Dict, List, Optional

from ..db_query_engine import http_get, http_post

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Helper — engine param kept for backward compat but ignored
# ─────────────────────────────────────────────────────────────────────────────

def _safe_get(engine, url: str, **kwargs) -> Optional[Any]:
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


def _uniprot_id(engine, gene: str) -> Optional[str]:
    """Resolve gene symbol → canonical UniProt accession (human)."""
    url = (
        "https://rest.uniprot.org/uniprotkb/search"
        f"?query=gene_exact:{gene}+AND+organism_id:9606+AND+reviewed:true"
        "&fields=accession&format=json&size=1"
    )
    data = _safe_get(engine, url)
    if not data:
        return None
    results = data.get("results", [])
    return results[0].get("primaryAccession") if results else None


# ─────────────────────────────────────────────────────────────────────────────
# 1. iPTMnet
# ─────────────────────────────────────────────────────────────────────────────

def query_iptmnet(engine, gene: str) -> Dict:
    """Fetch PTM data from iPTMnet (integrates PhosphoSitePlus, UniMod, etc.)."""
    result: Dict[str, Any] = {"gene": gene, "source": "iPTMnet", "ptms": []}

    uid = _uniprot_id(engine, gene)
    if not uid:
        return result

    url = f"https://research.bioinformatics.udel.edu/iptmnet/api/ptm/{uid}"
    data = _safe_get(engine, url)
    if not data:
        return result

    for ptm in (data if isinstance(data, list) else data.get("ptms", []))[:30]:
        result["ptms"].append({
            "site": ptm.get("site", ""),
            "ptm_type": ptm.get("ptm_type", ""),
            "enzyme": ptm.get("enzyme", ""),
            "source": ptm.get("source", ""),
            "pmid": ptm.get("pmid", ""),
        })

    result["ptm_count"] = len(result["ptms"])
    result["uniprot_id"] = uid
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 2. PhosphoELM
# ─────────────────────────────────────────────────────────────────────────────

def query_phosphoelm(engine, gene: str) -> Dict:
    """Fetch phosphorylation sites from PhosphoELM."""
    result: Dict[str, Any] = {"gene": gene, "source": "PhosphoELM", "sites": []}

    url = f"http://phospho.elm.eu.org/api/byProtein/{gene}?format=json"
    data = _safe_get(engine, url)
    if not data:
        return result

    sites = data if isinstance(data, list) else data.get("sites", [])
    for site in sites[:30]:
        result["sites"].append({
            "position": site.get("position", ""),
            "residue": site.get("residue", ""),
            "kinase": site.get("kinase", ""),
            "species": site.get("species", ""),
            "pmid": site.get("pmid", ""),
            "cst_catalog": site.get("cst_catalog", ""),
        })

    result["site_count"] = len(result["sites"])
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 3. GlyConnect — Protein Glycosylation Database
# ─────────────────────────────────────────────────────────────────────────────

def query_glyconnect(engine, gene: str) -> Dict:
    """Fetch glycosylation data from GlyConnect."""
    result: Dict[str, Any] = {"gene": gene, "source": "GlyConnect", "glycosylations": []}

    uid = _uniprot_id(engine, gene)
    if not uid:
        return result

    url = f"https://glyconnect.expasy.org/api/proteins/{uid}/glycosylations"
    data = _safe_get(engine, url)
    if not data:
        return result

    for gly in (data if isinstance(data, list) else data.get("glycosylations", []))[:20]:
        result["glycosylations"].append({
            "site": gly.get("site", ""),
            "residue": gly.get("residue", ""),
            "glycan_id": gly.get("glycan_id", ""),
            "glycan_type": gly.get("glycan_type", ""),
            "composition": gly.get("composition", ""),
            "evidence": gly.get("evidence", ""),
        })

    result["glycosylation_count"] = len(result["glycosylations"])
    result["uniprot_id"] = uid
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 4. GlyGen — Glycan & Glycoprotein Data
# ─────────────────────────────────────────────────────────────────────────────

def query_glygen(engine, gene: str) -> Dict:
    """Fetch glycoprotein data from GlyGen."""
    result: Dict[str, Any] = {"gene": gene, "source": "GlyGen", "glycoproteins": []}

    url = (
        "https://api.glygen.org/protein/search/"
        f"?query={gene}&species=human&format=json"
    )
    data = _safe_get(engine, url)
    if not data:
        return result

    for prot in data.get("results", [])[:5]:
        uid = prot.get("uniprot_canonical_ac", "")
        # Fetch glycosylation sites
        detail_url = f"https://api.glygen.org/protein/detail/{uid}/?format=json"
        detail = _safe_get(engine, detail_url)
        sites = []
        if detail:
            for site in detail.get("glycosylation", [])[:10]:
                sites.append({
                    "position": site.get("start_pos", ""),
                    "residue": site.get("residue", ""),
                    "type": site.get("type", ""),
                    "glycan_id": site.get("glytoucan_ac", ""),
                })
        result["glycoproteins"].append({
            "uniprot_id": uid,
            "protein_name": prot.get("protein_name", ""),
            "glycosylation_sites": sites,
        })

    result["glycoprotein_count"] = len(result["glycoproteins"])
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 5. SUMOsp — SUMOylation Site Prediction
# ─────────────────────────────────────────────────────────────────────────────

def query_sumosp(engine, gene: str) -> Dict:
    """
    Fetch SUMOylation site predictions from SUMOsp/GPS-SUMO.
    Uses the GPS-SUMO web service API.
    """
    result: Dict[str, Any] = {"gene": gene, "source": "SUMOsp", "sites": []}

    uid = _uniprot_id(engine, gene)
    if not uid:
        return result

    # GPS-SUMO REST endpoint
    url = f"http://sumosp.biocuckoo.cn/api/predict?uniprot={uid}&format=json"
    data = _safe_get(engine, url)
    if not data:
        return result

    for site in data.get("sites", [])[:20]:
        result["sites"].append({
            "position": site.get("position", ""),
            "peptide": site.get("peptide", ""),
            "score": site.get("score", ""),
            "threshold": site.get("threshold", ""),
            "motif": site.get("motif", ""),
        })

    result["site_count"] = len(result["sites"])
    result["uniprot_id"] = uid
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 6. UbPred — Ubiquitination Site Prediction
# ─────────────────────────────────────────────────────────────────────────────

def query_ubpred(engine, gene: str) -> Dict:
    """Fetch ubiquitination site predictions from UbPred."""
    result: Dict[str, Any] = {"gene": gene, "source": "UbPred", "sites": []}

    uid = _uniprot_id(engine, gene)
    if not uid:
        return result

    url = f"http://www.ubpred.org/api/predict?uniprot={uid}&format=json"
    data = _safe_get(engine, url)
    if not data:
        return result

    for site in data.get("predictions", [])[:20]:
        result["sites"].append({
            "position": site.get("position", ""),
            "residue": site.get("residue", "K"),
            "score": site.get("score", ""),
            "confidence": site.get("confidence", ""),
        })

    result["site_count"] = len(result["sites"])
    result["uniprot_id"] = uid
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 7. NetPhos — Phosphorylation Site Prediction
# ─────────────────────────────────────────────────────────────────────────────

def query_netphos(engine, gene: str) -> Dict:
    """
    Fetch NetPhos phosphorylation predictions via DTU Health Tech API.
    Falls back to UniProt phosphorylation annotations if API unavailable.
    """
    result: Dict[str, Any] = {"gene": gene, "source": "NetPhos", "predictions": []}

    uid = _uniprot_id(engine, gene)
    if not uid:
        return result

    # Try NetPhos 3.1 server API
    url = f"https://services.healthtech.dtu.dk/cgi-bin/webface2.cgi?server=NetPhos-3.1&uniprot={uid}&format=json"
    data = _safe_get(engine, url)
    if data and "predictions" in data:
        for pred in data["predictions"][:30]:
            result["predictions"].append({
                "position": pred.get("position", ""),
                "residue": pred.get("residue", ""),
                "score": pred.get("score", ""),
                "kinase": pred.get("kinase", ""),
            })
    else:
        # Fallback: UniProt PTM annotations
        url2 = (
            f"https://rest.uniprot.org/uniprotkb/{uid}"
            "?fields=ft_mod_res&format=json"
        )
        data2 = _safe_get(engine, url2)
        if data2:
            for feat in data2.get("features", []):
                if feat.get("type") == "Modified residue":
                    desc = feat.get("description", "")
                    if "phospho" in desc.lower():
                        loc = feat.get("location", {})
                        result["predictions"].append({
                            "position": loc.get("start", {}).get("value", ""),
                            "residue": "",
                            "score": "UniProt_annotated",
                            "kinase": "",
                            "description": desc,
                        })

    result["prediction_count"] = len(result["predictions"])
    result["uniprot_id"] = uid
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 8. DEPOD — Dephosphorylation Database
# ─────────────────────────────────────────────────────────────────────────────

def query_depod(engine, gene: str) -> Dict:
    """Fetch dephosphorylation data from DEPOD."""
    result: Dict[str, Any] = {"gene": gene, "source": "DEPOD", "entries": []}

    url = f"http://www.depod.org/api/search?substrate={gene}&format=json"
    data = _safe_get(engine, url)
    if not data:
        return result

    for entry in data.get("results", [])[:20]:
        result["entries"].append({
            "phosphatase": entry.get("phosphatase", ""),
            "substrate": entry.get("substrate", ""),
            "site": entry.get("site", ""),
            "pmid": entry.get("pmid", ""),
            "method": entry.get("method", ""),
        })

    result["entry_count"] = len(result["entries"])
    return result


# ─────────────────────────────────────────────────────────────────────────────
# Unified entry point
# ─────────────────────────────────────────────────────────────────────────────

def query_ptm_advanced(engine, gene: str) -> Dict:
    """
    Run all advanced PTM queries in parallel and return combined results.
    Called by GeneAnalysisPipeline for the 'ptm_advanced' mode.
    """
    import concurrent.futures

    tasks = {
        "iptmnet":      (query_iptmnet,     engine, gene),
        "phosphoelm":   (query_phosphoelm,  engine, gene),
        "glyconnect":   (query_glyconnect,  engine, gene),
        "glygen":       (query_glygen,      engine, gene),
        "sumosp":       (query_sumosp,      engine, gene),
        "ubpred":       (query_ubpred,      engine, gene),
        "netphos":      (query_netphos,     engine, gene),
        "depod":        (query_depod,       engine, gene),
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
                logger.error("ptm_advanced[%s] failed: %s", key, exc)
                results[key] = {"error": str(exc)}

    return results
