"""
immune_metabolic.py
===================
Adapters for immune infiltration, metabolomics, and pharmacogenomics:
  - TIMER2.0    : tumor immune estimation (6 immune cell types × 32 cancer types)
  - TISIDB      : tumor-immune system interaction
  - ImmPort     : immune-related gene annotation
  - HMDB v5     : human metabolite-gene associations
  - PharmGKB    : pharmacogenomics (drug-gene-variant)
  - TTD         : therapeutic target database
  - DrugBank    : drug-target interactions (open data)
  - OMIM        : gene-disease (Mendelian)
"""

import logging
from typing import Dict, List, Optional, Any

from ..db_query_engine import http_get, http_post, make_result

logger = logging.getLogger("adapter.immune_metabolic")

# ─────────────────────────────────────────────────────────────────────────────
# TIMER2.0  (http://timer.cistrome.org/)
# Tumor IMmune Estimation Resource
# ─────────────────────────────────────────────────────────────────────────────
TIMER2_BASE = "http://timer.cistrome.org"

TIMER2_CANCER_TYPES = [
    "ACC","BLCA","BRCA","CESC","CHOL","COAD","DLBC","ESCA","GBM",
    "HNSC","KICH","KIRC","KIRP","LAML","LGG","LIHC","LUAD","LUSC",
    "MESO","OV","PAAD","PCPG","PRAD","READ","SARC","SKCM","STAD",
    "TGCT","THCA","THYM","UCEC","UCS","UVM",
]

TIMER2_IMMUNE_CELLS = [
    "B_cell", "CD4_Tcell", "CD8_Tcell", "Neutrophil",
    "Macrophage", "Dendritic",
]


def timer2_immune_estimation(gene: str,
                              cancer_types: Optional[List[str]] = None) -> Dict:
    """
    Query TIMER2.0 for immune cell infiltration correlated with gene expression.
    Returns correlation between gene expression and 6 immune cell types
    across multiple TCGA cancer types.
    """
    if cancer_types is None:
        cancer_types = TIMER2_CANCER_TYPES[:20]  # top 20 to avoid timeout

    # TIMER2 gene_immune API
    params = {
        "gene": gene,
        "cancer": ",".join(cancer_types),
        "immune_cell": ",".join(TIMER2_IMMUNE_CELLS),
    }
    data = http_get(f"{TIMER2_BASE}/api/gene_immune/",
                    params=params, db_key="timer2")

    if not data:
        # Try alternate endpoint
        payload = {"gene": gene, "cancers": cancer_types}
        data = http_post(f"{TIMER2_BASE}/api/immune_gene",
                         json_data=payload, db_key="timer2")

    if not data:
        return make_result("timer2", gene, {
            "immune_correlations": [],
            "cancer_types": cancer_types,
            "immune_cells": TIMER2_IMMUNE_CELLS,
        }, "not_found", f"No TIMER2 data for {gene}")

    # Parse response: expected {cancer: {cell_type: {cor, pval}}}
    correlations = []
    result_data = data.get("data", data) if isinstance(data, dict) else {}
    for cancer, cells in (result_data.items() if isinstance(result_data, dict) else []):
        if isinstance(cells, dict):
            for cell, stats in cells.items():
                if isinstance(stats, dict):
                    correlations.append({
                        "cancer":      cancer,
                        "immune_cell": cell,
                        "correlation": stats.get("cor", stats.get("rho", None)),
                        "p_value":     stats.get("pval", stats.get("p", None)),
                        "method":      stats.get("method", "TIMER"),
                    })

    return make_result("timer2", gene, {
        "immune_correlations": correlations,
        "total": len(correlations),
        "cancer_types_queried": cancer_types,
        "immune_cells": TIMER2_IMMUNE_CELLS,
    }, "ok")


def timer2_gene_cancer(gene: str) -> Dict:
    """
    Query TIMER2.0 for gene expression across TCGA cancer types.
    """
    params = {"gene": gene}
    data = http_get(f"{TIMER2_BASE}/api/gene_cancer/",
                    params=params, db_key="timer2")
    if not data:
        return make_result("timer2_cancer", gene, {"expression": {}}, "not_found")

    expr = data.get("data", data) if isinstance(data, dict) else {}
    return make_result("timer2_cancer", gene, {
        "expression_by_cancer": expr,
        "gene": gene,
    }, "ok")


