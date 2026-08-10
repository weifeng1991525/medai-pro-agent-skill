"""
batch_runner.py
===============
Parallel batch analysis engine for multiple genes.

Features
--------
- Accept gene list from: CLI comma-separated, text file (one gene per line),
  or CSV/TSV file (first column used as gene symbols)
- Run GeneAnalysisPipeline for each gene in parallel (ThreadPool)
- Aggregate results into a multi-gene comparison Excel workbook
- Generate batch comparison figures (heatmaps, bubble charts, radar overlays)
- Per-gene output directories + a shared batch_summary/ directory
- Progress bar via tqdm (optional)
- Graceful error handling: failed genes are logged, not fatal
"""

import os
import csv
import json
import time
import logging
import traceback
from pathlib import Path
from typing import List, Dict, Optional, Any
from concurrent.futures import ThreadPoolExecutor, as_completed

logger = logging.getLogger("batch_runner")


# ── Gene list loaders ─────────────────────────────────────────────────────────

def load_gene_list(source: str) -> List[str]:
    """
    Load gene symbols from:
      - Comma/semicolon-separated string: "TP53,BRCA1,EGFR"
      - .txt file: one gene per line
      - .csv/.tsv file: first column used
    Returns deduplicated list preserving order.
    """
    genes = []
    src = source.strip()

    if os.path.isfile(src):
        ext = Path(src).suffix.lower()
        if ext in (".csv", ".tsv"):
            delim = "\t" if ext == ".tsv" else ","
            with open(src, newline="", encoding="utf-8") as f:
                reader = csv.reader(f, delimiter=delim)
                for row in reader:
                    if row and row[0].strip() and not row[0].startswith("#"):
                        genes.append(row[0].strip().upper())
        else:
            with open(src, encoding="utf-8") as f:
                for line in f:
                    g = line.strip().split()[0] if line.strip() else ""
                    if g and not g.startswith("#"):
                        genes.append(g.upper())
    else:
        for sep in (",", ";", " "):
            if sep in src:
                genes = [g.strip().upper() for g in src.split(sep) if g.strip()]
                break
        if not genes:
            genes = [src.upper()]

    seen, unique = set(), []
    for g in genes:
        if g not in seen:
            seen.add(g)
            unique.append(g)
    return unique


# ── Single-gene runner (called in thread) ────────────────────────────────────

def _run_single_gene(gene: str, output_dir: str, mode: str,
                     pipeline_kwargs: Dict) -> Dict:
    """Run full pipeline for one gene. Returns result dict."""
    from .analysis_pipeline import GeneAnalysisPipeline
    from .visualization import generate_mode_figures
    from .report_generator import generate_excel, generate_figure_legend_doc

    gene_dir = os.path.join(output_dir, gene)
    os.makedirs(gene_dir, exist_ok=True)
    t0 = time.time()

    try:
        pipeline = GeneAnalysisPipeline(gene, **pipeline_kwargs)
        pipeline.run()
        results = pipeline.results
        summary = pipeline.get_summary()

        fig_dir = os.path.join(gene_dir, "figures")
        os.makedirs(fig_dir, exist_ok=True)
        figure_files = generate_mode_figures(results, gene, fig_dir, mode)

        excel_path = os.path.join(gene_dir, f"{gene}_analysis.xlsx")
        generate_excel(results, gene, excel_path)

        legend_path = os.path.join(gene_dir, f"{gene}_figure_legends.docx")
        try:
            generate_figure_legend_doc(results, gene, figure_files, legend_path)
        except Exception:
            legend_path = ""

        elapsed = time.time() - t0
        logger.info(f"[batch] {gene} OK in {elapsed:.1f}s")
        return {"gene": gene, "status": "ok", "elapsed_s": round(elapsed, 1),
                "results": results, "summary": summary,
                "gene_dir": gene_dir, "excel_path": excel_path,
                "figure_files": figure_files}

    except Exception as e:
        elapsed = time.time() - t0
        logger.error(f"[batch] {gene} FAILED in {elapsed:.1f}s: {e}")
        logger.debug(traceback.format_exc())
        return {"gene": gene, "status": "error", "error": str(e),
                "elapsed_s": round(elapsed, 1), "results": {}, "summary": {}}


