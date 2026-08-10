"""
query_orchestrator.py  —  数据库查询总指挥 (v4.1)
=======================================================
Intelligently routes a user's analysis goal to the most relevant databases,
avoiding unnecessary queries and maximising speed.

Two-layer routing
-----------------
Layer 1 (always active): Rule engine
  - Keyword/pattern matching on the natural-language goal
  - Instant (<1 ms), zero external calls
  - Covers 35+ intent types

Layer 2 (optional): LLM refinement
  - OpenAI-compatible API (set OPENAI_API_KEY + optionally OPENAI_BASE_URL)
  - Only called when rule confidence < threshold OR user forces it
  - Falls back gracefully to Layer 1 if API unavailable

Usage
-----
    from query_orchestrator import QueryOrchestrator

    orch = QueryOrchestrator()
    plan = orch.plan("分析TP53在肺癌中的药物靶点与耐药机制")
    print(plan.summary())

    # Use the plan in the pipeline
    pipeline = GeneAnalysisPipeline("TP53", selected_dbs=plan.selected_dbs,
                                     mode=plan.recommended_mode)
"""

from __future__ import annotations

import os
import json
import time
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

logger = logging.getLogger("query_orchestrator")

# ── Priority tiers ────────────────────────────────────────────────────────────
# P0: Core, always fast (<5 s). Run first, block on results.
# P1: Important, usually fast (<10 s). Run in parallel with P0.
# P2: Supplementary (<20 s). Run after P0/P1 if relevant.
# P3: Optional / slow (>20 s). Only run when explicitly needed.

PRIORITY_TIERS = {
    "P0": ["ncbi_gene", "uniprot", "ensembl"],
    "P1": ["string_interactions", "kegg", "opentargets_diseases", "clinvar",
           "chembl", "pdb", "gtex"],
    "P2": ["alphafold", "reactome", "gprofiler_enrichment", "gnomad",
           "gwas_catalog", "disgenet", "mirdb", "mirtarbase", "cpg_islands",
           "phosphositeplus", "dbptm", "rmbase", "m6a_atlas",
           "sirna_design", "primer_design", "geo",
           # Regulation / annotation
           "jaspar", "biogrid", "ncbi_protein", "cbioportal"],
    "P3": ["encori_mirna_target", "encori_cerna", "encori_rbp",
           "circbase", "circfunbase", "circrnadisease",
           "lncrnadisease", "lnc2cancer", "postar3", "rnadisease",
           "timer2", "tisidb", "immport", "hmdb", "pharmgkb", "ttd",
           "omim", "drugbank_open", "string_network",
           # ORF / peptide (9 DBs)
           "orf_peptide", "peptide_atlas", "iedb", "apd3", "dbamp",
           "pepbdb", "sapdb", "camp", "conoserver",
           # Protein advanced (10 DBs)
           "interpro", "pfam", "prosite", "cath_scop", "elm",
           "disprot", "mobidb", "protabank", "proteomicsdb", "hpa",
           # PTM advanced (8 DBs)
           "iptmnet", "phosphoelm", "glyconnect", "glygen",
           "sumosp", "ubpred", "netphos", "depod",
           # Grouped aliases used in INTENT_DB_MAP
           "protein_advanced", "ptm_advanced",
           "pubchem", "herb_api"],
}

# Flat lookup: db_key → priority
DB_PRIORITY: Dict[str, str] = {
    db: tier for tier, dbs in PRIORITY_TIERS.items() for db in dbs
}

