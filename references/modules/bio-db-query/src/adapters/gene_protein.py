"""
gene_protein.py – Adapters for NCBI Gene, UniProt, Ensembl, NCBI Protein
"""
import re
import time
import logging
from typing import Dict, List, Optional, Any
from ..db_query_engine import http_get, http_post, make_result, NCBI_API_KEY

logger = logging.getLogger("adapter.gene_protein")

NCBI_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
UNIPROT_BASE = "https://rest.uniprot.org/uniprotkb"
ENSEMBL_BASE = "https://rest.ensembl.org"

ENSEMBL_SPECIES_MAP = {
    "human": "homo_sapiens",
    "homo_sapiens": "homo_sapiens",
    "mouse": "mus_musculus",
    "mus_musculus": "mus_musculus",
    "rat": "rattus_norvegicus",
    "rattus_norvegicus": "rattus_norvegicus",
}
NCBI_ORGANISM_MAP = {
    "human": "Homo sapiens",
    "homo_sapiens": "Homo sapiens",
    "mouse": "Mus musculus",
    "mus_musculus": "Mus musculus",
    "rat": "Rattus norvegicus",
    "rattus_norvegicus": "Rattus norvegicus",
}
UNIPROT_TAXON_MAP = {
    "human": 9606,
    "homo_sapiens": 9606,
    "mouse": 10090,
    "mus_musculus": 10090,
    "rat": 10116,
    "rattus_norvegicus": 10116,
}


def normalize_ensembl_species(species: str) -> str:
    key = (species or "").strip().lower()
    return ENSEMBL_SPECIES_MAP.get(key, "homo_sapiens")


def species_to_ncbi_organism(species: str) -> str:
    key = (species or "").strip().lower()
    return NCBI_ORGANISM_MAP.get(key, "Homo sapiens")


def species_to_uniprot_taxon(species: str) -> int:
    key = (species or "").strip().lower()
    return UNIPROT_TAXON_MAP.get(key, 9606)


# ── NCBI Gene ─────────────────────────────────────────────────────────────────
def ncbi_gene_search(symbol: str, organism: str = "Homo sapiens") -> Dict:
    """Search NCBI Gene by symbol, return top hit summary."""
    params = {
        "db": "gene",
        "term": f"{symbol}[Gene Name] AND {organism}[Organism] AND alive[prop]",
        "retmode": "json",
        "retmax": 3,
    }
    if NCBI_API_KEY:
        params["api_key"] = NCBI_API_KEY

    data = http_get(f"{NCBI_BASE}/esearch.fcgi", params=params, db_key="ncbi")
    if not data:
        return make_result("ncbi_gene", symbol, None, "error", "Search failed")

    ids = data.get("esearchresult", {}).get("idlist", [])
    if not ids:
        return make_result("ncbi_gene", symbol, None, "not_found", f"No gene found for {symbol}")

    gene_id = ids[0]
    summary = ncbi_gene_summary(gene_id)
    return make_result("ncbi_gene", symbol, summary, "ok")


def ncbi_gene_summary(gene_id: str) -> Optional[Dict]:
    """Fetch gene summary by NCBI Gene ID."""
    params = {"db": "gene", "id": gene_id, "retmode": "json"}
    if NCBI_API_KEY:
        params["api_key"] = NCBI_API_KEY
    data = http_get(f"{NCBI_BASE}/esummary.fcgi", params=params, db_key="ncbi")
    if not data:
        return None
    result = data.get("result", {})
    gene_data = result.get(str(gene_id), {})
    return {
        "gene_id": gene_id,
        "symbol": gene_data.get("name", ""),
        "full_name": gene_data.get("description", ""),
        "chromosome": gene_data.get("chromosome", ""),
        "map_location": gene_data.get("maplocation", ""),
        "summary": gene_data.get("summary", ""),
        "aliases": gene_data.get("otheraliases", ""),
        "organism": gene_data.get("organism", {}).get("scientificname", ""),
        "genomic_info": gene_data.get("genomicinfo", []),
    }


def ncbi_gene_sequence(gene_id: str, seq_type: str = "mRNA") -> Optional[str]:
    """Fetch mRNA or genomic sequence for a gene."""
    db = "nuccore"
    params = {
        "db": db,
        "term": f"{gene_id}[Gene ID] AND RefSeq[Filter] AND mRNA[Filter]",
        "retmode": "json", "retmax": 20,
    }
    if NCBI_API_KEY:
        params["api_key"] = NCBI_API_KEY
    search = http_get(f"{NCBI_BASE}/esearch.fcgi", params=params, db_key="ncbi")
    if not search:
        return None
    ids = search.get("esearchresult", {}).get("idlist", [])
    if not ids:
        return None

    # Prefer curated RefSeq accessions (NM_) over predicted models (XM_).
    summary_params = {"db": db, "id": ",".join(ids), "retmode": "json"}
    if NCBI_API_KEY:
        summary_params["api_key"] = NCBI_API_KEY
    summary = http_get(f"{NCBI_BASE}/esummary.fcgi", params=summary_params, db_key="ncbi") or {}
    result = summary.get("result", {})
    selected_id = ids[0]
    for uid in ids:
        acc = ((result.get(uid) or {}).get("accessionversion") or "").upper()
        if acc.startswith("NM_"):
            selected_id = uid
            break
    else:
        for uid in ids:
            acc = ((result.get(uid) or {}).get("accessionversion") or "").upper()
            if acc.startswith("NR_"):
                selected_id = uid
                break

    fetch_params = {"db": db, "id": selected_id, "rettype": "fasta", "retmode": "text"}
    if NCBI_API_KEY:
        fetch_params["api_key"] = NCBI_API_KEY
    return http_get(f"{NCBI_BASE}/efetch.fcgi", params=fetch_params, db_key="ncbi")


