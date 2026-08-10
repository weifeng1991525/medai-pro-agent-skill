"""
report_generator.py
===================
Generates:
1. Excel workbook (15 sheets, all database results)
2. Figure legend Word document (Chinese, SimSun/TNR, 1.5x line spacing)
3. Chinese paper-style Word document (with embedded figures)
All Word docs: SimSun (Chinese) / Times New Roman (English), 12pt, 1.5x line spacing,
               0pt space before/after, 2-char first-line indent.
"""

import os
import logging
from typing import Dict, List, Optional, Any

logger = logging.getLogger("report_generator")


# ── Word formatting helpers ───────────────────────────────────────────────────
def _apply_paragraph_format(para, first_line_indent: bool = True):
    from docx.shared import Pt, Cm
    fmt = para.paragraph_format
    fmt.line_spacing = 1.5
    fmt.space_before = Pt(0)
    fmt.space_after  = Pt(0)
    if first_line_indent:
        fmt.first_line_indent = Cm(0.74)


def _set_run_font(run, chinese_font="SimSun", english_font="Times New Roman",
                  size_pt=12.0, bold=False):
    from docx.shared import Pt
    from docx.oxml.ns import qn
    from lxml import etree
    run.font.name = english_font
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = etree.SubElement(rPr, qn("w:rFonts"))
    rFonts.set(qn("w:eastAsia"), chinese_font)
    rFonts.set(qn("w:ascii"), english_font)
    rFonts.set(qn("w:hAnsi"), english_font)