# ── Intent → DB mapping ───────────────────────────────────────────────────────
# Each intent maps to (required_dbs, optional_dbs, recommended_mode)
INTENT_DB_MAP: Dict[str, Dict] = {
    # ── Basic gene info ──────────────────────────────────────────────────────
    "basic_info": {
        "required": ["ncbi_gene", "uniprot", "ensembl"],
        "optional": ["pdb", "alphafold"],
        "mode": "quick",
        "description": "基因基本信息、蛋白质特征",
    },
    # ── Protein structure ────────────────────────────────────────────────────
    "structure": {
        "required": ["ncbi_gene", "uniprot", "pdb", "alphafold"],
        "optional": ["interpro", "pfam", "cath_scop"],
        "mode": "protein",
        "description": "蛋白质三维结构与结构域",
    },
    # ── Expression ──────────────────────────────────────────────────────────
    "expression": {
        "required": ["ncbi_gene", "uniprot", "gtex"],
        "optional": ["geo", "string_interactions"],
        "mode": "quick",
        "description": "基因/蛋白质表达谱",
    },
    # ── PPI / interaction ────────────────────────────────────────────────────
    "interaction": {
        "required": ["ncbi_gene", "uniprot", "string_interactions"],
        "optional": ["string_network", "kegg", "reactome"],
        "mode": "quick",
        "description": "蛋白质互作网络",
    },
    # ── Pathway ─────────────────────────────────────────────────────────────
    "pathway": {
        "required": ["ncbi_gene", "uniprot", "kegg", "reactome"],
        "optional": ["gprofiler_enrichment", "string_interactions"],
        "mode": "comprehensive",
        "description": "通路富集分析",
    },
    # ── Disease association ──────────────────────────────────────────────────
    "disease": {
        "required": ["ncbi_gene", "uniprot", "opentargets_diseases", "disgenet"],
        "optional": ["clinvar", "gwas_catalog", "omim"],
        "mode": "variant",
        "description": "疾病关联分析",
    },
    # ── Drug target ──────────────────────────────────────────────────────────
    "drug_target": {
        "required": ["ncbi_gene", "uniprot", "chembl", "opentargets_diseases"],
        "optional": ["pubchem", "drugbank_open", "ttd", "pharmgkb", "kegg"],
        "mode": "drug_target",
        "description": "药物靶点与成药性分析",
    },
    # ── Drug resistance ──────────────────────────────────────────────────────
    "drug_resistance": {
        "required": ["ncbi_gene", "uniprot", "chembl", "pharmgkb"],
        "optional": ["clinvar", "opentargets_diseases", "ttd", "gwas_catalog"],
        "mode": "drug_target",
        "description": "耐药机制分析",
    },
    # ── Variant / mutation ───────────────────────────────────────────────────
    "variant": {
        "required": ["ncbi_gene", "uniprot", "clinvar", "gnomad"],
        "optional": ["gwas_catalog", "opentargets_diseases", "disgenet"],
        "mode": "variant",
        "description": "遗传变异与突变分析",
    },
    # ── GWAS ────────────────────────────────────────────────────────────────
    "gwas": {
        "required": ["ncbi_gene", "uniprot", "gwas_catalog"],
        "optional": ["clinvar", "opentargets_diseases", "disgenet"],
        "mode": "variant",
        "description": "GWAS关联分析",
    },
    # ── PTM ─────────────────────────────────────────────────────────────────
    "ptm": {
        "required": ["ncbi_gene", "uniprot", "phosphositeplus", "dbptm"],
        "optional": ["iptmnet", "phosphoelm", "string_interactions"],
        "mode": "ptm_advanced",
        "description": "翻译后修饰分析",
    },
    # ── Glycosylation ────────────────────────────────────────────────────────
    "glycosylation": {
        "required": ["ncbi_gene", "uniprot", "glyconnect", "glygen"],
        "optional": ["phosphositeplus"],
        "mode": "ptm_advanced",
        "description": "糖基化修饰分析",
    },
    # ── Phosphorylation ──────────────────────────────────────────────────────
    "phosphorylation": {
        "required": ["ncbi_gene", "uniprot", "phosphositeplus", "netphos"],
        "optional": ["phosphoelm", "depod", "iptmnet"],
        "mode": "ptm_advanced",
        "description": "磷酸化位点分析",
    },
    # ── RNA modification ────────────────────────────────────────────────────
    "rna_modification": {
        "required": ["ncbi_gene", "uniprot", "rmbase", "m6a_atlas"],
        "optional": ["encori_mirna_target"],
        "mode": "ncrna",
        "description": "RNA修饰（m6A等）分析",
    },
    # ── miRNA ────────────────────────────────────────────────────────────────
    "mirna": {
        "required": ["ncbi_gene", "uniprot", "mirdb", "mirtarbase"],
        "optional": ["encori_mirna_target", "encori_cerna"],
        "mode": "mirna",
        "description": "miRNA靶向调控分析",
    },
    # ── ceRNA / lncRNA ───────────────────────────────────────────────────────
    "cerna_lncrna": {
        "required": ["ncbi_gene", "uniprot", "encori_cerna", "lncrnadisease"],
        "optional": ["lnc2cancer", "rnadisease", "encori_mirna_target"],
        "mode": "ncrna",
        "description": "ceRNA/lncRNA调控网络",
    },
    # ── circRNA ──────────────────────────────────────────────────────────────
    "circrna": {
        "required": ["ncbi_gene", "uniprot", "circbase", "circrnadisease"],
        "optional": ["circfunbase", "encori_cerna"],
        "mode": "ncrna",
        "description": "circRNA功能与疾病关联",
    },
    # ── RBP ──────────────────────────────────────────────────────────────────
    "rbp": {
        "required": ["ncbi_gene", "uniprot", "encori_rbp", "postar3"],
        "optional": ["encori_mirna_target"],
        "mode": "ncrna",
        "description": "RNA结合蛋白调控分析",
    },
    # ── Immune ───────────────────────────────────────────────────────────────
    "immune": {
        "required": ["ncbi_gene", "uniprot", "timer2", "opentargets_diseases"],
        "optional": ["tisidb", "immport", "string_interactions"],
        "mode": "immune",
        "description": "肿瘤免疫微环境分析",
    },
    # ── Immunotherapy ────────────────────────────────────────────────────────
    "immunotherapy": {
        "required": ["ncbi_gene", "uniprot", "timer2", "chembl", "opentargets_diseases"],
        "optional": ["tisidb", "immport", "clinvar", "pharmgkb"],
        "mode": "immune",
        "description": "免疫治疗靶点分析",
    },
    # ── Biomarker ────────────────────────────────────────────────────────────
    "biomarker": {
        "required": ["ncbi_gene", "uniprot", "gtex", "opentargets_diseases", "clinvar"],
        "optional": ["gwas_catalog", "disgenet", "geo", "timer2"],
        "mode": "comprehensive",
        "description": "生物标志物分析",
    },
    # ── TCM / herbal ─────────────────────────────────────────────────────────
    "tcm": {
        "required": ["ncbi_gene", "uniprot", "herb_api", "kegg"],
        "optional": ["chembl", "string_interactions", "opentargets_diseases"],
        "mode": "tcm",
        "description": "中药网络药理学分析",
    },
    # ── siRNA design ─────────────────────────────────────────────────────────
    "sirna": {
        "required": ["ncbi_gene", "uniprot", "sirna_design"],
        "optional": ["mirdb", "mirtarbase"],
        "mode": "quick",
        "description": "siRNA设计",
    },
    # ── Primer design ────────────────────────────────────────────────────────
    "primer": {
        "required": ["ncbi_gene", "ensembl", "primer_design"],
        "optional": [],
        "mode": "quick",
        "description": "引物设计",
    },
    # ── Methylation / epigenetics ────────────────────────────────────────────
    "methylation": {
        "required": ["ncbi_gene", "uniprot", "cpg_islands"],
        "optional": ["ensembl"],
        "mode": "quick",
        "description": "DNA甲基化与表观遗传分析",
    },
    # ── Metabolomics ─────────────────────────────────────────────────────────
    "metabolomics": {
        "required": ["ncbi_gene", "uniprot", "hmdb", "kegg"],
        "optional": ["reactome"],
        "mode": "immune",
        "description": "代谢组学关联分析",
    },
    # ── Pharmacogenomics ─────────────────────────────────────────────────────
    "pharmacogenomics": {
        "required": ["ncbi_gene", "uniprot", "pharmgkb", "ttd"],
        "optional": ["chembl", "clinvar", "opentargets_diseases"],
        "mode": "drug_target",
        "description": "药物基因组学分析",
    },
    # ── ORF / peptide ────────────────────────────────────────────────────────
    "orf_peptide": {
        "required": ["ncbi_gene", "uniprot", "orf_peptide"],
        "optional": ["peptide_atlas", "iedb"],
        "mode": "orf",
        "description": "ORF预测与肽段分析",
    },
    # ── Epitope / vaccine ────────────────────────────────────────────────────
    "epitope": {
        "required": ["ncbi_gene", "uniprot", "iedb"],
        "optional": ["orf_peptide", "timer2"],
        "mode": "peptide",
        "description": "免疫表位与疫苗靶点分析",
    },
    # ── Antimicrobial peptide ────────────────────────────────────────────────
    "amp": {
        "required": ["ncbi_gene", "uniprot", "orf_peptide"],
        "optional": [],
        "mode": "peptide",
        "description": "抗菌肽分析",
    },
    # ── Protein disorder / IDR ───────────────────────────────────────────────
    "disorder": {
        "required": ["ncbi_gene", "uniprot", "protein_advanced"],
        "optional": [],
        "mode": "protein",
        "description": "蛋白质无序区域分析",
    },
    # ── Protein stability ────────────────────────────────────────────────────
    "stability": {
        "required": ["ncbi_gene", "uniprot", "protein_advanced"],
        "optional": ["pdb"],
        "mode": "protein",
        "description": "蛋白质稳定性分析",
    },
    # ── Comprehensive ────────────────────────────────────────────────────────
    "comprehensive": {
        "required": ["ncbi_gene", "uniprot", "ensembl", "pdb", "gtex",
                     "string_interactions", "kegg", "opentargets_diseases",
                     "clinvar", "chembl", "phosphositeplus"],
        "optional": ["alphafold", "reactome", "gwas_catalog", "disgenet",
                     "mirdb", "mirtarbase", "rmbase", "cpg_islands",
                     "sirna_design", "primer_design"],
        "mode": "comprehensive",
        "description": "全面综合分析",
    },
}

