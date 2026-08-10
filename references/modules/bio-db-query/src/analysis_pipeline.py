"""
analysis_pipeline.py  —  Gene Analysis Pipeline (v4.2)
=======================================================
Architecture: 3-wave parallel execution
  Wave 1 (P0 core, ~3s):  NCBI Gene + UniProt + Ensembl  → extract IDs
  Wave 2 (P1 fast, ~8s):  Structure + Expression + Interactions + Variants
                           + Pathways + Drugs + Regulation (all parallel)
  Wave 3 (P2/P3, ~15s):   ncRNA + Immune + PTM + ORF/Peptide + Protein
                           (only for relevant modes)

Mode-based step filtering avoids running irrelevant databases.
No LLM API calls — pure Python.
"""

from __future__ import annotations

import time
import logging
from typing import Dict, List, Optional, Any

from .db_query_engine import run_parallel, make_result, http_get

# ── Adapter imports (lazy where possible) ────────────────────────────────────
from .adapters.gene_protein   import (ncbi_gene_search, uniprot_search,
                                       ensembl_lookup, ensembl_get_promoter_sequence,
                                       ncbi_gene_sequence, species_to_ncbi_organism)
from .adapters.structure      import pdb_search_by_gene, alphafold_get
from .adapters.expression     import (gtex_get_expression, gtex_symbol_to_gencode,
                                       geo_search_datasets)
from .adapters.interaction    import string_get_interactions, string_get_network
from .adapters.regulation     import (jaspar_search_tf, scan_promoter_for_tf_sites,
                                       mirdb_get_targets, mirtarbase_get_targets,
                                       ucsc_get_cpg_islands)
from .adapters.ptm_rnamod     import (phosphositeplus_get_ptm, dbptm_get_ptm,
                                       rmbase_get_modifications, m6a_atlas_get)
from .adapters.variant_disease import (clinvar_get_variants, gnomad_get_variants,
                                        gwas_catalog_get_associations,
                                        disgenet_get_diseases, opentargets_get_diseases,
                                        opentargets_get_drugs)
from .adapters.pathway_drug   import (kegg_get_gene_pathways, reactome_get_pathways,
                                       gprofiler_enrichment, chembl_get_drugs_for_target,
                                       herb_api_search)
from .adapters.design_tools   import design_sirna, design_primers
from .adapters.ncrna_interaction import (
    encori_mirna_target, encori_cerna_network, encori_rbp_binding,
    circbase_search, circfunbase_get_info, circrnadisease_search,
    lncrnadisease_search, lnc2cancer_search, postar3_rbp_sites, rnadisease_search,
)
from .adapters.immune_metabolic import (
    timer2_immune_estimation, tisidb_gene_immune, immport_gene_info,
    hmdb_gene_metabolites, pharmgkb_gene_info, ttd_target_info, omim_gene_search,
)
from .adapters.orf_peptide      import query_orf_peptide
from .adapters.protein_advanced import query_protein_advanced
from .adapters.ptm_advanced     import query_ptm_advanced

logger = logging.getLogger("analysis_pipeline")