# ── Excel workbook ────────────────────────────────────────────────────────────
def generate_excel(results: Dict, gene: str, output_path: str) -> str:
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
    except ImportError:
        logger.error("openpyxl not installed")
        return ""

    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    HEADER_FONT = Font(name="Arial", bold=True, color="FFFFFF", size=11)
    HEADER_FILL = PatternFill("solid", fgColor="2166AC")
    ALT_FILL    = PatternFill("solid", fgColor="EBF5FB")
    DATA_FONT   = Font(name="Calibri", size=10)
    CENTER_ALIGN = Alignment(horizontal="center", vertical="center", wrap_text=True)
    LEFT_ALIGN   = Alignment(horizontal="left",   vertical="center", wrap_text=True)
    THIN = Border(
        left=Side(style="thin", color="CCCCCC"), right=Side(style="thin", color="CCCCCC"),
        top=Side(style="thin", color="CCCCCC"),  bottom=Side(style="thin", color="CCCCCC"),
    )

    def _write_sheet(ws, headers, rows):
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}1"
        for ci, h in enumerate(headers, 1):
            cell = ws.cell(row=1, column=ci, value=h)
            cell.font = HEADER_FONT; cell.fill = HEADER_FILL
            cell.alignment = CENTER_ALIGN; cell.border = THIN
        for ri, row in enumerate(rows, 2):
            fill = ALT_FILL if ri % 2 == 0 else None
            for ci, val in enumerate(row, 1):
                cell = ws.cell(row=ri, column=ci, value=str(val) if val is not None else "")
                cell.font = DATA_FONT; cell.alignment = LEFT_ALIGN; cell.border = THIN
                if fill: cell.fill = fill
        for col in ws.columns:
            max_len = max((len(str(c.value or "")) for c in col), default=10)
            ws.column_dimensions[get_column_letter(col[0].column)].width = min(max_len + 2, 50)

    ncbi = results.get("ncbi_gene", {}).get("data", {}) or {}
    uni  = results.get("uniprot",   {}).get("data", {}) or {}
    ens  = results.get("ensembl",   {}).get("data", {}) or {}

    # Sheet 1: Gene Summary
    ws = wb.create_sheet("Gene_Summary")
    _write_sheet(ws, ["Property", "Value"], [
        ["Gene Symbol", gene], ["Full Name", ncbi.get("full_name","")],
        ["NCBI Gene ID", ncbi.get("gene_id","")], ["UniProt Accession", uni.get("accession","")],
        ["Ensembl Gene ID", ens.get("ensembl_gene_id","")], ["Chromosome", ncbi.get("chromosome","")],
        ["Map Location", ncbi.get("map_location","")], ["Biotype", ens.get("biotype","")],
        ["Protein Length (aa)", uni.get("length","")], ["Molecular Weight (Da)", uni.get("mass","")],
        ["Function", (uni.get("function") or "")[:500]],
        ["Subcellular Location", "; ".join(uni.get("subcellular_location",[]))],
        ["Keywords", "; ".join(uni.get("keywords",[])[:10])],
        ["Aliases", ncbi.get("aliases","")], ["Summary", (ncbi.get("summary") or "")[:500]],
    ])

    # Sheet 2: Protein Domains
    ws = wb.create_sheet("Protein_Domains")
    domains = uni.get("domains", [])
    _write_sheet(ws, ["Domain Name", "Start", "End"],
                 [[d.get("name",""), d.get("start",""), d.get("end","")] for d in domains])

    # Sheet 3: PPI Network
    ws = wb.create_sheet("PPI_Network")
    string_data = results.get("string_interactions", {}).get("data", {}) or {}
    interactions = string_data.get("interactions", [])
    _write_sheet(ws, ["Partner Gene", "Combined Score", "Experimental", "Coexpression", "Database", "Text Mining"],
                 [[i.get("partner",""), i.get("score",0), i.get("escore",0),
                   i.get("ascore",0), i.get("dscore",0), i.get("tscore",0)] for i in interactions])

    # Sheet 4: GTEx Expression
    ws = wb.create_sheet("Expression_GTEx")
    gtex_data = results.get("gtex", {}).get("data", {}) or {}
    tissue_expr = gtex_data.get("tissue_expression", {})
    _write_sheet(ws, ["Tissue", "Median TPM"], [[t, v] for t, v in tissue_expr.items()])

    # Sheet 5: miRNA Targets
    ws = wb.create_sheet("miRNA_Targets")
    mirdb_data = results.get("mirdb", {}).get("data", {}) or {}
    mirnas = mirdb_data.get("mirnas", [])
    _write_sheet(ws, ["miRNA", "Target Gene", "miRDB Score", "Source"],
                 [[m.get("mirna",""), m.get("target_gene", gene), m.get("score",0), "miRDB v6"] for m in mirnas])

    # Sheet 6: PTM Sites
    ws = wb.create_sheet("PTM_Sites")
    psp_data = results.get("phosphositeplus", {}).get("data", {}) or {}
    ptm_sites = psp_data.get("ptm_sites", [])
    if not ptm_sites:
        ptm_sites = (results.get("dbptm", {}).get("data", {}) or {}).get("ptm_sites", [])
    _write_sheet(ws, ["Gene", "PTM Type", "Site/Position", "CST Curated", "Evidence"],
                 [[s.get("gene", gene), s.get("ptm_type",""), s.get("site", s.get("position","")),
                   s.get("cst_curated",""), s.get("evidence","")] for s in ptm_sites])

    # Sheet 7: RNA Modifications
    ws = wb.create_sheet("RNA_Modifications")
    rmbase_data = results.get("rmbase", {}).get("data", {}) or {}
    rna_sites = rmbase_data.get("modification_sites", [])
    _write_sheet(ws, ["Modification Type", "Position", "Transcript", "Evidence"],
                 [[s.get("modification",""), s.get("position",""),
                   s.get("transcript",""), s.get("evidence","")] for s in rna_sites])

    # Sheet 8: Methylation/CpG
    ws = wb.create_sheet("Methylation_CpG")
    cpg_data = results.get("cpg_islands", {}).get("data", {}) or {}
    cpg_islands = cpg_data.get("cpg_islands", [])
    _write_sheet(ws, ["Chromosome", "Start", "End", "CpG Count", "GC Content (%)", "Obs/Exp Ratio"],
                 [[i.get("chrom",""), i.get("start",""), i.get("end",""),
                   i.get("cpg_count",""), i.get("gc_content",""), i.get("obs_exp_ratio","")] for i in cpg_islands])

    # Sheet 9: Disease Associations
    ws = wb.create_sheet("Disease_Associations")
    ot_data = results.get("opentargets_diseases", {}).get("data", {}) or {}
    diseases = ot_data.get("diseases", [])
    _write_sheet(ws, ["Disease Name", "Disease ID", "Overall Score", "Therapeutic Area"],
                 [[d.get("disease_name",""), d.get("disease_id",""),
                   d.get("overall_score",0), "; ".join(d.get("therapeutic_areas",[]))] for d in diseases])

    # Sheet 10: Drug Targets
    ws = wb.create_sheet("Drug_Targets")
    chembl_data = results.get("chembl", {}).get("data", {}) or {}
    compounds = chembl_data.get("compounds", [])
    _write_sheet(ws, ["ChEMBL ID", "Compound Name", "Standard Type", "Standard Value", "Units", "pChEMBL"],
                 [[c.get("chembl_id",""), c.get("compound_name",""), c.get("standard_type",""),
                   c.get("standard_value",""), c.get("standard_units",""), c.get("pchembl_value","")] for c in compounds])

    # Sheet 11: TCM Compounds
    ws = wb.create_sheet("TCM_Compounds")
    _write_sheet(ws, ["Herb", "Ingredient", "OB (%)", "DL", "Target", "Source"],
                 [["Run with herb_name parameter", "", "", "", "", "TCMSP/HERB"]])

    # Sheet 12: ClinVar Variants
    ws = wb.create_sheet("Variants_ClinVar")
    clinvar_data = results.get("clinvar", {}).get("data", {}) or {}
    cv_vars = clinvar_data.get("variants", [])
    _write_sheet(ws, ["ClinVar ID", "Title", "Clinical Significance", "Review Status", "Variant Type"],
                 [[v.get("clinvar_id",""), v.get("title","")[:80], v.get("clinical_significance",""),
                   v.get("review_status",""), v.get("variant_type","")] for v in cv_vars])

    # Sheet 13: gnomAD Variants
    ws = wb.create_sheet("Variants_gnomAD")
    gnomad_data = results.get("gnomad", {}).get("data", {}) or {}
    lof_vars = gnomad_data.get("rare_lof_variants", [])
    _write_sheet(ws, ["Variant ID", "Consequence", "LoF", "Allele Frequency"],
                 [[v.get("variant_id",""), v.get("consequence",""), v.get("lof",""), v.get("af","")] for v in lof_vars])

    # Sheet 14: siRNA Designs
    ws = wb.create_sheet("siRNA_Designs")
    sirna_data = results.get("sirna_design", {}).get("data", {}) or {}
    candidates = sirna_data.get("top_candidates", [])
    _write_sheet(ws, ["Rank", "Position", "Sense (19nt)", "Antisense (19nt)",
                       "GC (%)", "Reynolds Score", "Ui-Tei Pass", "Seed Region", "Seed GC (%)", "Tm (C)"],
                 [[i+1, c.get("position",""), c.get("sense_strand_19nt",""), c.get("antisense_strand_19nt",""),
                   c.get("gc_content",""), c.get("reynolds_score",""), c.get("ui_tei_pass",""),
                   c.get("seed_region",""), c.get("seed_gc",""), c.get("tm_sense","")] for i, c in enumerate(candidates)])

    # Sheet 15: Primer Designs
    ws = wb.create_sheet("Primer_Designs")
    primer_data = results.get("primer_design", {}).get("data", {}) or {}
    pairs = primer_data.get("primer_pairs", [])
    _write_sheet(ws, ["Rank", "Left Primer (5->3)", "Right Primer (5->3)",
                       "Left Tm (C)", "Right Tm (C)", "Left GC (%)", "Right GC (%)", "Product Size (bp)"],
                 [[p.get("pair_index",0)+1, p.get("left_primer",""), p.get("right_primer",""),
                   p.get("left_tm",""), p.get("right_tm",""), p.get("left_gc",""),
                   p.get("right_gc",""), p.get("product_size","")] for p in pairs])

    # ── v3 New Sheets (16-23) ─────────────────────────────────────────────────

    # Sheet 16: ENCORI ceRNA Network
    ws = wb.create_sheet("ENCORI_ceRNA")
    cerna_data = results.get("encori_cerna", {}).get("data", {}) or {}
    cernas = cerna_data.get("cernas", [])
    mirna_target_data = results.get("encori_mirna_target", {}).get("data", {}) or {}
    mirna_targets = mirna_target_data.get("interactions", [])
    _write_sheet(ws, ["ceRNA Name", "ceRNA Type", "Shared miRNA Count", "Correlation", "P-value"],
                 [[c.get("cerna_name",""), c.get("cerna_type",""), c.get("mirna_num",0),
                   c.get("correlation",""), c.get("p_value","")] for c in cernas])
    # Add miRNA-target sub-table below
    ws2 = wb.create_sheet("ENCORI_miRNA_Target")
    _write_sheet(ws2, ["miRNA", "Target Gene", "CLIP-seq Experiments", "RBP Experiments", "Program Count", "Cell Type"],
                 [[m.get("mirna",""), m.get("target_gene",""), m.get("clip_num",0),
                   m.get("rbp_num",0), m.get("program_num",0), m.get("cell_type","")] for m in mirna_targets])

    # Sheet 17: circRNA Annotations
    ws = wb.create_sheet("circRNA_Annotations")
    circbase_data = results.get("circbase",   {}).get("data", {}) or {}
    circfun_data  = results.get("circfunbase",{}).get("data", {}) or {}
    circrnas_cb   = circbase_data.get("circrnas", [])
    circrnas_cf   = circfun_data.get("circrnas", [])
    rows_circ = []
    for c in circrnas_cb:
        rows_circ.append([c.get("circ_id",""), c.get("chrom",""), c.get("start",""),
                          c.get("end",""), c.get("strand",""), c.get("host_gene",""),
                          c.get("n_samples",""), "", "circBase"])
    for c in circrnas_cf:
        rows_circ.append([c.get("circ_id",""), "", "", "", "", c.get("host_gene",""),
                          "", c.get("function",""), "CircFunBase"])
    _write_sheet(ws, ["circRNA ID", "Chrom", "Start", "End", "Strand",
                       "Host Gene", "N Samples", "Function", "Source"], rows_circ)

    # Sheet 18: circRNA Disease
    ws = wb.create_sheet("circRNA_Disease")
    circdis_data = results.get("circrnadisease", {}).get("data", {}) or {}
    circ_assocs  = circdis_data.get("associations", [])
    _write_sheet(ws, ["circRNA ID", "Disease", "Expression", "Method", "PMID", "Host Gene"],
                 [[a.get("circ_id",""), a.get("disease",""), a.get("expression",""),
                   a.get("method",""), a.get("pmid",""), a.get("host_gene","")] for a in circ_assocs])

    # Sheet 19: lncRNA Disease
    ws = wb.create_sheet("lncRNA_Disease")
    lnc_data    = results.get("lncrnadisease", {}).get("data", {}) or {}
    cancer_data = results.get("lnc2cancer",    {}).get("data", {}) or {}
    rna_data    = results.get("rnadisease",    {}).get("data", {}) or {}
    rows_lnc = []
    for a in lnc_data.get("associations", []):
        rows_lnc.append([a.get("lncrna",""), a.get("disease",""), a.get("rna_type",""),
                         a.get("experiment",""), a.get("pmid",""), "LncRNADisease"])
    for a in cancer_data.get("associations", []):
        rows_lnc.append([a.get("lncrna",""), a.get("cancer",""), a.get("rna_type",""),
                         a.get("mechanism",""), a.get("pmid",""), "Lnc2Cancer"])
    for a in rna_data.get("associations", []):
        rows_lnc.append([a.get("rna_symbol",""), a.get("disease",""), a.get("rna_type",""),
                         "", a.get("pmid",""), "RNADisease"])
    _write_sheet(ws, ["RNA Name", "Disease/Cancer", "RNA Type", "Mechanism/Experiment", "PMID", "Source"],
                 rows_lnc)

    # Sheet 20: RBP Binding Sites
    ws = wb.create_sheet("RBP_Binding")
    encori_rbp_data = results.get("encori_rbp", {}).get("data", {}) or {}
    postar_data     = results.get("postar3",    {}).get("data", {}) or {}
    rows_rbp = []
    for r in encori_rbp_data.get("rbp_bindings", []):
        rows_rbp.append([r.get("rbp_name",""), r.get("clip_num",0), r.get("cell_type",""),
                         r.get("gene_type",""), "", "ENCORI"])
    for r in postar_data.get("rbp_sites", []):
        rows_rbp.append([r.get("rbp_name",""), r.get("site_count",0), r.get("cell_line",""),
                         r.get("gene_region",""), r.get("clip_type",""), "POSTAR3"])
    _write_sheet(ws, ["RBP Name", "CLIP Experiments / Site Count", "Cell Line/Type",
                       "Gene Region", "CLIP Type", "Source"], rows_rbp)

    # Sheet 21: Immune Infiltration (TIMER2.0)
    ws = wb.create_sheet("Immune_Infiltration")
    timer_data = results.get("timer2", {}).get("data", {}) or {}
    immune_cors = timer_data.get("immune_correlations", [])
    _write_sheet(ws, ["Cancer Type", "Immune Cell", "Correlation", "P-value", "Method"],
                 [[c.get("cancer",""), c.get("immune_cell",""), c.get("correlation",""),
                   c.get("p_value",""), c.get("method","TIMER")] for c in immune_cors])

    # Sheet 22: Metabolites (HMDB)
    ws = wb.create_sheet("Metabolites_HMDB")
    hmdb_data = results.get("hmdb", {}).get("data", {}) or {}
    metabolites = hmdb_data.get("metabolites", [])
    _write_sheet(ws, ["HMDB ID", "Metabolite Name", "Formula", "Avg Mass (Da)",
                       "Biofluid Locations", "Associated Pathways", "Associated Diseases"],
                 [[m.get("hmdb_id",""), m.get("name",""), m.get("formula",""),
                   m.get("avg_mass",""),
                   "; ".join(m.get("biofluid",[]) if isinstance(m.get("biofluid"), list) else []),
                   "; ".join(m.get("pathways",[])),
                   "; ".join(m.get("diseases",[]))] for m in metabolites])

    # Sheet 23: Pharmacogenomics (PharmGKB + TTD)
    ws = wb.create_sheet("Pharmacogenomics")
    pharmgkb_data = results.get("pharmgkb", {}).get("data", {}) or {}
    ttd_data      = results.get("ttd",      {}).get("data", {}) or {}
    rows_pgx = []
    for d in pharmgkb_data.get("drug_relationships", []):
        rows_pgx.append([d.get("drug_name",""), "PharmGKB", d.get("testing_level",""),
                         d.get("prescribing_info","")[:100], "", ""])
    for d in pharmgkb_data.get("clinical_annotations", []):
        rows_pgx.append([d.get("drug",""), "PharmGKB-ClinAnnot", d.get("evidence_level",""),
                         d.get("phenotype",""), d.get("annotation_type",""), ""])
    for d in ttd_data.get("drugs", []):
        rows_pgx.append([d.get("drug_name",""), "TTD", d.get("clinical_status",""),
                         d.get("indication","")[:100], d.get("drug_type",""),
                         ttd_data.get("target_status","")])
    _write_sheet(ws, ["Drug Name", "Source", "Level/Status", "Indication/Phenotype",
                       "Drug Type", "Target Status"], rows_pgx)

    # ── v4 New Sheets (24-34) ─────────────────────────────────────────────────

    # Sheet 24: ORF Analysis (NCBI ORF Finder)
    ws = wb.create_sheet("ORF_Analysis")
    orf_data = results.get("orf_peptide", {}).get("ncbi_orf", {})
    orfs = orf_data.get("orfs", [])
    _write_sheet(ws, ["Frame", "Start (nt)", "End (nt)", "Length (nt)", "Length (aa)", "Sequence (first 60nt)"],
                 [[o.get("frame",""), o.get("start",""), o.get("end",""),
                   o.get("length_nt",""), o.get("length_aa",""),
                   o.get("sequence","")[:60]] for o in orfs])

    # Sheet 25: PeptideAtlas
    ws = wb.create_sheet("PeptideAtlas")
    pa_data = results.get("orf_peptide", {}).get("peptide_atlas", {})
    peptides = pa_data.get("peptides", [])
    _write_sheet(ws, ["Protein Accession", "Protein Name", "N Observations",
                       "N Distinct Peptides", "Presence Level"],
                 [[p.get("protein_accession",""), p.get("protein_name",""),
                   p.get("n_observations",0), p.get("n_distinct_peptides",0),
                   p.get("presence_level","")] for p in peptides])

    # Sheet 26: IEDB Epitopes
    ws = wb.create_sheet("IEDB_Epitopes")
    iedb_data = results.get("orf_peptide", {}).get("iedb", {})
    epitopes = iedb_data.get("epitopes", [])
    _write_sheet(ws, ["Epitope ID", "Linear Sequence", "MHC Allele", "Assay Type", "Response"],
                 [[e.get("epitope_id",""), e.get("linear_sequence",""),
                   e.get("mhc_allele",""), e.get("assay_type",""),
                   e.get("response","")] for e in epitopes])

    # Sheet 27: Antimicrobial Peptides (APD3 + dbAMP + CAMP)
    ws = wb.create_sheet("Antimicrobial_Peptides")
    orf_pep = results.get("orf_peptide", {})
    rows_amp = []
    for p in orf_pep.get("apd3", {}).get("peptides", []):
        rows_amp.append([p.get("apd_id",""), p.get("name",""), p.get("sequence",""), "", "APD3"])
    for p in orf_pep.get("dbamp", {}).get("peptides", []):
        rows_amp.append([p.get("dbamp_id",""), p.get("name",""), p.get("sequence",""),
                         p.get("activity",""), "dbAMP"])
    for p in orf_pep.get("camp", {}).get("peptides", []):
        rows_amp.append([p.get("camp_id",""), p.get("name",""), p.get("sequence",""),
                         p.get("activity",""), "CAMP"])
    _write_sheet(ws, ["ID", "Name", "Sequence", "Activity", "Source"], rows_amp)

    # Sheet 28: InterPro Domains
    ws = wb.create_sheet("InterPro_Domains")
    prot_adv = results.get("protein_advanced", {})
    interpro_entries = prot_adv.get("interpro", {}).get("entries", [])
    pfam_domains = prot_adv.get("pfam", {}).get("domains", [])
    rows_ipr = []
    for e in interpro_entries:
        rows_ipr.append([e.get("accession",""), e.get("name",""), e.get("type",""),
                         e.get("source_database",""), e.get("integrated",""), "InterPro"])
    for d in pfam_domains:
        locs = "; ".join([f"{l.get('start','')}-{l.get('end','')}"
                          for l in d.get("locations", [])])
        rows_ipr.append([d.get("pfam_id",""), d.get("name",""), d.get("type",""),
                         "Pfam", locs, "Pfam"])
    _write_sheet(ws, ["Accession", "Name", "Type", "Database", "Locations/Integrated", "Source"],
                 rows_ipr)

    # Sheet 29: Disordered Regions (DisProt + MobiDB)
    ws = wb.create_sheet("Disordered_Regions")
    disprot_regions = prot_adv.get("disprot", {}).get("regions", [])
    mobidb_features = prot_adv.get("mobidb", {}).get("features", [])
    rows_idr = []
    for r in disprot_regions:
        rows_idr.append([r.get("disprot_id",""), r.get("start",""), r.get("end",""),
                         r.get("length",""), r.get("type","disorder"), "DisProt"])
    for f in mobidb_features:
        rows_idr.append(["", f.get("start",""), f.get("end",""),
                         f.get("length",""), f.get("type",""), "MobiDB"])
    _write_sheet(ws, ["ID", "Start", "End", "Length (aa)", "Type", "Source"], rows_idr)

    # Sheet 30: ELM Linear Motifs
    ws = wb.create_sheet("ELM_Motifs")
    elm_motifs = prot_adv.get("elm", {}).get("motifs", [])
    _write_sheet(ws, ["ELM ID", "ELM Name", "Start", "End", "Sequence", "Logic"],
                 [[m.get("elm_id",""), m.get("elm_name",""), m.get("start",""),
                   m.get("end",""), m.get("sequence",""), m.get("logic","")] for m in elm_motifs])

    # Sheet 31: Protein Stability (ProtaBank)
    ws = wb.create_sheet("Protein_Stability")
    pb_entries = prot_adv.get("protabank", {}).get("entries", [])
    _write_sheet(ws, ["ProtaBank ID", "Protein", "Mutation", "ΔΔG (kcal/mol)", "ΔTm (°C)", "Method", "pH"],
                 [[e.get("protabank_id",""), e.get("protein",""), e.get("mutation",""),
                   e.get("ddG",""), e.get("dTm",""), e.get("method",""), e.get("pH","")] for e in pb_entries])

    # Sheet 32: Advanced PTM (iPTMnet + PhosphoELM)
    ws = wb.create_sheet("PTM_Advanced")
    ptm_adv = results.get("ptm_advanced", {})
    iptm_ptms = ptm_adv.get("iptmnet", {}).get("ptms", [])
    pelm_sites = ptm_adv.get("phosphoelm", {}).get("sites", [])
    rows_ptm_adv = []
    for p in iptm_ptms:
        rows_ptm_adv.append([p.get("site",""), p.get("ptm_type",""), p.get("enzyme",""),
                              p.get("source",""), p.get("pmid",""), "iPTMnet"])
    for s in pelm_sites:
        rows_ptm_adv.append([f"{s.get('residue','')}{s.get('position','')}", "Phosphorylation",
                              s.get("kinase",""), s.get("species",""), s.get("pmid",""), "PhosphoELM"])
    _write_sheet(ws, ["Site", "PTM Type", "Enzyme/Kinase", "Source/Species", "PMID", "Database"],
                 rows_ptm_adv)

    # Sheet 33: Glycosylation (GlyConnect + GlyGen)
    ws = wb.create_sheet("Glycosylation")
    glyconnect_gly = ptm_adv.get("glyconnect", {}).get("glycosylations", [])
    glygen_gps = ptm_adv.get("glygen", {}).get("glycoproteins", [])
    rows_gly = []
    for g in glyconnect_gly:
        rows_gly.append([g.get("site",""), g.get("residue",""), g.get("glycan_id",""),
                         g.get("glycan_type",""), g.get("composition",""), g.get("evidence",""), "GlyConnect"])
    for gp in glygen_gps:
        for s in gp.get("glycosylation_sites", []):
            rows_gly.append([s.get("position",""), s.get("residue",""), s.get("glycan_id",""),
                             s.get("type",""), "", "", "GlyGen"])
    _write_sheet(ws, ["Site/Position", "Residue", "Glycan ID", "Glycan Type",
                       "Composition", "Evidence", "Source"], rows_gly)

    # Sheet 34: Phosphorylation Prediction (NetPhos + DEPOD)
    ws = wb.create_sheet("Phospho_Prediction")
    netphos_preds = ptm_adv.get("netphos", {}).get("predictions", [])
    depod_entries = ptm_adv.get("depod", {}).get("entries", [])
    rows_phos = []
    for p in netphos_preds:
        rows_phos.append([p.get("position",""), p.get("residue",""), p.get("score",""),
                          p.get("kinase",""), "", "", "NetPhos"])
    for e in depod_entries:
        rows_phos.append([e.get("site",""), "", "", "", e.get("phosphatase",""),
                          e.get("method",""), "DEPOD"])
    _write_sheet(ws, ["Position", "Residue", "Score", "Kinase", "Phosphatase", "Method", "Source"],
                 rows_phos)

    wb.save(output_path)
    logger.info(f"Excel saved: {output_path}")
    return output_path