# ── Keyword → intent mapping ──────────────────────────────────────────────────
# Ordered by specificity (more specific first)
KEYWORD_INTENT_RULES: List[Tuple[List[str], str]] = [
    # Drug / therapy
    (["耐药", "drug resistance", "resistance", "抗药"], "drug_resistance"),
    (["免疫治疗", "immunotherapy", "checkpoint", "pd-l1", "pd-1", "ctla"], "immunotherapy"),
    (["中药", "中医", "tcm", "herbal", "草药", "黄芪", "人参", "当归"], "tcm"),
    (["药物靶点", "drug target", "成药", "druggability", "靶向药"], "drug_target"),
    (["药物基因组", "pharmacogenomics", "pharmgkb", "药物反应"], "pharmacogenomics"),
    (["siRNA", "sirna", "基因沉默", "knockdown", "rnai"], "sirna"),
    (["引物", "primer", "pcr", "扩增"], "primer"),
    # Disease / variant
    (["gwas", "全基因组关联", "snp", "位点关联"], "gwas"),
    (["变异", "mutation", "variant", "突变", "clinvar", "致病"], "variant"),
    (["疾病关联", "disease association", "disgenet", "omim", "遗传病"], "disease"),
    # Expression / structure
    (["表达谱", "expression", "gtex", "组织表达", "rna-seq"], "expression"),
    (["结构", "structure", "pdb", "alphafold", "折叠", "3d", "晶体"], "structure"),
    (["互作", "interaction", "ppi", "蛋白互作", "string", "网络"], "interaction"),
    (["通路", "pathway", "kegg", "reactome", "信号通路", "富集"], "pathway"),
    # PTM
    (["糖基化", "glycosylation", "glycan", "n-linked", "o-linked"], "glycosylation"),
    (["磷酸化", "phosphorylation", "kinase", "激酶", "netphos"], "phosphorylation"),
    (["翻译后修饰", "ptm", "post-translational", "泛素", "乙酰化", "sumo"], "ptm"),
    # RNA
    (["m6a", "rna修饰", "rna modification", "表观转录", "rmbase"], "rna_modification"),
    (["mirna", "microrna", "mirdb", "mirtarbase", "微小rna"], "mirna"),
    (["cerna", "lncrna", "长链非编码", "竞争性内源"], "cerna_lncrna"),
    (["circrna", "环状rna", "circbase", "circular rna"], "circrna"),
    (["rbp", "rna结合蛋白", "clip", "postar"], "rbp"),
    # Immune / metabolic
    (["免疫浸润", "immune infiltration", "timer", "肿瘤免疫", "免疫微环境"], "immune"),
    (["代谢", "metabolomics", "metabolite", "hmdb", "代谢物"], "metabolomics"),
    # Protein features
    (["无序", "disorder", "idr", "intrinsically disordered", "disprot", "mobidb"], "disorder"),
    (["稳定性", "stability", "thermostability", "ddg", "protabank"], "stability"),
    (["表位", "epitope", "iedb", "疫苗", "vaccine", "mhc"], "epitope"),
    (["抗菌肽", "antimicrobial peptide", "amp", "apd", "dbamp"], "amp"),
    (["orf", "开放阅读框", "peptide", "肽段", "peptideatlas"], "orf_peptide"),
    # Methylation
    (["甲基化", "methylation", "cpg", "表观遗传", "epigenetic"], "methylation"),
    (["生物标志物", "biomarker", "标志物", "诊断标志"], "biomarker"),
    # Fallback
    (["综合", "全面", "comprehensive", "complete", "all"], "comprehensive"),
]


