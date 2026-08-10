"""
pathway_drug.py – Adapters for KEGG, Reactome, GO enrichment,
                  ChEMBL, PubChem, DrugBank, BindingDB,
                  TCM (TCMSP/HERB), molecular docking prep
"""
import logging
from typing import Dict, List, Optional
from ..db_query_engine import http_get, http_post, make_result

logger = logging.getLogger("adapter.pathway_drug")

KEGG_BASE     = "https://rest.kegg.jp"
REACTOME_BASE = "https://reactome.org/ContentService"
GPROFILER_URL = "https://biit.cs.ut.ee/gprofiler/api/gost/profile/"
CHEMBL_BASE   = "https://www.ebi.ac.uk/chembl/api/data"
PUBCHEM_BASE  = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"
BINDINGDB_BASE = "https://www.bindingdb.org/axis2/services/BDBService"


# ── KEGG ──────────────────────────────────────────────────────────────────────
def kegg_get_gene_pathways(gene_symbol: str) -> Dict:
    """Get KEGG pathways for a human gene."""
    # Step 1: find KEGG gene ID
    find_data = http_get(f"{KEGG_BASE}/find/hsa/{gene_symbol}", db_key="kegg")
    if not find_data or not isinstance(find_data, str):
        return make_result("kegg", gene_symbol, None, "error", "KEGG find failed")

    lines = [l.strip() for l in find_data.strip().split("\n") if l.strip()]
    if not lines:
        return make_result("kegg", gene_symbol, None, "not_found", f"Gene {gene_symbol} not in KEGG")

    # Parse: "hsa:7157\tTP53, TRP53; tumor protein p53"
    kegg_id = lines[0].split("\t")[0].strip()  # e.g. "hsa:7157"

    # Step 2: get pathways
    path_data = http_get(f"{KEGG_BASE}/link/pathway/{kegg_id}", db_key="kegg")
    if not path_data or not isinstance(path_data, str):
        return make_result("kegg", gene_symbol, {"kegg_id": kegg_id, "pathways": []}, "ok")

    pathway_ids = []
    for line in path_data.strip().split("\n"):
        parts = line.strip().split("\t")
        if len(parts) >= 2:
            pid = parts[1].strip()  # e.g. "path:hsa04110"
            if pid.startswith("path:hsa"):
                pathway_ids.append(pid.replace("path:", ""))

    # Step 3: get pathway names
    pathways = []
    for pid in pathway_ids[:20]:
        info = http_get(f"{KEGG_BASE}/get/{pid}", db_key="kegg")
        name = ""
        if info and isinstance(info, str):
            for line in info.split("\n"):
                if line.startswith("NAME"):
                    name = line.replace("NAME", "").strip().rstrip(" - Homo sapiens (human)")
                    break
        pathways.append({"pathway_id": pid, "name": name})

    return make_result("kegg", gene_symbol, {
        "kegg_gene_id": kegg_id,
        "n_pathways": len(pathways),
        "pathways": pathways,
    }, "ok")


def kegg_get_pathway_genes(pathway_id: str) -> Dict:
    """Get all genes in a KEGG pathway."""
    data = http_get(f"{KEGG_BASE}/link/hsa/{pathway_id}", db_key="kegg")
    if not data or not isinstance(data, str):
        return make_result("kegg_pathway", pathway_id, None, "error", "Failed")

    genes = []
    for line in data.strip().split("\n"):
        parts = line.strip().split("\t")
        if len(parts) >= 2:
            genes.append(parts[1].replace("hsa:", ""))

    return make_result("kegg_pathway", pathway_id, {
        "pathway_id": pathway_id,
        "n_genes": len(genes),
        "entrez_ids": genes,
    }, "ok")


# ── Reactome ──────────────────────────────────────────────────────────────────
def reactome_get_pathways(uniprot_accession: str) -> Dict:
    """Get Reactome pathways for a protein."""
    params = {"species": 9606}
    data = http_get(f"{REACTOME_BASE}/data/pathways/low/entity/{uniprot_accession}",
                    params=params, db_key="reactome")
    if not data:
        return make_result("reactome", uniprot_accession, None, "error", "Reactome request failed")

    pathways = []
    for p in (data if isinstance(data, list) else []):
        pathways.append({
            "pathway_id": p.get("stId", ""),
            "name": p.get("displayName", ""),
            "species": p.get("speciesName", ""),
            "is_inferred": p.get("isInferred", False),
        })

    return make_result("reactome", uniprot_accession, {
        "n_pathways": len(pathways),
        "pathways": pathways,
    }, "ok")