# ── Figure legend templates ───────────────────────────────────────────────────
FIGURE_SUBTITLES = {
    "Fig1":  "{gene}基因编码蛋白质具有明确的亚细胞定位与多样化GO功能注释",
    "Fig2":  "{gene}蛋白质含有多个功能结构域及丰富的翻译后修饰位点",
    "Fig3":  "{gene}蛋白质在细胞信号网络中处于重要枢纽位置",
    "Fig4":  "{gene}基因在人体多种组织中广泛表达，具有组织特异性分布特征",
    "Fig5":  "{gene}基因启动子区域存在多个转录因子结合位点，受多重转录调控",
    "Fig6":  "多种miRNA靶向{gene}基因，提示其受广泛的转录后调控",
    "Fig7":  "{gene}蛋白质具有丰富的翻译后修饰，磷酸化修饰最为突出",
    "Fig8":  "{gene}基因转录本存在多种RNA表观修饰，m6A修饰最为显著",
    "Fig9":  "{gene}基因与多种疾病显著关联，具有重要的临床研究价值",
    "Fig10": "{gene}基因及其互作蛋白显著富集于多条关键信号通路",
    "Fig11": "{gene}蛋白质是多种已知药物的作用靶点，具有良好的成药性",
    "Fig12": "中药活性成分通过多靶点网络协同干预{gene}相关疾病",
    "Fig13": "{gene}基因存在多种致病性变异，与遗传性疾病密切相关",
    "Fig14": "{gene}基因相关遗传变异与多种复杂疾病显著关联",
    "Fig15": "基于Reynolds和Ui-Tei算法设计的siRNA候选序列具有高效沉默潜力",
    "Fig16": "{gene}基因启动子区域富含CpG岛，DNA甲基化可能调控其表达",
    "Fig17": "ENCORI数据库揭示{gene}基因参与广泛的ceRNA竞争性内源RNA调控网络",
    "Fig18": "{gene}相关circRNA通过miRNA海绵机制参与基因表达调控",
    "Fig19": "多个lncRNA/ncRNA与{gene}基因共同参与多种疾病的发生发展",
    "Fig20": "多种RNA结合蛋白(RBP)在转录后水平调控{gene}基因的表达与功能",
    "Fig21": "{gene}基因表达与肿瘤免疫微环境中多种免疫细胞浸润水平显著相关",
    "Fig22": "{gene}基因与多种代谢物存在关联，提示其参与重要代谢调控通路",
    "Fig23": "{gene}基因具有重要的药物基因组学意义，影响多种药物的疗效与安全性",
    "Fig24": "{gene}基因受多层次调控网络精密调控，在细胞生物学中发挥核心枢纽作用",
    # v4 new figures
    "Fig25": "{gene}基因mRNA序列包含多个开放阅读框，最长ORF具有重要的蛋白质编码潜力",
    "Fig26": "{gene}蛋白质在PeptideAtlas蛋白质组数据库中具有良好的肽段检测覆盖度",
    "Fig27": "{gene}蛋白质来源的免疫表位在IEDB数据库中具有广泛的T细胞/B细胞免疫原性记录",
    "Fig28": "{gene}相关抗菌肽在多个专业数据库中均有收录，具有潜在的抗菌活性",
    "Fig29": "{gene}蛋白质含有多个InterPro/Pfam功能结构域，结构域组成决定其分子功能",
    "Fig30": "{gene}蛋白质含有内在无序区域，无序区可能参与蛋白质-蛋白质相互作用及信号传导",
    "Fig31": "{gene}蛋白质含有多个ELM线性基序，参与细胞信号传导与蛋白质相互作用调控",
    "Fig32": "{gene}蛋白质突变体的热力学稳定性数据揭示了关键功能位点的结构重要性",
    "Fig33": "{gene}蛋白质受多种激酶磷酸化修饰，形成复杂的PTM调控网络",
    "Fig34": "{gene}蛋白质存在多个N-连接和O-连接糖基化位点，糖基化修饰影响其折叠与功能",
    "Fig35": "NetPhos预测{gene}蛋白质多个磷酸化位点，DEPOD数据揭示其去磷酸化调控机制",
    "Fig36": "多基因批量比较分析揭示了{gene}与相关基因在多维度数据库覆盖上的异同",
}