# ── Query plan dataclass ──────────────────────────────────────────────────────
@dataclass
class QueryPlan:
    """The output of QueryOrchestrator.plan()."""
    goal: str
    detected_intents: List[str]
    selected_dbs: List[str]          # ordered by priority
    skipped_dbs: List[str]
    recommended_mode: str
    priority_filter: str             # "P0", "P1", "P2", "P3", "all"
    estimated_seconds: float
    confidence: float                # 0-1, rule engine confidence
    llm_used: bool
    routing_notes: List[str] = field(default_factory=list)

    def summary(self) -> str:
        lines = [
            f"╔══ 查询总指挥 · 分析计划 ══════════════════════════════",
            f"║  目标: {self.goal[:70]}",
            f"║  识别意图: {', '.join(self.detected_intents) or '综合分析'}",
            f"║  推荐模式: {self.recommended_mode}",
            f"║  选中数据库 ({len(self.selected_dbs)}个): "
            + ", ".join(self.selected_dbs[:8])
            + (f" ... +{len(self.selected_dbs)-8}个" if len(self.selected_dbs) > 8 else ""),
            f"║  跳过数据库 ({len(self.skipped_dbs)}个): "
            + ", ".join(self.skipped_dbs[:6])
            + (f" ... +{len(self.skipped_dbs)-6}个" if len(self.skipped_dbs) > 6 else ""),
            f"║  预计耗时: ~{self.estimated_seconds:.0f}秒",
            f"║  路由方式: {'LLM精细路由' if self.llm_used else '规则引擎路由'} "
            f"(置信度 {self.confidence:.0%})",
        ]
        if self.routing_notes:
            for note in self.routing_notes:
                lines.append(f"║  ⚠ {note}")
        lines.append("╚══════════════════════════════════════════════════════")
        return "\n".join(lines)

    def to_dict(self) -> Dict:
        return {
            "goal": self.goal,
            "detected_intents": self.detected_intents,
            "selected_dbs": self.selected_dbs,
            "skipped_dbs": self.skipped_dbs,
            "recommended_mode": self.recommended_mode,
            "priority_filter": self.priority_filter,
            "estimated_seconds": self.estimated_seconds,
            "confidence": self.confidence,
            "llm_used": self.llm_used,
            "routing_notes": self.routing_notes,
        }


