"""
variant_disease.py – Adapters for ClinVar, gnomAD, GWAS Catalog,
                     DisGeNET, OpenTargets, dbSNP
"""
import os
import logging
from typing import Dict, List, Optional
from ..db_query_engine import http_get, http_post, make_result, NCBI_API_KEY

logger = logging.getLogger("adapter.variant_disease")

NCBI_BASE   = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
GWAS_BASE   = "https://www.ebi.ac.uk/gwas/rest/api"
DISGENET_BASE = "https://www.disgenet.org/api"
OT_BASE     = "https://api.platform.opentargets.org/api/v4/graphql"
GNOMAD_BASE = "https://gnomad.broadinstitute.org/api"

DISGENET_KEY = os.environ.get("DISGENET_API_KEY", "")


# ── ClinVar ───────────────────────────────────────────────────────────────────
def clinvar_get_variants(gene_symbol: str,
                          significance: str = "pathogenic") -> Dict:
    """Fetch ClinVar variants for a gene."""
    sig_map = {
        "pathogenic": "pathogenic[clinical_significance] OR likely_pathogenic[clinical_significance]",
        "all": "",
        "benign": "benign[clinical_significance] OR likely_benign[clinical_significance]",
    }
    sig_filter = sig_map.get(significance, sig_map["pathogenic"])
    term = f"{gene_symbol}[gene]"
    if sig_filter:
        term += f" AND ({sig_filter})"

    params = {"db": "clinvar", "term": term, "retmode": "json", "retmax": 100}
    if NCBI_API_KEY:
        params["api_key"] = NCBI_API_KEY

    search = http_get(f"{NCBI_BASE}/esearch.fcgi", params=params, db_key="ncbi")
    if not search:
        return make_result("clinvar", gene_symbol, None, "error", "ClinVar search failed")

    ids = search.get("esearchresult", {}).get("idlist", [])
    total = int(search.get("esearchresult", {}).get("count", 0))

    variants = []
    if ids:
        sum_params = {"db": "clinvar", "id": ",".join(ids[:50]), "retmode": "json"}
        if NCBI_API_KEY:
            sum_params["api_key"] = NCBI_API_KEY
        summary = http_get(f"{NCBI_BASE}/esummary.fcgi", params=sum_params, db_key="ncbi")
        if summary:
            result = summary.get("result", {})
            for vid in ids[:50]:
                rec = result.get(str(vid), {})
                if not rec or rec.get("uid") == "0":
                    continue
                # Extract clinical significance
                germline = rec.get("germline_classification", {})
                clin_sig = germline.get("description", rec.get("clinical_significance", {}).get("description", ""))
                variants.append({
                    "clinvar_id": vid,
                    "title": rec.get("title", ""),
                    "clinical_significance": clin_sig,
                    "review_status": germline.get("review_status",
                                                   rec.get("clinical_significance", {}).get("review_status", "")),
                    "variant_type": rec.get("obj_type", ""),
                    "gene_sort": rec.get("gene_sort", gene_symbol),
                    "accession": rec.get("accession", ""),
                    "last_evaluated": germline.get("last_evaluated", ""),
                })

    return make_result("clinvar", gene_symbol, {
        "gene": gene_symbol,
        "total_variants": total,
        "significance_filter": significance,
        "variants": variants,
    }, "ok")


