"""
expression.py – Adapters for GTEx, GEO, cBioPortal
"""
import re
import logging
from typing import Dict, List, Optional
from ..db_query_engine import http_get, http_post, make_result, NCBI_API_KEY

logger = logging.getLogger("adapter.expression")

GTEX_BASE   = "https://gtexportal.org/api/v2"
NCBI_BASE   = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
CBIO_BASE   = "https://www.cbioportal.org/api"


# ── GTEx ──────────────────────────────────────────────────────────────────────
def gtex_get_expression(gencode_id: str) -> Dict:
    """
    Fetch median TPM expression across all GTEx v8 tissues.
    gencode_id: ENSG00000141510.11 (with version) or ENSG00000141510 (without).
    """
    params = {"gencodeId": gencode_id, "datasetId": "gtex_v8"}
    data = http_get(f"{GTEX_BASE}/expression/medianGeneExpression",
                    params=params, db_key="gtex")
    if not data:
        return make_result("gtex", gencode_id, None, "error", "GTEx request failed")

    records = data.get("data", data if isinstance(data, list) else [])
    if not records:
        return make_result("gtex", gencode_id, None, "not_found", "No expression data")

    tissue_expr = {}
    for rec in records:
        tissue = rec.get("tissueSiteDetailId", rec.get("tissueSiteDetail", ""))
        median = rec.get("median", rec.get("medianTpm", 0))
        tissue_expr[tissue] = round(float(median), 3)

    # Sort by expression level
    sorted_expr = dict(sorted(tissue_expr.items(), key=lambda x: x[1], reverse=True))
    top5 = list(sorted_expr.items())[:5]

    return make_result("gtex", gencode_id, {
        "gencode_id": gencode_id,
        "tissue_expression": sorted_expr,
        "top5_tissues": top5,
        "n_tissues": len(sorted_expr),
        "max_tpm": max(sorted_expr.values()) if sorted_expr else 0,
        "unit": "median TPM",
    }, "ok")


def gtex_get_tissue_list() -> List[str]:
    """Return list of all GTEx tissue IDs."""
    data = http_get(f"{GTEX_BASE}/dataset/tissueSiteDetail", db_key="gtex")
    if not data:
        return []
    records = data.get("data", data if isinstance(data, list) else [])
    return [r.get("tissueSiteDetailId", "") for r in records if r.get("tissueSiteDetailId")]


def gtex_symbol_to_gencode(symbol: str) -> Optional[str]:
    """Convert gene symbol to GENCODE ID via GTEx gene search."""
    params = {"geneId": symbol, "datasetId": "gtex_v8"}
    data = http_get(f"{GTEX_BASE}/reference/gene", params=params, db_key="gtex")
    if not data:
        return None
    records = data.get("data", [])
    if records:
        return records[0].get("gencodeId", None)
    return None


# ── GEO ───────────────────────────────────────────────────────────────────────
def geo_search_datasets(gene_symbol: str, max_results: int = 10) -> Dict:
    """Search GEO DataSets for studies involving a gene."""
    params = {
        "db": "gds",
        "term": f"{gene_symbol}[Gene Name] AND Homo sapiens[Organism] AND expression profiling[DataSet Type]",
        "retmode": "json",
        "retmax": max_results,
    }
    if NCBI_API_KEY:
        params["api_key"] = NCBI_API_KEY

    data = http_get(f"{NCBI_BASE}/esearch.fcgi", params=params, db_key="ncbi")
    if not data:
        return make_result("geo", gene_symbol, None, "error", "GEO search failed")

    ids = data.get("esearchresult", {}).get("idlist", [])
    total = int(data.get("esearchresult", {}).get("count", 0))

    datasets = []
    if ids:
        sum_params = {"db": "gds", "id": ",".join(ids[:5]), "retmode": "json"}
        if NCBI_API_KEY:
            sum_params["api_key"] = NCBI_API_KEY
        summary = http_get(f"{NCBI_BASE}/esummary.fcgi", params=sum_params, db_key="ncbi")
        if summary:
            result = summary.get("result", {})
            for gid in ids[:5]:
                rec = result.get(str(gid), {})
                if rec:
                    datasets.append({
                        "gds_id": rec.get("accession", ""),
                        "title": rec.get("title", ""),
                        "summary": rec.get("summary", "")[:200],
                        "platform": rec.get("GPL", ""),
                        "n_samples": rec.get("n_samples", 0),
                        "pubmed_id": rec.get("pubmedids", []),
                    })

    return make_result("geo", gene_symbol, {
        "total_datasets": total,
        "datasets": datasets,
    }, "ok")


# ── cBioPortal ────────────────────────────────────────────────────────────────
def cbioportal_get_mutations(gene_symbol: str,
                              study_id: str = "tcga_pan_can_atlas_2018") -> Dict:
    """Fetch mutation data for a gene from cBioPortal."""
    # Get molecular profile ID for mutations
    profiles_url = f"{CBIO_BASE}/studies/{study_id}/molecular-profiles"
    profiles = http_get(profiles_url, db_key="default")
    if not profiles:
        return make_result("cbioportal", gene_symbol, None, "error", "Could not fetch profiles")

    mut_profile = None
    for p in (profiles if isinstance(profiles, list) else []):
        if p.get("molecularAlterationType") == "MUTATION_EXTENDED":
            mut_profile = p.get("molecularProfileId")
            break

    if not mut_profile:
        return make_result("cbioportal", gene_symbol, None, "not_found", "No mutation profile")

    # Fetch mutations
    url = f"{CBIO_BASE}/mutations/fetch"
    body = {
        "entrezGeneIds": [],
        "hugoGeneSymbols": [gene_symbol],
        "molecularProfileId": mut_profile,
        "sampleListId": f"{study_id}_all",
    }
    data = http_post(url, json_body=body,
                     headers={"Content-Type": "application/json"}, db_key="default")
    if not data:
        return make_result("cbioportal", gene_symbol, None, "error", "Mutation fetch failed")

    mutations = []
    for m in (data if isinstance(data, list) else [])[:50]:
        mutations.append({
            "sample_id": m.get("sampleId", ""),
            "mutation_type": m.get("mutationType", ""),
            "protein_change": m.get("proteinChange", ""),
            "chromosome": m.get("chr", ""),
            "start_position": m.get("startPosition", ""),
            "reference_allele": m.get("referenceAllele", ""),
            "variant_allele": m.get("variantAllele", ""),
        })

    return make_result("cbioportal", gene_symbol, {
        "study_id": study_id,
        "total_mutations": len(data) if isinstance(data, list) else 0,
        "mutations_sample": mutations,
    }, "ok")
