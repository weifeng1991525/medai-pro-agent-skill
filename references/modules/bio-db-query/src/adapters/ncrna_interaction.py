"""
ncrna_interaction.py
====================
Adapters for ncRNA interaction databases:
  - ENCORI/StarBase v3  : ceRNA, miRNA-target, RBP-RNA, lncRNA interactions
  - circBase            : circRNA annotation lookup
  - CircFunBase         : circRNA functional annotation (REST API)
  - circRNADisease v2   : circRNA-disease associations
  - CircR2Disease v2    : experimentally validated circRNA-disease
  - LncRNADisease v3    : lncRNA/circRNA-disease associations
  - Lnc2Cancer 3.0      : lncRNA/circRNA-cancer associations
  - LncACTdb 3.0        : ceRNA network (lncRNA-miRNA-mRNA)
  - POSTAR3             : RBP binding sites (post-transcriptional regulation)
  - RNADisease v4       : multi-class ncRNA-disease
"""

import logging
import re
from typing import Dict, List, Optional, Any

from ..db_query_engine import http_get, http_post, make_result

logger = logging.getLogger("adapter.ncrna_interaction")

# ─────────────────────────────────────────────────────────────────────────────
# ENCORI / StarBase v3  (https://rnasysu.com/encori/)
# API base: https://rnasysu.com/encori/api/
# ─────────────────────────────────────────────────────────────────────────────
ENCORI_BASE = "https://rnasysu.com/encori/api"


def encori_mirna_target(gene: str, assembly: str = "hg38",
                        gene_type: str = "mRNA",
                        clip_num: int = 1,
                        rbp_num: int = 1) -> Dict:
    """
    Query ENCORI for miRNA-target interactions of a gene.
    Returns miRNAs that target the given gene (CLIP-seq supported).
    """
    params = {
        "assembly": assembly,
        "geneType": gene_type,
        "geneName": gene,
        "miRNAnum": clip_num,
        "RBPnum": rbp_num,
        "programNum": 1,
        "target": "all",
        "cellType": "all",
    }
    data = http_get(f"{ENCORI_BASE}/miRNATarget/", params=params, db_key="encori")
    if not data:
        return make_result("encori_mirna_target", gene, None, "error", "ENCORI miRNA-target query failed")

    interactions = []
    if isinstance(data, list):
        for item in data[:50]:
            interactions.append({
                "mirna":        item.get("miRNAname", ""),
                "target_gene":  item.get("geneName", gene),
                "clip_num":     item.get("clipExpNum", 0),
                "rbp_num":      item.get("RBPExpNum", 0),
                "program_num":  item.get("programNum", 0),
                "cell_type":    item.get("cellType", ""),
            })

    return make_result("encori_mirna_target", gene, {
        "interactions": interactions,
        "total": len(interactions),
        "assembly": assembly,
    }, "ok")


def encori_cerna_network(gene: str, assembly: str = "hg38",
                         gene_type: str = "mRNA",
                         mirna_num: int = 2) -> Dict:
    """
    Query ENCORI ceRNA network for a gene.
    Returns competing endogenous RNAs (lncRNA/pseudogene/circRNA) that
    share miRNA sponging with the query gene.
    """
    params = {
        "assembly": assembly,
        "geneType": gene_type,
        "ceRNA": "all",
        "miRNAnum": mirna_num,
        "familyConserved": 0,
        "geneName": gene,
    }
    data = http_get(f"{ENCORI_BASE}/ceRNA/", params=params, db_key="encori")
    if not data:
        return make_result("encori_cerna", gene, None, "error", "ENCORI ceRNA query failed")

    cernas = []
    if isinstance(data, list):
        for item in data[:60]:
            cernas.append({
                "cerna_name":   item.get("ceRNAname", ""),
                "cerna_type":   item.get("ceRNAtype", ""),
                "mirna_num":    item.get("miRNAnum", 0),
                "correlation":  item.get("correlation", None),
                "p_value":      item.get("pValue", None),
            })

    return make_result("encori_cerna", gene, {
        "cernas": cernas,
        "total": len(cernas),
        "query_gene": gene,
    }, "ok")