# ── gnomAD ────────────────────────────────────────────────────────────────────
def gnomad_get_variants(gene_symbol: str,
                         dataset: str = "gnomad_r4",
                         lof_only: bool = False) -> Dict:
    """Fetch variant data from gnomAD via GraphQL API."""
    query = """
    {
      gene(gene_symbol: "%s", reference_genome: GRCh38) {
        gene_id
        symbol
        variants(dataset: %s) {
          variant_id
          consequence
          lof
          lof_filter
          lof_flags
          exome {
            ac
            an
            af
          }
          genome {
            ac
            an
            af
          }
        }
      }
    }
    """ % (gene_symbol, dataset)

    data = http_post(GNOMAD_BASE, json_body={"query": query},
                     headers={"Content-Type": "application/json"}, db_key="gnomad")
    if not data:
        return make_result("gnomad", gene_symbol, None, "error", "gnomAD GraphQL failed")

    gene_data = data.get("data", {}).get("gene", {})
    if not gene_data:
        return make_result("gnomad", gene_symbol, None, "not_found", "Gene not found in gnomAD")

    all_variants = gene_data.get("variants", [])

    # Filter LoF if requested
    if lof_only:
        variants = [v for v in all_variants if v.get("lof") == "HC"]
    else:
        variants = all_variants

    # Summarize by consequence
    consequence_counts = {}
    for v in variants:
        csq = v.get("consequence", "unknown")
        consequence_counts[csq] = consequence_counts.get(csq, 0) + 1

    # Top rare variants (AF < 0.001)
    rare_lof = []
    for v in variants:
        af_exome = (v.get("exome") or {}).get("af", 1.0) or 1.0
        af_genome = (v.get("genome") or {}).get("af", 1.0) or 1.0
        af = min(af_exome, af_genome)
        if af < 0.001 and v.get("lof") == "HC":
            rare_lof.append({
                "variant_id": v.get("variant_id", ""),
                "consequence": v.get("consequence", ""),
                "lof": v.get("lof", ""),
                "af": round(af, 8),
            })

    return make_result("gnomad", gene_symbol, {
        "gene_id": gene_data.get("gene_id", ""),
        "symbol": gene_data.get("symbol", gene_symbol),
        "dataset": dataset,
        "total_variants": len(all_variants),
        "consequence_counts": consequence_counts,
        "rare_lof_variants": rare_lof[:20],
        "n_rare_lof": len(rare_lof),
    }, "ok")


# ── GWAS Catalog ──────────────────────────────────────────────────────────────
def gwas_catalog_get_associations(gene_symbol: str,
                                   p_threshold: float = 5e-8) -> Dict:
    """Fetch GWAS associations for a gene from GWAS Catalog."""
    params = {"geneName": gene_symbol, "size": 100}
    data = http_get(f"{GWAS_BASE}/associations/search/findByGene",
                    params=params, db_key="gwas")
    if not data:
        return make_result("gwas_catalog", gene_symbol, None, "error", "GWAS Catalog request failed")

    embedded = data.get("_embedded", {})
    assoc_list = embedded.get("associations", [])

    significant = []
    for assoc in assoc_list:
        pval = assoc.get("pvalue", 1.0)
        try:
            pval = float(pval)
        except (TypeError, ValueError):
            pval = 1.0
        if pval <= p_threshold:
            loci = assoc.get("loci", [{}])
            snps = []
            traits = []
            for loc in loci:
                for sa in loc.get("strongestRiskAlleles", []):
                    snps.append(sa.get("riskAlleleName", ""))
            study = assoc.get("study", {})
            for trait in study.get("diseaseTrait", [{}]):
                traits.append(trait.get("trait", ""))

            significant.append({
                "snp": snps[0] if snps else "",
                "p_value": pval,
                "or_beta": assoc.get("orPerCopyNum", assoc.get("betaNum", "")),
                "trait": traits[0] if traits else "",
                "pubmed_id": study.get("publicationInfo", {}).get("pubmedId", ""),
                "study_accession": study.get("accessionId", ""),
                "initial_sample_size": study.get("initialSampleSize", ""),
            })

    significant.sort(key=lambda x: x["p_value"])

    return make_result("gwas_catalog", gene_symbol, {
        "gene": gene_symbol,
        "total_associations": len(assoc_list),
        "significant_associations": significant,
        "n_significant": len(significant),
        "p_threshold": p_threshold,
    }, "ok")