# ── g:Profiler (GO/KEGG/Reactome enrichment) ──────────────────────────────────
def gprofiler_enrichment(gene_list: List[str],
                          organism: str = "hsapiens",
                          sources: Optional[List[str]] = None) -> Dict:
    """
    Run ORA enrichment via g:Profiler API.
    sources: ['GO:BP','GO:MF','GO:CC','KEGG','REAC','WP']
    """
    if sources is None:
        sources = ["GO:BP", "GO:MF", "GO:CC", "KEGG", "REAC"]

    body = {
        "organism": organism,
        "query": gene_list,
        "sources": sources,
        "user_threshold": 0.05,
        "significance_threshold_method": "fdr",
        "no_evidences": False,
    }
    data = http_post(GPROFILER_URL, json_body=body,
                     headers={"Content-Type": "application/json"}, db_key="default")
    if not data:
        return make_result("gprofiler", "gene_list", None, "error", "g:Profiler request failed")

    results = data.get("result", [])
    enriched = []
    for r in results:
        if r.get("significant", False):
            enriched.append({
                "source": r.get("source", ""),
                "term_id": r.get("native", ""),
                "term_name": r.get("name", ""),
                "p_value": r.get("p_value", 1),
                "fdr": r.get("p_value", 1),  # g:Profiler returns adjusted p
                "intersection_size": r.get("intersection_size", 0),
                "term_size": r.get("term_size", 0),
                "genes": r.get("intersections", []),
            })

    enriched.sort(key=lambda x: x["p_value"])
    return make_result("gprofiler", "gene_list", {
        "n_enriched": len(enriched),
        "enriched_terms": enriched,
        "sources": sources,
    }, "ok")


# ── ChEMBL ────────────────────────────────────────────────────────────────────
def chembl_get_drugs_for_target(gene_symbol: str,
                                  pchembl_min: float = 6.0) -> Dict:
    """Get drugs/compounds targeting a gene from ChEMBL."""
    # Step 1: find target
    params = {"q": gene_symbol, "organism": "Homo sapiens", "format": "json", "limit": 3}
    target_data = http_get(f"{CHEMBL_BASE}/target/search", params=params, db_key="chembl")
    if not target_data:
        return make_result("chembl", gene_symbol, None, "error", "ChEMBL target search failed")

    targets = target_data.get("targets", [])
    if not targets:
        return make_result("chembl", gene_symbol, None, "not_found", "No ChEMBL target found")

    target_id = targets[0].get("target_chembl_id", "")
    target_name = targets[0].get("pref_name", "")

    # Step 2: get activities
    act_params = {
        "target_chembl_id": target_id,
        "pchembl_value__gte": pchembl_min,
        "assay_type": "B",
        "format": "json",
        "limit": 100,
    }
    act_data = http_get(f"{CHEMBL_BASE}/activity", params=act_params, db_key="chembl")
    if not act_data:
        return make_result("chembl", gene_symbol, {"target_id": target_id, "compounds": []}, "ok")

    activities = act_data.get("activities", [])
    compounds = []
    seen = set()
    for act in activities:
        mol_id = act.get("molecule_chembl_id", "")
        if mol_id in seen:
            continue
        seen.add(mol_id)
        compounds.append({
            "chembl_id": mol_id,
            "compound_name": act.get("molecule_pref_name", ""),
            "standard_type": act.get("standard_type", ""),
            "standard_value": act.get("standard_value", ""),
            "standard_units": act.get("standard_units", ""),
            "pchembl_value": act.get("pchembl_value", ""),
            "assay_id": act.get("assay_chembl_id", ""),
        })

    return make_result("chembl", gene_symbol, {
        "target_chembl_id": target_id,
        "target_name": target_name,
        "n_compounds": len(compounds),
        "compounds": compounds,
        "pchembl_threshold": pchembl_min,
    }, "ok")


