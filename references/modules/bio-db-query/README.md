# Bio-DB Query Skill v3.0

Comprehensive bioinformatics database query skill for gene/protein analysis.
Integrates **74+ databases** across 18 categories. Pure Python, no LLM API calls.

## Quick Start

```bash
pip install -r requirements.txt
python main.py --gene TP53 --mode comprehensive --output_dir ./output
python main.py --gene B2m --species rat --chip-qpcr --output_dir ./output
```

## ChIP-qPCR Promoter Fast Path (v4.2)

Use this command for promoter sequence retrieval and ChIP-qPCR primer design in one run:

```bash
python main.py --gene B2m --species rat --chip-qpcr --output_dir ./output
```

Output directory:
- `output/{GENE}/chip_qpcr/{GENE}_promoter_-{upstream}_+{downstream}.fa`
- `output/{GENE}/chip_qpcr/{GENE}_chip_qpcr_primers.tsv`
- `output/{GENE}/chip_qpcr/{GENE}_chip_qpcr_summary.json`

## Analysis Modes

| Mode | Figures | Description |
|------|---------|-------------|
| `comprehensive` | 1–24 | Full analysis (all 74 databases) |
| `quick` | 1–4 | Gene info + PPI + expression |
| `tcm` | 1,3,9–12 | TCM network pharmacology |
| `mirna` | 1,6–8 | miRNA target analysis |
| `variant` | 1,13–14 | Variant annotation |
| `drug_target` | 1,3,9–11 | Drug-target interaction |
| `ncrna` | 1,17–20,24 | ncRNA interaction network (v3 new) |
| `immune` | 1,9,21–24 | Tumor immune microenvironment (v3 new) |

## Outputs

- **24 figures** (PNG + SVG, ≥300 DPI, English labels, no overlap)
- **Excel workbook** (24 sheets: gene summary, domains, PPI, GTEx, miRNA, PTM, RNA mods, methylation, diseases, drugs, TCM, ClinVar, gnomAD, siRNA, primers, ENCORI ceRNA, ENCORI miRNA targets, circRNA annotations, circRNA disease, lncRNA disease, RBP binding, immune infiltration, metabolites, pharmacogenomics)
- **Figure legend Word doc** (Chinese, SimSun/TNR, 12pt, 1.5× line spacing, 2-char indent)
- **Chinese paper-style Word doc** (abstract, intro, methods, results with embedded figures, discussion, references)

## Databases Covered (74 total)

| Category | Databases |
|----------|-----------|
| Gene/Protein | NCBI Gene, UniProt, Ensembl, NCBI Protein |
| Structure | RCSB PDB, AlphaFold DB |
| Expression | GTEx v8, GEO, TCGA/GDC, cBioPortal |
| Interaction | STRING v11, BioGRID |
| Regulation | JASPAR, EPD, ENCODE, UCSC |
| miRNA/ncRNA | miRDB v6, miRTarBase, TargetScan, miRBase |
| PTM | PhosphoSitePlus, dbPTM, GPS |
| RNA Modification | RMBase v3, m6A-Atlas, MODOMICS |
| Methylation | MethBank, ENCODE WGBS, UCSC CpG |
| Variant/Disease | dbSNP, ClinVar, gnomAD v4, GWAS Catalog, DisGeNET, Open Targets |
| Pathway | KEGG, Reactome, GO/g:Profiler |
| Drug/Compound | ChEMBL, PubChem, DrugBank, BindingDB |
| TCM | TCMSP, HERB, BATMAN-TCM, SymMap |
| Design Tools | siRNA (Reynolds+Ui-Tei), Primer3, AutoDock Vina prep |
| Single Cell | CellxGene, CellMarker 2.0 |
| **ncRNA Interaction** *(v3)* | **ENCORI/StarBase v3, circBase, CircFunBase, circRNADisease v2, LncRNADisease v3, Lnc2Cancer 3.0, POSTAR3, RNADisease v4** |
| **Immune/Metabolic** *(v3)* | **TIMER2.0, TISIDB, ImmPort, HMDB v5, PharmGKB, TTD, DrugBank (open), OMIM** |

## Figures (v3, 24 total)