# ── Estimated query times (seconds) per DB ───────────────────────────────────
DB_EST_SECONDS: Dict[str, float] = {
    "ncbi_gene": 2.0, "uniprot": 2.0, "ensembl": 2.0,
    "pdb": 3.0, "alphafold": 3.0,
    "gtex": 4.0, "geo": 8.0,
    "string_interactions": 4.0, "string_network": 5.0,
    "kegg": 3.0, "reactome": 5.0, "gprofiler_enrichment": 5.0,
    "chembl": 5.0, "pubchem": 4.0, "herb_api": 6.0,
    "opentargets_diseases": 4.0, "disgenet": 5.0,
    "clinvar": 4.0, "gnomad": 6.0, "gwas_catalog": 5.0, "omim": 4.0,
    "mirdb": 4.0, "mirtarbase": 4.0,
    "phosphositeplus": 5.0, "dbptm": 5.0,
    "rmbase": 5.0, "m6a_atlas": 5.0,
    "cpg_islands": 4.0, "sirna_design": 3.0, "primer_design": 3.0,
    "encori_mirna_target": 8.0, "encori_cerna": 8.0, "encori_rbp": 8.0,
    "circbase": 6.0, "circfunbase": 6.0, "circrnadisease": 6.0,
    "lncrnadisease": 6.0, "lnc2cancer": 6.0, "postar3": 8.0, "rnadisease": 6.0,
    "timer2": 10.0, "tisidb": 8.0, "immport": 6.0,
    "hmdb": 6.0, "pharmgkb": 5.0, "ttd": 5.0, "drugbank_open": 5.0,
    "orf_peptide": 12.0, "protein_advanced": 15.0, "ptm_advanced": 12.0,
}
_DEFAULT_EST = 6.0


