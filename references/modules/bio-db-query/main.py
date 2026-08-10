#!/usr/bin/env python3
"""
main.py — Bio-DB Query Skill v4.1 Entry Point
==============================================
Single-gene usage:
    python main.py --gene TP53 [options]

Natural-language query (QueryOrchestrator):
    python main.py --gene TP53 --query "分析TP53在肺癌中的药物靶点与耐药机制"
    python main.py --gene TP53 --query "drug target analysis" --show-plan
    python main.py --gene TP53 --fast   # P0+P1 only, <15s

Batch usage:
    python main.py --batch "TP53,BRCA1,EGFR" [options]
    python main.py --batch genes.txt [options]
    python main.py --batch genes.csv [options]

Options:
    --gene          Gene symbol for single-gene mode
    --batch         Gene list: comma-separated, .txt, or .csv file
    --query         Natural-language analysis goal (activates QueryOrchestrator)
    --fast          Fast mode: P0+P1 databases only, target <15s
    --show-plan     Print the QueryOrchestrator routing plan and exit
    --mode          comprehensive|quick|tcm|mirna|variant|drug_target|
                    ncrna|immune|orf|peptide|protein|ptm_advanced
                    (auto-set by --query if not specified)
    --output_dir    Output directory (default: ./output)
    --species       human|mouse|rat (default: human)
    --herb_name     Chinese herb for TCM mode (e.g., 黄芪)
    --disease_name  Disease for TCM/drug/immune mode
    --no_figures    Skip figure generation
    --no_excel      Skip Excel generation
    --no_word       Skip Word document generation
    --workers       Parallel workers per gene (default: 16)
    --gene_workers  Parallel genes in batch mode (default: 4)
    --cache_days    Cache TTL in days (default: 7)
    --string_score  STRING score threshold (default: 0.4)
    --mirdb_score   miRDB score threshold (default: 80)
    --sirna_count   siRNA candidates (default: 10)
    --primer_count  Primer pairs (default: 5)
    --cache-stats   Print cache statistics and exit
    --clear-cache   Clear L1 in-memory cache
"""

import argparse
import logging
import os
import sys
import time
import json
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("main")

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT / "src"))

SPECIES_TO_ORGANISM = {
    "human": "Homo sapiens",
    "mouse": "Mus musculus",
    "rat": "Rattus norvegicus",
}

# ── Figure mode map (v4: 36 figures) ─────────────────────────────────────────
FIGURE_MAP = {
    "comprehensive": list(range(1, 37)),
    "quick":         [1, 2, 3, 4],
    "tcm":           [1, 3, 9, 10, 11, 12],
    "mirna":         [1, 6, 7, 8, 17, 18],
    "variant":       [1, 13, 14],
    "drug_target":   [1, 3, 9, 10, 11, 23],
    "ncrna":         [1, 17, 18, 19, 20, 24],
    "immune":        [1, 9, 21, 22, 23, 24],
    "orf":           [1, 25, 26, 27, 28, 36],
    "peptide":       [1, 26, 27, 28, 36],
    "protein":       [1, 2, 29, 30, 31, 32, 36],
    "ptm_advanced":  [1, 7, 33, 34, 35, 36],
}