| Figure | Content | Databases |
|--------|---------|-----------|
| Fig01 | Gene overview (info card + GO bar) | NCBI Gene, UniProt, GO |
| Fig02 | Protein domain architecture | UniProt, PDB, AlphaFold |
| Fig03 | PPI network (STRING) | STRING, BioGRID |
| Fig04 | GTEx tissue expression heatmap | GTEx v8 |
| Fig05 | Promoter TFBS landscape | JASPAR, UCSC |
| Fig06 | miRNA target network | miRDB, miRTarBase |
| Fig07 | PTM site lollipop | PhosphoSitePlus, dbPTM |
| Fig08 | RNA modification map | RMBase, m6A-Atlas |
| Fig09 | Disease association bubble | DisGeNET, Open Targets |
| Fig10 | Pathway enrichment dot plot | KEGG, Reactome, g:Profiler |
| Fig11 | Drug target landscape | ChEMBL, PubChem |
| Fig12 | TCM network pharmacology | TCMSP, HERB |
| Fig13 | Variant lollipop (ClinVar) | ClinVar, gnomAD |
| Fig14 | GWAS association Manhattan | GWAS Catalog |
| Fig15 | siRNA design scoring | Local algorithm |
| Fig16 | CpG methylation landscape | UCSC CpG, MethBank |
| **Fig17** | **ENCORI ceRNA regulatory network** | **ENCORI/StarBase v3** |
| **Fig18** | **circRNA–miRNA–mRNA axis** | **circBase, CircFunBase** |
| **Fig19** | **lncRNA/ncRNA disease bubble** | **LncRNADisease, Lnc2Cancer, RNADisease** |
| **Fig20** | **RBP binding site distribution** | **ENCORI, POSTAR3** |
| **Fig21** | **Tumor immune infiltration heatmap** | **TIMER2.0, TISIDB** |
| **Fig22** | **Metabolite association network** | **HMDB v5** |
| **Fig23** | **Pharmacogenomics summary** | **PharmGKB, TTD** |
| **Fig24** | **Integrated regulatory landscape** | **All v3 databases** |

## Examples

```bash
# TP53 comprehensive analysis (24 figures)
python main.py --gene TP53 --mode comprehensive

# EGFR drug target analysis
python main.py --gene EGFR --mode drug_target

# BRCA1 variant annotation
python main.py --gene BRCA1 --mode variant

# TCM network pharmacology (黄芪 → 肺癌)
python main.py --gene TNF --mode tcm --herb_name 黄芪 --disease_name 肺癌

# ncRNA interaction network (v3 new)
python main.py --gene HOTAIR --mode ncrna

# Tumor immune microenvironment (v3 new)
python main.py --gene CD274 --mode immune --disease_name lung_cancer

# Custom thresholds
python main.py --gene MYC --string_score 0.7 --mirdb_score 90 --sirna_count 20
```

## Project Structure

```
bio_db_query_skill/
├── main.py                    # CLI entry point
├── requirements.txt
├── agents/
│   └── openai.yaml            # Codex skill metadata (v3.0.0)
├── config/
│   ├── databases_registry.json   # 74 databases, endpoints, rate limits
│   ├── query_templates.json      # Standard query templates
│   ├── analysis_workflows.json   # 7 workflow definitions
│   └── output_formats.json       # Word/Excel/figure specs
└── src/
    ├── __init__.py
    ├── db_query_engine.py         # Rate limiter, cache, retry, parallel executor
    ├── analysis_pipeline.py       # GeneAnalysisPipeline (11 parallel steps)
    ├── visualization.py           # 24 publication-quality figures
    ├── report_generator.py        # Excel (24 sheets) + Word docs
    └── adapters/
        ├── gene_protein.py        # NCBI Gene, UniProt, Ensembl
        ├── structure.py           # RCSB PDB, AlphaFold
        ├── expression.py          # GTEx, GEO, cBioPortal
        ├── interaction.py         # STRING, BioGRID
        ├── regulation.py          # JASPAR, miRDB, miRTarBase, UCSC CpG
        ├── ptm_rnamod.py          # PhosphoSitePlus, dbPTM, RMBase, m6A-Atlas
        ├── variant_disease.py     # ClinVar, gnomAD, GWAS Catalog, DisGeNET, Open Targets
        ├── pathway_drug.py        # KEGG, Reactome, g:Profiler, ChEMBL, PubChem, HERB
        ├── design_tools.py        # siRNA design, Primer3, AutoDock Vina prep
        ├── ncrna_interaction.py   # ENCORI, circBase, CircFunBase, LncRNADisease, POSTAR3, RNADisease (v3)
        └── immune_metabolic.py    # TIMER2.0, HMDB, PharmGKB, TTD, OMIM (v3)
```

## Notes

- **Cache**: API responses cached for 7 days in `~/.bio_db_cache/` (configurable via `--cache_days`)
- **Rate limiting**: Per-database rate limits enforced automatically
- **Retry**: Exponential backoff on HTTP errors (3 retries)
- **Parallel**: Up to 8 concurrent database queries (configurable via `--workers`)
- **NCBI API key**: Set `NCBI_API_KEY` environment variable for higher rate limits
- **v3 new modes**: `ncrna` and `immune` focus on ncRNA regulatory networks and tumor immune microenvironment respectively
- **Species mapping fix (v4.2)**: `rat` is normalized to `rattus_norvegicus` for Ensembl REST, avoiding 400 lookup/sequence errors.

## Changelog

### v3.0.0
- Added 20 new databases: ENCORI/StarBase v3, circBase, CircFunBase, circRNADisease v2, LncRNADisease v3, Lnc2Cancer 3.0, POSTAR3, RNADisease v4, TIMER2.0, TISIDB, ImmPort, HMDB v5, PharmGKB, TTD, DrugBank (open), OMIM
- Added 8 new figures (Fig17–24)
- Added 9 new Excel sheets (sheets 16–24)
- Added 2 new analysis modes: `ncrna`, `immune`
- Updated `agents/openai.yaml` to v3.0.0
- Updated `config/databases_registry.json` to 74 databases

### v2.0.0
- Initial release with 54 databases, 16 figures, 15 Excel sheets