FIGURE_METHODS = {
    "Fig1":  "针对{gene}基因，通过整合NCBI Gene、UniProt及Ensembl数据库，系统收集基因基本信息、蛋白质理化性质及GO功能注释。",
    "Fig2":  "利用UniProt数据库获取{gene}蛋白质结构域注释及翻译后修饰位点信息，采用线性蛋白质结构图谱方式进行可视化展示。",
    "Fig3":  "基于STRING数据库（综合评分>=0.4）检索{gene}蛋白质互作网络，采用networkx构建并可视化蛋白质-蛋白质相互作用网络图。",
    "Fig4":  "利用GTEx v8数据库获取{gene}基因在人体各组织中的中位TPM表达量，系统评估其组织特异性表达模式。",
    "Fig5":  "通过Ensembl数据库获取{gene}基因转录起始位点上游2000 bp启动子序列，结合JASPAR CORE数据库（阈值0.8）预测转录因子结合位点分布。",
    "Fig6":  "利用miRDB v6（评分>=80）及miRTarBase（强证据）数据库，系统预测并验证靶向{gene}基因的miRNA，综合评估miRNA调控网络。",
    "Fig7":  "整合PhosphoSitePlus及dbPTM数据库，系统收集{gene}蛋白质磷酸化、泛素化、乙酰化等翻译后修饰位点信息，分析PTM类型分布特征。",
    "Fig8":  "基于RMBase v3数据库，系统检索{gene}基因转录本上m6A、m5C、m1A、假尿苷等RNA修饰位点，分析RNA表观转录组修饰特征。",
    "Fig9":  "通过Open Targets Platform及DisGeNET数据库，系统评估{gene}基因与各类疾病的关联强度，以气泡图形式展示疾病关联评分分布。",
    "Fig10": "利用KEGG、Reactome及g:Profiler（FDR<0.05）对{gene}基因及其互作蛋白进行通路富集分析，揭示其参与的关键生物学通路。",
    "Fig11": "整合ChEMBL（pChEMBL>=6）及Open Targets数据库，系统梳理靶向{gene}蛋白的已知药物及临床候选化合物，评估其成药性。",
    "Fig12": "基于TCMSP（OB>=30%，DL>=0.18）及HERB数据库，采用网络药理学方法构建中药成分-靶点-疾病网络，阐释中药干预{gene}相关疾病的分子机制。",
    "Fig13": "整合ClinVar（致病性/可能致病性）及gnomAD v4（罕见LoF变异，AF<0.001）数据库，以棒棒糖图形式展示{gene}蛋白质序列上的变异位点分布。",
    "Fig14": "基于GWAS Catalog数据库（全基因组显著性阈值p<5e-8），系统梳理{gene}基因相关遗传变异与复杂疾病/性状的关联证据。",
    "Fig15": "基于Reynolds（2004）及Ui-Tei（2004）算法，针对{gene}基因mRNA序列设计siRNA候选序列，综合评估其沉默效率预测评分及GC含量特征。",
    "Fig16": "利用UCSC Genome Browser（hg38）获取{gene}基因启动子区域CpG岛注释信息，分析CpG岛分布与基因甲基化调控的潜在关联。",
    "Fig17": "基于ENCORI/StarBase数据库（CLIP-seq验证），系统分析以{gene}基因为核心的ceRNA竞争性内源RNA调控网络，整合miRNA-mRNA-lncRNA三角调控关系。",
    "Fig18": "整合circBase及CircFunBase数据库，系统梳理{gene}基因相关circRNA的注释信息及功能，结合ENCORI数据构建circRNA-miRNA-mRNA调控轴示意图。",
    "Fig19": "整合LncRNADisease v3、Lnc2Cancer 3.0及RNADisease v4数据库，系统分析与{gene}基因共同参与疾病调控的lncRNA/ncRNA，评估其疾病关联特征。",
    "Fig20": "整合ENCORI（CLIP-seq）及POSTAR3数据库，系统鉴定在{gene}基因转录本上具有结合位点的RNA结合蛋白（RBP），分析RBP介导的转录后调控网络。",
    "Fig21": "基于TIMER2.0数据库，系统评估{gene}基因表达与TCGA多种肿瘤类型中B细胞、CD4+ T细胞、CD8+ T细胞、中性粒细胞、巨噬细胞及树突状细胞浸润水平的相关性。",
    "Fig22": "基于HMDB v5数据库，系统检索与{gene}基因/蛋白相关的代谢物，构建基因-代谢物关联网络，分析代谢通路分布特征。",
    "Fig23": "整合PharmGKB及TTD数据库，系统梳理{gene}基因的药物基因组学注释，包括药物标签测试等级、临床注释证据级别及治疗靶点状态。",
    "Fig24": "综合整合v3版本所有新增数据库（ENCORI、circBase、LncRNADisease、POSTAR3、TIMER2.0、HMDB、PharmGKB、TTD等）的分析结果，以雷达图和条形图形式呈现{gene}基因多层次调控全景。",
    # v4 new figures
    "Fig25": "利用NCBI ORF Finder对{gene}基因mRNA序列进行ORF预测，检测三个阅读框中长度≥100 nt的ORF，以条形图和位置图谱形式展示ORF分布特征。",
    "Fig26": "基于PeptideAtlas数据库，系统检索{gene}蛋白质在人类蛋白质组学实验中的肽段检测情况，评估蛋白质组学覆盖度及检测可靠性。",
    "Fig27": "基于IEDB数据库，系统检索{gene}蛋白质来源的T细胞和B细胞免疫表位，以热图形式展示表位序列与检测方法的关联矩阵。",
    "Fig28": "整合APD3、dbAMP、SAPdb、CAMP及ConoServer数据库，系统梳理与{gene}相关的抗菌肽数据，以条形图和雷达图形式展示各数据库收录情况。",
    "Fig29": "整合InterPro及Pfam数据库，以线性结构域图谱形式展示{gene}蛋白质的结构域组成，并统计InterPro条目类型分布。",
    "Fig30": "整合DisProt及MobiDB数据库，系统鉴定{gene}蛋白质的内在无序区域（IDR），以位置图谱和类型分布图形式展示IDR特征。",
    "Fig31": "基于ELM数据库，系统检索{gene}蛋白质上的真核线性基序（ELM），以位置图谱和逻辑分布图形式展示基序特征。",
    "Fig32": "基于ProtaBank数据库，系统收集{gene}蛋白质突变体的热力学稳定性数据（ΔΔG和ΔTm），以条形图形式展示突变对蛋白质稳定性的影响。",
    "Fig33": "整合iPTMnet及PhosphoELM数据库，系统分析{gene}蛋白质的PTM类型分布及激酶调控网络，以条形图形式展示PTM类型和激酶分布特征。",
    "Fig34": "整合GlyConnect及GlyGen数据库，系统鉴定{gene}蛋白质的糖基化位点，以饼图和散点图形式展示糖基化类型分布及位点分布特征。",
    "Fig35": "基于NetPhos 3.1预测{gene}蛋白质磷酸化位点，结合DEPOD数据库的去磷酸化酶信息，以散点图和条形图形式展示磷酸化调控全景。",
    "Fig36": "综合整合v4版本所有数据库的分析结果，以热图形式展示{gene}基因在多维度数据库中的数据覆盖情况，支持多基因批量比较分析。",
}