# ── PubChem ───────────────────────────────────────────────────────────────────
def pubchem_get_compound(name_or_cid: str) -> Dict:
    """Fetch compound info from PubChem by name or CID."""
    if str(name_or_cid).isdigit():
        url = f"{PUBCHEM_BASE}/compound/cid/{name_or_cid}/JSON"
    else:
        url = f"{PUBCHEM_BASE}/compound/name/{name_or_cid}/JSON"

    data = http_get(url, db_key="pubchem")
    if not data:
        return make_result("pubchem", str(name_or_cid), None, "error", "PubChem request failed")

    compounds = data.get("PC_Compounds", [])
    if not compounds:
        return make_result("pubchem", str(name_or_cid), None, "not_found", "Compound not found")

    cmpd = compounds[0]
    props = {}
    for p in cmpd.get("props", []):
        urn = p.get("urn", {})
        label = urn.get("label", "")
        name_key = urn.get("name", "")
        val = p.get("value", {})
        key = f"{label}_{name_key}".strip("_")
        props[key] = list(val.values())[0] if val else ""

    cid = cmpd.get("id", {}).get("id", {}).get("cid", "")
    return make_result("pubchem", str(name_or_cid), {
        "cid": cid,
        "iupac_name": props.get("IUPAC Name_Preferred", props.get("IUPAC Name_", "")),
        "molecular_formula": props.get("Molecular Formula_", ""),
        "molecular_weight": props.get("Molecular Weight_", ""),
        "canonical_smiles": props.get("SMILES_Canonical", ""),
        "isomeric_smiles": props.get("SMILES_Isomeric", ""),
        "inchi": props.get("InChI_Standard", ""),
        "inchikey": props.get("InChIKey_Standard", ""),
        "xlogp": props.get("Log P_XLogP3", ""),
        "h_bond_donors": props.get("Count_Hydrogen Bond Donor", ""),
        "h_bond_acceptors": props.get("Count_Hydrogen Bond Acceptor", ""),
        "rotatable_bonds": props.get("Count_Rotatable Bond", ""),
        "tpsa": props.get("Topological Polar Surface Area_", ""),
        "url_3d": f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/{cid}/record/SDF?record_type=3d",
    }, "ok")


# ── TCM (TCMSP) ───────────────────────────────────────────────────────────────
def tcmsp_get_herb_ingredients(herb_name: str,
                                ob_threshold: float = 30.0,
                                dl_threshold: float = 0.18) -> Dict:
    """
    Get active ingredients from TCMSP for a TCM herb.
    Filters by OB (oral bioavailability) >= 30% and DL (drug-likeness) >= 0.18.
    Note: TCMSP web scraping; for bulk use download the database.
    """
    # TCMSP API endpoint (may require session)
    url = "https://old.tcmsp-e.com/tcmsp.php"
    params = {"qr": herb_name, "qsr": "herb_name"}
    data = http_get(url, params=params, db_key="default")

    if not data or (isinstance(data, str) and len(data) < 200):
        return make_result("tcmsp", herb_name, {
            "note": "TCMSP requires web session. Use HERB API or local database for programmatic access.",
            "herb_url": f"https://old.tcmsp-e.com/tcmsp.php?qr={herb_name}&qsr=herb_name",
            "herb_api": "https://herb.ac.cn/",
            "filters": {"OB_threshold": ob_threshold, "DL_threshold": dl_threshold},
            "best_practice": (
                "1. Download TCMSP database from tcmsp-e.com\n"
                "2. Filter: OB >= 30% AND DL >= 0.18\n"
                "3. Get targets via SwissTargetPrediction or TCMSP target tab\n"
                "4. Intersect with disease targets from DisGeNET/OMIM\n"
                "5. Build PPI network via STRING\n"
                "6. Pathway enrichment via KEGG/GO"
            ),
        }, "guidance")

    return make_result("tcmsp", herb_name, {"raw": str(data)[:500]}, "partial")


def herb_api_search(herb_name: str) -> Dict:
    """Search HERB database for TCM herb information."""
    params = {"keyword": herb_name}
    data = http_get("https://herb.ac.cn/api/herb/search", params=params, db_key="default")
    if not data:
        return make_result("herb", herb_name, {
            "note": "HERB API: https://herb.ac.cn/",
            "url": f"https://herb.ac.cn/#/herb?keyword={herb_name}",
        }, "guidance")

    herbs = data.get("data", data if isinstance(data, list) else [])
    results = []
    for h in (herbs if isinstance(herbs, list) else [])[:5]:
        results.append({
            "herb_id": h.get("herb_id", h.get("id", "")),
            "herb_name_cn": h.get("herb_cn_name", h.get("name_cn", "")),
            "herb_name_en": h.get("herb_en_name", h.get("name_en", "")),
            "pinyin": h.get("pinyin", ""),
            "n_ingredients": h.get("ingredient_count", 0),
            "n_targets": h.get("target_count", 0),
        })

    return make_result("herb", herb_name, {"herbs": results}, "ok")