# ── Mode → step groups ────────────────────────────────────────────────────────
# Each mode lists which wave-2 and wave-3 groups to run.
# Wave 1 (P0 core) always runs.
MODE_STEPS: Dict[str, Dict[str, bool]] = {
    "comprehensive": {
        "structure": True, "expression": True, "interaction": True,
        "regulation": True, "ptm": True, "rna_mod": True,
        "variant": True, "drug": True, "pathway": True,
        "design": True, "tcm": False,
        "ncrna": True, "immune": True,
        "orf_peptide": True, "protein_advanced": True, "ptm_advanced": True,
    },
    "quick": {
        "structure": True, "expression": True, "interaction": True,
        "regulation": False, "ptm": False, "rna_mod": False,
        "variant": False, "drug": False, "pathway": True,
        "design": False, "tcm": False,
        "ncrna": False, "immune": False,
        "orf_peptide": False, "protein_advanced": False, "ptm_advanced": False,
    },
    "tcm": {
        "structure": False, "expression": True, "interaction": True,
        "regulation": False, "ptm": False, "rna_mod": False,
        "variant": False, "drug": True, "pathway": True,
        "design": False, "tcm": True,
        "ncrna": False, "immune": False,
        "orf_peptide": False, "protein_advanced": False, "ptm_advanced": False,
    },
    "mirna": {
        "structure": False, "expression": True, "interaction": True,
        "regulation": True, "ptm": False, "rna_mod": True,
        "variant": False, "drug": False, "pathway": True,
        "design": False, "tcm": False,
        "ncrna": True, "immune": False,
        "orf_peptide": False, "protein_advanced": False, "ptm_advanced": False,
    },
    "variant": {
        "structure": False, "expression": False, "interaction": False,
        "regulation": False, "ptm": False, "rna_mod": False,
        "variant": True, "drug": True, "pathway": False,
        "design": False, "tcm": False,
        "ncrna": False, "immune": False,
        "orf_peptide": False, "protein_advanced": False, "ptm_advanced": False,
    },
    "drug_target": {
        "structure": True, "expression": True, "interaction": True,
        "regulation": False, "ptm": False, "rna_mod": False,
        "variant": True, "drug": True, "pathway": True,
        "design": False, "tcm": False,
        "ncrna": False, "immune": False,
        "orf_peptide": False, "protein_advanced": False, "ptm_advanced": False,
    },
    "ncrna": {
        "structure": False, "expression": True, "interaction": False,
        "regulation": True, "ptm": False, "rna_mod": True,
        "variant": False, "drug": False, "pathway": False,
        "design": False, "tcm": False,
        "ncrna": True, "immune": False,
        "orf_peptide": False, "protein_advanced": False, "ptm_advanced": False,
    },
    "immune": {
        "structure": False, "expression": True, "interaction": True,
        "regulation": False, "ptm": False, "rna_mod": False,
        "variant": False, "drug": True, "pathway": True,
        "design": False, "tcm": False,
        "ncrna": False, "immune": True,
        "orf_peptide": False, "protein_advanced": False, "ptm_advanced": False,
    },
    "orf": {
        "structure": False, "expression": False, "interaction": False,
        "regulation": False, "ptm": False, "rna_mod": False,
        "variant": False, "drug": False, "pathway": False,
        "design": False, "tcm": False,
        "ncrna": False, "immune": False,
        "orf_peptide": True, "protein_advanced": False, "ptm_advanced": False,
    },
    "peptide": {
        "structure": False, "expression": False, "interaction": False,
        "regulation": False, "ptm": False, "rna_mod": False,
        "variant": False, "drug": False, "pathway": False,
        "design": False, "tcm": False,
        "ncrna": False, "immune": False,
        "orf_peptide": True, "protein_advanced": False, "ptm_advanced": False,
    },
    "protein": {
        "structure": True, "expression": False, "interaction": True,
        "regulation": False, "ptm": True, "rna_mod": False,
        "variant": False, "drug": False, "pathway": False,
        "design": False, "tcm": False,
        "ncrna": False, "immune": False,
        "orf_peptide": False, "protein_advanced": True, "ptm_advanced": False,
    },
    "ptm_advanced": {
        "structure": False, "expression": False, "interaction": False,
        "regulation": False, "ptm": True, "rna_mod": False,
        "variant": False, "drug": False, "pathway": False,
        "design": False, "tcm": False,
        "ncrna": False, "immune": False,
        "orf_peptide": False, "protein_advanced": False, "ptm_advanced": True,
    },
}

# Default TFs for promoter scan
DEFAULT_TF_LIST = [
    "TP53", "MYC", "SP1", "E2F1", "CTCF", "STAT3",
    "HIF1A", "YY1", "EGR1", "KLF4",
]