def _estimate_time(dbs: List[str]) -> float:
    """Estimate wall-clock time assuming full parallelism (max of all)."""
    if not dbs:
        return 0.0
    return max(DB_EST_SECONDS.get(db, _DEFAULT_EST) for db in dbs)


# ── Rule engine ───────────────────────────────────────────────────────────────

# Pre-build a flat keyword→intent lookup for O(1) per-keyword matching
# (avoids re-scanning the full rule list on every call)
_KW_TO_INTENT: Dict[str, str] = {}
for _kws, _intent in KEYWORD_INTENT_RULES:
    for _kw in _kws:
        if _kw not in _KW_TO_INTENT:  # first match wins (rules ordered by specificity)
            _KW_TO_INTENT[_kw] = _intent


def _detect_intents(goal: str) -> Tuple[List[str], float]:
    """
    Detect analysis intents from natural-language goal.
    Uses pre-built keyword→intent lookup for fast O(n_keywords) matching.
    Returns (intents, confidence).
    """
    goal_lower = goal.lower()
    matched: List[str] = []
    seen: Set[str] = set()

    for kw, intent in _KW_TO_INTENT.items():
        if kw in goal_lower and intent not in seen:
            matched.append(intent)
            seen.add(intent)

    if not matched:
        matched = ["comprehensive"]
        confidence = 0.4
    elif len(matched) == 1:
        confidence = 0.9
    else:
        confidence = 0.75

    return matched, confidence


def _merge_db_lists(intents: List[str]) -> Tuple[List[str], List[str]]:
    """
    Merge required + optional DB lists from all detected intents.
    Returns (required_dbs, optional_dbs).
    """
    required: Set[str] = set()
    optional: Set[str] = set()

    for intent in intents:
        mapping = INTENT_DB_MAP.get(intent, INTENT_DB_MAP["comprehensive"])
        required.update(mapping["required"])
        optional.update(mapping.get("optional", []))

    # optional that are already required → remove from optional
    optional -= required
    return list(required), list(optional)


def _sort_by_priority(dbs: List[str]) -> List[str]:
    """Sort DB list: P0 first, then P1, P2, P3, unknown last."""
    order = {"P0": 0, "P1": 1, "P2": 2, "P3": 3, "unknown": 4}
    return sorted(dbs, key=lambda d: order.get(DB_PRIORITY.get(d, "unknown"), 4))


# ── LLM refinement layer ──────────────────────────────────────────────────────