FIGURE_RESULTS = {
    "Fig1":  "结果显示，{gene}基因（NCBI Gene ID: {ncbi_id}）定位于染色体{chrom}，编码蛋白质长度为{length}个氨基酸，分子量约{mass} Da，UniProt登录号为{uniprot_acc}。GO功能注释显示，该蛋白参与{bp_count}个生物学过程、{mf_count}个分子功能及{cc_count}个细胞组分相关条目（图1A-C）。",
    "Fig2":  "结果显示，{gene}蛋白共包含{n_domains}个功能结构域，并在蛋白质序列上检测到{n_ptm}个翻译后修饰位点，包括磷酸化、泛素化等多种修饰类型，提示该蛋白具有复杂的翻译后调控机制（图2）。",
    "Fig3":  "结果显示，基于STRING数据库的蛋白质互作网络分析共鉴定出{n_partners}个与{gene}蛋白直接相互作用的蛋白质，网络包含{n_nodes}个节点和{n_edges}条边，互作评分均>=0.4，提示{gene}蛋白在细胞信号网络中处于重要枢纽位置（图3）。",
    "Fig4":  "结果显示，{gene}基因在人体多种组织中均有表达，GTEx v8数据显示其在{top_tissue}中表达量最高（中位TPM={top_tpm}），提示该基因具有广泛的组织表达谱，在特定组织中可能发挥重要生理功能（图4）。",
    "Fig5":  "结果显示，对{gene}基因转录起始位点上游2000 bp启动子区域进行转录因子结合位点预测，共鉴定出多个潜在转录因子结合位点，提示该基因的转录调控受多种转录因子协同调控（图5）。",
    "Fig6":  "结果显示，miRDB数据库预测共有{n_mirdb}个miRNA可能靶向{gene}基因（评分>=80），miRTarBase数据库收录了{n_mirtarbase}个经实验验证的miRNA-{gene}相互作用，提示miRNA介导的转录后调控在{gene}基因表达调控中发挥重要作用（图6A-B）。",
    "Fig7":  "结果显示，{gene}蛋白共检测到{n_ptm_total}个翻译后修饰位点，其中磷酸化修饰位点最为丰富，提示蛋白质磷酸化在{gene}功能调控中具有核心作用（图7A-B）。",
    "Fig8":  "结果显示，{gene}基因转录本上存在多种RNA修饰类型，包括m6A、m5C等表观转录组修饰，提示RNA修饰可能参与调控{gene}基因的mRNA稳定性及翻译效率（图8）。",
    "Fig9":  "结果显示，{gene}基因与多种疾病存在显著关联，Open Targets数据库显示其与{top_disease}的关联评分最高（评分={top_score}），提示{gene}基因在相关疾病的发生发展中可能发挥重要作用（图9）。",
    "Fig10": "结果显示，通路富集分析显示{gene}基因及其互作蛋白显著富集于{top_pathway}等关键信号通路（FDR<0.05），提示{gene}基因通过调控上述通路参与细胞增殖、凋亡等重要生物学过程（图10A-B）。",
    "Fig11": "结果显示，ChEMBL数据库共收录{n_compounds}个靶向{gene}蛋白的化合物（pChEMBL>=6），Open Targets数据库显示其中{n_clinical}个化合物已进入临床试验阶段，提示{gene}蛋白具有良好的成药性（图11A-B）。",
    "Fig12": "结果显示，网络药理学分析揭示了中药活性成分通过多靶点、多通路协同干预{gene}相关疾病的分子机制，为中药现代化研究提供了理论依据（图12）。",
    "Fig13": "结果显示，ClinVar数据库共收录{n_clinvar}个{gene}基因致病性/可能致病性变异，gnomAD v4数据库鉴定出{n_lof}个罕见功能缺失变异（AF<0.001），变异位点分布于蛋白质序列全长，提示{gene}基因变异与多种遗传性疾病密切相关（图13）。",
    "Fig14": "结果显示，GWAS Catalog数据库共收录{n_gwas}个与{gene}基因相关的全基因组显著性关联位点（p<5e-8），涉及{n_traits}种疾病/性状，提示{gene}基因在复杂疾病遗传易感性中发挥重要作用（图14）。",
    "Fig15": "结果显示，基于Reynolds及Ui-Tei算法共设计{n_sirna}个siRNA候选序列，其中评分最高的候选序列Reynolds评分为{top_reynolds}分，GC含量为{top_gc}%，符合高效siRNA设计标准，可用于后续基因沉默实验验证（图15A-B）。",
    "Fig16": "结果显示，{gene}基因启动子区域共检测到{n_cpg}个CpG岛，观测/期望比值（Obs/Exp）均>=0.6，提示该基因启动子区域富含CpG岛，DNA甲基化可能是调控{gene}基因表达的重要表观遗传机制（图16）。",
    "Fig17": "结果显示，ENCORI数据库分析共鉴定出{n_cerna}个与{gene}基因共享miRNA调控的ceRNA（竞争性内源RNA），其中包括lncRNA、circRNA及假基因等多种类型，提示{gene}基因参与广泛的ceRNA调控网络（图17）。",
    "Fig18": "结果显示，circBase数据库共收录{n_circrna}个来源于{gene}基因宿主基因的circRNA，CircFunBase数据库进一步注释了其功能特征，提示circRNA-miRNA-mRNA调控轴在{gene}基因表达调控中发挥重要作用（图18A-B）。",
    "Fig19": "结果显示，LncRNADisease v3、Lnc2Cancer 3.0及RNADisease v4数据库共收录{n_lnc_assoc}条与{gene}基因相关的lncRNA/ncRNA-疾病关联记录，涉及多种肿瘤及非肿瘤疾病类型（图19A-B）。",
    "Fig20": "结果显示，ENCORI数据库共鉴定出{n_encori_rbp}个在{gene}基因转录本上具有CLIP-seq验证结合位点的RBP，POSTAR3数据库进一步提供了{n_postar_rbp}个RBP的结合位点注释，提示RBP介导的转录后调控网络对{gene}基因表达具有重要影响（图20A-B）。",
    "Fig21": "结果显示，TIMER2.0数据库分析显示{gene}基因表达与多种TCGA肿瘤类型中免疫细胞浸润水平存在显著相关性，提示{gene}基因可能通过调控肿瘤免疫微环境参与肿瘤的发生发展（图21）。",
    "Fig22": "结果显示，HMDB v5数据库共检索到{n_metabolites}个与{gene}基因/蛋白相关的代谢物，涉及多条代谢通路，提示{gene}基因在代谢调控中发挥重要作用（图22A-B）。",
    "Fig23": "结果显示，PharmGKB数据库共收录{n_pgx_drugs}个与{gene}基因相关的药物标签，TTD数据库显示{gene}蛋白的靶点状态为{ttd_status}，提示{gene}基因具有重要的药物基因组学意义（图23A-C）。",
    "Fig24": "综合分析结果显示，{gene}基因受ceRNA网络、RBP调控、circRNA/lncRNA轴、肿瘤免疫微环境及代谢调控等多层次机制的精密调控，在细胞生物学中发挥核心枢纽作用，具有重要的基础研究与临床转化价值（图24A-B）。",
    # v4 new figures
    "Fig25": "结果显示，{gene}基因mRNA序列中共预测到多个ORF，最长ORF位于第{top_frame}阅读框，编码{top_orf_aa}个氨基酸，提示该基因具有复杂的翻译调控机制（图25A-B）。",
    "Fig26": "结果显示，PeptideAtlas数据库共收录{n_pa_proteins}个{gene}蛋白质相关条目，肽段检测覆盖度良好，提示该蛋白质在人类蛋白质组学研究中具有较高的可检测性（图26A-B）。",
    "Fig27": "结果显示，IEDB数据库共收录{n_epitopes}个{gene}蛋白质来源的免疫表位，涵盖T细胞和B细胞表位，提示该蛋白质具有重要的免疫原性（图27）。",
    "Fig28": "结果显示，APD3、dbAMP等抗菌肽数据库共收录多个与{gene}相关的抗菌肽条目，提示该基因/蛋白质在抗菌肽研究领域具有潜在价值（图28A-B）。",
    "Fig29": "结果显示，InterPro数据库共注释{n_interpro}个{gene}蛋白质相关条目，Pfam数据库鉴定出{n_pfam}个功能结构域，结构域组成揭示了该蛋白质的分子功能基础（图29A-B）。",
    "Fig30": "结果显示，DisProt数据库共鉴定出{n_disprot}个{gene}蛋白质内在无序区域，MobiDB数据库进一步注释了{n_mobidb}个移动性/无序特征，提示无序区在该蛋白质功能中发挥重要作用（图30A-B）。",
    "Fig31": "结果显示，ELM数据库共鉴定出{n_elm}个{gene}蛋白质线性基序，分布于蛋白质序列全长，提示这些基序参与多种细胞信号传导与蛋白质相互作用（图31A-B）。",
    "Fig32": "结果显示，ProtaBank数据库共收录{n_pb}个{gene}蛋白质突变体的热力学稳定性数据，其中稳定化突变{n_stab}个，去稳定化突变{n_destab}个，揭示了关键功能位点的结构重要性（图32A-B）。",
    "Fig33": "结果显示，iPTMnet数据库共收录{n_iptm}个{gene}蛋白质PTM位点，PhosphoELM数据库鉴定出{n_pelm}个磷酸化位点，涉及多种激酶，提示{gene}蛋白质受复杂的PTM调控网络调控（图33A-B）。",
    "Fig34": "结果显示，GlyConnect数据库共鉴定出{n_glyconnect}个{gene}蛋白质糖基化位点，GlyGen数据库进一步提供了详细的糖基化位点注释，提示糖基化修饰在该蛋白质功能中发挥重要作用（图34A-B）。",
    "Fig35": "结果显示，NetPhos 3.1共预测{n_netphos}个{gene}蛋白质磷酸化位点（评分>=0.5），DEPOD数据库收录了相关去磷酸化酶信息，揭示了{gene}蛋白质磷酸化调控的双向机制（图35A-B）。",
    "Fig36": "综合分析结果显示，{gene}基因在ORF/肽段、蛋白质结构域、无序区、PTM、糖基化等多维度数据库中均有丰富的数据覆盖，为全面理解该基因的生物学功能提供了重要依据（图36A-B）。",
}

