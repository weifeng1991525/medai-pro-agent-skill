"""
protein_advanced.py — Advanced Protein Analysis adapter (v4)

Databases covered:
  InterPro, PFAM, PROSITE, CATH/SCOP, ELM, DisProt, MobiDB,
  ProtaBank, ProteomicsDB, Human Protein Atlas (protein-level)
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
    if results:
        return results[0].get("primaryAccession")
    return None


# ─────────────────────────────────────────────────────────────────────────────
# 1. InterPro
# ─────────────────────────────────────────────────────────────────────────────

def query_interpro(engine, gene: str) -> Dict:
    """Fetch InterPro domain/family annotations for a gene."""
    result: Dict[str, Any] = {"gene": gene, "source": "InterPro", "entries": []}

    uid = _uniprot_id(engine, gene)
    if not uid:
        return result

    url = f"https://www.ebi.ac.uk/interpro/api/entry/all/protein/UniProt/{uid}/?format=json"
    data = _safe_get(engine, url)
    if not data:
        return result

    for item in data.get("results", [])[:20]:
        meta = item.get("metadata", {})
        result["entries"].append({
            "accession": meta.get("accession", ""),
            "name": meta.get("name", ""),
            "type": meta.get("type", ""),
            "source_database": meta.get("source_database", ""),
            "integrated": meta.get("integrated", ""),
        })

    result["entry_count"] = len(result["entries"])
    result["uniprot_id"] = uid
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 2. PFAM (via InterPro API)
# ─────────────────────────────────────────────────────────────────────────────

def query_pfam(engine, gene: str) -> Dict:
    """Fetch Pfam domain annotations via InterPro."""
    result: Dict[str, Any] = {"gene": gene, "source": "PFAM", "domains": []}

    uid = _uniprot_id(engine, gene)
    if not uid:
        return result

    url = (
        f"https://www.ebi.ac.uk/interpro/api/entry/pfam/protein/UniProt/{uid}/"
        "?format=json"
    )
    data = _safe_get(engine, url)
    if not data:
        return result

    for item in data.get("results", [])[:15]:
        meta = item.get("metadata", {})
        locations = item.get("proteins", [{}])[0].get("entry_protein_locations", [])
        frags = []
        for loc in locations:
            for frag in loc.get("fragments", []):
                frags.append({"start": frag.get("start"), "end": frag.get("end")})
        result["domains"].append({
            "pfam_id": meta.get("accession", ""),
            "name": meta.get("name", ""),
            "type": meta.get("type", ""),
            "locations": frags,
        })

    result["domain_count"] = len(result["domains"])
    result["uniprot_id"] = uid
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 3. PROSITE (via ExPASy)
# ─────────────────────────────────────────────────────────────────────────────

def query_prosite(engine, gene: str) -> Dict:
    """Fetch PROSITE pattern/profile annotations via UniProt cross-references."""
    result: Dict[str, Any] = {"gene": gene, "source": "PROSITE", "patterns": []}

    uid = _uniprot_id(engine, gene)
    if not uid:
        return result

    url = (
        f"https://rest.uniprot.org/uniprotkb/{uid}"
        "?fields=xref_prosite&format=json"
    )
    data = _safe_get(engine, url)
    if not data:
        return result

    xrefs = data.get("uniProtKBCrossReferences", [])
    for xref in xrefs:
        if xref.get("database") == "PROSITE":
            props = {p["key"]: p["value"] for p in xref.get("properties", [])}
            result["patterns"].append({
                "prosite_id": xref.get("id", ""),
                "entry_name": props.get("EntryName", ""),
                "match_status": props.get("MatchStatus", ""),
            })

    result["pattern_count"] = len(result["patterns"])
    result["uniprot_id"] = uid
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 4. CATH / SCOP (via CATH API)
# ─────────────────────────────────────────────────────────────────────────────

def query_cath_scop(engine, gene: str) -> Dict:
    """Fetch CATH structural classification for a gene's protein structures."""
    result: Dict[str, Any] = {"gene": gene, "source": "CATH_SCOP", "domains": []}

    uid = _uniprot_id(engine, gene)
    if not uid:
        return result

    url = f"https://www.cathdb.info/version/v4_3_0/api/rest/uniprot/{uid}/domain_summary"
    data = _safe_get(engine, url)
    if not data:
        return result

    for dom in data.get("data", [])[:15]:
        result["domains"].append({
            "cath_id": dom.get("cath_domain_id", ""),
            "pdb_id": dom.get("pdb_id", ""),
            "chain": dom.get("chain_id", ""),
            "superfamily": dom.get("superfamily_id", ""),
            "superfamily_name": dom.get("superfamily_name", ""),
            "class": dom.get("class_name", ""),
        })

    result["domain_count"] = len(result["domains"])
    result["uniprot_id"] = uid
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 5. ELM — Eukaryotic Linear Motif
# ─────────────────────────────────────────────────────────────────────────────