def _llm_refine(goal: str, rule_plan: Dict) -> Optional[Dict]:
    """
    Call an OpenAI-compatible LLM to refine the routing plan.
    Returns updated plan dict or None if unavailable.
    """
    api_key = os.environ.get("OPENAI_API_KEY", "")
    if not api_key:
        return None

    try:
        import openai
        base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
        client = openai.OpenAI(api_key=api_key, base_url=base_url)

        all_dbs = list(DB_PRIORITY.keys())
        system_prompt = (
            "You are a bioinformatics database routing expert. "
            "Given a user's analysis goal, select the most relevant databases "
            "from the provided list. Return JSON only.\n\n"
            f"Available databases: {json.dumps(all_dbs)}\n\n"
            "Available modes: comprehensive, quick, tcm, mirna, variant, "
            "drug_target, ncrna, immune, orf, peptide, protein, ptm_advanced\n\n"
            "Return JSON: {\"selected_dbs\": [...], \"mode\": \"...\", "
            "\"reasoning\": \"...\"}"
        )
        user_msg = (
            f"Analysis goal: {goal}\n\n"
            f"Rule engine suggestion: {json.dumps(rule_plan, ensure_ascii=False)}"
        )

        resp = client.chat.completions.create(
            model=os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user",   "content": user_msg},
            ],
            temperature=0.1,
            max_tokens=512,
            response_format={"type": "json_object"},
            timeout=10,
        )
        return json.loads(resp.choices[0].message.content)
    except Exception as exc:
        logger.debug(f"LLM refinement unavailable: {exc}")
        return None


# ── Main orchestrator class ───────────────────────────────────────────────────