# ─────────────────────────────────────────────────────────────────────────────
# TISIDB  (http://cis.hku.hk/TISIDB/)
# Tumor-Immune System Interaction DataBase
# ─────────────────────────────────────────────────────────────────────────────
TISIDB_BASE = "http://cis.hku.hk/TISIDB"


def tisidb_gene_immune(gene: str) -> Dict:
    """
    Query TISIDB for tumor-immune interactions involving a gene.
    Returns immune cell correlations and immunomodulator annotations.
    """
    params = {"gene": gene, "type": "gene"}
    data = http_get(f"{TISIDB_BASE}/api/gene",
                    params=params, db_key="tisidb")
    if not data:
        return make_result("tisidb", gene, {"immune_data": []}, "not_found",
                           f"No TISIDB data for {gene}")

    immune_data = data.get("data", data.get("results", [])) if isinstance(data, dict) else []
    results = []
    for item in (immune_data if isinstance(immune_data, list) else [])[:30]:
        results.append({
            "immune_cell":   item.get("immuneCell", item.get("cell", "")),
            "cancer":        item.get("cancer", ""),
            "correlation":   item.get("correlation", None),
            "p_value":       item.get("pValue", None),
            "immunomodulator": item.get("immunomodulator", ""),
        })

    return make_result("tisidb", gene, {
        "immune_interactions": results,
        "total": len(results),
    }, "ok")


# ─────────────────────────────────────────────────────────────────────────────
# ImmPort  (https://www.immport.org/)
# Immune-related gene/pathway database
# ─────────────────────────────────────────────────────────────────────────────
IMMPORT_BASE = "https://www.immport.org/shared/data/query"

IMMUNE_GENE_LIST_URL = (
    "https://www.immport.org/shared/data/query/api/data/export/zip?"
    "table=gene_symbol&query=gene_symbol%3D{gene}"
)


def immport_gene_info(gene: str) -> Dict:
    """
    Query ImmPort for immune-related annotation of a gene.
    Returns immune function categories and related pathways.
    """
    params = {"table": "gene_symbol", "query": f"gene_symbol={gene}"}
    data = http_get(f"{IMMPORT_BASE}/api/data/query",
                    params=params, db_key="immport")
    if not data:
        # Try the public gene search
        params2 = {"geneSymbol": gene}
        data = http_get("https://www.immport.org/shared/data/query/api/gene",
                        params=params2, db_key="immport")

    if not data:
        return make_result("immport", gene, {
            "is_immune_gene": False,
            "immune_categories": [],
        }, "not_found", f"No ImmPort data for {gene}")

    items = data if isinstance(data, list) else data.get("data", [])
    categories = []
    for item in (items or [])[:20]:
        categories.append({
            "category":    item.get("category", item.get("immuneCategory", "")),
            "subcategory": item.get("subcategory", ""),
            "gene_symbol": item.get("geneSymbol", gene),
        })

    return make_result("immport", gene, {
        "is_immune_gene": len(categories) > 0,
        "immune_categories": categories,
        "total": len(categories),
    }, "ok")


# ─────────────────────────────────────────────────────────────────────────────
# HMDB v5  (https://hmdb.ca/)
# Human Metabolome Database
# ─────────────────────────────────────────────────────────────────────────────
HMDB_BASE = "https://hmdb.ca"


def hmdb_gene_metabolites(gene: str) -> Dict:
    """
    Query HMDB for metabolites associated with a gene/protein.
    Returns metabolite names, HMDB IDs, pathways, and biofluid locations.
    """
    # HMDB REST API: search by gene/protein name
    params = {"query": gene, "query_type": "gene_name", "page": 1}
    data = http_get(f"{HMDB_BASE}/metabolites/search.json",
                    params=params, db_key="hmdb")
    if not data:
        params2 = {"q": gene, "type": "metabolites"}
        data = http_get(f"{HMDB_BASE}/unearth/q",
                        params=params2, db_key="hmdb")

    if not data:
        return make_result("hmdb", gene, {"metabolites": [], "total": 0},
                           "not_found", f"No HMDB data for {gene}")

    items = data if isinstance(data, list) else data.get("metabolites", data.get("results", []))
    metabolites = []
    for item in (items or [])[:30]:
        metabolites.append({
            "hmdb_id":       item.get("accession", item.get("hmdb_id", "")),
            "name":          item.get("name", item.get("common_name", "")),
            "formula":       item.get("chemical_formula", ""),
            "avg_mass":      item.get("average_molecular_weight", ""),
            "biofluid":      item.get("biofluid_locations", []),
            "pathways":      [p.get("name", "") for p in item.get("pathways", [])[:5]],
            "diseases":      [d.get("name", "") for d in item.get("diseases", [])[:5]],
            "protein_assoc": item.get("protein_associations", []),
        })

    return make_result("hmdb", gene, {
        "metabolites": metabolites,
        "total": len(metabolites),
        "gene": gene,
    }, "ok")