def query_elm(engine, gene: str) -> Dict:
    """Fetch ELM linear motif annotations for a protein."""
    result: Dict[str, Any] = {"gene": gene, "source": "ELM", "motifs": []}

    uid = _uniprot_id(engine, gene)
    if not uid:
        return result

    url = f"http://elm.eu.org/instances.json?q={uid}&taxon=Homo+sapiens"
    data = _safe_get(engine, url)
    if not data:
        return result

    instances = data if isinstance(data, list) else data.get("instances", [])
    for inst in instances[:20]:
        result["motifs"].append({
            "elm_id": inst.get("elm_identifier", inst.get("id", "")),
            "elm_name": inst.get("elm_name", ""),
            "start": inst.get("start", ""),
            "end": inst.get("end", ""),
            "sequence": inst.get("sequence", ""),
            "logic": inst.get("logic", ""),
        })

    result["motif_count"] = len(result["motifs"])
    result["uniprot_id"] = uid
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 6. DisProt — Intrinsically Disordered Proteins
# ─────────────────────────────────────────────────────────────────────────────

def query_disprot(engine, gene: str) -> Dict:
    """Fetch DisProt intrinsic disorder annotations."""
    result: Dict[str, Any] = {"gene": gene, "source": "DisProt", "regions": []}

    url = (
        "https://disprot.org/api/search"
        f"?query={gene}&organism=9606&format=json&page_size=5"
    )
    data = _safe_get(engine, url)
    if not data:
        return result

    for prot in data.get("data", [])[:5]:
        disprot_id = prot.get("disprot_id", "")
        for region in prot.get("disprot_consensus", {}).get("disorder", [])[:10]:
            result["regions"].append({
                "disprot_id": disprot_id,
                "start": region.get("start", ""),
                "end": region.get("end", ""),
                "length": region.get("end", 0) - region.get("start", 0) + 1,
                "type": region.get("type", "disorder"),
            })

    result["region_count"] = len(result["regions"])
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 7. MobiDB — Mobile/Disordered Protein Regions
# ─────────────────────────────────────────────────────────────────────────────

def query_mobidb(engine, gene: str) -> Dict:
    """Fetch MobiDB disorder/mobility annotations."""
    result: Dict[str, Any] = {"gene": gene, "source": "MobiDB", "features": []}

    uid = _uniprot_id(engine, gene)
    if not uid:
        return result

    url = f"https://mobidb.org/api/entry/{uid}"
    data = _safe_get(engine, url)
    if not data:
        return result

    features = data.get("mobidb_consensus", {}).get("disorder", {})
    for feat_type, regions in features.items():
        for reg in (regions if isinstance(regions, list) else [])[:10]:
            result["features"].append({
                "type": feat_type,
                "start": reg.get("start", ""),
                "end": reg.get("end", ""),
                "length": reg.get("end", 0) - reg.get("start", 0) + 1,
            })

    result["feature_count"] = len(result["features"])
    result["uniprot_id"] = uid
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 8. ProtaBank — Protein Stability Database
# ─────────────────────────────────────────────────────────────────────────────

def query_protabank(engine, gene: str) -> Dict:
    """Fetch ProtaBank thermodynamic stability data for a protein."""
    result: Dict[str, Any] = {"gene": gene, "source": "ProtaBank", "entries": []}

    url = f"https://protabank.org/api/search?protein={gene}&format=json"
    data = _safe_get(engine, url)
    if not data:
        return result

    for entry in data.get("results", [])[:10]:
        result["entries"].append({
            "protabank_id": entry.get("id", ""),
            "protein": entry.get("protein", ""),
            "mutation": entry.get("mutation", ""),
            "ddG": entry.get("ddG", ""),
            "dTm": entry.get("dTm", ""),
            "method": entry.get("method", ""),
            "pH": entry.get("pH", ""),
        })

    result["entry_count"] = len(result["entries"])
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 9. ProteomicsDB
# ─────────────────────────────────────────────────────────────────────────────