def encori_rbp_binding(gene: str, assembly: str = "hg38",
                       gene_type: str = "mRNA") -> Dict:
    """
    Query ENCORI for RNA-binding protein (RBP) binding sites on a gene.
    """
    params = {
        "assembly": assembly,
        "geneType": gene_type,
        "geneName": gene,
        "RBPname": "all",
        "clipExpNum": 1,
    }
    data = http_get(f"{ENCORI_BASE}/RBPTarget/", params=params, db_key="encori")
    if not data:
        return make_result("encori_rbp", gene, None, "error", "ENCORI RBP query failed")

    rbps = []
    if isinstance(data, list):
        for item in data[:50]:
            rbps.append({
                "rbp_name":   item.get("RBPname", ""),
                "clip_num":   item.get("clipExpNum", 0),
                "cell_type":  item.get("cellType", ""),
                "gene_type":  item.get("geneType", ""),
            })

    return make_result("encori_rbp", gene, {
        "rbp_bindings": rbps,
        "total": len(rbps),
    }, "ok")


def encori_lncrna_mirna(lncrna: str, assembly: str = "hg38") -> Dict:
    """
    Query ENCORI for miRNAs that interact with a lncRNA (sponging).
    """
    params = {
        "assembly": assembly,
        "geneType": "lncRNA",
        "geneName": lncrna,
        "miRNAnum": 1,
        "programNum": 1,
        "target": "all",
    }
    data = http_get(f"{ENCORI_BASE}/miRNATarget/", params=params, db_key="encori")
    if not data:
        return make_result("encori_lncrna_mirna", lncrna, None, "error", "ENCORI lncRNA-miRNA query failed")

    interactions = []
    if isinstance(data, list):
        for item in data[:40]:
            interactions.append({
                "mirna":       item.get("miRNAname", ""),
                "lncrna":      lncrna,
                "clip_num":    item.get("clipExpNum", 0),
                "program_num": item.get("programNum", 0),
            })

    return make_result("encori_lncrna_mirna", lncrna, {
        "interactions": interactions,
        "total": len(interactions),
    }, "ok")


# ─────────────────────────────────────────────────────────────────────────────
# circBase  (https://www.circbase.org/)
# No formal REST API; use CGI search endpoint
# ─────────────────────────────────────────────────────────────────────────────
CIRCBASE_BASE = "https://www.circbase.org/cgi-bin"


def circbase_search(gene: str, species: str = "hsa") -> Dict:
    """
    Search circBase for circRNAs derived from a host gene.
    Returns circRNA IDs, genomic coordinates, and host gene info.
    """
    params = {
        "search_string": gene,
        "submit": "Search",
        "species": "Homo sapiens" if species == "hsa" else species,
    }
    # circBase returns tab-separated text via the search CGI
    data = http_get(f"{CIRCBASE_BASE}/listsearch.cgi", params=params,
                    db_key="circbase", return_text=True)
    if not data:
        return make_result("circbase", gene, None, "error", "circBase query failed")

    circrnas = []
    lines = data.strip().split("\n") if isinstance(data, str) else []
    for line in lines[1:]:  # skip header
        parts = line.strip().split("\t")
        if len(parts) >= 6:
            circrnas.append({
                "circ_id":    parts[0] if len(parts) > 0 else "",
                "chrom":      parts[1] if len(parts) > 1 else "",
                "start":      parts[2] if len(parts) > 2 else "",
                "end":        parts[3] if len(parts) > 3 else "",
                "strand":     parts[4] if len(parts) > 4 else "",
                "host_gene":  parts[5] if len(parts) > 5 else gene,
                "n_samples":  parts[6] if len(parts) > 6 else "",
            })

    return make_result("circbase", gene, {
        "circrnas": circrnas[:30],
        "total": len(circrnas),
        "host_gene": gene,
    }, "ok")


# ─────────────────────────────────────────────────────────────────────────────
# CircFunBase  (https://bis.zju.edu.cn/CircFunBase/)
# Has documented REST API
# ─────────────────────────────────────────────────────────────────────────────
CIRCFUNBASE_BASE = "https://bis.zju.edu.cn/CircFunBase"


def circfunbase_get_info(gene: str) -> Dict:
    """
    Query CircFunBase for functional circRNAs associated with a gene.
    Uses the CircRNA.GetInfo API endpoint.
    """
    # Search by host gene name
    params = {"circRNAname": gene}
    data = http_get(f"{CIRCFUNBASE_BASE}/api/CircRNA.GetInfo",
                    params=params, db_key="circfunbase")
    if not data or data.get("ret") != "0":
        # Try searching by gene symbol via browse
        params2 = {"gene": gene, "species": "Homo sapiens"}
        data2 = http_get(f"{CIRCFUNBASE_BASE}/api/Gene.GetCircRNA",
                         params=params2, db_key="circfunbase")
        if not data2:
            return make_result("circfunbase", gene, {"circrnas": [], "total": 0}, "not_found",
                               f"No CircFunBase data for {gene}")
        circrnas = data2.get("data", []) or []
    else:
        circrnas = [data.get("data", {})] if data.get("data") else []

    results = []
    for c in circrnas[:20]:
        results.append({
            "circ_id":      c.get("circRNAname", c.get("circ_id", "")),
            "host_gene":    c.get("hostGene", gene),
            "function":     c.get("function", ""),
            "disease":      c.get("disease", ""),
            "tissue":       c.get("tissue", ""),
            "expression":   c.get("expression", ""),
            "mechanism":    c.get("mechanism", ""),
        })

    return make_result("circfunbase", gene, {
        "circrnas": results,
        "total": len(results),
    }, "ok")