# ── Batch runner ──────────────────────────────────────────────────────────────

class BatchRunner:
    """
    Parallel batch analysis for a list of genes.

    Parameters
    ----------
    genes : list[str]
    output_dir : str
    mode : str
    max_gene_workers : int   – genes processed in parallel (default 4)
    pipeline_workers : int   – internal threads per gene (default 4)
    pipeline_kwargs : dict   – forwarded to GeneAnalysisPipeline
    """

    def __init__(self, genes: List[str], output_dir: str,
                 mode: str = "comprehensive",
                 max_gene_workers: int = 4,
                 pipeline_workers: int = 4,
                 pipeline_kwargs: Optional[Dict] = None):
        self.genes            = genes
        self.output_dir       = output_dir
        self.mode             = mode
        self.max_gene_workers = max_gene_workers
        self.pipeline_workers = pipeline_workers
        self.pipeline_kwargs  = pipeline_kwargs or {}
        self.pipeline_kwargs.setdefault("max_workers", pipeline_workers)
        self.batch_results: Dict[str, Dict] = {}
        os.makedirs(output_dir, exist_ok=True)
        logger.info(f"BatchRunner: {len(genes)} genes, {max_gene_workers} parallel, mode={mode}")

    def run(self) -> Dict[str, Dict]:
        """Run all genes in parallel. Returns {gene: result_dict}."""
        n = len(self.genes)
        t0 = time.time()
        logger.info(f"Starting batch of {n} genes...")

        try:
            from tqdm import tqdm
            pbar = tqdm(total=n, desc="Batch", unit="gene")
        except ImportError:
            pbar = None

        with ThreadPoolExecutor(max_workers=self.max_gene_workers) as ex:
            futures = {
                ex.submit(_run_single_gene, g, self.output_dir,
                          self.mode, self.pipeline_kwargs): g
                for g in self.genes
            }
            for fut in as_completed(futures):
                gene = futures[fut]
                try:
                    res = fut.result()
                except Exception as e:
                    res = {"gene": gene, "status": "error", "error": str(e),
                           "results": {}, "summary": {}}
                self.batch_results[gene] = res
                if pbar:
                    pbar.set_postfix_str(f"{'✓' if res['status']=='ok' else '✗'} {gene}")
                    pbar.update(1)
                else:
                    logger.info(f"[{len(self.batch_results)}/{n}] {gene}: {res['status']}")

        if pbar:
            pbar.close()

        ok = sum(1 for r in self.batch_results.values() if r["status"] == "ok")
        logger.info(f"Batch done: {ok}/{n} OK in {time.time()-t0:.1f}s")
        return self.batch_results

    # ── Summary helpers ───────────────────────────────────────────────────────

    def get_batch_summary_table(self) -> List[Dict]:
        """Flat summary table: one row per gene with key metrics."""
        rows = []
        for gene, res in self.batch_results.items():
            if res["status"] != "ok":
                rows.append({"gene": gene, "status": "error",
                             "error": res.get("error", "")})
                continue
            results = res.get("results", {})
            ncbi_d   = results.get("ncbi_gene",  {}).get("data", {}) or {}
            uni_d    = results.get("uniprot",    {}).get("data", {}) or {}
            ot_d     = results.get("opentargets_diseases", {}).get("data", {}) or {}
            string_d = results.get("string_interactions",  {}).get("data", {}) or {}
            kegg_d   = results.get("kegg",       {}).get("data", {}) or {}
            chembl_d = results.get("chembl",     {}).get("data", {}) or {}
            psp_d    = results.get("phosphositeplus", {}).get("data", {}) or {}
            mirdb_d  = results.get("mirdb",      {}).get("data", {}) or {}
            clinvar_d= results.get("clinvar",    {}).get("data", {}) or {}
            timer_d  = results.get("timer2",     {}).get("data", {}) or {}
            interp_d = results.get("interpro",   {}).get("data", {}) or {}
            orf_d    = results.get("orf_finder",  {}).get("data", {}) or {}
            pep_d    = results.get("peptide_atlas",{}).get("data", {}) or {}
            iedb_d   = results.get("iedb",       {}).get("data", {}) or {}
            gly_d    = results.get("glyconnect",  {}).get("data", {}) or {}
            disp_d   = results.get("disprot",    {}).get("data", {}) or {}

            rows.append({
                "gene":              gene,
                "status":            "ok",
                "elapsed_s":         res.get("elapsed_s", ""),
                "chromosome":        ncbi_d.get("chromosome", ""),
                "protein_length":    uni_d.get("length", ""),
                "protein_mass_Da":   uni_d.get("mass", ""),
                "n_ppi_partners":    len(string_d.get("interactions", [])),
                "n_diseases":        len(ot_d.get("diseases", [])),
                "n_kegg_pathways":   len(kegg_d.get("pathways", [])),
                "n_drugs_chembl":    len(chembl_d.get("compounds", [])),
                "n_ptm_sites":       len(psp_d.get("ptm_sites", [])),
                "n_mirna_targets":   len(mirdb_d.get("mirnas", [])),
                "n_clinvar_variants":clinvar_d.get("total_variants", 0),
                "n_immune_cors":     len(timer_d.get("immune_correlations", [])),
                "n_interpro_entries":len(interp_d.get("entries", [])),
                "n_orfs":            len(orf_d.get("orfs", [])),
                "n_peptides":        len(pep_d.get("peptides", [])),
                "n_epitopes":        len(iedb_d.get("epitopes", [])),
                "n_glycosites":      len(gly_d.get("glycosites", [])),
                "n_idr_regions":     len(disp_d.get("idr_regions", [])),
            })
        return rows

    def generate_batch_figures(self, batch_summary_dir: str) -> Dict[str, List[str]]:
        """Generate cross-gene comparison figures."""
        from .visualization import plot_batch_comparison
        os.makedirs(batch_summary_dir, exist_ok=True)
        return plot_batch_comparison(self.batch_results, batch_summary_dir)

    def generate_batch_excel(self, output_path: str) -> str:
        """Multi-sheet Excel: Summary + per-gene Disease/Pathway/Drug/PTM sheets."""
        try:
            import openpyxl
            from openpyxl.styles import Font, PatternFill, Alignment
            from openpyxl.utils import get_column_letter
        except ImportError:
            logger.error("openpyxl not installed"); return ""

        wb = openpyxl.Workbook()
        hfont = Font(bold=True, color="FFFFFF", size=11)
        hfill = PatternFill("solid", fgColor="2166AC")
        halign = Alignment(horizontal="center", vertical="center", wrap_text=True)

        def _hdr(ws, headers):
            for ci, h in enumerate(headers, 1):
                c = ws.cell(1, ci, h)
                c.font = hfont; c.fill = hfill; c.alignment = halign
            ws.row_dimensions[1].height = 22

        def _aw(ws, mx=40):
            for col in ws.columns:
                w = max((len(str(c.value or "")) for c in col), default=8)
                ws.column_dimensions[get_column_letter(col[0].column)].width = min(w+2, mx)

        # Summary sheet
        ws = wb.active; ws.title = "Batch_Summary"
        rows = self.get_batch_summary_table()
        if rows:
            _hdr(ws, list(rows[0].keys()))
            for ri, row in enumerate(rows, 2):
                for ci, k in enumerate(rows[0].keys(), 1):
                    ws.cell(ri, ci, row.get(k, ""))
            _aw(ws)

        # Per-gene detail sheets
        for gene, res in self.batch_results.items():
            if res["status"] != "ok": continue
            results = res.get("results", {})
            sn = gene[:28]

            for sheet_name, db_key, headers, row_fn in [
                (f"{sn}_Disease", "opentargets_diseases",
                 ["Disease", "Score", "Therapeutic Area"],
                 lambda d: [d.get("disease_name",""), d.get("overall_score",""),
                            "; ".join(d.get("therapeutic_areas",[]))]),
                (f"{sn}_Pathway", "kegg",
                 ["Pathway ID", "Pathway Name"],
                 lambda p: [p.get("pathway_id",""), p.get("pathway_name","")]),
                (f"{sn}_Drug", "chembl",
                 ["ChEMBL ID", "Compound", "Type", "pChEMBL"],
                 lambda c: [c.get("chembl_id",""), c.get("compound_name",""),
                            c.get("standard_type",""), c.get("pchembl_value","")]),
                (f"{sn}_PTM", "phosphositeplus",
                 ["Position", "Residue", "PTM Type"],
                 lambda s: [s.get("position",""), s.get("residue",""), s.get("ptm_type","")]),
                (f"{sn}_ORF", "orf_finder",
                 ["ORF ID", "Start", "End", "Strand", "Length (aa)", "Frame"],
                 lambda o: [o.get("orf_id",""), o.get("start",""), o.get("end",""),
                            o.get("strand",""), o.get("length_aa",""), o.get("frame","")]),
                (f"{sn}_Epitope", "iedb",
                 ["Epitope ID", "Sequence", "MHC Class", "Assay", "Organism"],
                 lambda e: [e.get("epitope_id",""), e.get("linear_sequence",""),
                            e.get("mhc_class",""), e.get("assay_type",""), e.get("organism","")]),
            ]:
                ws2 = wb.create_sheet(sheet_name)
                db_data = results.get(db_key, {}).get("data", {}) or {}
                # find the list key
                list_key = next((k for k, v in db_data.items() if isinstance(v, list)), None)
                items = db_data.get(list_key, []) if list_key else []
                _hdr(ws2, headers)
                for ri, item in enumerate(items[:80], 2):
                    for ci, val in enumerate(row_fn(item), 1):
                        ws2.cell(ri, ci, val)
                _aw(ws2)

        wb.save(output_path)
        logger.info(f"Batch Excel: {output_path}")
        return output_path

    def save_batch_json(self, output_path: str) -> str:
        """Save lightweight batch summary JSON."""
        summary = {
            gene: {"status": r.get("status"), "elapsed_s": r.get("elapsed_s"),
                   "error": r.get("error",""), "summary": r.get("summary",{})}
            for gene, r in self.batch_results.items()
        }
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)
        return output_path