# ── UniProt ───────────────────────────────────────────────────────────────────
UNIPROT_FIELDS = (
    "accession,gene_names,protein_name,sequence,go,keyword,"
    "cc_function,cc_subcellular_location,ft_domain,ft_mod_res,"
    "xref_pdb,xref_string,length,mass,organism_name,cc_disease"
)


def uniprot_search(symbol: str, reviewed: bool = True, species: str = "human") -> Dict:
    """Search UniProt for a gene symbol in the selected species."""
    organism_taxid = species_to_uniprot_taxon(species)
    reviewed_filter = " AND reviewed:true" if reviewed else ""
    params = {
        "query": f"gene_exact:{symbol} AND organism_id:{organism_taxid}{reviewed_filter}",
        "format": "json",
        "fields": UNIPROT_FIELDS,
        "size": 1,
    }
    data = http_get(f"{UNIPROT_BASE}/search", params=params, db_key="uniprot")
    if not data:
        return make_result("uniprot", symbol, None, "error", "Request failed")

    results = data.get("results", [])
    if not results:
        # Fallback: try without reviewed filter
        if reviewed:
            return uniprot_search(symbol, reviewed=False, species=species)
        return make_result("uniprot", symbol, None, "not_found", f"No UniProt entry for {symbol}")

    entry = results[0]
    parsed = _parse_uniprot_entry(entry)
    return make_result("uniprot", symbol, parsed, "ok")


def uniprot_get_by_accession(accession: str) -> Dict:
    """Fetch UniProt entry by accession."""
    data = http_get(f"{UNIPROT_BASE}/{accession}.json", db_key="uniprot")
    if not data:
        return make_result("uniprot", accession, None, "error", "Not found")
    return make_result("uniprot", accession, _parse_uniprot_entry(data), "ok")


def _parse_uniprot_entry(entry: Dict) -> Dict:
    """Parse UniProt JSON entry into clean dict."""
    acc = entry.get("primaryAccession", "")
    gene_names = entry.get("genes", [])
    primary_gene = ""
    if gene_names:
        gn = gene_names[0]
        primary_gene = gn.get("geneName", {}).get("value", "")

    protein_name = ""
    pn = entry.get("proteinDescription", {})
    rec = pn.get("recommendedName", {})
    if rec:
        protein_name = rec.get("fullName", {}).get("value", "")

    # Function
    function_text = ""
    for comment in entry.get("comments", []):
        if comment.get("commentType") == "FUNCTION":
            texts = comment.get("texts", [])
            if texts:
                function_text = texts[0].get("value", "")
                break

    # Subcellular location
    subcell = []
    for comment in entry.get("comments", []):
        if comment.get("commentType") == "SUBCELLULAR LOCATION":
            for loc in comment.get("subcellularLocations", []):
                loc_val = loc.get("location", {}).get("value", "")
                if loc_val:
                    subcell.append(loc_val)

    # Domains from features
    domains = []
    ptm_sites = []
    for feat in entry.get("features", []):
        ft = feat.get("type", "")
        desc = feat.get("description", "")
        start = feat.get("location", {}).get("start", {}).get("value", "")
        end = feat.get("location", {}).get("end", {}).get("value", "")
        if ft == "Domain":
            domains.append({"name": desc, "start": start, "end": end})
        elif ft == "Modified residue":
            ptm_sites.append({"description": desc, "position": start})

    # PDB cross-refs
    pdb_ids = []
    for xref in entry.get("uniProtKBCrossReferences", []):
        if xref.get("database") == "PDB":
            pdb_ids.append(xref.get("id", ""))

    # GO terms
    go_terms = {"biological_process": [], "molecular_function": [], "cellular_component": []}
    for xref in entry.get("uniProtKBCrossReferences", []):
        if xref.get("database") == "GO":
            go_id = xref.get("id", "")
            props = {p.get("key", ""): p.get("value", "") for p in xref.get("properties", [])}
            term = props.get("GoTerm", "")
            aspect = props.get("GoEvidenceType", "")
            if term.startswith("P:"):
                go_terms["biological_process"].append({"id": go_id, "term": term[2:]})
            elif term.startswith("F:"):
                go_terms["molecular_function"].append({"id": go_id, "term": term[2:]})
            elif term.startswith("C:"):
                go_terms["cellular_component"].append({"id": go_id, "term": term[2:]})

    seq = entry.get("sequence", {})
    return {
        "accession": acc,
        "gene_name": primary_gene,
        "protein_name": protein_name,
        "organism": entry.get("organism", {}).get("scientificName", ""),
        "length": seq.get("length", 0),
        "mass": seq.get("molWeight", 0),
        "sequence": seq.get("value", ""),
        "function": function_text,
        "subcellular_location": subcell,
        "domains": domains,
        "ptm_sites_uniprot": ptm_sites,
        "pdb_ids": pdb_ids[:10],
        "go_terms": go_terms,
        "keywords": [kw.get("name", "") for kw in entry.get("keywords", [])],
    }


