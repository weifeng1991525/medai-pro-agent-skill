"""
structure.py – Adapters for PDB (RCSB) and AlphaFold DB
"""
import logging
from typing import Dict, List, Optional
from ..db_query_engine import http_get, http_post, make_result

logger = logging.getLogger("adapter.structure")

PDB_SEARCH = "https://search.rcsb.org/rcsbsearch/v2/query"
PDB_DATA   = "https://data.rcsb.org/rest/v1/core"
PDB_FILES  = "https://files.rcsb.org/download"
AF_API     = "https://alphafold.ebi.ac.uk/api"
AF_FILES   = "https://alphafold.ebi.ac.uk/files"


# ── PDB ───────────────────────────────────────────────────────────────────────
def pdb_search_by_gene(gene_symbol: str, max_results: int = 10) -> Dict:
    """Search PDB for structures of a given gene."""
    query_body = {
        "query": {
            "type": "terminal",
            "service": "text",
            "parameters": {
                "attribute": "rcsb_gene_name.value",
                "operator": "exact_match",
                "value": gene_symbol,
            },
        },
        "return_type": "entry",
        "request_options": {
            "paginate": {"start": 0, "rows": max_results},
            "sort": [{"sort_by": "score", "direction": "descending"}],
        },
    }
    data = http_post(PDB_SEARCH, json_body=query_body,
                     headers={"Content-Type": "application/json"}, db_key="pdb")
    if not data:
        return make_result("pdb", gene_symbol, None, "error", "PDB search failed")

    hits = data.get("result_set", [])
    pdb_ids = [h.get("identifier", "") for h in hits if h.get("identifier")]

    structures = []
    for pid in pdb_ids[:max_results]:
        info = pdb_get_entry(pid)
        if info:
            structures.append(info)

    return make_result("pdb", gene_symbol, {
        "total_structures": data.get("total_count", len(pdb_ids)),
        "structures": structures,
    }, "ok")


def pdb_get_entry(pdb_id: str) -> Optional[Dict]:
    """Fetch PDB entry metadata."""
    data = http_get(f"{PDB_DATA}/entry/{pdb_id}", db_key="pdb")
    if not data:
        return None

    struct = data.get("struct", {})
    exptl = data.get("exptl", [{}])
    cell = data.get("cell", {})
    rcsb = data.get("rcsb_entry_info", {})

    return {
        "pdb_id": pdb_id,
        "title": struct.get("title", ""),
        "method": exptl[0].get("method", "") if exptl else "",
        "resolution": rcsb.get("resolution_combined", [None])[0] if rcsb.get("resolution_combined") else None,
        "deposition_date": data.get("rcsb_accession_info", {}).get("deposit_date", ""),
        "organism": rcsb.get("organism_taxonomy_count", ""),
        "polymer_entity_count": rcsb.get("polymer_entity_count", 0),
        "molecular_weight": rcsb.get("molecular_weight", None),
        "download_url": f"{PDB_FILES}/{pdb_id}.pdb",
    }


def pdb_download_url(pdb_id: str, fmt: str = "pdb") -> str:
    """Return download URL for a PDB structure."""
    return f"{PDB_FILES}/{pdb_id.upper()}.{fmt}"


# ── AlphaFold ─────────────────────────────────────────────────────────────────
def alphafold_get(uniprot_accession: str) -> Dict:
    """Fetch AlphaFold prediction metadata for a UniProt accession."""
    data = http_get(f"{AF_API}/prediction/{uniprot_accession}", db_key="alphafold")
    if not data:
        return make_result("alphafold", uniprot_accession, None, "error", "No AlphaFold prediction found")

    if isinstance(data, list) and data:
        entry = data[0]
    elif isinstance(data, dict):
        entry = data
    else:
        return make_result("alphafold", uniprot_accession, None, "not_found", "No prediction")

    parsed = {
        "uniprot_accession": uniprot_accession,
        "entry_id": entry.get("entryId", ""),
        "gene": entry.get("gene", ""),
        "organism": entry.get("organismScientificName", ""),
        "sequence_length": entry.get("sequenceLength", 0),
        "model_created_date": entry.get("modelCreatedDate", ""),
        "latest_version": entry.get("latestVersion", 4),
        "pdb_url": entry.get("pdbUrl", f"{AF_FILES}/AF-{uniprot_accession}-F1-model_v4.pdb"),
        "cif_url": entry.get("cifUrl", f"{AF_FILES}/AF-{uniprot_accession}-F1-model_v4.cif"),
        "pae_image_url": entry.get("paeImageUrl", ""),
        "confidence_note": "pLDDT > 90: very high; 70-90: high; 50-70: low; < 50: very low",
    }
    return make_result("alphafold", uniprot_accession, parsed, "ok")