# ── Convenience function ──────────────────────────────────────────────────────

def run_batch(gene_source: str, output_dir: str,
              mode: str = "comprehensive",
              max_gene_workers: int = 4,
              pipeline_workers: int = 4,
              **pipeline_kwargs) -> "BatchRunner":
    """Load genes, run batch, generate all summary outputs. Returns BatchRunner."""
    genes = load_gene_list(gene_source)
    if not genes:
        raise ValueError(f"No genes found in: {gene_source!r}")
    logger.info(f"Loaded {len(genes)} genes: {genes[:10]}{'...' if len(genes)>10 else ''}")

    runner = BatchRunner(genes=genes, output_dir=output_dir, mode=mode,
                         max_gene_workers=max_gene_workers,
                         pipeline_workers=pipeline_workers,
                         pipeline_kwargs=pipeline_kwargs)
    runner.run()

    batch_dir = os.path.join(output_dir, "batch_summary")
    os.makedirs(batch_dir, exist_ok=True)
    runner.generate_batch_excel(os.path.join(batch_dir, "batch_comparison.xlsx"))
    runner.save_batch_json(os.path.join(batch_dir, "batch_results.json"))
    runner.generate_batch_figures(batch_dir)
    logger.info(f"Batch outputs → {batch_dir}")
    return runner