# ─────────────────────────────────────────────────────────────────────────────
# circRNADisease v2  (https://cgga.org.cn/circRNADisease/)
# No public REST API; use web scraping fallback
# ─────────────────────────────────────────────────────────────────────────────
CIRCRNADISEASE_BASE = "https://cgga.org.cn/circRNADisease"


def circrnadisease_search(gene: str) -> Dict:
    """
    Query circRNADisease v2 for circRNA-disease associations
    involving the host gene.
    """
    params = {"keyword": gene, "type": "gene"}
    data = http_get(f"{CIRCRNADISEASE_BASE}/search",
                    params=params, db_key="circrnadisease")
    if not data:
        return make_result("circrnadisease", gene, {"associations": [], "total": 0},
                           "not_found", f"No circRNADisease data for {gene}")

    associations = []
    items = data if isinstance(data, list) else data.get("data", data.get("results", []))
    for item in (items or [])[:30]:
        associations.append({
            "circ_id":    item.get("circRNA", item.get("circ_id", "")),
            "disease":    item.get("disease", item.get("Disease", "")),
            "expression": item.get("expression", item.get("Expression", "")),
            "method":     item.get("method", item.get("Method", "")),
            "pmid":       item.get("PMID", item.get("pmid", "")),
            "host_gene":  item.get("gene", gene),
        })

    return make_result("circrnadisease", gene, {
        "associations": associations,
        "total": len(associations),
    }, "ok")


# ─────────────────────────────────────────────────────────────────────────────
# LncRNADisease v3  (http://www.rnanut.net/lncrnadisease/)
# ─────────────────────────────────────────────────────────────────────────────
LNCRNADISEASE_BASE = "http://www.rnanut.net/lncrnadisease"


def lncrnadisease_search(gene: str) -> Dict:
    """
    Query LncRNADisease v3 for lncRNA/circRNA-disease associations.
    Falls back to gene-name search if direct lncRNA search fails.
    """
    # Try as lncRNA name first, then as related gene
    for search_type in ["lncRNA", "gene"]:
        params = {"keyword": gene, "type": search_type, "page": 1, "pageSize": 30}
        data = http_get(f"{LNCRNADISEASE_BASE}/api/search",
                        params=params, db_key="lncrnadisease")
        if data and (isinstance(data, list) or data.get("data")):
            break
    else:
        return make_result("lncrnadisease", gene, {"associations": [], "total": 0},
                           "not_found", f"No LncRNADisease data for {gene}")

    items = data if isinstance(data, list) else data.get("data", [])
    associations = []
    for item in (items or [])[:30]:
        associations.append({
            "lncrna":     item.get("lncRNA", item.get("RNA", "")),
            "disease":    item.get("disease", item.get("Disease", "")),
            "rna_type":   item.get("RNAtype", "lncRNA"),
            "species":    item.get("species", "Homo sapiens"),
            "pmid":       item.get("PMID", ""),
            "experiment": item.get("experiment", ""),
        })

    return make_result("lncrnadisease", gene, {
        "associations": associations,
        "total": len(associations),
    }, "ok")


# ─────────────────────────────────────────────────────────────────────────────
# Lnc2Cancer 3.0  (http://bio-bigdata.hrbmu.edu.cn/lnc2cancer/)
# ─────────────────────────────────────────────────────────────────────────────
LNC2CANCER_BASE = "http://bio-bigdata.hrbmu.edu.cn/lnc2cancer"