def parse_args():
    p = argparse.ArgumentParser(
        description="Bio-DB Query Skill v4 — Comprehensive bioinformatics analysis",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    # Input (not required when using utility flags like --cache-stats)
    grp = p.add_mutually_exclusive_group(required=False)
    grp.add_argument("--gene",  help="Single gene symbol (e.g., TP53)")
    grp.add_argument("--batch", help="Batch: comma-separated genes, .txt, or .csv file")

    # Mode
    p.add_argument("--mode", default=None,
                   choices=list(FIGURE_MAP.keys()),
                   help="Analysis mode (auto-set by --query if omitted)")

    # QueryOrchestrator
    p.add_argument("--query",     default="",
                   help="Natural-language analysis goal (activates QueryOrchestrator)")
    p.add_argument("--fast",      action="store_true",
                   help="Fast mode: P0+P1 databases only, target <15s")
    p.add_argument("--ncbi-only", action="store_true", dest="ncbi_only",
                   help="Query only NCBI Gene for a fast structured gene summary")
    p.add_argument("--include-sequence", action="store_true", dest="include_sequence",
                   help="With --ncbi-only, also fetch one RefSeq mRNA FASTA record")
    p.add_argument("--chip-qpcr", action="store_true", dest="chip_qpcr",
                   help="Design ChIP-qPCR primers on promoter around canonical TSS")
    p.add_argument("--show-plan", action="store_true", dest="show_plan",
                   help="Print QueryOrchestrator routing plan and exit")

    # Output
    p.add_argument("--output_dir",   default="./output")
    p.add_argument("--species",      default="human", choices=["human","mouse","rat"])
    p.add_argument("--herb_name",    default="")
    p.add_argument("--disease_name", default="")

    # Flags
    p.add_argument("--no_figures", action="store_true")
    p.add_argument("--no_excel",   action="store_true")
    p.add_argument("--no_word",    action="store_true")

    # Performance
    p.add_argument("--workers",      type=int, default=16,
                   help="Parallel workers per gene pipeline (default: 16)")
    p.add_argument("--gene_workers", type=int, default=4,
                   help="Parallel genes in batch mode")
    p.add_argument("--cache_days",   type=int, default=7)

    # Thresholds
    p.add_argument("--string_score", type=float, default=0.4)
    p.add_argument("--mirdb_score",  type=float, default=80)
    p.add_argument("--sirna_count",  type=int,   default=10)
    p.add_argument("--primer_count", type=int,   default=5)
    p.add_argument("--promoter-upstream", type=int, default=2000,
                   help="Promoter upstream window in bp for --chip-qpcr")
    p.add_argument("--promoter-downstream", type=int, default=200,
                   help="Promoter downstream window in bp for --chip-qpcr")
    p.add_argument("--chip-product-min", type=int, default=70,
                   help="Minimum amplicon size for --chip-qpcr")
    p.add_argument("--chip-product-max", type=int, default=160,
                   help="Maximum amplicon size for --chip-qpcr")

    # Cache utilities
    p.add_argument("--cache-stats", action="store_true", dest="cache_stats",
                   help="Print cache statistics and exit")
    p.add_argument("--clear-cache", action="store_true", dest="clear_cache",
                   help="Clear L1 in-memory cache")
    return p.parse_args()


def _resolve_mode(args) -> str:
    """Determine effective analysis mode (args.mode > orchestrator > default)."""
    if args.mode:
        return args.mode
    return "comprehensive"


def _pipeline_kwargs(args, effective_mode: str = None) -> dict:
    mode = effective_mode or _resolve_mode(args)
    return dict(
        species=args.species,
        mode=mode,
        herb_name=args.herb_name,
        disease_name=args.disease_name,
        max_workers=args.workers,
        cache_ttl_days=args.cache_days,
        string_score_threshold=args.string_score,
        mirdb_score_threshold=args.mirdb_score,
        sirna_count=args.sirna_count,
        primer_count=args.primer_count,
    )


def _run_orchestrator(args, gene: str):
    """
    Run QueryOrchestrator and return (plan, effective_mode).
    If --query not set and not --fast, returns (None, default_mode).
    """
    from src.query_orchestrator import QueryOrchestrator

    if args.ncbi_only or (not args.query and not args.fast):
        return None, _resolve_mode(args)

    goal = args.query or f"分析{gene}基因的综合生物信息学特征"
    orch = QueryOrchestrator(
        fast_mode=args.fast,
        use_llm=True,
    )
    plan = orch.plan(goal, gene=gene)

    if args.show_plan:
        print(plan.summary())
        sys.exit(0)

    logger.info(plan.summary())
    effective_mode = args.mode or plan.recommended_mode
    return plan, effective_mode


def setup_dirs(output_dir: str, gene: str) -> dict:
    base = Path(output_dir) / gene
    dirs = {k: base / sub for k, sub in
            [("base",""), ("figures","figures"), ("data","data"),
             ("reports","reports")]}
    for d in dirs.values():
        d.mkdir(parents=True, exist_ok=True)
    return {k: str(v) for k, v in dirs.items()}


# ── Single-gene analysis ──────────────────────────────────────────────────────

def run_single(args) -> int:
    """Run single-gene analysis. Returns 0 on success."""
    from src.analysis_pipeline import GeneAnalysisPipeline
    from src.visualization import BioVisualization, generate_mode_figures
    from src.report_generator import (generate_excel, generate_figure_legend_doc,
                                      generate_paper_doc)

    gene = args.gene.upper()
    dirs = setup_dirs(args.output_dir, gene)
    t0   = time.time()

    # ── QueryOrchestrator routing ─────────────────────────────────────────────
    plan, effective_mode = _run_orchestrator(args, gene)
    logger.info(f"Single-gene analysis: {gene} | mode={effective_mode}"
                + (f" | query='{args.query[:40]}'" if args.query else "")
                + (" | fast_mode" if args.fast else ""))

    # Pipeline
    pipeline = GeneAnalysisPipeline(gene_symbol=gene, **_pipeline_kwargs(args, effective_mode))
    pipeline.run()
    results = pipeline.results

    # Attach orchestrator plan to results for reporting
    if plan is not None:
        results["_orchestrator_plan"] = plan.to_dict()

    # Save raw JSON
    json_path = os.path.join(dirs["data"], f"{gene}_raw_results.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2, default=str)

    # Figures
    figure_files = {}
    if not args.no_figures:
        logger.info("Generating figures...")
        figure_files = generate_mode_figures(results, gene, dirs["figures"], effective_mode)

    # Excel
    if not args.no_excel:
        xlsx = os.path.join(dirs["reports"], f"{gene}_analysis.xlsx")
        generate_excel(results, gene, xlsx)
        logger.info(f"Excel: {os.path.basename(xlsx)}")

    # Word
    if not args.no_word:
        legend_path = os.path.join(dirs["reports"], f"{gene}_figure_legends.docx")
        paper_path  = os.path.join(dirs["reports"], f"{gene}_paper_report.docx")
        try:
            generate_figure_legend_doc(results, gene, figure_files, legend_path)
        except Exception as e:
            logger.warning(f"Legend doc: {e}")
        try:
            generate_paper_doc(results, gene, figure_files, paper_path)
        except Exception as e:
            logger.warning(f"Paper doc: {e}")

    elapsed = time.time() - t0
    _print_single_summary(gene, results, figure_files, dirs, elapsed, plan)
    return 0


def _print_single_summary(gene, results, figure_files, dirs, elapsed, plan=None):
    ncbi     = results.get("ncbi_gene",  {}).get("data", {}) or {}
    uni      = results.get("uniprot",    {}).get("data", {}) or {}
    string_d = results.get("string_interactions", {}).get("data", {}) or {}
    ot_d     = results.get("opentargets_diseases",{}).get("data", {}) or {}
    n_figs   = sum(len(v) for v in figure_files.values())
    print("\n" + "="*68)
    print(f"  Bio-DB Query Skill v4.1 — {gene} Analysis Complete")
    print("="*68)
    print(f"  Full name:    {ncbi.get('full_name','N/A')}")
    print(f"  UniProt:      {uni.get('accession','N/A')}")
    print(f"  Chromosome:   {ncbi.get('chromosome','N/A')}")
    print(f"  Protein (aa): {uni.get('length','N/A')}")
    print(f"  PPI partners: {len(string_d.get('interactions',[]))}")
    print(f"  Diseases:     {len(ot_d.get('diseases',[]))}")
    print(f"  Figures:      {n_figs} files")
    print(f"  Elapsed:      {elapsed:.1f}s")
    if plan:
        print(f"  Routing:      {len(plan.selected_dbs)} DBs selected "
              f"({'LLM' if plan.llm_used else 'rules'}, "
              f"conf={plan.confidence:.0%})")
    print(f"  Output:       {dirs['base']}")
    print("="*68 + "\n")


# ── Batch analysis ────────────────────────────────────────────────────────────

def run_ncbi_only(args) -> int:
    """Run a lightweight NCBI-only query for a single gene."""
    from src.adapters.gene_protein import ncbi_gene_search, ncbi_gene_sequence

    gene = args.gene.upper()
    dirs = setup_dirs(args.output_dir, gene)
    t0 = time.time()
    organism = SPECIES_TO_ORGANISM.get(args.species, "Homo sapiens")

    logger.info(f"NCBI-only query: gene={gene} species={args.species}")
    ncbi_result = ncbi_gene_search(gene, organism=organism)
    results = {
        "ncbi_gene": ncbi_result,
        "_meta": {
            "gene": gene,
            "mode": "ncbi_only",
            "species": args.species,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        },
    }

    if args.include_sequence and ncbi_result.get("status") == "ok":
        gene_id = (ncbi_result.get("data") or {}).get("gene_id")
        seq = ncbi_gene_sequence(gene_id) if gene_id else None
        results["ncbi_mrna_sequence"] = {
            "database": "ncbi_nuccore",
            "query": gene_id or gene,
            "status": "ok" if seq else "not_found",
            "error": "" if seq else "No RefSeq mRNA sequence found",
            "data": seq,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }

    json_path = os.path.join(dirs["data"], f"{gene}_raw_results.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2, default=str)

    elapsed = time.time() - t0
    _print_ncbi_summary(gene, results, dirs, elapsed)
    return 0 if ncbi_result.get("status") == "ok" else 1


def _print_ncbi_summary(gene, results, dirs, elapsed):
    ncbi = results.get("ncbi_gene", {}).get("data", {}) or {}
    print("\n" + "="*68)
    print(f"  Bio-DB Query Skill v4.2 - {gene} NCBI Query Complete")
    print("="*68)
    print(f"  Full name:    {ncbi.get('full_name', 'N/A')}")
    print(f"  Gene ID:      {ncbi.get('gene_id', 'N/A')}")
    print(f"  Organism:     {ncbi.get('organism', 'N/A')}")
    print(f"  Chromosome:   {ncbi.get('chromosome', 'N/A')}")
    print(f"  Map location: {ncbi.get('map_location', 'N/A')}")
    print(f"  Aliases:      {ncbi.get('aliases', 'N/A')}")
    print(f"  Elapsed:      {elapsed:.1f}s")
    print(f"  Output JSON:  {os.path.join(dirs['data'], f'{gene}_raw_results.json')}")
    print("="*68 + "\n")


def run_chip_qpcr(args) -> int:
    """Design promoter ChIP-qPCR primers for one gene."""
    from src.adapters.gene_protein import ensembl_lookup, ensembl_get_promoter_sequence
    from src.adapters.design_tools import design_primers

    gene = args.gene.upper()
    base_dir = Path(args.output_dir) / gene / "chip_qpcr"
    base_dir.mkdir(parents=True, exist_ok=True)

    lookup = ensembl_lookup(gene, species=args.species)
    if lookup.get("status") != "ok":
        logger.error(f"Ensembl lookup failed for {gene} ({args.species})")
        return 1
    ens = lookup.get("data") or {}
    ensembl_gene_id = ens.get("ensembl_gene_id", "")
    if not ensembl_gene_id:
        logger.error("Missing Ensembl gene id")
        return 1

    prom_res = ensembl_get_promoter_sequence(
        ensembl_gene_id,
        upstream=args.promoter_upstream,
        downstream=args.promoter_downstream,
        species=args.species,
    )
    if prom_res.get("status") != "ok":
        logger.error(f"Promoter fetch failed: {prom_res.get('error', 'unknown error')}")
        return 1

    prom = prom_res.get("data") or {}
    seq = str(prom.get("promoter_sequence", "")).strip().upper()
    if len(seq) < 400:
        logger.error("Promoter sequence too short for ChIP-qPCR primer design")
        return 1

    upstream = int(prom.get("upstream_bp", args.promoter_upstream))
    strand = int(prom.get("strand", 1))
    chrom = str(prom.get("chromosome", ""))
    region_start = int(prom.get("region_start", 0))
    region_end = int(prom.get("region_end", 0))
    tss = int(prom.get("tss_genomic", 0))
    species_name = str(prom.get("species", args.species))

    windows = [
        ("ChIP_P1_core", -120, -16, "core_promoter_primary"),
        ("ChIP_P2_core", -260, -90, "core_promoter_backup"),
        ("ChIP_P3_mid", -700, -520, "mid_upstream_site"),
        ("ChIP_NegCtrl_distal", -1900, -1750, "distal_negative_candidate"),
    ]

    def _best_pair_for_window(left_rel: int, right_rel: int):
        idx_start = upstream + left_rel
        idx_end = upstream + right_rel
        if idx_start < 0 or idx_end >= len(seq) or idx_start >= idx_end:
            return None

        target = (idx_start, idx_end - idx_start + 1)
        design = design_primers(
            seq,
            product_size_min=args.chip_product_min,
            product_size_max=args.chip_product_max,
            tm_opt=60.0,
            tm_min=57.0,
            tm_max=63.5,
            gc_min=30.0,
            gc_max=80.0,
            n_return=max(args.primer_count, 8),
            target_region=target,
        )
        pairs = ((design.get("data") or {}).get("primer_pairs", [])) if design.get("status") == "ok" else []

        if not pairs:
            # Fallback: global design then filter by overlap with target window.
            fallback = design_primers(
                seq,
                product_size_min=args.chip_product_min,
                product_size_max=args.chip_product_max,
                tm_opt=60.0,
                tm_min=57.0,
                tm_max=63.5,
                gc_min=30.0,
                gc_max=80.0,
                n_return=120,
                target_region=None,
            )
            if fallback.get("status") == "ok":
                pairs = (fallback.get("data") or {}).get("primer_pairs", [])

        best = None
        best_score = float("inf")
        for p in pairs:
            left_pos = p.get("left_position", [None, None])
            right_pos = p.get("right_position", [None, None])
            if not left_pos or not right_pos or left_pos[0] is None or right_pos[0] is None:
                continue
            amp_start_rel = int(left_pos[0]) - upstream
            amp_end_rel = int(right_pos[0]) - upstream
            overlap = not (amp_end_rel < left_rel or amp_start_rel > right_rel)
            if not overlap:
                continue
            penalty = float(p.get("pair_penalty", 999.0))
            center = (amp_start_rel + amp_end_rel) / 2.0
            target_center = (left_rel + right_rel) / 2.0
            score = penalty + abs(center - target_center) / 100.0
            if score < best_score:
                best_score = score
                best = p
        return best

    selected = []
    for pid, left_rel, right_rel, note in windows:
        best = _best_pair_for_window(left_rel, right_rel)
        if not best:
            continue
        left_start_idx = int(best["left_position"][0])
        left_len = int(best["left_position"][1])
        right_end_idx = int(best["right_position"][0])
        right_len = int(best["right_position"][1])
        right_start_idx = right_end_idx - right_len + 1

        amp_rel_start = left_start_idx - upstream
        amp_rel_end = right_end_idx - upstream
        amplicon_bp = int(best.get("product_size", right_end_idx - left_start_idx + 1))

        if strand == 1:
            amp_genomic_start = region_start + left_start_idx
            amp_genomic_end = region_start + right_end_idx
        else:
            amp_genomic_start = region_end - right_end_idx
            amp_genomic_end = region_end - left_start_idx
        if amp_genomic_start > amp_genomic_end:
            amp_genomic_start, amp_genomic_end = amp_genomic_end, amp_genomic_start

        selected.append({
            "primer_id": pid,
            "forward_primer_5to3": best.get("left_primer", ""),
            "reverse_primer_5to3": best.get("right_primer", ""),
            "amplicon_bp": amplicon_bp,
            "forward_tm_C": round(float(best.get("left_tm", 0.0)), 2),
            "reverse_tm_C": round(float(best.get("right_tm", 0.0)), 2),
            "forward_gc_pct": round(float(best.get("left_gc", 0.0)), 1),
            "reverse_gc_pct": round(float(best.get("right_gc", 0.0)), 1),
            "amplicon_rel_to_TSS_bp": f"{amp_rel_start}..{amp_rel_end}",
            "genomic_amplicon": f"{amp_genomic_start}-{amp_genomic_end}",
            "note": note,
        })

    if not selected:
        logger.error("No ChIP-qPCR primer pairs selected")
        return 1

    fasta_path = base_dir / f"{gene}_promoter_-{upstream}_+{int(prom.get('downstream_bp', args.promoter_downstream))}.fa"
    tsv_path = base_dir / f"{gene}_chip_qpcr_primers.tsv"
    json_path = base_dir / f"{gene}_chip_qpcr_summary.json"

    header = (
        f">{species_name}_{gene}_promoter|Ensembl={ensembl_gene_id}|"
        f"Chr{chrom}:{region_start}-{region_end}:{strand}|TSS={tss}|"
        f"Window=-{upstream}/+{int(prom.get('downstream_bp', args.promoter_downstream))}"
    )
    wrapped_seq = "\n".join(seq[i:i+80] for i in range(0, len(seq), 80))
    with open(fasta_path, "w", encoding="utf-8") as f:
        f.write(header + "\n" + wrapped_seq + "\n")

    cols = [
        "primer_id", "forward_primer_5to3", "reverse_primer_5to3", "amplicon_bp",
        "forward_tm_C", "reverse_tm_C", "forward_gc_pct", "reverse_gc_pct",
        "amplicon_rel_to_TSS_bp", "genomic_amplicon", "note",
    ]
    with open(tsv_path, "w", encoding="utf-8") as f:
        f.write("\t".join(cols) + "\n")
        for row in selected:
            f.write("\t".join(str(row.get(c, "")) for c in cols) + "\n")

    summary = {
        "gene": gene,
        "species": species_name,
        "ensembl_gene_id": ensembl_gene_id,
        "chromosome": chrom,
        "strand": strand,
        "tss_genomic": tss,
        "promoter_region": f"{region_start}-{region_end}",
        "upstream_bp": upstream,
        "downstream_bp": int(prom.get("downstream_bp", args.promoter_downstream)),
        "output_files": {
            "promoter_fasta": str(fasta_path),
            "primer_table_tsv": str(tsv_path),
        },
        "primers": selected,
    }
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print("\n" + "="*68)
    print(f"  Bio-DB Query Skill v4.2 - {gene} ChIP-qPCR Primer Design Complete")
    print("="*68)
    print(f"  Species:      {species_name}")
    print(f"  Ensembl ID:   {ensembl_gene_id}")
    print(f"  TSS:          chr{chrom}:{tss} (strand {strand})")
    print(f"  Primer pairs: {len(selected)}")
    print(f"  FASTA:        {fasta_path}")
    print(f"  TSV:          {tsv_path}")
    print(f"  JSON:         {json_path}")
    print("="*68 + "\n")
    return 0


def run_batch_mode(args) -> int:
    """Run batch analysis. Returns 0 on success."""
    from src.batch_runner import run_batch

    effective_mode = _resolve_mode(args)
    logger.info(f"Batch mode: source={args.batch!r} | mode={effective_mode} | "
                f"gene_workers={args.gene_workers}")

    runner = run_batch(
        gene_source=args.batch,
        output_dir=args.output_dir,
        mode=effective_mode,
        max_gene_workers=args.gene_workers,
        pipeline_workers=args.workers,
        **_pipeline_kwargs(args, effective_mode),
    )

    ok  = sum(1 for r in runner.batch_results.values() if r["status"] == "ok")
    err = len(runner.batch_results) - ok
    print("\n" + "="*68)
    print(f"  Bio-DB Query Skill v4 — Batch Complete")
    print("="*68)
    print(f"  Genes analysed: {len(runner.batch_results)}")
    print(f"  Successful:     {ok}")
    print(f"  Failed:         {err}")
    print(f"  Output:         {args.output_dir}/batch_summary/")
    print("="*68 + "\n")
    return 0 if err == 0 else 1


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    # Pre-parse for utility flags that don't need --gene/--batch
    _argv = sys.argv[1:]
    if "--cache-stats" in _argv:
        from src.db_query_engine import cache_stats
        print(json.dumps(cache_stats(), indent=2))
        sys.exit(0)
    if "--clear-cache" in _argv:
        from src.db_query_engine import clear_l1_cache
        clear_l1_cache()
        print("L1 cache cleared.")
        sys.exit(0)

    args = parse_args()

    # ── Require --gene or --batch for analysis ────────────────────────────────
    if not args.gene and not args.batch:
        if args.show_plan:
            print("Use --gene SYMBOL --query 'your goal' --show-plan")
        else:
            # Re-create parser just for help display
            import argparse as _ap
            _p = _ap.ArgumentParser(prog="main.py")
            _p.print_usage()
            print("Use --gene SYMBOL or --batch GENES to start analysis.")
        sys.exit(0)

    if args.ncbi_only and args.batch:
        print("--ncbi-only only supports single-gene mode via --gene SYMBOL.")
        sys.exit(1)
    if args.chip_qpcr and args.batch:
        print("--chip-qpcr only supports single-gene mode via --gene SYMBOL.")
        sys.exit(1)
    if args.chip_qpcr and args.ncbi_only:
        print("--chip-qpcr and --ncbi-only are mutually exclusive.")
        sys.exit(1)

    if args.batch:
        sys.exit(run_batch_mode(args))
    elif args.ncbi_only:
        sys.exit(run_ncbi_only(args))
    elif args.chip_qpcr:
        sys.exit(run_chip_qpcr(args))
    else:
        sys.exit(run_single(args))


if __name__ == "__main__":
    main()