class QueryOrchestrator:
    """
    Intelligent query routing brain.

    Parameters
    ----------
    use_llm : bool
        Whether to attempt LLM refinement (default True, falls back gracefully).
    llm_confidence_threshold : float
        Only call LLM when rule confidence < this value (default 0.7).
    priority_filter : str
        "P0", "P1", "P2", "P3", "all" — limit to DBs at or above this tier.
        "all" = no filter (default).
    fast_mode : bool
        Shortcut for priority_filter="P1" (only P0+P1 DBs).
    include_optional : bool
        Whether to include optional DBs in the plan (default True).
    """

    def __init__(
        self,
        use_llm: bool = True,
        llm_confidence_threshold: float = 0.7,
        priority_filter: str = "all",
        fast_mode: bool = False,
        include_optional: bool = True,
    ):
        self.use_llm = use_llm
        self.llm_confidence_threshold = llm_confidence_threshold
        self.priority_filter = "P1" if fast_mode else priority_filter
        self.include_optional = include_optional
        self._knowledge_base: Optional[Dict] = None
        self._rules: Optional[Dict] = None

    def _load_knowledge_base(self) -> Dict:
        if self._knowledge_base is None:
            kb_path = Path(__file__).parent.parent / "config" / "knowledge_base.json"
            if kb_path.exists():
                with open(kb_path, encoding="utf-8") as f:
                    self._knowledge_base = json.load(f)
            else:
                self._knowledge_base = {}
        return self._knowledge_base

    def get_db_knowledge(self, db_key: str) -> Dict:
        """Return background knowledge + best practices for a database."""
        kb = self._load_knowledge_base()
        return kb.get(db_key, {})

    def plan(
        self,
        goal: str,
        gene: Optional[str] = None,
        extra_dbs: Optional[List[str]] = None,
        exclude_dbs: Optional[List[str]] = None,
    ) -> QueryPlan:
        """
        Generate a QueryPlan for the given analysis goal.

        Parameters
        ----------
        goal : str
            Natural-language description of the analysis purpose.
        gene : str, optional
            Gene symbol (used for gene-type-specific routing, e.g. lncRNA genes).
        extra_dbs : list, optional
            Additional DBs to always include.
        exclude_dbs : list, optional
            DBs to always exclude.
        """
        t0 = time.time()
        notes: List[str] = []
        llm_used = False

        # ── Layer 1: Rule engine ──────────────────────────────────────────────
        intents, confidence = _detect_intents(goal)
        required_dbs, optional_dbs = _merge_db_lists(intents)

        # Determine recommended mode (first intent wins)
        recommended_mode = INTENT_DB_MAP.get(
            intents[0], INTENT_DB_MAP["comprehensive"]
        )["mode"]

        rule_plan = {
            "intents": intents,
            "required_dbs": required_dbs,
            "optional_dbs": optional_dbs,
            "mode": recommended_mode,
        }

        # ── Layer 2: LLM refinement (optional) ───────────────────────────────
        if self.use_llm and confidence < self.llm_confidence_threshold:
            llm_result = _llm_refine(goal, rule_plan)
            if llm_result:
                llm_dbs = llm_result.get("selected_dbs", [])
                if llm_dbs:
                    required_dbs = [d for d in llm_dbs if d in DB_PRIORITY]
                    optional_dbs = []
                    recommended_mode = llm_result.get("mode", recommended_mode)
                    confidence = 0.95
                    llm_used = True
                    notes.append(f"LLM路由: {llm_result.get('reasoning','')[:80]}")

        # ── Build final DB list ───────────────────────────────────────────────
        selected: List[str] = list(required_dbs)
        if self.include_optional:
            selected.extend(d for d in optional_dbs if d not in selected)

        # Apply extra / exclude
        if extra_dbs:
            for d in extra_dbs:
                if d not in selected:
                    selected.append(d)
        if exclude_dbs:
            selected = [d for d in selected if d not in exclude_dbs]

        # Apply priority filter
        tier_order = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}
        max_tier = tier_order.get(self.priority_filter, 99)
        all_known = set(DB_PRIORITY.keys())
        filtered_out: List[str] = []
        if self.priority_filter != "all":
            kept, filtered_out = [], []
            for d in selected:
                db_tier = tier_order.get(DB_PRIORITY.get(d, "P3"), 3)
                if db_tier <= max_tier:
                    kept.append(d)
                else:
                    filtered_out.append(d)
            selected = kept
            if filtered_out:
                notes.append(
                    f"fast_mode: 跳过{len(filtered_out)}个低优先级DB "
                    f"({', '.join(filtered_out[:4])}{'...' if len(filtered_out)>4 else ''})"
                )

        # Sort by priority
        selected = _sort_by_priority(selected)

        # Compute skipped DBs (all known DBs not in selected)
        skipped = [d for d in DB_PRIORITY if d not in selected]

        # Estimate time
        est_time = _estimate_time(selected)

        logger.info(
            f"[Orchestrator] goal='{goal[:50]}' → intents={intents} "
            f"→ {len(selected)} DBs, mode={recommended_mode}, "
            f"~{est_time:.0f}s, conf={confidence:.0%}, llm={llm_used}"
        )

        return QueryPlan(
            goal=goal,
            detected_intents=intents,
            selected_dbs=selected,
            skipped_dbs=skipped,
            recommended_mode=recommended_mode,
            priority_filter=self.priority_filter,
            estimated_seconds=est_time,
            confidence=confidence,
            llm_used=llm_used,
            routing_notes=notes,
        )

    def plan_from_tags(self, tags: List[str], gene: Optional[str] = None) -> QueryPlan:
        """
        Generate a plan from structured intent tags instead of natural language.
        tags: list of intent names, e.g. ["drug_target", "variant", "immune"]
        """
        valid_tags = [t for t in tags if t in INTENT_DB_MAP]
        if not valid_tags:
            valid_tags = ["comprehensive"]
        goal = "结构化标签分析: " + ", ".join(valid_tags)
        required_dbs, optional_dbs = _merge_db_lists(valid_tags)
        recommended_mode = INTENT_DB_MAP[valid_tags[0]]["mode"]
        selected = list(required_dbs)
        if self.include_optional:
            selected.extend(d for d in optional_dbs if d not in selected)
        selected = _sort_by_priority(selected)
        skipped = [d for d in DB_PRIORITY if d not in selected]
        return QueryPlan(
            goal=goal,
            detected_intents=valid_tags,
            selected_dbs=selected,
            skipped_dbs=skipped,
            recommended_mode=recommended_mode,
            priority_filter=self.priority_filter,
            estimated_seconds=_estimate_time(selected),
            confidence=1.0,
            llm_used=False,
        )

    def list_intents(self) -> List[Dict]:
        """Return all available intent types with descriptions."""
        return [
            {"intent": k, "description": v["description"],
             "required_dbs": v["required"], "mode": v["mode"]}
            for k, v in INTENT_DB_MAP.items()
        ]