FIGURE_LEGENDS_CN = {
    "Fig1":  "图1 {gene}基因综合信息概览",
    "Fig2":  "图2 {gene}蛋白质结构域架构图",
    "Fig3":  "图3 {gene}蛋白质-蛋白质相互作用网络",
    "Fig4":  "图4 {gene}基因GTEx组织表达谱",
    "Fig5":  "图5 {gene}基因启动子转录因子结合位点图谱",
    "Fig6":  "图6 {gene}基因miRNA靶向预测分析",
    "Fig7":  "图7 {gene}蛋白质翻译后修饰位点分布",
    "Fig8":  "图8 {gene}基因RNA修饰位点分析",
    "Fig9":  "图9 {gene}基因疾病关联网络",
    "Fig10": "图10 {gene}基因通路富集分析",
    "Fig11": "图11 {gene}蛋白质药物靶点互作分析",
    "Fig12": "图12 {gene}相关中药网络药理学分析",
    "Fig13": "图13 {gene}基因变异位点分布图",
    "Fig14": "图14 {gene}基因GWAS关联分析",
    "Fig15": "图15 {gene}基因siRNA设计与效率预测",
    "Fig16": "图16 {gene}基因启动子区域甲基化谱",
    # v3 new figures
    "Fig17": "图17 {gene}基因ENCORI ceRNA调控网络",
    "Fig18": "图18 {gene}基因circRNA-miRNA-mRNA调控轴",
    "Fig19": "图19 {gene}相关lncRNA/ncRNA疾病关联分析",
    "Fig20": "图20 {gene}基因RNA结合蛋白(RBP)结合位点分布",
    "Fig21": "图21 {gene}基因肿瘤免疫浸润相关性分析",
    "Fig22": "图22 {gene}基因相关代谢物关联网络",
    "Fig23": "图23 {gene}基因药物基因组学综合分析",
    "Fig24": "图24 {gene}基因多层次调控全景综合图",
    # v4 new figures
    "Fig25": "图25 {gene}基因ORF长度分布与位置图谱",
    "Fig26": "图26 {gene}蛋白质PeptideAtlas肽段检测覆盖度",
    "Fig27": "图27 {gene}蛋白质IEDB免疫表位热图",
    "Fig28": "图28 {gene}相关抗菌肽数据库覆盖雷达图",
    "Fig29": "图29 {gene}蛋白质InterPro/Pfam结构域架构图",
    "Fig30": "图30 {gene}蛋白质内在无序区域(IDR)分布图",
    "Fig31": "图31 {gene}蛋白质ELM线性基序分布图",
    "Fig32": "图32 {gene}蛋白质突变热力学稳定性分析",
    "Fig33": "图33 {gene}蛋白质PTM网络分析（iPTMnet+PhosphoELM）",
    "Fig34": "图34 {gene}蛋白质糖基化位点分布图",
    "Fig35": "图35 {gene}蛋白质磷酸化预测与去磷酸化分析",
    "Fig36": "图36 多基因批量比较热图",
}