def lnc2cancer_search(gene: str) -> Dict:
    """
    Query Lnc2Cancer 3.0 for lncRNA/circRNA-cancer associations.
    """
    params = {"keyword": gene, "searchType": "gene"}
    data = http_get(f"{LNC2CANCER_BASE}/api/search",
                    params=params, db_key="lnc2cancer")
    if not data:
        # Try alternate endpoint
        params2 = {"q": gene, "type": "gene"}
        data = http_get(f"{LNC2CANCER_BASE}/search.jsp",
                        params=params2, db_key="lnc2cancer")

    if not data:
        return make_result("lnc2cancer", gene, {"associations": [], "total": 0},
                           "not_found", f"No Lnc2Cancer data for {gene}")

    items = data if isinstance(data, list) else data.get("data", data.get("results", []))
    associations = []
    for item in (items or [])[:30]:
        associations.append({
            "lncrna":      item.get("lncRNA", item.get("RNA", "")),
            "cancer":      item.get("cancer", item.get("Cancer", item.get("disease", ""))),
            "rna_type":    item.get("RNAtype", "lncRNA"),
            "regulation":  item.get("regulation", item.get("Regulation", "")),
            "mechanism":   item.get("mechanism", item.get("Mechanism", "")),
            "pmid":        item.get("PMID", ""),
        })

    return make_result("lnc2cancer", gene, {
        "associations": associations,
        "total": len(associations),
    }, "ok")


# ─────────────────────────────────────────────────────────────────────────────
# POSTAR3  (http://111.198.139.65/)
# RBP binding sites from CLIP-seq data
# ─────────────────────────────────────────────────────────────────────────────
POSTAR3_BASE = "http://111.198.139.65"


def postar3_rbp_sites(gene: str, species: str = "human") -> Dict:
    """
    Query POSTAR3 for RBP binding sites on a gene's transcript.
    Returns RBP names, binding site counts, and functional annotations.
    """
    params = {
        "species": species,
        "geneName": gene,
        "RBPname": "all",
    }
    data = http_get(f"{POSTAR3_BASE}/api/getRBPSites",
                    params=params, db_key="postar3")
    if not data:
        # Try alternate search
        params2 = {"gene": gene, "organism": species}
        data = http_get(f"{POSTAR3_BASE}/CLIPdb/search",
                        params=params2, db_key="postar3")

    if not data:
        return make_result("postar3", gene, {"rbp_sites": [], "total": 0},
                           "not_found", f"No POSTAR3 data for {gene}")

    items = data if isinstance(data, list) else data.get("data", data.get("results", []))
    rbp_sites = []
    for item in (items or [])[:40]:
        rbp_sites.append({
            "rbp_name":    item.get("RBPname", item.get("rbp", "")),
            "site_count":  item.get("siteCount", item.get("count", 0)),
            "cell_line":   item.get("cellLine", item.get("cell", "")),
            "clip_type":   item.get("CLIPtype", item.get("method", "")),
            "gene_region": item.get("geneRegion", item.get("region", "")),
            "function":    item.get("function", ""),
        })

    return make_result("postar3", gene, {
        "rbp_sites": rbp_sites,
        "total": len(rbp_sites),
        "gene": gene,
    }, "ok")


# ─────────────────────────────────────────────────────────────────────────────
# RNADisease v4  (http://www.rnadisease.org/)
# Multi-class ncRNA-disease associations (18 RNA types)
# ─────────────────────────────────────────────────────────────────────────────
RNADISEASE_BASE = "http://www.rnadisease.org"


def rnadisease_search(gene: str) -> Dict:
    """
    Query RNADisease v4 for ncRNA-disease associations.
    Covers miRNA, lncRNA, circRNA, piRNA, snoRNA, etc.
    """
    params = {
        "symbol": gene,
        "type": "RNA Symbol",
        "page": 1,
        "pageSize": 30,
    }
    data = http_get(f"{RNADISEASE_BASE}/api/search",
                    params=params, db_key="rnadisease")
    if not data:
        params2 = {"keyword": gene, "searchType": "gene"}
        data = http_get(f"{RNADISEASE_BASE}/search",
                        params=params2, db_key="rnadisease")

    if not data:
        return make_result("rnadisease", gene, {"associations": [], "total": 0},
                           "not_found", f"No RNADisease data for {gene}")

    items = data if isinstance(data, list) else data.get("data", data.get("results", []))
    associations = []
    for item in (items or [])[:30]:
        associations.append({
            "rna_symbol":  item.get("RNASymbol", item.get("symbol", gene)),
            "rna_type":    item.get("RNAtype", item.get("type", "")),
            "disease":     item.get("disease", item.get("Disease", "")),
            "species":     item.get("species", "Homo sapiens"),
            "pmid":        item.get("PMID", ""),
            "score":       item.get("score", None),
        })

    return make_result("rnadisease", gene, {
        "associations": associations,
        "total": len(associations),
    }, "ok")