# ── DisGeNET ──────────────────────────────────────────────────────────────────
def disgenet_get_diseases(ncbi_gene_id: str,
                           score_threshold: float = 0.3) -> Dict:
    """Fetch gene-disease associations from DisGeNET."""
    if not DISGENET_KEY:
        return make_result("disgenet", ncbi_gene_id, {
            "note": "DisGeNET requires free API key. Register at disgenet.org",
            "url": "https://www.disgenet.org/api/",
            "usage": "Set DISGENET_API_KEY environment variable",
        }, "guidance")

    headers = {"Authorization": f"Bearer {DISGENET_KEY}"}
    params = {"source": "ALL", "format": "json", "min_score": score_threshold}
    data = http_get(f"{DISGENET_BASE}/gda/gene/{ncbi_gene_id}",
                    params=params, headers=headers, db_key="disgenet")
    if not data:
        return make_result("disgenet", ncbi_gene_id, None, "error", "DisGeNET request failed")

    records = data if isinstance(data, list) else data.get("payload", [])
    diseases = []
    for rec in records[:50]:
        diseases.append({
            "disease_id": rec.get("diseaseid", ""),
            "disease_name": rec.get("disease_name", rec.get("diseaseName", "")),
            "score": rec.get("score", 0),
            "ei": rec.get("ei", 0),  # Evidence Index
            "disease_type": rec.get("disease_type", ""),
            "disease_class": rec.get("disease_class_name", ""),
            "n_pmids": rec.get("n_pmids", 0),
        })

    diseases.sort(key=lambda x: x["score"], reverse=True)
    return make_result("disgenet", ncbi_gene_id, {
        "n_diseases": len(diseases),
        "diseases": diseases,
        "score_threshold": score_threshold,
    }, "ok")


# ── Open Targets ──────────────────────────────────────────────────────────────
def opentargets_get_diseases(ensembl_gene_id: str, top_n: int = 20) -> Dict:
    """Fetch disease associations from Open Targets Platform."""
    query = """
    {
      target(ensemblId: "%s") {
        id
        approvedSymbol
        associatedDiseases(page: {index: 0, size: %d}) {
          rows {
            disease {
              id
              name
              therapeuticAreas { name }
            }
            score
            datatypeScores {
              componentId
              score
            }
          }
        }
      }
    }
    """ % (ensembl_gene_id, top_n)

    data = http_post(OT_BASE, json_body={"query": query},
                     headers={"Content-Type": "application/json"}, db_key="opentargets")
    if not data:
        return make_result("opentargets", ensembl_gene_id, None, "error", "OpenTargets GraphQL failed")

    target = data.get("data", {}).get("target", {})
    if not target:
        return make_result("opentargets", ensembl_gene_id, None, "not_found", "Target not found")

    rows = target.get("associatedDiseases", {}).get("rows", [])
    diseases = []
    for row in rows:
        disease = row.get("disease", {})
        diseases.append({
            "disease_id": disease.get("id", ""),
            "disease_name": disease.get("name", ""),
            "therapeutic_areas": [ta.get("name", "") for ta in disease.get("therapeuticAreas", [])],
            "overall_score": round(row.get("score", 0), 4),
            "datatype_scores": {d["componentId"]: round(d["score"], 4)
                                 for d in row.get("datatypeScores", [])},
        })

    return make_result("opentargets", ensembl_gene_id, {
        "symbol": target.get("approvedSymbol", ""),
        "ensembl_id": ensembl_gene_id,
        "n_diseases": len(diseases),
        "diseases": diseases,
    }, "ok")


def opentargets_get_drugs(ensembl_gene_id: str) -> Dict:
    """Fetch known drugs targeting a gene from Open Targets."""
    query = """
    {
      target(ensemblId: "%s") {
        approvedSymbol
        knownDrugs(size: 50) {
          rows {
            drug {
              id
              name
              maximumClinicalTrialPhase
              mechanismsOfAction { rows { actionType } }
            }
            mechanismOfAction
            disease { name }
          }
        }
      }
    }
    """ % ensembl_gene_id

    data = http_post(OT_BASE, json_body={"query": query},
                     headers={"Content-Type": "application/json"}, db_key="opentargets")
    if not data:
        return make_result("opentargets_drugs", ensembl_gene_id, None, "error", "Failed")

    target = data.get("data", {}).get("target", {})
    rows = target.get("knownDrugs", {}).get("rows", [])

    drugs = []
    seen = set()
    for row in rows:
        drug = row.get("drug", {})
        name = drug.get("name", "")
        if name in seen:
            continue
        seen.add(name)
        drugs.append({
            "drug_id": drug.get("id", ""),
            "drug_name": name,
            "max_phase": drug.get("maximumClinicalTrialPhase", 0),
            "mechanism": row.get("mechanismOfAction", ""),
            "disease": row.get("disease", {}).get("name", ""),
        })

    drugs.sort(key=lambda x: x["max_phase"] or 0, reverse=True)
    return make_result("opentargets_drugs", ensembl_gene_id, {
        "symbol": target.get("approvedSymbol", ""),
        "n_drugs": len(drugs),
        "drugs": drugs,
    }, "ok")