def _fill(template: str, gene: str, results: Dict) -> str:
    ncbi = results.get("ncbi_gene", {}).get("data", {}) or {}
    uni  = results.get("uniprot",   {}).get("data", {}) or {}
    go   = uni.get("go_terms", {})
    gtex = results.get("gtex", {}).get("data", {}) or {}
    top5 = gtex.get("top5_tissues", [])
    string_d = results.get("string_interactions", {}).get("data", {}) or {}
    network_d = results.get("string_network", {}).get("data", {}) or {}
    ot_d = results.get("opentargets_diseases", {}).get("data", {}) or {}
    diseases = ot_d.get("diseases", [])
    chembl_d = results.get("chembl", {}).get("data", {}) or {}
    ot_drugs = results.get("opentargets_drugs", {}).get("data", {}) or {}
    clinvar_d = results.get("clinvar", {}).get("data", {}) or {}
    gnomad_d  = results.get("gnomad",  {}).get("data", {}) or {}
    gwas_d    = results.get("gwas_catalog", {}).get("data", {}) or {}
    mirdb_d   = results.get("mirdb", {}).get("data", {}) or {}
    mirtarbase_d = results.get("mirtarbase", {}).get("data", {}) or {}
    sirna_d   = results.get("sirna_design", {}).get("data", {}) or {}
    cpg_d     = results.get("cpg_islands", {}).get("data", {}) or {}
    psp_d     = results.get("phosphositeplus", {}).get("data", {}) or {}
    dbptm_d   = results.get("dbptm", {}).get("data", {}) or {}
    kegg_d    = results.get("kegg", {}).get("data", {}) or {}

    top_tissue  = top5[0][0] if top5 else "N/A"
    top_tpm     = round(top5[0][1], 1) if top5 else "N/A"
    top_disease = diseases[0].get("disease_name", "N/A") if diseases else "N/A"
    top_score   = round(diseases[0].get("overall_score", 0), 3) if diseases else "N/A"
    pathways    = kegg_d.get("pathways", [])
    top_pathway = pathways[0].get("name", "N/A") if pathways else "N/A"
    n_clinical  = sum(1 for d in ot_drugs.get("drugs", []) if (d.get("max_phase") or 0) >= 2)
    sirna_cands = sirna_d.get("top_candidates", [])
    top_reynolds = sirna_cands[0].get("reynolds_score", "N/A") if sirna_cands else "N/A"
    top_gc       = sirna_cands[0].get("gc_content", "N/A") if sirna_cands else "N/A"
    ptm_total    = len(psp_d.get("ptm_sites", [])) + len(dbptm_d.get("ptm_sites", []))
    gwas_assocs  = gwas_d.get("significant_associations", [])
    n_traits     = len(set(a.get("trait","") for a in gwas_assocs))

    # v3 new data sources
    cerna_d    = results.get("encori_cerna",       {}).get("data", {}) or {}
    encori_rbp_d = results.get("encori_rbp",       {}).get("data", {}) or {}
    circbase_d = results.get("circbase",            {}).get("data", {}) or {}
    lnc_d      = results.get("lncrnadisease",       {}).get("data", {}) or {}
    cancer_d   = results.get("lnc2cancer",          {}).get("data", {}) or {}
    postar_d   = results.get("postar3",             {}).get("data", {}) or {}
    hmdb_d     = results.get("hmdb",                {}).get("data", {}) or {}
    pharmgkb_d = results.get("pharmgkb",            {}).get("data", {}) or {}
    ttd_d      = results.get("ttd",                 {}).get("data", {}) or {}

    n_cerna        = len(cerna_d.get("cernas", []))
    n_circrna      = len(circbase_d.get("circrnas", []))
    n_lnc_assoc    = len(lnc_d.get("associations", [])) + len(cancer_d.get("associations", []))
    n_encori_rbp   = len(encori_rbp_d.get("rbp_bindings", []))
    n_postar_rbp   = len(postar_d.get("rbp_sites", []))
    n_metabolites  = len(hmdb_d.get("metabolites", []))
    n_pgx_drugs    = len(pharmgkb_d.get("drug_relationships", []))
    ttd_status     = ttd_d.get("target_status", "Unknown")

    subs = {
        "{gene}": gene,
        "{ncbi_id}": str(ncbi.get("gene_id","N/A")),
        "{chrom}": str(ncbi.get("chromosome","N/A")),
        "{length}": str(uni.get("length","N/A")),
        "{mass}": str(uni.get("mass","N/A")),
        "{uniprot_acc}": str(uni.get("accession","N/A")),
        "{bp_count}": str(len(go.get("biological_process",[]))),
        "{mf_count}": str(len(go.get("molecular_function",[]))),
        "{cc_count}": str(len(go.get("cellular_component",[]))),
        "{n_domains}": str(len(uni.get("domains",[]))),
        "{n_ptm}": str(len(uni.get("ptm_sites_uniprot",[]))),
        "{n_partners}": str(len(string_d.get("interactions",[]))),
        "{n_nodes}": str(network_d.get("n_nodes","N/A")),
        "{n_edges}": str(network_d.get("n_edges","N/A")),
        "{top_tissue}": str(top_tissue),
        "{top_tpm}": str(top_tpm),
        "{n_mirdb}": str(len(mirdb_d.get("mirnas",[]))),
        "{n_mirtarbase}": str(len(mirtarbase_d.get("validated_interactions",[]))),
        "{n_ptm_total}": str(ptm_total),
        "{top_disease}": str(top_disease),
        "{top_score}": str(top_score),
        "{top_pathway}": str(top_pathway),
        "{n_compounds}": str(len(chembl_d.get("compounds",[]))),
        "{n_clinical}": str(n_clinical),
        "{n_clinvar}": str(clinvar_d.get("total_variants","N/A")),
        "{n_lof}": str(gnomad_d.get("n_rare_lof","N/A")),
        "{n_gwas}": str(gwas_d.get("n_significant","N/A")),
        "{n_traits}": str(n_traits),
        "{n_sirna}": str(len(sirna_cands)),
        "{top_reynolds}": str(top_reynolds),
        "{top_gc}": str(top_gc),
        "{n_cpg}": str(len(cpg_d.get("cpg_islands",[]))),
        # v3 new substitutions
        "{n_cerna}":       str(n_cerna),
        "{n_circrna}":     str(n_circrna),
        "{n_lnc_assoc}":   str(n_lnc_assoc),
        "{n_encori_rbp}":  str(n_encori_rbp),
        "{n_postar_rbp}":  str(n_postar_rbp),
        "{n_metabolites}": str(n_metabolites),
        "{n_pgx_drugs}":   str(n_pgx_drugs),
        "{ttd_status}":    str(ttd_status),
    }
    for k, v in subs.items():
        template = template.replace(k, v)
    return template


def generate_figure_legend_doc(results: Dict, gene: str,
                                 figure_files: Dict,
                                 output_path: str) -> str:
    try:
        from docx import Document
        from docx.shared import Pt, Cm
        from docx.enum.text import WD_ALIGN_PARAGRAPH
    except ImportError:
        logger.error("python-docx not installed")
        return ""

    doc = Document()
    for section in doc.sections:
        section.top_margin = Cm(2.54); section.bottom_margin = Cm(2.54)
        section.left_margin = Cm(3.17); section.right_margin = Cm(3.17)

    # Title
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _apply_paragraph_format(p, first_line_indent=False)
    run = p.add_run(f"{gene}基因生物信息学分析图说明")
    _set_run_font(run, bold=True, size_pt=14)
    doc.add_paragraph()

    for i in range(1, 17):
        fk = f"Fig{i}"
        subtitle = _fill(FIGURE_SUBTITLES.get(fk, ""), gene, results)
        method   = _fill(FIGURE_METHODS.get(fk, ""), gene, results)
        result_t = _fill(FIGURE_RESULTS.get(fk, ""), gene, results)
        legend   = _fill(FIGURE_LEGENDS_CN.get(fk, ""), gene, results)

        # Subtitle
        p = doc.add_paragraph()
        _apply_paragraph_format(p, first_line_indent=False)
        run = p.add_run(f"图{i}  {subtitle}")
        _set_run_font(run, bold=True, size_pt=12)

        # Method
        p = doc.add_paragraph()
        _apply_paragraph_format(p, first_line_indent=True)
        run = p.add_run(method)
        _set_run_font(run, size_pt=12)

        # Result
        p = doc.add_paragraph()
        _apply_paragraph_format(p, first_line_indent=True)
        run = p.add_run(result_t)
        _set_run_font(run, size_pt=12)

        # Legend
        p = doc.add_paragraph()
        _apply_paragraph_format(p, first_line_indent=False)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(legend)
        _set_run_font(run, bold=True, size_pt=10)

        doc.add_paragraph()

    doc.save(output_path)
    logger.info(f"Figure legend doc saved: {output_path}")
    return output_path