# ─────────────────────────────────────────────────────────────────────────────
# PharmGKB  (https://www.pharmgkb.org/)
# Pharmacogenomics knowledge base
# ─────────────────────────────────────────────────────────────────────────────
PHARMGKB_BASE = "https://api.pharmgkb.org/v1"


def pharmgkb_gene_info(gene: str) -> Dict:
    """
    Query PharmGKB for pharmacogenomics data on a gene.
    Returns drug-gene relationships, clinical annotations, and variant annotations.
    """
    # Search for gene
    params = {"symbol": gene, "view": "max"}
    data = http_get(f"{PHARMGKB_BASE}/data/gene",
                    params=params, db_key="pharmgkb")
    if not data:
        return make_result("pharmgkb", gene, {
            "drug_relationships": [],
            "clinical_annotations": [],
        }, "not_found", f"No PharmGKB data for {gene}")

    gene_data = data.get("data", [])
    if not gene_data:
        return make_result("pharmgkb", gene, {
            "drug_relationships": [],
            "clinical_annotations": [],
        }, "not_found")

    gene_obj = gene_data[0] if isinstance(gene_data, list) else gene_data
    pharmgkb_id = gene_obj.get("id", "")

    # Get drug relationships
    drug_rels = []
    if pharmgkb_id:
        rel_data = http_get(f"{PHARMGKB_BASE}/data/drugLabel",
                            params={"relatedGenes.id": pharmgkb_id, "view": "base"},
                            db_key="pharmgkb")
        if rel_data:
            for item in (rel_data.get("data", []) or [])[:20]:
                drug_rels.append({
                    "drug_name":   item.get("name", ""),
                    "source":      item.get("source", ""),
                    "prescribing_info": item.get("prescribingInfo", ""),
                    "testing_level":    item.get("testingLevel", ""),
                })

    # Get clinical annotations
    clin_annots = []
    if pharmgkb_id:
        clin_data = http_get(f"{PHARMGKB_BASE}/data/clinicalAnnotation",
                             params={"relatedGenes.id": pharmgkb_id, "view": "base"},
                             db_key="pharmgkb")
        if clin_data:
            for item in (clin_data.get("data", []) or [])[:20]:
                clin_annots.append({
                    "drug":          item.get("relatedDrugs", [{}])[0].get("name", "") if item.get("relatedDrugs") else "",
                    "phenotype":     item.get("phenotypes", [{}])[0].get("name", "") if item.get("phenotypes") else "",
                    "evidence_level": item.get("evidenceLevel", ""),
                    "annotation_type": item.get("type", ""),
                })

    return make_result("pharmgkb", gene, {
        "pharmgkb_id":         pharmgkb_id,
        "drug_relationships":  drug_rels,
        "clinical_annotations": clin_annots,
        "total_drugs":         len(drug_rels),
        "total_annotations":   len(clin_annots),
    }, "ok")


# ─────────────────────────────────────────────────────────────────────────────
# TTD  (https://db.idrblab.net/ttd/)
# Therapeutic Target Database
# ─────────────────────────────────────────────────────────────────────────────
TTD_BASE = "https://db.idrblab.net/ttd/api"


