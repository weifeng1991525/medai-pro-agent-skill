"""
interaction.py – Adapters for STRING and BioGRID protein-protein interactions
"""
import os
import logging
from typing import Dict, List, Optional
from ..db_query_engine import http_get, make_result

logger = logging.getLogger("adapter.interaction")

STRING_BASE = "https://string-db.org/api"
BIOGRID_BASE = "https://webservice.thebiogrid.org"
BIOGRID_KEY = os.environ.get("BIOGRID_API_KEY", "")


# ── STRING ────────────────────────────────────────────────────────────────────
def string_get_interactions(gene_symbol: str,
                             species: int = 9606,
                             score_threshold: int = 400,
                             limit: int = 50) -> Dict:
    """
    Fetch protein-protein interaction partners from STRING.
    score_threshold: 150=low, 400=medium, 700=high, 900=highest confidence
    """
    params = {
        "identifiers": gene_symbol,
        "species": species,
        "limit": limit,
        "required_score": score_threshold,
        "caller_identity": "bio_db_query_skill",
    }
    data = http_get(f"{STRING_BASE}/json/interaction_partners",
                    params=params, db_key="string")
    if not data:
        return make_result("string", gene_symbol, None, "error", "STRING request failed")

    if isinstance(data, str) and "Error" in data:
        return make_result("string", gene_symbol, None, "error", data)

    interactions = []
    for item in (data if isinstance(data, list) else []):
        interactions.append({
            "partner": item.get("preferredName_B", item.get("stringId_B", "")),
            "score": item.get("score", 0),
            "nscore": item.get("nscore", 0),   # neighborhood
            "fscore": item.get("fscore", 0),   # gene fusion
            "pscore": item.get("pscore", 0),   # phylogenetic
            "ascore": item.get("ascore", 0),   # coexpression
            "escore": item.get("escore", 0),   # experimental
            "dscore": item.get("dscore", 0),   # database
            "tscore": item.get("tscore", 0),   # text mining
        })

    # Sort by combined score
    interactions.sort(key=lambda x: x["score"], reverse=True)

    return make_result("string", gene_symbol, {
        "query_gene": gene_symbol,
        "score_threshold": score_threshold,
        "n_interactions": len(interactions),
        "interactions": interactions,
    }, "ok")


def string_get_network(gene_list: List[str],
                        species: int = 9606,
                        score_threshold: int = 400) -> Dict:
    """Fetch full network for a list of genes (for network visualization)."""
    identifiers = "%0d".join(gene_list)  # newline-separated
    params = {
        "identifiers": identifiers,
        "species": species,
        "required_score": score_threshold,
        "caller_identity": "bio_db_query_skill",
    }
    data = http_get(f"{STRING_BASE}/json/network", params=params, db_key="string")
    if not data:
        return make_result("string_network", str(gene_list[:3]), None, "error", "Failed")

    edges = []
    for item in (data if isinstance(data, list) else []):
        edges.append({
            "source": item.get("preferredName_A", ""),
            "target": item.get("preferredName_B", ""),
            "score": item.get("score", 0),
            "escore": item.get("escore", 0),
        })

    nodes = set()
    for e in edges:
        nodes.add(e["source"])
        nodes.add(e["target"])

    return make_result("string_network", "multi_gene", {
        "nodes": list(nodes),
        "edges": edges,
        "n_nodes": len(nodes),
        "n_edges": len(edges),
    }, "ok")


def string_get_enrichment(gene_list: List[str], species: int = 9606) -> Dict:
    """Get functional enrichment for a gene list from STRING."""
    identifiers = "%0d".join(gene_list)
    params = {
        "identifiers": identifiers,
        "species": species,
        "caller_identity": "bio_db_query_skill",
    }
    data = http_get(f"{STRING_BASE}/json/enrichment", params=params, db_key="string")
    if not data:
        return make_result("string_enrichment", "gene_list", None, "error", "Failed")

    enriched = []
    for item in (data if isinstance(data, list) else []):
        if float(item.get("fdr", 1)) < 0.05:
            enriched.append({
                "category": item.get("category", ""),
                "term": item.get("term", ""),
                "description": item.get("description", ""),
                "fdr": item.get("fdr", 1),
                "p_value": item.get("p_value", 1),
                "genes": item.get("preferredNames", []),
            })

    return make_result("string_enrichment", "gene_list", {
        "n_enriched_terms": len(enriched),
        "enriched_terms": enriched,
    }, "ok")


# ── BioGRID ───────────────────────────────────────────────────────────────────
def biogrid_get_interactions(gene_symbol: str,
                              organism: int = 9606,
                              max_results: int = 100) -> Dict:
    """Fetch interactions from BioGRID (requires free API key)."""
    if not BIOGRID_KEY:
        return make_result("biogrid", gene_symbol, None, "error",
                           "BIOGRID_API_KEY not set. Register free at thebiogrid.org")

    params = {
        "searchNames": "true",
        "geneList": gene_symbol,
        "organism": organism,
        "accesskey": BIOGRID_KEY,
        "format": "json",
        "max": max_results,
        "includeInteractors": "true",
    }
    data = http_get(f"{BIOGRID_BASE}/interactions/", params=params, db_key="default")
    if not data:
        return make_result("biogrid", gene_symbol, None, "error", "BioGRID request failed")

    interactions = []
    for iid, item in (data.items() if isinstance(data, dict) else []):
        interactions.append({
            "interactor_a": item.get("OFFICIAL_SYMBOL_A", ""),
            "interactor_b": item.get("OFFICIAL_SYMBOL_B", ""),
            "experimental_system": item.get("EXPERIMENTAL_SYSTEM", ""),
            "experimental_system_type": item.get("EXPERIMENTAL_SYSTEM_TYPE", ""),
            "throughput": item.get("THROUGHPUT", ""),
            "pubmed_id": item.get("PUBMED_ID", ""),
        })

    return make_result("biogrid", gene_symbol, {
        "n_interactions": len(interactions),
        "interactions": interactions,
    }, "ok")