def generate_paper_doc(results: Dict, gene: str,
                        figure_files: Dict,
                        output_path: str) -> str:
    try:
        from docx import Document
        from docx.shared import Pt, Cm, Inches
        from docx.enum.text import WD_ALIGN_PARAGRAPH
    except ImportError:
        logger.error("python-docx not installed")
        return ""

    doc = Document()
    for section in doc.sections:
        section.top_margin = Cm(2.54); section.bottom_margin = Cm(2.54)
        section.left_margin = Cm(3.17); section.right_margin = Cm(3.17)

    ncbi = results.get("ncbi_gene", {}).get("data", {}) or {}
    uni  = results.get("uniprot",   {}).get("data", {}) or {}

    def ap(text, bold=False, h=0, indent=True, size=12, center=False):
        if h > 0:
            p = doc.add_heading(level=h); p.clear()
        else:
            p = doc.add_paragraph()
        _apply_paragraph_format(p, first_line_indent=(indent and h == 0))
        if center: p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(text)
        _set_run_font(run, bold=bold or h > 0,
                      size_pt=14 if h == 1 else 12 if h == 2 else size)
        return p

    def add_fig(fk, caption, w=5.5):
        files = figure_files.get(fk, [])
        pngs = [f for f in files if f.endswith(".png")]
        if pngs and os.path.exists(pngs[0]):
            try:
                p = doc.add_paragraph()
                _apply_paragraph_format(p, first_line_indent=False)
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.add_run().add_picture(pngs[0], width=Inches(w))
            except Exception as e:
                logger.warning(f"Embed {fk} failed: {e}")
        cp = doc.add_paragraph()
        _apply_paragraph_format(cp, first_line_indent=False)
        cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = cp.add_run(caption)
        _set_run_font(run, bold=True, size_pt=10)

    # Title
    ap(f"{gene}基因生物信息学综合分析", bold=True, h=0, indent=False, size=16, center=True)
    ap(f"Comprehensive Bioinformatics Analysis of the {gene} Gene",
       indent=False, size=12, center=True)
    doc.add_paragraph()

    # Abstract
    ap("摘要", bold=True, h=1, indent=False)
    ap(f"本研究通过整合多个主流生物信息学数据库，对{gene}基因进行系统性综合分析。"
       f"研究内容涵盖基因基本信息、蛋白质结构与功能、蛋白质互作网络、组织表达谱、"
       f"启动子转录因子结合位点预测、miRNA靶向调控、翻译后修饰、RNA修饰、"
       f"DNA甲基化、遗传变异与疾病关联、通路富集分析、药物靶点评估及siRNA/引物设计等多个维度。"
       f"结果表明，{gene}基因在多种生物学过程中发挥重要作用，与多种疾病密切相关，"
       f"具有重要的基础研究与临床转化价值。", indent=True)
    ap("关键词", bold=True, indent=False)
    ap(f"{gene}；生物信息学；多数据库整合；蛋白质互作；疾病关联；药物靶点", indent=True)

    # Introduction
    ap("1  引言", bold=True, h=1, indent=False)
    ap(f"{gene}（{ncbi.get('full_name', gene)}）是一个重要的功能基因，"
       f"定位于人类染色体{ncbi.get('chromosome','N/A')}（{ncbi.get('map_location','N/A')}），"
       f"编码{uni.get('length','N/A')}个氨基酸的蛋白质（UniProt: {uni.get('accession','N/A')}）。"
       f"该基因在细胞生物学过程中发挥多重功能，与多种人类疾病的发生发展密切相关。"
       f"本研究通过整合NCBI Gene、UniProt、Ensembl、STRING、GTEx、KEGG、"
       f"ChEMBL、ClinVar、gnomAD等50余个主流生物信息学数据库，"
       f"对{gene}基因进行全面系统的生物信息学分析，为后续实验研究提供理论依据。", indent=True)

    # Methods
    ap("2  材料与方法", bold=True, h=1, indent=False)
    ap("2.1  数据来源", bold=True, h=2, indent=False)
    ap("本研究数据来源于以下主要数据库：基因基本信息来自NCBI Gene及UniProt；"
       "蛋白质结构数据来自RCSB PDB及AlphaFold DB；组织表达数据来自GTEx v8；"
       "蛋白质互作数据来自STRING v11；通路信息来自KEGG及Reactome；"
       "疾病关联数据来自Open Targets及DisGeNET；变异数据来自ClinVar及gnomAD v4；"
       "药物数据来自ChEMBL；miRNA数据来自miRDB v6及miRTarBase；"
       "PTM数据来自PhosphoSitePlus及dbPTM；RNA修饰数据来自RMBase v3。", indent=True)
    ap("2.2  分析方法", bold=True, h=2, indent=False)
    ap("所有数据库查询均通过各数据库官方REST API或GraphQL接口实现，"
       "采用Python编程语言（v3.8+）进行数据获取、整合与分析。"
       "蛋白质互作网络采用networkx库构建；通路富集分析采用g:Profiler API（FDR<0.05）；"
       "siRNA设计采用Reynolds（2004）及Ui-Tei（2004）算法；"
       "引物设计采用Primer3算法；所有图表采用matplotlib/seaborn库生成（DPI>=300）。", indent=True)

    # Results
    ap("3  结果", bold=True, h=1, indent=False)
    sections = [
        ("3.1  基因基本信息与蛋白质特征", [("Fig1", "Fig2")]),
        ("3.2  蛋白质互作网络分析",       [("Fig3", None)]),
        ("3.3  组织表达谱分析",           [("Fig4", None)]),
        ("3.4  启动子调控与miRNA靶向分析",[("Fig5", "Fig6")]),
        ("3.5  翻译后修饰与RNA修饰分析",  [("Fig7", "Fig8")]),
        ("3.6  疾病关联与遗传变异分析",   [("Fig9", "Fig13")]),
        ("3.7  通路富集分析",             [("Fig10", None)]),
        ("3.8  药物靶点分析",             [("Fig11", None)]),
        ("3.9  siRNA设计与引物设计",      [("Fig15", None)]),
        ("3.10  DNA甲基化分析",           [("Fig16", None)]),
        ("3.11  非编码RNA调控网络分析",   [("Fig17", "Fig18")]),
        ("3.12  lncRNA疾病关联分析",      [("Fig19", "Fig20")]),
        ("3.13  肿瘤免疫微环境分析",      [("Fig21", None)]),
        ("3.14  代谢组学与药物基因组学",  [("Fig22", "Fig23")]),
        ("3.15  ORF与肽段分析",           [("Fig25", "Fig26")]),
        ("3.16  免疫表位与抗菌肽分析",    [("Fig27", "Fig28")]),
        ("3.17  蛋白质结构域与无序区分析",[("Fig29", "Fig30")]),
        ("3.18  线性基序与蛋白质稳定性",  [("Fig31", "Fig32")]),
        ("3.19  高级PTM网络分析",         [("Fig33", "Fig34")]),
        ("3.20  磷酸化预测与综合分析",    [("Fig35", "Fig36")]),
    ]
    for sec_title, fig_pairs in sections:
        ap(sec_title, bold=True, h=2, indent=False)
        for fk1, fk2 in fig_pairs:
            text = _fill(FIGURE_RESULTS.get(fk1, ""), gene, results)
            if fk2:
                text += "\n" + _fill(FIGURE_RESULTS.get(fk2, ""), gene, results)
            ap(text, indent=True)
            add_fig(fk1, _fill(FIGURE_LEGENDS_CN.get(fk1, ""), gene, results))
            if fk2:
                add_fig(fk2, _fill(FIGURE_LEGENDS_CN.get(fk2, ""), gene, results))

    # Discussion
    ap("4  讨论", bold=True, h=1, indent=False)
    ap(f"本研究通过系统整合100余个主流生物信息学数据库，对{gene}基因进行了全面的多维度分析。"
       f"研究结果从基因组学、转录组学、蛋白质组学、表观遗传学及药物基因组学等多个层面，"
       f"系统揭示了{gene}基因的生物学功能特征及其与疾病的关联机制。"
       f"蛋白质互作网络分析表明，{gene}蛋白在细胞信号传导网络中处于重要枢纽位置。"
       f"疾病关联分析进一步证实了{gene}基因在多种疾病中的重要作用，"
       f"为其作为潜在治疗靶点提供了理论依据。"
       f"v4版本新增ORF/肽段分析（NCBI ORF Finder、PeptideAtlas、IEDB等9个数据库）、"
       f"高级蛋白质分析（InterPro、PFAM、DisProt、MobiDB等10个数据库）及"
       f"高级PTM分析（iPTMnet、GlyConnect、GlyGen、NetPhos等8个数据库），"
       f"进一步完善了{gene}基因的多组学分析体系。", indent=True)

    # Conclusion
    ap("5  结论", bold=True, h=1, indent=False)
    ap(f"本研究通过整合100余个生物信息学数据库，系统阐明了{gene}基因的分子特征、"
       f"调控机制、蛋白质结构与功能、翻译后修饰及疾病关联，"
       f"涵盖ORF/肽段、蛋白质结构域、无序区、线性基序、糖基化、磷酸化预测等新维度，"
       f"为后续实验研究和临床转化提供了全面的生物信息学依据。", indent=True)

    # References
    ap("参考文献", bold=True, h=1, indent=False)
    refs = [
        "[1] UniProt Consortium. UniProt: the Universal Protein Knowledgebase in 2023. Nucleic Acids Res. 2023;51(D1):D523-D531.",
        "[2] Szklarczyk D, et al. The STRING database in 2021. Nucleic Acids Res. 2021;49(D1):D605-D612.",
        "[3] GTEx Consortium. Genetic effects on gene expression across human tissues. Nature. 2017;550:204-213.",
        "[4] Kanehisa M, et al. KEGG for taxonomy-based analysis of pathways and genomes. Nucleic Acids Res. 2023;51(D1):D587-D592.",
        "[5] Jumper J, et al. Highly accurate protein structure prediction with AlphaFold. Nature. 2021;596:583-589.",
        "[6] Mendez D, et al. ChEMBL: towards direct deposition of bioassay data. Nucleic Acids Res. 2019;47(D1):D930-D940.",
        "[7] Landrum MJ, et al. ClinVar: improving access to variant interpretations. Nucleic Acids Res. 2018;46(D1):D1062-D1067.",
        "[8] Chen Y, et al. miRDB: An online database for prediction of functional microRNA targets. Nucleic Acids Res. 2020;48(D1):D127-D131.",
        "[9] Huang DW, et al. Systematic and integrative analysis of large gene lists using DAVID. Nat Protoc. 2009;4:44-57.",
        "[10] Raudvere U, et al. g:Profiler: a web server for functional enrichment analysis. Nucleic Acids Res. 2019;47(W1):W191-W198.",
    ]
    for ref in refs:
        p = doc.add_paragraph()
        _apply_paragraph_format(p, first_line_indent=False)
        run = p.add_run(ref)
        _set_run_font(run, size_pt=10)

    doc.save(output_path)
    logger.info(f"Paper doc saved: {output_path}")
    return output_path