def query_proteomicsdb(engine, gene: str) -> Dict:
    """Fetch ProteomicsDB expression and peptide data."""
    result: Dict[str, Any] = {"gene": gene, "source": "ProteomicsDB", "tissues": []}

    # Search for protein
    search_url = (
        "https://www.proteomicsdb.org/proteomicsdb/logic/api/proteinexpression.xsodata"
        f"/InputParams(PROTEINFILTER='{gene}',MS_LEVEL=1,TISSUE_ID_SELECTION='',"
        "TISSUE_CATEGORY_SELECTION='tissue;fluid',SCOPE_SELECTION=1,"
        "GROUP_BY_TISSUE=1,CALCULATION_METHOD=0,EXP_ID=-1)/Results"
        "?$format=json&$top=20"
    )
    data = _safe_get(engine, search_url)
    if not data:
        return result

    for item in data.get("d", {}).get("results", [])[:20]:
        result["tissues"].append({
            "tissue": item.get("TISSUE_NAME", ""),
            "tissue_id": item.get("TISSUE_ID", ""),
            "normalized_intensity": item.get("NORMALIZED_INTENSITY", 0),
            "min_normalized_intensity": item.get("MIN_NORMALIZED_INTENSITY", 0),
            "max_normalized_intensity": item.get("MAX_NORMALIZED_INTENSITY", 0),
            "sample_count": item.get("SAMPLE_COUNT", 0),
        })

    result["tissue_count"] = len(result["tissues"])
    return result


# ─────────────────────────────────────────────────────────────────────────────
# 10. Human Protein Atlas (protein-level)
# ─────────────────────────────────────────────────────────────────────────────

def query_hpa_protein(engine, gene: str) -> Dict:
    """Fetch Human Protein Atlas protein expression and subcellular location."""
    result: Dict[str, Any] = {
        "gene": gene,
        "source": "Human_Protein_Atlas",
        "tissue_expression": [],
        "subcellular_locations": [],
    }

    url = f"https://www.proteinatlas.org/{gene}.json"
    data = _safe_get(engine, url)
    if not data:
        return result

    # Tissue expression
    for tissue in data.get("tissue", [])[:20]:
        result["tissue_expression"].append({
            "tissue": tissue.get("tissue", ""),
            "cell_type": tissue.get("cell_type", ""),
            "level": tissue.get("level", ""),
            "reliability": tissue.get("reliability", ""),
        })

    # Subcellular location
    for loc in data.get("subcellular_location", []):
        result["subcellular_locations"].append({
            "location": loc.get("location", ""),
            "reliability": loc.get("reliability", ""),
            "go_id": loc.get("go_id", ""),
        })

    result["tissue_count"] = len(result["tissue_expression"])
    result["location_count"] = len(result["subcellular_locations"])
    return result


# ─────────────────────────────────────────────────────────────────────────────
# Unified entry point
# ─────────────────────────────────────────────────────────────────────────────

def query_protein_advanced(engine, gene: str) -> Dict:
    """
    Run all advanced protein queries in parallel and return combined results.
    Called by GeneAnalysisPipeline for the 'protein' mode.
    """
    import concurrent.futures

    tasks = {
        "interpro":      (query_interpro,      engine, gene),
        "pfam":          (query_pfam,           engine, gene),
        "prosite":       (query_prosite,        engine, gene),
        "cath_scop":     (query_cath_scop,      engine, gene),
        "elm":           (query_elm,            engine, gene),
        "disprot":       (query_disprot,        engine, gene),
        "mobidb":        (query_mobidb,         engine, gene),
        "protabank":     (query_protabank,      engine, gene),
        "proteomicsdb":  (query_proteomicsdb,   engine, gene),
        "hpa_protein":   (query_hpa_protein,    engine, gene),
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
                logger.error("protein_advanced[%s] failed: %s", key, exc)
                results[key] = {"error": str(exc)}

    return results