class GeneAnalysisPipeline:
    """
    Full multi-database analysis pipeline for a single gene.

    3-wave parallel execution:
      Wave 1 (~3s):  P0 core DBs → extract IDs
      Wave 2 (~8s):  All P1 DBs in parallel (mode-filtered)
      Wave 3 (~15s): All P2/P3 DBs in parallel (mode-filtered)

    Usage:
        pipeline = GeneAnalysisPipeline("TP53", mode="drug_target")
        results = pipeline.run()
    """

    def __init__(
        self,
        gene_symbol: str,
        species: str = "human",
        max_workers: int = 16,
        mode: str = "comprehensive",
        herb_name: str = "",
        disease_name: str = "",
        string_score_threshold: float = 0.4,
        mirdb_score_threshold: float = 80,
        sirna_count: int = 10,
        primer_count: int = 5,
        cache_ttl_days: int = 7,
        mirdb_local: Optional[str] = None,
        mirtarbase_local: Optional[str] = None,
        psp_local_dir: Optional[str] = None,
        disgenet_gene_id: Optional[str] = None,
        output_dir: str = ".",
    ):
        self.gene = gene_symbol.upper()
        self.species = species
        self.max_workers = max_workers
        self.mode = mode
        self.herb_name = herb_name
        self.disease_name = disease_name
        self.string_score_threshold = string_score_threshold
        self.mirdb_score_threshold = mirdb_score_threshold
        self.sirna_count = sirna_count
        self.primer_count = primer_count
        self.cache_ttl_days = cache_ttl_days
        self.mirdb_local = mirdb_local
        self.mirtarbase_local = mirtarbase_local
        self.psp_local_dir = psp_local_dir
        self.disgenet_gene_id = disgenet_gene_id
        self.output_dir = output_dir
        self.results: Dict[str, Any] = {}
        self._start_time: Optional[float] = None

        # IDs extracted from Wave 1
        self._uniprot_acc: Optional[str] = None
        self._ensembl_id: Optional[str] = None
        self._ncbi_gene_id: Optional[str] = None
        self._gencode_id: Optional[str] = None
        self._promoter_seq: Optional[str] = None
        self._mrna_seq: Optional[str] = None

        # Effective step flags (mode-filtered)
        self._steps = MODE_STEPS.get(mode, MODE_STEPS["comprehensive"])

    def run(self) -> Dict:
        """
        Run the full analysis pipeline in 3 parallel waves.
        Returns the results dict.
        """
        self._start_time = time.time()
        logger.info(f"Pipeline start: gene={self.gene} mode={self.mode} "
                    f"workers={self.max_workers}")

        # ── Wave 1: P0 core (always, ~3s) ────────────────────────────────────
        self._wave1_core()

        # ── Wave 2: P1 fast (mode-filtered, ~8s) ─────────────────────────────
        self._wave2_fast()

        # ── Wave 3: P2/P3 deep (mode-filtered, ~15s) ─────────────────────────
        self._wave3_deep()

        elapsed = time.time() - self._start_time
        logger.info(f"Pipeline complete: {elapsed:.1f}s | "
                    f"{len(self.results)} result keys")

        self.results["_meta"] = {
            "gene": self.gene,
            "mode": self.mode,
            "elapsed_seconds": round(elapsed, 1),
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "databases_queried": [k for k in self.results if not k.startswith("_")],
        }
        return self.results

    # ── Wave 1: P0 core ───────────────────────────────────────────────────────

    def _wave1_core(self):
        """Fetch NCBI Gene + UniProt + Ensembl in parallel, extract IDs."""
        t0 = time.time()
        organism = species_to_ncbi_organism(self.species)
        tasks = [
            {"key": "ncbi_gene", "fn": ncbi_gene_search, "args": [self.gene],
             "kwargs": {"organism": organism}},
            {"key": "uniprot",   "fn": uniprot_search,   "args": [self.gene],
             "kwargs": {"species": self.species}},
            {"key": "ensembl",   "fn": ensembl_lookup,   "args": [self.gene],
             "kwargs": {"species": self.species}},
        ]
        wave1 = run_parallel(tasks, max_workers=3)
        self.results.update(wave1)

        # Extract IDs for downstream use
        uni = (wave1.get("uniprot") or {}).get("data") or {}
        ens = (wave1.get("ensembl") or {}).get("data") or {}
        ncbi = (wave1.get("ncbi_gene") or {}).get("data") or {}

        self._uniprot_acc  = uni.get("accession")
        self._ensembl_id   = ens.get("ensembl_gene_id")
        self._ncbi_gene_id = ncbi.get("gene_id")

        logger.info(f"Wave1 ({time.time()-t0:.1f}s): "
                    f"UniProt={self._uniprot_acc} "
                    f"Ensembl={self._ensembl_id} "
                    f"NCBI={self._ncbi_gene_id}")

    # ── Wave 2: P1 fast ───────────────────────────────────────────────────────

    def _wave2_fast(self):
        """Run all P1 databases in parallel (mode-filtered)."""
        t0 = time.time()
        tasks = []
        s = self._steps

        # Structure
        if s.get("structure"):
            tasks.append({"key": "pdb", "fn": pdb_search_by_gene, "args": [self.gene]})
            if self._uniprot_acc:
                tasks.append({"key": "alphafold", "fn": alphafold_get,
                               "args": [self._uniprot_acc]})

        # Expression
        if s.get("expression"):
            tasks.append({"key": "geo", "fn": geo_search_datasets, "args": [self.gene]})
            # GTEx: resolve GENCODE ID
            gencode_id = gtex_symbol_to_gencode(self.gene)
            if not gencode_id and self._ensembl_id:
                # Use Ensembl ID with version suffix as fallback
                base = self._ensembl_id.split(".")[0]
                gencode_id = base + ".1"
            if gencode_id:
                self._gencode_id = gencode_id
                tasks.append({"key": "gtex", "fn": gtex_get_expression,
                               "args": [gencode_id]})

        # Interactions
        if s.get("interaction"):
            tasks.append({"key": "string_interactions", "fn": string_get_interactions,
                           "args": [self.gene],
                           "kwargs": {"score_threshold": 400, "limit": 50}})

        # Variants + disease
        if s.get("variant"):
            tasks += [
                {"key": "clinvar",      "fn": clinvar_get_variants,
                 "args": [self.gene]},
                {"key": "gnomad",       "fn": gnomad_get_variants,
                 "args": [self.gene]},
                {"key": "gwas_catalog", "fn": gwas_catalog_get_associations,
                 "args": [self.gene]},
            ]
            if self._ensembl_id:
                tasks += [
                    {"key": "opentargets_diseases", "fn": opentargets_get_diseases,
                     "args": [self._ensembl_id]},
                    {"key": "opentargets_drugs",    "fn": opentargets_get_drugs,
                     "args": [self._ensembl_id]},
                ]
            if self._ncbi_gene_id:
                tasks.append({"key": "disgenet", "fn": disgenet_get_diseases,
                               "args": [self._ncbi_gene_id]})

        # Drug (without variant flag — drug_target mode)
        if s.get("drug") and not s.get("variant"):
            tasks.append({"key": "chembl", "fn": chembl_get_drugs_for_target,
                           "args": [self.gene]})
            if self._ensembl_id:
                tasks += [
                    {"key": "opentargets_diseases", "fn": opentargets_get_diseases,
                     "args": [self._ensembl_id]},
                    {"key": "opentargets_drugs",    "fn": opentargets_get_drugs,
                     "args": [self._ensembl_id]},
                ]
        elif s.get("drug") and s.get("variant"):
            # Both variant and drug — add chembl
            tasks.append({"key": "chembl", "fn": chembl_get_drugs_for_target,
                           "args": [self.gene]})

        # Pathways
        if s.get("pathway"):
            tasks.append({"key": "kegg", "fn": kegg_get_gene_pathways,
                           "args": [self.gene]})
            if self._uniprot_acc:
                tasks.append({"key": "reactome", "fn": reactome_get_pathways,
                               "args": [self._uniprot_acc]})

        # TCM
        if s.get("tcm") and self.herb_name:
            tasks.append({"key": "herb_api", "fn": herb_api_search,
                           "args": [self.herb_name, self.gene]})

        # Regulation (miRNA targets)
        if s.get("regulation"):
            tasks += [
                {"key": "mirdb",      "fn": mirdb_get_targets,
                 "args": [self.gene],
                 "kwargs": {"local_file": self.mirdb_local}},
                {"key": "mirtarbase", "fn": mirtarbase_get_targets,
                 "args": [self.gene],
                 "kwargs": {"local_file": self.mirtarbase_local}},
            ]

        # PTM (basic)
        if s.get("ptm"):
            if self._uniprot_acc:
                tasks.append({"key": "dbptm", "fn": dbptm_get_ptm,
                               "args": [self._uniprot_acc]})
            if self.psp_local_dir:
                tasks.append({"key": "phosphositeplus", "fn": phosphositeplus_get_ptm,
                               "args": [self.gene],
                               "kwargs": {"local_dir": self.psp_local_dir}})
            else:
                self.results["phosphositeplus"] = make_result(
                    "phosphositeplus", self.gene,
                    {"note": "Set psp_local_dir to enable PhosphoSitePlus",
                     "download": "https://www.phosphosite.org/staticDownloads"},
                    "guidance")

        # RNA modifications
        if s.get("rna_mod"):
            tasks += [
                {"key": "rmbase",    "fn": rmbase_get_modifications, "args": [self.gene]},
                {"key": "m6a_atlas", "fn": m6a_atlas_get,            "args": [self.gene]},
            ]

        if tasks:
            wave2 = run_parallel(tasks, max_workers=self.max_workers)
            self.results.update(wave2)

        # Post-wave2: build STRING network from top interactors
        if s.get("interaction"):
            self._build_string_network()

        logger.info(f"Wave2 ({time.time()-t0:.1f}s): {len(tasks)} tasks")

    def _build_string_network(self):
        """Build STRING network image from top PPI partners (non-blocking)."""
        ppi = (self.results.get("string_interactions") or {}).get("data") or {}
        partners = [i["partner"] for i in ppi.get("interactions", [])[:15]]
        if partners:
            gene_list = [self.gene] + partners
            try:
                network = string_get_network(gene_list, score_threshold=400)
                self.results["string_network"] = network
            except Exception as e:
                logger.warning(f"STRING network: {e}")

    # ── Wave 3: P2/P3 deep ───────────────────────────────────────────────────

    def _wave3_deep(self):
        """Run all P2/P3 databases in parallel (mode-filtered)."""
        t0 = time.time()
        tasks = []
        s = self._steps

        # Promoter + CpG (regulation)
        if s.get("regulation"):
            if self._ensembl_id:
                tasks.append({"key": "promoter_sequence",
                               "fn": ensembl_get_promoter_sequence,
                               "args": [self._ensembl_id],
                               "kwargs": {
                                   "upstream": 2000,
                                   "downstream": 200,
                                   "species": self.species,
                               }})
            ens_data = (self.results.get("ensembl") or {}).get("data") or {}
            if ens_data.get("chromosome") and ens_data.get("start"):
                chrom = f"chr{ens_data['chromosome']}"
                start = max(0, ens_data["start"] - 2000)
                end   = ens_data["start"] + 500
                tasks.append({"key": "cpg_islands", "fn": ucsc_get_cpg_islands,
                               "args": [chrom, start, end]})

        # g:Profiler enrichment is useful for deep pathway analysis, but it
        # makes quick mode unexpectedly slow because it runs after PPI fetch.
        if s.get("pathway") and self.mode != "quick":
            ppi_data = (self.results.get("string_interactions") or {}).get("data") or {}
            ppi_partners = [i["partner"] for i in ppi_data.get("interactions", [])[:30]]
            if ppi_partners:
                gene_list = [self.gene] + ppi_partners
                tasks.append({"key": "gprofiler_enrichment",
                               "fn": gprofiler_enrichment,
                               "args": [gene_list]})

        # siRNA + primer design
        if s.get("design") and self._ncbi_gene_id:
            tasks.append({"key": "_mrna_fetch", "fn": self._fetch_mrna_seq,
                           "args": []})

        # ncRNA interactions
        if s.get("ncrna"):
            tasks += [
                {"key": "encori_mirna_target", "fn": encori_mirna_target,
                 "args": [self.gene]},
                {"key": "encori_cerna",        "fn": encori_cerna_network,
                 "args": [self.gene]},
                {"key": "encori_rbp",          "fn": encori_rbp_binding,
                 "args": [self.gene]},
                {"key": "circbase",            "fn": circbase_search,
                 "args": [self.gene]},
                {"key": "circfunbase",         "fn": circfunbase_get_info,
                 "args": [self.gene]},
                {"key": "circrnadisease",      "fn": circrnadisease_search,
                 "args": [self.gene]},
                {"key": "lncrnadisease",       "fn": lncrnadisease_search,
                 "args": [self.gene]},
                {"key": "lnc2cancer",          "fn": lnc2cancer_search,
                 "args": [self.gene]},
                {"key": "postar3",             "fn": postar3_rbp_sites,
                 "args": [self.gene]},
                {"key": "rnadisease",          "fn": rnadisease_search,
                 "args": [self.gene]},
            ]

        # Immune + metabolomics
        if s.get("immune"):
            tasks += [
                {"key": "timer2",   "fn": timer2_immune_estimation, "args": [self.gene]},
                {"key": "tisidb",   "fn": tisidb_gene_immune,       "args": [self.gene]},
                {"key": "immport",  "fn": immport_gene_info,        "args": [self.gene]},
                {"key": "hmdb",     "fn": hmdb_gene_metabolites,    "args": [self.gene]},
                {"key": "pharmgkb", "fn": pharmgkb_gene_info,       "args": [self.gene]},
                {"key": "ttd",      "fn": ttd_target_info,          "args": [self.gene]},
                {"key": "omim",     "fn": omim_gene_search,         "args": [self.gene]},
            ]

        # ORF / peptide
        if s.get("orf_peptide"):
            tasks.append({"key": "orf_peptide", "fn": self._run_orf_peptide,
                           "args": []})

        # Protein advanced
        if s.get("protein_advanced"):
            tasks.append({"key": "protein_advanced", "fn": self._run_protein_advanced,
                           "args": []})

        # PTM advanced
        if s.get("ptm_advanced"):
            tasks.append({"key": "ptm_advanced", "fn": self._run_ptm_advanced,
                           "args": []})

        if tasks:
            wave3 = run_parallel(tasks, max_workers=self.max_workers)
            # Remove internal helper key
            wave3.pop("_mrna_fetch", None)
            self.results.update(wave3)

        # Post-wave3: TF scan on promoter (fast, local)
        if s.get("regulation"):
            self._run_tf_scan()

        # Post-wave3: siRNA + primer design (uses mRNA seq)
        if s.get("design"):
            self._run_design_tools()

        logger.info(f"Wave3 ({time.time()-t0:.1f}s): {len(tasks)} tasks")

    # ── Helper methods ────────────────────────────────────────────────────────

    def _fetch_mrna_seq(self) -> Optional[str]:
        """Fetch mRNA sequence from NCBI (called as a wave-3 task)."""
        if not self._ncbi_gene_id:
            return None
        try:
            raw = ncbi_gene_sequence(self._ncbi_gene_id)
            if raw and isinstance(raw, str) and ">" in raw:
                lines = raw.strip().split("\n")
                seq = "".join(l for l in lines if not l.startswith(">"))
                if len(seq) > 100:
                    self._mrna_seq = seq
                    return seq
        except Exception as e:
            logger.warning(f"mRNA fetch: {e}")
        return None

    def _run_tf_scan(self):
        """Run TF binding site scan on promoter sequence (local, fast)."""
        prom = (self.results.get("promoter_sequence") or {}).get("data") or {}
        seq = prom.get("promoter_sequence", "")
        if seq and len(seq) > 100:
            try:
                tf_scan = scan_promoter_for_tf_sites(seq, DEFAULT_TF_LIST[:10])
                self.results["tf_binding_sites"] = tf_scan
            except Exception as e:
                logger.warning(f"TF scan: {e}")

    def _run_design_tools(self):
        """Run siRNA and primer design using mRNA sequence."""
        seq = self._mrna_seq
        if not seq:
            return
        try:
            sirna = design_sirna(seq, n_candidates=self.sirna_count)
            self.results["sirna_design"] = sirna
        except Exception as e:
            logger.warning(f"siRNA design: {e}")
        try:
            target = seq[:2000] if len(seq) > 2000 else seq
            primers = design_primers(target, n_return=self.primer_count)
            self.results["primer_design"] = primers
        except Exception as e:
            logger.warning(f"Primer design: {e}")

    def _run_orf_peptide(self) -> Dict:
        """Run ORF/peptide adapter (no self.engine — uses http_get directly)."""
        try:
            return query_orf_peptide(None, self.gene)
        except Exception as e:
            logger.error(f"orf_peptide: {e}")
            return {"status": "error", "error": str(e)}

    def _run_protein_advanced(self) -> Dict:
        """Run protein advanced adapter."""
        try:
            return query_protein_advanced(None, self.gene)
        except Exception as e:
            logger.error(f"protein_advanced: {e}")
            return {"status": "error", "error": str(e)}

    def _run_ptm_advanced(self) -> Dict:
        """Run PTM advanced adapter."""
        try:
            return query_ptm_advanced(None, self.gene)
        except Exception as e:
            logger.error(f"ptm_advanced: {e}")
            return {"status": "error", "error": str(e)}

    def get_summary(self) -> Dict:
        """Return a concise summary of all results."""
        summary = {"gene": self.gene, "mode": self.mode, "sections": {}}
        section_map = {
            "Basic Info":         ["ncbi_gene", "uniprot", "ensembl"],
            "Structure":          ["pdb", "alphafold"],
            "Expression":         ["gtex", "geo"],
            "Interactions":       ["string_interactions", "string_network"],
            "Regulation":         ["promoter_sequence", "tf_binding_sites",
                                   "mirdb", "mirtarbase", "cpg_islands"],
            "Modifications":      ["phosphositeplus", "dbptm", "rmbase", "m6a_atlas"],
            "Disease/Variants":   ["clinvar", "gnomad", "gwas_catalog", "disgenet",
                                   "opentargets_diseases", "opentargets_drugs"],
            "Pathways/Drugs":     ["kegg", "reactome", "gprofiler_enrichment",
                                   "chembl", "herb_api"],
            "Design Tools":       ["sirna_design", "primer_design"],
            "ncRNA Interactions": ["encori_mirna_target", "encori_cerna", "encori_rbp",
                                   "circbase", "circfunbase", "postar3"],
            "ncRNA Disease":      ["circrnadisease", "lncrnadisease",
                                   "lnc2cancer", "rnadisease"],
            "Immune/Metabolic":   ["timer2", "tisidb", "immport", "hmdb",
                                   "pharmgkb", "ttd", "omim"],
            "ORF/Peptide":        ["orf_peptide"],
            "Protein Advanced":   ["protein_advanced"],
            "PTM Advanced":       ["ptm_advanced"],
        }
        for section, keys in section_map.items():
            section_data = {}
            for k in keys:
                r = self.results.get(k) or {}
                section_data[k] = {
                    "status": r.get("status", "not_run"),
                    "n_records": _count_records(r),
                }
            summary["sections"][section] = section_data
        return summary


def _count_records(result: Dict) -> int:
    if not result or result.get("status") not in ("ok", "partial", "guidance"):
        return 0
    data = result.get("data") or {}
    if isinstance(data, dict):
        for k in ["n_interactions", "n_diseases", "n_drugs", "n_pathways",
                   "n_structures", "n_mirnas", "n_ptm_sites", "n_sites",
                   "n_variants", "total_variants", "n_significant",
                   "n_enriched", "n_candidates_screened", "n_pairs_returned"]:
            if k in data:
                return data[k]
        for v in data.values():
            if isinstance(v, list):
                return len(v)
    return 1