def ttd_target_info(gene: str) -> Dict:
    """
    Query TTD for therapeutic target information on a gene.
    Returns target status, drug interactions, and disease indications.
    """
    params = {"targetName": gene, "format": "json"}
    data = http_get(f"{TTD_BASE}/target/search",
                    params=params, db_key="ttd")
    if not data:
        params2 = {"query": gene, "type": "target"}
        data = http_get(f"{TTD_BASE}/search",
                        params=params2, db_key="ttd")

    if not data:
        return make_result("ttd", gene, {
            "target_status": "Unknown",
            "drugs": [],
            "diseases": [],
        }, "not_found", f"No TTD data for {gene}")

    items = data if isinstance(data, list) else data.get("data", data.get("targets", []))
    if not items:
        return make_result("ttd", gene, {
            "target_status": "Unknown",
            "drugs": [],
            "diseases": [],
        }, "not_found")

    target = items[0] if isinstance(items, list) else items
    drugs = []
    for d in (target.get("drugs", target.get("relatedDrugs", [])) or [])[:20]:
        drugs.append({
            "drug_name":    d.get("drugName", d.get("name", "")),
            "ttd_drug_id":  d.get("ttdDrugID", d.get("id", "")),
            "clinical_status": d.get("clinicalStatus", d.get("status", "")),
            "drug_type":    d.get("drugType", ""),
            "indication":   d.get("indication", ""),
        })

    diseases = []
    for dis in (target.get("diseases", target.get("relatedDiseases", [])) or [])[:15]:
        diseases.append({
            "disease_name": dis.get("diseaseName", dis.get("name", "")),
            "icd11":        dis.get("ICD11", ""),
        })

    return make_result("ttd", gene, {
        "ttd_target_id":  target.get("ttdTargetID", target.get("id", "")),
        "target_name":    target.get("targetName", gene),
        "target_type":    target.get("targetType", ""),
        "target_status":  target.get("targetStatus", ""),
        "uniprot_id":     target.get("uniprotID", ""),
        "drugs":          drugs,
        "diseases":       diseases,
        "total_drugs":    len(drugs),
    }, "ok")


# ─────────────────────────────────────────────────────────────────────────────
# DrugBank (open data)  (https://go.drugbank.com/)
# ─────────────────────────────────────────────────────────────────────────────
DRUGBANK_BASE = "https://go.drugbank.com/unearth/q"


def drugbank_search(gene: str) -> Dict:
    """
    Query DrugBank open data for drugs targeting a gene/protein.
    Uses the public search endpoint (no API key required for basic search).
    """
    params = {"q": gene, "searcher": "targets"}
    data = http_get(f"{DRUGBANK_BASE}",
                    params=params, db_key="drugbank", return_text=True)
    if not data:
        return make_result("drugbank", gene, {"drugs": [], "total": 0},
                           "not_found", f"No DrugBank data for {gene}")

    # Parse JSON if returned, else return raw indicator
    if isinstance(data, dict):
        items = data.get("drugs", data.get("results", []))
        drugs = []
        for item in (items or [])[:20]:
            drugs.append({
                "drugbank_id":  item.get("drugbank-id", item.get("id", "")),
                "name":         item.get("name", ""),
                "type":         item.get("type", ""),
                "groups":       item.get("groups", []),
                "indication":   item.get("indication", "")[:200] if item.get("indication") else "",
                "mechanism":    item.get("mechanism-of-action", "")[:200] if item.get("mechanism-of-action") else "",
            })
        return make_result("drugbank", gene, {
            "drugs": drugs,
            "total": len(drugs),
        }, "ok")

    return make_result("drugbank", gene, {
        "drugs": [],
        "total": 0,
        "note": "DrugBank requires authentication for full API access",
    }, "partial")


# ─────────────────────────────────────────────────────────────────────────────
# OMIM  (https://www.omim.org/)
# Online Mendelian Inheritance in Man
# ─────────────────────────────────────────────────────────────────────────────
OMIM_BASE = "https://api.omim.org/api"


def omim_gene_search(gene: str, api_key: str = "") -> Dict:
    """
    Query OMIM for Mendelian disease associations of a gene.
    Note: OMIM API requires a free API key (register at omim.org).
    Falls back to graceful empty result if no key provided.
    """
    import os
    key = api_key or os.environ.get("OMIM_API_KEY", "")
    if not key:
        return make_result("omim", gene, {
            "entries": [],
            "note": "OMIM API key required. Set OMIM_API_KEY env variable.",
        }, "partial")

    params = {
        "search": f"gene:{gene}",
        "format": "json",
        "apiKey": key,
        "include": "geneMap",
        "start": 0,
        "limit": 20,
    }
    data = http_get(f"{OMIM_BASE}/entry/search",
                    params=params, db_key="omim")
    if not data:
        return make_result("omim", gene, {"entries": []}, "not_found")

    entries = []
    search_res = data.get("omim", {}).get("searchResponse", {})
    for entry in (search_res.get("entryList", []) or [])[:20]:
        e = entry.get("entry", {})
        entries.append({
            "mim_number":   e.get("mimNumber", ""),
            "title":        e.get("titles", {}).get("preferredTitle", ""),
            "mim_type":     e.get("mimType", ""),
            "gene_symbol":  gene,
        })

    return make_result("omim", gene, {
        "entries": entries,
        "total": len(entries),
    }, "ok")