# ── Ensembl ───────────────────────────────────────────────────────────────────
ENSEMBL_HEADERS = {"Content-Type": "application/json", "Accept": "application/json"}


def ensembl_lookup(symbol: str, species: str = "homo_sapiens") -> Dict:
    """Look up gene by symbol in Ensembl."""
    species_name = normalize_ensembl_species(species)
    url = f"{ENSEMBL_BASE}/lookup/symbol/{species_name}/{symbol}"
    data = http_get(url, params={"expand": 1}, headers=ENSEMBL_HEADERS, db_key="ensembl")
    if not data or "error" in str(data).lower()[:50]:
        return make_result("ensembl", symbol, None, "not_found", "Symbol not found")

    transcripts = data.get("Transcript", [])
    canonical = None
    for t in transcripts:
        if t.get("is_canonical") == 1:
            canonical = t
            break
    if not canonical and transcripts:
        canonical = transcripts[0]
    strand = int(data.get("strand", 0) or 0)
    canonical_tss = 0
    if canonical:
        if strand == -1:
            canonical_tss = int(canonical.get("end", 0) or 0)
        else:
            canonical_tss = int(canonical.get("start", 0) or 0)
    if not canonical_tss:
        canonical_tss = int(data.get("end", 0) if strand == -1 else data.get("start", 0))

    parsed = {
        "ensembl_gene_id": data.get("id", ""),
        "symbol": data.get("display_name", symbol),
        "description": data.get("description", ""),
        "biotype": data.get("biotype", ""),
        "chromosome": data.get("seq_region_name", ""),
        "start": data.get("start", 0),
        "end": data.get("end", 0),
        "strand": data.get("strand", 0),
        "assembly": data.get("assembly_name", "GRCh38"),
        "canonical_transcript": canonical.get("id", "") if canonical else "",
        "canonical_tss": canonical_tss,
        "species": species_name,
        "transcript_count": len(transcripts),
    }
    return make_result("ensembl", symbol, parsed, "ok")


def ensembl_get_promoter_sequence(ensembl_gene_id: str,
                                   upstream: int = 2000,
                                   downstream: int = 200,
                                   species: str = "homo_sapiens") -> Dict:
    """Fetch promoter sequence around canonical TSS from Ensembl."""
    species_name = normalize_ensembl_species(species)
    lookup_url = f"{ENSEMBL_BASE}/lookup/id/{ensembl_gene_id}"
    lookup = http_get(lookup_url, params={"expand": 1}, headers=ENSEMBL_HEADERS, db_key="ensembl")
    if not lookup:
        return make_result("ensembl_promoter", ensembl_gene_id, None, "error", "Ensembl ID lookup failed")

    strand = int(lookup.get("strand", 0) or 0)
    chrom = str(lookup.get("seq_region_name", "") or "")
    if not chrom or strand not in (-1, 1):
        return make_result("ensembl_promoter", ensembl_gene_id, None, "error", "Missing chromosome/strand")

    transcripts = lookup.get("Transcript", []) or []
    canonical = None
    for t in transcripts:
        if t.get("is_canonical") == 1:
            canonical = t
            break
    if not canonical and transcripts:
        canonical = transcripts[0]

    if canonical:
        tss = int(canonical.get("end", 0) if strand == -1 else canonical.get("start", 0))
    else:
        tss = int(lookup.get("end", 0) if strand == -1 else lookup.get("start", 0))
    if tss <= 0:
        return make_result("ensembl_promoter", ensembl_gene_id, None, "error", "Invalid TSS")

    if strand == 1:
        region_start = max(1, tss - int(upstream))
        region_end = tss + int(downstream)
    else:
        region_start = max(1, tss - int(downstream))
        region_end = tss + int(upstream)

    seq_url = f"{ENSEMBL_BASE}/sequence/region/{species_name}/{chrom}:{region_start}..{region_end}:{strand}"
    seq = http_get(seq_url, params={"content-type": "text/plain"},
                   headers={"Accept": "text/plain"}, db_key="ensembl")
    if not seq:
        return make_result("ensembl_promoter", ensembl_gene_id, None, "error", "Sequence fetch failed")
    promoter = str(seq).strip().upper()
    return make_result("ensembl_promoter", ensembl_gene_id,
                       {
                           "promoter_sequence": promoter,
                           "upstream_bp": int(upstream),
                           "downstream_bp": int(downstream),
                           "tss_genomic": tss,
                           "strand": strand,
                           "chromosome": chrom,
                           "region_start": region_start,
                           "region_end": region_end,
                           "species": species_name,
                       }, "ok")
