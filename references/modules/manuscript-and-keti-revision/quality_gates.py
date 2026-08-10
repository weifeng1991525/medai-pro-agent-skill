#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
quality_gates.py — 双层质量门

阻断级检查 (blocking): 任一失败则阻止交付
  - EndNote 域丢失 (ADDIN EN.CITE 计数减少)
  - 参考文献区文本被改动
  - 引用 token 缺失 (translated vs source 数量不一致)
  - translated_text 未填充
  - 引用占位符残留 ([[CIT 出现在重建后 DOCX)
  - 引用标记后多余闭括号 ([6,17]] 模式)
  - 格式标记残留 (<<B>> 等出现在重建后 DOCX)
  - 首次使用缩写未定义
  - 参考文献前中文字符过多 (英文稿)

审阅级检查 (review): 生成审阅意见清单，不阻断
  - 斜体缺失 (基因/蛋白符号、统计符号)
  - 图注子图引用
  - 格式细节 (温度/离心力/范围/单位空格)
  - 模板句模式 (重复/拟人化/过度因果/段首模板)
"""

from __future__ import annotations

import re
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from lxml import etree
from docx import Document

from config import QUALITY_GATES, DOC_ANALYSIS
from format_tokenizer import (
    CITATION_TOKEN_RE,
    FORMAT_TOKEN_RE,
    strip_tokens,
    count_format_tokens,
    detect_token_residue,
    _count_field_elements,
    _w,
)


# ============================================================================
# 数据结构
# ============================================================================

class GateIssue:
    """单个质量门问题"""
    def __init__(self, gate_type: str, check_name: str, severity: str,
                 segment_id: Optional[int], description: str,
                 snippet: str = "", suggestion: str = ""):
        self.gate_type = gate_type        # "blocking" / "review"
        self.check_name = check_name
        self.severity = severity          # "error" / "warning" / "info"
        self.segment_id = segment_id
        self.description = description
        self.snippet = snippet
        self.suggestion = suggestion

    def to_dict(self) -> Dict[str, Any]:
        return {
            "gate_type": self.gate_type,
            "check_name": self.check_name,
            "severity": self.severity,
            "segment_id": self.segment_id,
            "description": self.description,
            "snippet": self.snippet,
            "suggestion": self.suggestion,
        }


class QualityGateResult:
    """质量门运行结果"""
    def __init__(self):
        self.blocking_issues: List[GateIssue] = []
        self.review_issues: List[GateIssue] = []
        self.passed: bool = True
        self.summary: Dict[str, Any] = {}

    @property
    def has_blocking(self) -> bool:
        return len(self.blocking_issues) > 0

    def add_blocking(self, check_name: str, description: str,
                     segment_id: int = None, snippet: str = "",
                     suggestion: str = ""):
        issue = GateIssue("blocking", check_name, "error",
                          segment_id, description, snippet, suggestion)
        self.blocking_issues.append(issue)
        self.passed = False

    def add_review(self, check_name: str, description: str,
                   segment_id: int = None, snippet: str = "",
                   suggestion: str = "", severity: str = "warning"):
        issue = GateIssue("review", check_name, severity,
                          segment_id, description, snippet, suggestion)
        self.review_issues.append(issue)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "passed": self.passed,
            "blocking_count": len(self.blocking_issues),
            "review_count": len(self.review_issues),
            "blocking_issues": [i.to_dict() for i in self.blocking_issues],
            "review_issues": [i.to_dict() for i in self.review_issues],
            "summary": self.summary,
        }


# ============================================================================
# 阻断级检查
# ============================================================================

def _check_endnote_field_loss(source_stats: Dict, rebuilt_stats: Dict,
                               result: QualityGateResult):
    """检查 EndNote 引用域是否丢失。

    仅当 ADDIN EN.CITE 计数减少时阻断；总 fldChar 单独减少不阻断
    （可能来自图片 SEQ 域等无关变化）。

    额外检测纯文本 ADDIN（域结构已损坏的情况）：
    如果原文中存在纯文本 ADDIN EN.CITE（plain_addin_count > 0），
    说明域结构已经损坏，添加 review 级意见提醒用户。
    """
    src_count = source_stats.get("endnote_cite_count", 0)
    rebuilt_count = rebuilt_stats.get("endnote_cite_count", 0)

    if src_count > 0 and rebuilt_count < src_count:
        result.add_blocking(
            "endnote_field_loss",
            f"EndNote 引用域丢失: 原文 {src_count} 个 ADDIN EN.CITE, "
            f"重建后 {rebuilt_count} 个",
            suggestion="检查 rebuild_docx 是否正确复制了 EndNote 域结构"
        )

    # 纯文本 ADDIN 检测（域结构已损坏）
    plain_addin = source_stats.get("plain_addin_count", 0)
    if plain_addin > 0:
        result.add_review(
            "endnote_plain_text_detected",
            f"检测到 {plain_addin} 个纯文本 ADDIN EN.CITE 标记，"
            f"EndNote 域结构可能已损坏（域代码以普通文本形式出现而非域结构）",
            suggestion="建议在 Word 中重新格式化 EndNote 引用："
                       "选中引用文本 → 右键 → '切换域代码' 检查域结构，"
                       "或重新插入 EndNote 引用以恢复域结构"
        )


def _check_ref_section_unchanged(segments: List[Dict],
                                  result: QualityGateResult):
    """检查参考文献区段落的文本是否被改动。

    比较参考文献区段落的 source_text 与 translated_text
    （去除 token 标记后），不一致则阻断。
    """
    for seg in segments:
        if not seg.get("is_ref_section"):
            continue
        src = strip_tokens(seg.get("source_text", ""))
        trans = strip_tokens(seg.get("translated_text", ""))
        if src != trans:
            result.add_blocking(
                "ref_section_text_changed",
                f"参考文献区段落 {seg['id']} 文本被改动",
                segment_id=seg["id"],
                snippet=f"原文: {src[:60]}\n译文: {trans[:60]}",
                suggestion="参考文献区文本不应被润色修改，请恢复原文"
            )


def _check_citation_tokens_preserved(segments: List[Dict],
                                      result: QualityGateResult):
    """检查引用 token 数量在 source 和 translated 之间是否一致。"""
    for seg in segments:
        src_counts = count_format_tokens(seg.get("source_text", ""))
        trans_counts = count_format_tokens(seg.get("translated_text", ""))

        if src_counts["citation"] != trans_counts["citation"]:
            result.add_blocking(
                "citation_token_missing",
                f"段落 {seg['id']} 引用 token 数量不一致: "
                f"原文 {src_counts['citation']}, 译文 {trans_counts['citation']}",
                segment_id=seg["id"],
                suggestion="确保 translated_text 中保留所有引用 token"
            )


def _check_translated_text_filled(segments: List[Dict],
                                   result: QualityGateResult):
    """检查所有 segment 的 translated_text 是否已填充。"""
    placeholders = {"", None, "[PENDING]", "[TODO]", "[PLACEHOLDER]"}
    for seg in segments:
        trans = seg.get("translated_text", "")
        if trans in placeholders:
            result.add_blocking(
                "translated_text_empty",
                f"段落 {seg['id']} 的 translated_text 未填充",
                segment_id=seg["id"],
                suggestion="确保所有段落的 translated_text 已填充润色结果"
            )


def _check_citation_placeholder_residue(rebuilt_docx_path: str,
                                         result: QualityGateResult):
    """检查重建后 DOCX 中无 [[CIT 残留。"""
    residue = detect_token_residue(rebuilt_docx_path)
    for ph in residue.get("citation_placeholders", []):
        result.add_blocking(
            "citation_placeholder_residue",
            f"重建后 DOCX 中存在引用占位符残留: {ph[:40]}",
            snippet=ph[:60],
            suggestion="检查 rebuild_docx 的 token 解析逻辑"
        )


def _check_extra_closing_bracket(segments: List[Dict],
                                  result: QualityGateResult):
    """检查引用标记后是否有多余闭括号 (如 [6,17]] 模式)。"""
    pattern = QUALITY_GATES["blocking"]["extra_bracket_pattern"]
    extra_bracket_re = re.compile(pattern)

    for seg in segments:
        text = strip_tokens(seg.get("translated_text", ""))
        for m in extra_bracket_re.finditer(text):
            result.add_blocking(
                "extra_closing_bracket",
                f"段落 {seg['id']} 引用标记后有多余闭括号: {m.group(0)}",
                segment_id=seg["id"],
                snippet=m.group(0),
                suggestion="删除引用标记后多余的 ] 符号"
            )


def _check_format_marker_residue(rebuilt_docx_path: str,
                                  result: QualityGateResult):
    """检查重建后 DOCX 正文无格式标记残留。"""
    residue = detect_token_residue(rebuilt_docx_path)
    for marker in residue.get("format_markers", []):
        result.add_blocking(
            "format_marker_residue",
            f"重建后 DOCX 中存在格式标记残留: {marker}",
            snippet=marker,
            suggestion="检查 rebuild_docx 的 token 解析逻辑"
        )


def _check_abbreviation_defined(segments: List[Dict],
                                 result: QualityGateResult):
    """检查首次使用的缩写是否有定义。

    兼容两种格式:
      - canonical: Full Name (ABBR)
      - figure-legend: ABBR: Full Name 或 ABBR, Full Name
    """
    abbr_cfg = QUALITY_GATES.get("abbreviation", {})
    canonical_re = re.compile(abbr_cfg.get("canonical_pattern", r''))
    legend_patterns = [re.compile(p) for p in abbr_cfg.get("figure_legend_patterns", [])]

    # 收集所有已定义的缩写
    defined_abbrs = set()
    all_text_parts = []

    for seg in segments:
        text = strip_tokens(seg.get("translated_text", ""))
        all_text_parts.append((seg["id"], text))

        # canonical: Full Name (ABBR)
        for m in canonical_re.finditer(text):
            defined_abbrs.add(m.group(2))

        # figure-legend: ABBR: Full Name 或 ABBR, Full Name
        for pat in legend_patterns:
            for m in pat.finditer(text):
                defined_abbrs.add(m.group(1))

    # 检查每个段落中使用的缩写是否已定义
    # 缩写使用模式: 全大写字母 2+ 个
    abbr_use_re = re.compile(r'\b([A-Z]{2,})\b')
    seen_abbrs = set()

    for seg_id, text in all_text_parts:
        # 参考文献区不检查缩写定义
        seg_obj = next((s for s in segments if s["id"] == seg_id), None)
        if seg_obj and seg_obj.get("is_ref_section"):
            continue

        for m in abbr_use_re.finditer(text):
            abbr = m.group(1)
            if abbr in seen_abbrs:
                continue
            if abbr in defined_abbrs:
                seen_abbrs.add(abbr)
                continue
            # 检查是否在同段落有定义
            if seg_obj:
                seg_text = strip_tokens(seg_obj.get("translated_text", ""))
                has_def = bool(canonical_re.search(seg_text) and
                               abbr in canonical_re.search(seg_text).group(2))
                if not has_def:
                    for pat in legend_patterns:
                        for pm in pat.finditer(seg_text):
                            if pm.group(1) == abbr:
                                has_def = True
                                break
                if has_def:
                    seen_abbrs.add(abbr)
                    continue

            # 常见已知缩写白名单（不需要定义）
            if abbr in _KNOWN_ABBR_WHITELIST:
                seen_abbrs.add(abbr)
                continue

            # 排除常见英文全大写单词（非缩写）
            if abbr in _COMMON_ENGLISH_UPPERCASE:
                seen_abbrs.add(abbr)
                continue

            result.add_blocking(
                "abbreviation_undefined",
                f"段落 {seg_id} 使用缩写 {abbr} 但未找到定义",
                segment_id=seg_id,
                snippet=abbr,
                suggestion=f"在首次使用 {abbr} 前添加全称定义，如 Full Name ({abbr})"
            )
            seen_abbrs.add(abbr)


# 常见英文全大写单词（非缩写，不需要定义）
_COMMON_ENGLISH_UPPERCASE = {
    "AND", "OR", "NOT", "BUT", "THE", "FOR", "WITH", "FROM", "INTO",
    "THAT", "THIS", "THESE", "THOSE", "WERE", "HAVE", "HAS", "HAD",
    "BEEN", "BEING", "BETWEEN", "THROUGH", "DURING", "AFTER", "BEFORE",
    "ABOVE", "BELOW", "USING", "BASED", "SHOWN", "FOUND", "OBSERVED",
    "DEMONSTRATED", "COMPARED", "PERFORMED", "ANALYZED", "EVALUATED",
    "DETERMINED", "MEASURED", "CALCULATED", "ESTIMATED", "ASSESSED",
    "STATISTICAL", "SIGNIFICANT", "RESPECTIVELY", "FURTHERMORE",
    "MOREOVER", "HOWEVER", "THEREFORE", "CONSEQUENTLY", "ACCORDINGLY",
    "NEVERTHELESS", "NONETHELESS", "IN", "ON", "AT", "BY", "TO", "OF",
    "AS", "IS", "IT", "WE", "US", "OUR", "THEY", "THEM", "THEIR",
    "HE", "SHE", "HIS", "HER", "ALL", "BOTH", "EACH", "EVERY", "SOME",
    "ANY", "SUCH", "SAME", "OTHER", "ANOTHER", "MANY", "MUCH", "FEW",
    "LITTLE", "MOST", "LEAST", "BEST", "WORST", "FIRST", "SECOND",
    "THIRD", "FOURTH", "FIFTH", "ONE", "TWO", "THREE", "FOUR", "FIVE",
    "SIX", "SEVEN", "EIGHT", "NINE", "TEN", "UP", "DOWN", "OUT", "OFF",
    "OVER", "UNDER", "YES", "NO", "NOR", "SO", "IF", "THEN", "ELSE",
    "ALSO", "ONLY", "JUST", "EVEN", "STILL", "YET", "VERY", "QUITE",
    "RATHER", "TOO", "HERE", "THERE", "WHERE", "WHEN", "WHY", "HOW",
    "WHAT", "WHO", "WHICH", "WHOSE", "CAN", "COULD", "MAY", "MIGHT",
    "MUST", "SHALL", "SHOULD", "WILL", "WOULD", "DO", "DOES", "DID",
    "DONE", "GET", "GOT", "GIVE", "GAVE", "GIVEN", "MAKE", "MADE",
    "TAKE", "TOOK", "TAKEN", "COME", "CAME", "WENT", "GONE", "SEE",
    "SAW", "SEEN", "KNOW", "KNEW", "KNOWN", "THINK", "THOUGHT", "SAY",
    "SAID", "TOLD", "FIND", "FOUND", "SHOW", "SHOWED", "SHOWN", "USE",
    "USED", "USING", "STUDY", "STUDIES", "GROUP", "GROUPS", "CONTROL",
    "CONTROLS", "TREATMENT", "TREATMENTS", "SAMPLE", "SAMPLES", "DATA",
    "RESULT", "RESULTS", "METHOD", "METHODS", "MATERIAL", "MATERIALS",
    "FIGURE", "FIGURES", "TABLE", "TABLES", "SUPPLEMENTARY", "APPENDIX",
    "ERROR", "ERRORS", "DEVIATION", "DEVIATIONS", "MEAN", "MEANS",
    "MEDIAN", "MEDIANS", "STANDARD", "STANDARDS", "TOTAL", "TOTALS",
    "AVERAGE", "AVERAGES", "NUMBER", "NUMBERS", "COUNT", "COUNTS",
    "RATE", "RATES", "RATIO", "RATIOS", "LEVEL", "LEVELS", "VALUE",
    "VALUES", "INCREASE", "INCREASES", "INCREASED", "DECREASE",
    "DECREASES", "DECREASED", "REDUCE", "REDUCES", "REDUCED",
    "ELEVATE", "ELEVATES", "ELEVATED", "SUPPRESS", "SUPPRESSES",
    "SUPPRESSED", "PROMOTE", "PROMOTES", "PROMOTED", "INHIBIT",
    "INHIBITS", "INHIBITED", "INDUCE", "INDUCES", "INDUCED",
    "STIMULATE", "STIMULATES", "STIMULATED", "ACTIVATE", "ACTIVATES",
    "ACTIVATED", "EXPRESS", "EXPRESSES", "EXPRESSED", "OVEREXPRESS",
    "OVEREXPRESSES", "OVEREXPRESSED", "KNOCKDOWN", "KNOCKOUT",
    "WILDTYPE", "MUTANT", "MUTANTS", "HUMAN", "HUMANS", "MICE", "MOUSE",
    "RAT", "RATS", "CELL", "CELLS", "TISSUE", "TISSUES", "BLOOD",
    "SERUM", "PLASMA", "PROTEIN", "PROTEINS", "GENE", "GENES",
    "ANTIBODY", "ANTIBODIES", "STAINING", "STAINED", "SECTION",
    "SECTIONS", "SLIDE", "SLIDES", "MICROSCOPE", "MICROSCOPY",
    "CAMERA", "CAMERAS", "SOFTWARE", "PROGRAM", "PROGRAMS", "VERSION",
    "VERSIONS", "PACKAGE", "PACKAGES", "LIBRARY", "LIBRARIES",
    "DATABASE", "DATABASES", "ALGORITHM", "ALGORITHMS", "PARAMETER",
    "PARAMETERS", "VARIABLE", "VARIABLES", "FUNCTION", "FUNCTIONS",
    "MODEL", "MODELS", "SYSTEM", "SYSTEMS", "PROCESS", "PROCESSES",
    "STEP", "STEPS", "PHASE", "PHASES", "STAGE", "STAGES", "TYPE",
    "TYPES", "CLASS", "CLASSES", "CATEGORY", "CATEGORIES", "SET",
    "SETS", "LIST", "LISTS", "CHART", "CHARTS", "GRAPH", "GRAPHS",
    "PLOT", "PLOTS", "IMAGE", "IMAGES", "PICTURE", "PICTURES", "PHOTO",
    "PHOTOS", "VIDEO", "VIDEOS", "AUDIO", "FILE", "FILES", "FOLDER",
    "FOLDERS", "DIRECTORY", "DIRECTORIES", "PATH", "PATHS", "URL",
    "URLS", "LINK", "LINKS", "BUTTON", "BUTTONS", "MENU", "MENUS",
    "WINDOW", "WINDOWS", "SCREEN", "SCREENS", "PAGE", "PAGES", "BOOK",
    "BOOKS", "CHAPTER", "CHAPTERS", "ARTICLE", "ARTICLES", "PAPER",
    "PAPERS", "JOURNAL", "JOURNALS", "AUTHOR", "AUTHORS", "EDITOR",
    "EDITORS", "PUBLISHER", "PUBLISHERS", "YEAR", "YEARS", "MONTH",
    "MONTHS", "DAY", "DAYS", "HOUR", "HOURS", "MINUTE", "MINUTES",
    "SECOND", "SECONDS", "TIME", "TIMES", "DATE", "DATES", "VOLUME",
    "VOLUMES", "ISSUE", "ISSUES", "LINE", "LINES", "COLUMN", "COLUMNS",
    "ROW", "ROWS", "KEY", "KEYS", "NAME", "NAMES", "TITLE", "TITLES",
    "LABEL", "LABELS", "TEXT", "TEXTS", "NOTE", "NOTES", "COMMENT",
    "COMMENTS", "REVIEW", "REVIEWS", "TEST", "TESTS", "EXAM", "EXAMS",
    "QUIZ", "QUIZZES", "QUESTION", "QUESTIONS", "ANSWER", "ANSWERS",
    "PROBLEM", "PROBLEMS", "SOLUTION", "SOLUTIONS", "TASK", "TASKS",
    "JOB", "JOBS", "WORK", "WORKS", "PROJECT", "PROJECTS", "PLAN",
    "PLANS", "GOAL", "GOALS", "OBJECTIVE", "OBJECTIVES", "AIM", "AIMS",
    "PURPOSE", "PURPOSES", "REASON", "REASONS", "CAUSE", "CAUSES",
    "EFFECT", "EFFECTS", "OUTCOME", "OUTCOMES", "CONSEQUENCE",
    "CONSEQUENCES", "IMPACT", "IMPACTS", "INFLUENCE", "INFLUENCES",
    "ROLE", "ROLES", "MECHANISM", "MECHANISMS", "PATHWAY", "PATHWAYS",
    "ACTIVITY", "ACTIVITIES", "ACTION", "ACTIONS", "REACTION",
    "REACTIONS", "INTERACTION", "INTERACTIONS", "RELATIONSHIP",
    "RELATIONSHIPS", "ASSOCIATION", "ASSOCIATIONS", "CORRELATION",
    "CORRELATIONS", "DIFFERENCE", "DIFFERENCES", "SIMILARITY",
    "SIMILARITIES", "COMPARISON", "COMPARISONS", "CONTRAST",
    "CONTRASTS", "CHANGE", "CHANGES", "VARIATION", "VARIATIONS",
    "MODIFICATION", "MODIFICATIONS", "ADDITION", "ADDITIONS",
    "REMOVAL", "REMOVALS", "IMPROVEMENT", "IMPROVEMENTS",
    "ENHANCEMENT", "ENHANCEMENTS", "SUPPRESSION", "SUPPRESSIONS",
    "INHIBITION", "INHIBITIONS", "ACTIVATION", "ACTIVATIONS",
    "EXPRESSION", "EXPRESSIONS", "PRODUCTION", "PRODUCTIONS",
    "SECRETION", "SECRETIONS", "RELEASE", "RELEASES", "ABSORPTION",
    "ABSORPTIONS", "DISTRIBUTION", "DISTRIBUTIONS", "METABOLISM",
    "METABOLISMS", "EXCRETION", "EXCRETIONS", "TRANSPORT", "TRANSPORTS",
    "TRAFFICKING", "LOCALIZATION", "TRANSLOCATION", "DEGRADATION",
    "CLEAVAGE", "PHOSPHORYLATION", "UBIQUITINATION", "ACETYLATION",
    "METHYLATION", "GLYCOSYLATION", "SUMOYLATION", "NEDDYLATION",
    "PALMITOYLATION", "MYRISTOYLATION", "ISOPRENYLATION",
    "CARBOXYLATION", "HYDROXYLATION", "OXIDATION", "REDUCTION",
    "NITRATION", "SULFATION", "AUTOPHAGY", "APOPTOSIS", "NECROSIS",
    "FERROPTOSIS", "PYROPTOSIS", "NECROPTOSIS", "PROLIFERATION",
    "DIFFERENTIATION", "MIGRATION", "INVASION", "METASTASIS",
    "ANGIOGENESIS", "MODIFIED", "REFERENCE", "HERE",
}


# 常见不需要定义的缩写白名单
_KNOWN_ABBR_WHITELIST = {
    "DNA", "RNA", "PCR", "RT-PCR", "qPCR", "cDNA", "mRNA",
    "SDS", "PAGE", "PBS", "TBST", "DMSO", "EDTA", "EGTA",
    "BSA", "FBS", "DMEM", "RPMI", "HEPES", "TRIS",
    "ELISA", "FACS", "FISH", "IHC", "IF",
    "ANOVA", "SD", "SE", "SEM", "CI", "OR", "HR",
    "WHO", "USA", "UK", "EU", "UN",
    "NMR", "MRI", "CT", "PET", "UV", "IR",
    "GTP", "ATP", "GDP", "ADP", "AMP", "CMP", "GMP", "TMP", "UMP",
    "GFP", "RFP", "YFP", "CFP", "BFP",
    "KO", "WT", "KD", "OE",
    "IP", "COIP", "CHP", "RIP",
    "GO", "KEGG", "GSEA",
    "SNP", "INDEL", "CNV", "SV",
    "BLAST", "HMM", "PDB", "RMSD",
    "NCBI", "UCSC", "ENCODE",
    "FDR", "BH", "QC",
    "HRP", "AP", "FITC", "PE", "APC",
    "TBS", "TE", "LB", "TB",
    "DEPC", "DTT", "TCEP",
    "BAC", "PAC", "YAC",
    "MOI", "CFU", "PFU",
    "IC50", "EC50", "KI", "KD",
    "AUC", "ROC",
    "HRP", "ECL",
    "TNT", "TBS",
    "MHC", "HLA",
    "DC", "NK", "TIL", "CAR",
    "IL", "TNF", "IFN", "TGF", "EGF", "FGF", "PDGF", "VEGF",
    "MAPK", "PI3K", "AKT", "MTOR", "ERK", "JNK",
    "NF", "AP", "STAT",
    "ROS", "RNS", "NO", "CO",
    "GSH", "GSSG", "NAD", "NADP",
    "CO2", "O2", "H2O2",
    "BMI", "WBC", "RBC", "PLT",
    "ALT", "AST", "BUN", "CR",
    "HE", "IHC", "IF", "ICC",
    "TEM", "SEM",
    "DAPI", "HOECHST",
    "DTT", "PMSF",
    "TFA", "ACN",
    "LC", "GC", "MS", "HPLC", "UPLC",
    "CE", "IEF",
    "CD", "FC",
    "FCM", "FC",
    "MRNA",
    "LNA", "PNA",
    "SIRNA", "MIRNA", "SHRNA",
    "CRISPR", "SGRNA", "GRNA",
    "ZFN", "TALEN",
    "AAV", "LV", "RV",
    "CMV", "EF1A", "CAG",
    "IRES", "WPRE",
    "P2A", "T2A", "E2A",
    "FLAG", "HA", "MYC", "HIS",
    "GST", "MBP",
    "TEV",
    "HRP",
    "AP",
    "GFP",
    "RFP",
    "BFP",
    "YFP",
    "CFP",
    "LUC",
    "GUS",
    "LACZ",
    "CAT",
    "SEAP",
    "MTT",
    "XTT",
    "WST",
    "CCK8",
    "BRDU",
    "EDU",
    "PI",
    "7AAD",
    "DAPI",
}


def _check_excessive_chinese_before_refs(segments: List[Dict],
                                          source_stats: Dict,
                                          result: QualityGateResult):
    """检查英文稿中参考文献前中文字符是否过多。"""
    if source_stats.get("is_chinese", False):
        return  # 中文稿不检查此项

    ref_start = source_stats.get("ref_section_start", -1)
    if ref_start < 0:
        return

    threshold = QUALITY_GATES["blocking"].get("max_chinese_before_refs_ratio", 0.15)

    cn_chars = 0
    total_chars = 0
    for seg in segments:
        if seg.get("is_ref_section"):
            continue
        text = strip_tokens(seg.get("translated_text", ""))
        cn_chars += len(re.findall(r"[\u4e00-\u9fff]", text))
        total_chars += len(text)

    if total_chars > 0:
        ratio = cn_chars / total_chars
        if ratio > threshold:
            result.add_blocking(
                "excessive_chinese_before_refs",
                f"英文稿参考文献前中文字符占比 {ratio:.1%} 超过阈值 {threshold:.1%}",
                snippet=f"中文字符 {cn_chars} / 总字符 {total_chars}",
                suggestion="英文稿正文不应包含大量中文字符，请检查翻译是否完整"
            )


# ============================================================================
# 审阅级检查
# ============================================================================

def _check_italic_missing(segments: List[Dict], result: QualityGateResult):
    """检查基因/蛋白符号、统计符号是否缺少斜体标记。

    蛋白残基突变标记（如 R273H, A123T, G12C）和蛋白变异命名（如 p.R273H,
    c.123A>T）不应斜体，在此排除。
    """
    review_cfg = QUALITY_GATES.get("review", {})
    gene_re = re.compile(review_cfg.get("gene_symbol_pattern", r''))
    protein_residue_re = re.compile(
        review_cfg.get("protein_residue_pattern", r'\b[A-Z]\d+[A-Z]\b')
    )
    protein_variant_re = re.compile(
        review_cfg.get("protein_variant_pattern", r'\b[pc]\.\d+[A-Z]>[A-Z]\b')
    )
    stat_symbols = review_cfg.get("stat_symbols", [])

    for seg in segments:
        if seg.get("is_ref_section"):
            continue

        text = seg.get("translated_text", "")
        plain = strip_tokens(text)

        # 预先收集本段中所有蛋白残基突变标记和变异命名，用于排除
        residue_matches = set(m.group(0) for m in protein_residue_re.finditer(plain))
        variant_matches = set(m.group(0) for m in protein_variant_re.finditer(plain))
        # 同时收集 p.XXXX / c.XXXX 格式中的残基部分
        for vm in protein_variant_re.finditer(plain):
            # 提取 p.R273H 中的 R273H
            inner = re.search(r'[A-Z]\d+[A-Z]', vm.group(0))
            if inner:
                residue_matches.add(inner.group(0))

        # 检查基因符号是否被 <<I>> 包裹
        for m in gene_re.finditer(plain):
            symbol = m.group(0)
            # 跳过已知非基因的全大写词
            if symbol in _NON_GENE_UPPERCASE:
                continue
            # 跳过蛋白残基突变标记（如 R273H, A123T）— 不应斜体
            if symbol in residue_matches:
                continue
            # 检查是否已有斜体标记
            italic_pattern = f"<<I>>{symbol}<</I>>"
            if italic_pattern not in text:
                # 也检查部分包裹的情况
                if f"<<I>>{symbol}" not in text and f"{symbol}<</I>>" not in text:
                    result.add_review(
                        "italic_missing",
                        f"段落 {seg['id']} 基因/蛋白符号 {symbol} 可能缺少斜体标记",
                        segment_id=seg["id"],
                        snippet=symbol,
                        suggestion=f"用 <<I>>{symbol}<</I>> 包裹以标记斜体",
                        severity="warning"
                    )

        # 检查统计符号是否斜体
        for stat_sym in stat_symbols:
            # 匹配统计符号后跟数值或比较符的模式
            stat_use_re = re.compile(
                rf'\b{re.escape(stat_sym)}\s*[=<>]\s*\d'
            )
            for m in stat_use_re.finditer(plain):
                # 检查是否已有斜体标记
                context_start = max(0, m.start() - 10)
                context = text[context_start:m.end() + 10]
                if f"<<I>>{stat_sym}" not in context:
                    result.add_review(
                        "italic_missing",
                        f"段落 {seg['id']} 统计符号 {stat_sym} 可能缺少斜体标记",
                        segment_id=seg["id"],
                        snippet=m.group(0),
                        suggestion=f"统计符号 {stat_sym} 应使用斜体: <<I>>{stat_sym}<</I>>",
                        severity="warning"
                    )


# 非基因的全大写词白名单
_NON_GENE_UPPERCASE = {
    "ANOVA", "DNA", "RNA", "PCR", "ELISA", "FACS", "FISH", "IHC",
    "SDS", "PAGE", "PBS", "DMSO", "EDTA", "BSA", "FBS", "DMEM",
    "WHO", "USA", "UK", "EU", "UN", "NMR", "MRI", "CT", "PET",
    "UV", "IR", "GFP", "RFP", "YFP", "CFP", "BFP", "KO", "WT",
    "KD", "OE", "GO", "KEGG", "GSEA", "SNP", "INDEL", "CNV", "SV",
    "BLAST", "HMM", "PDB", "RMSD", "NCBI", "UCSC", "ENCODE",
    "FDR", "BH", "QC", "HRP", "AP", "FITC", "PE", "APC",
    "TBS", "TE", "LB", "TB", "DEPC", "DTT", "TCEP",
    "BAC", "PAC", "YAC", "MOI", "CFU", "PFU",
    "IC50", "EC50", "AUC", "ROC", "ECL", "TNT",
    "MHC", "HLA", "DC", "NK", "TIL", "CAR",
    "IL", "TNF", "IFN", "TGF", "EGF", "FGF", "PDGF", "VEGF",
    "MAPK", "PI3K", "MTOR", "ERK", "JNK",
    "ROS", "RNS", "NO", "CO", "GSH", "GSSG", "NAD", "NADP",
    "CO2", "O2", "H2O2", "BMI", "WBC", "RBC", "PLT",
    "ALT", "AST", "BUN", "HE", "IF", "ICC", "TEM", "SEM",
    "DAPI", "PMSF", "TFA", "ACN", "LC", "GC", "MS", "HPLC", "UPLC",
    "CE", "IEF", "CD", "FC", "FCM", "MRNA", "LNA", "PNA",
    "SIRNA", "MIRNA", "SHRNA", "CRISPR", "SGRNA", "GRNA",
    "ZFN", "TALEN", "AAV", "LV", "RV", "CMV", "EF1A", "CAG",
    "IRES", "WPRE", "P2A", "T2A", "E2A", "FLAG", "HA", "MYC", "HIS",
    "GST", "MBP", "TEV", "LUC", "GUS", "LACZ", "CAT", "SEAP",
    "MTT", "XTT", "WST", "CCK8", "BRDU", "EDU", "PI", "7AAD",
    "SD", "SE", "SEM", "CI", "OR", "HR", "ATP", "GTP", "GDP", "ADP",
    "AMP", "CMP", "GMP", "TMP", "UMP", "RT", "PCR", "QPCR",
    "TNT", "TBS", "MHC", "HLA", "DC", "NK", "TIL", "CAR",
    "FIGURE", "TABLE", "AND", "OR", "NOT", "BUT", "THE", "FOR",
    "WITH", "FROM", "INTO", "THAT", "THIS", "THESE", "THOSE",
    "WERE", "HAVE", "HAS", "HAD", "BEEN", "BEING", "BETWEEN",
    "THROUGH", "DURING", "AFTER", "BEFORE", "ABOVE", "BELOW",
    "USING", "BASED", "SHOWN", "FOUND", "OBSERVED", "DEMONSTRATED",
    "COMPARED", "PERFORMED", "ANALYZED", "EVALUATED", "DETERMINED",
    "MEASURED", "CALCULATED", "ESTIMATED", "ASSESSED",
    "STATISTICAL", "SIGNIFICANT", "RESPECTIVELY", "FURTHERMORE",
    "MOREOVER", "HOWEVER", "THEREFORE", "CONSEQUENTLY",
    "ACCORDINGLY", "NEVERTHELESS", "NONETHELESS",
    "IN", "ON", "AT", "BY", "TO", "OF", "AS", "IS", "IT",
    "WE", "US", "OUR", "THEY", "THEM", "THEIR", "HE", "SHE", "HIS", "HER",
    "ALL", "BOTH", "EACH", "EVERY", "SOME", "ANY", "SUCH", "SAME",
    "OTHER", "ANOTHER", "MANY", "MUCH", "FEW", "LITTLE",
    "MOST", "LEAST", "BEST", "WORST",
    "FIRST", "SECOND", "THIRD", "FOURTH", "FIFTH",
    "ONE", "TWO", "THREE", "FOUR", "FIVE", "SIX", "SEVEN", "EIGHT", "NINE", "TEN",
    "UP", "DOWN", "OUT", "OFF", "OVER", "UNDER",
    "YES", "NO", "NOT", "NOR", "SO", "IF", "THEN", "ELSE",
    "ALSO", "ONLY", "JUST", "EVEN", "STILL", "YET",
    "VERY", "QUITE", "RATHER", "TOO",
    "HERE", "THERE", "WHERE", "WHEN", "WHY", "HOW",
    "WHAT", "WHO", "WHICH", "WHOSE",
    "CAN", "COULD", "MAY", "MIGHT", "MUST", "SHALL", "SHOULD", "WILL", "WOULD",
    "DO", "DOES", "DID", "DONE",
    "GET", "GOT", "GIVE", "GAVE", "GIVEN",
    "MAKE", "MADE", "TAKE", "TOOK", "TAKEN",
    "COME", "CAME", "GO", "WENT", "GONE",
    "SEE", "SAW", "SEEN", "KNOW", "KNEW", "KNOWN",
    "THINK", "THOUGHT", "SAY", "SAID", "TOLD",
    "FIND", "FOUND", "SHOW", "SHOWED", "SHOWN",
    "USE", "USED", "USING",
    "STUDY", "STUDIES", "GROUP", "GROUPS",
    "CONTROL", "CONTROLS", "TREATMENT", "TREATMENTS",
    "SAMPLE", "SAMPLES", "DATA", "RESULT", "RESULTS",
    "METHOD", "METHODS", "MATERIAL", "MATERIALS",
    "FIGURE", "FIGURES", "TABLE", "TABLES",
    "SUPPLEMENTARY", "SUPPLEMENTARY",
    "APPENDIX", "APPENDICES",
    "ERROR", "ERRORS", "DEVIATION", "DEVIATIONS",
    "MEAN", "MEANS", "MEDIAN", "MEDIANS",
    "STANDARD", "STANDARDS",
    "TOTAL", "TOTALS", "AVERAGE", "AVERAGES",
    "NUMBER", "NUMBERS", "COUNT", "COUNTS",
    "RATE", "RATES", "RATIO", "RATIOS",
    "LEVEL", "LEVELS", "VALUE", "VALUES",
    "INCREASE", "INCREASES", "INCREASED",
    "DECREASE", "DECREASES", "DECREASED",
    "REDUCE", "REDUCES", "REDUCED",
    "ELEVATE", "ELEVATES", "ELEVATED",
    "SUPPRESS", "SUPPRESSES", "SUPPRESSED",
    "PROMOTE", "PROMOTES", "PROMOTED",
    "INHIBIT", "INHIBITS", "INHIBITED",
    "INDUCE", "INDUCES", "INDUCED",
    "STIMULATE", "STIMULATES", "STIMULATED",
    "ACTIVATE", "ACTIVATES", "ACTIVATED",
    "EXPRESS", "EXPRESSES", "EXPRESSED",
    "OVEREXPRESS", "OVEREXPRESSES", "OVEREXPRESSED",
    "KNOCKDOWN", "KNOCKOUT",
    "WILDTYPE", "MUTANT", "MUTANTS",
    "HUMAN", "HUMANS", "MICE", "MOUSE", "RAT", "RATS",
    "CELL", "CELLS", "TISSUE", "TISSUES",
    "BLOOD", "SERUM", "PLASMA",
    "PROTEIN", "PROTEINS", "GENE", "GENES",
    "MRNA", "MIRNA", "SIRNA",
    "ANTIBODY", "ANTIBODIES",
    "STAINING", "STAINED",
    "SECTION", "SECTIONS",
    "SLIDE", "SLIDES",
    "MICROSCOPE", "MICROSCOPY",
    "CAMERA", "CAMERAS",
    "SOFTWARE", "PROGRAM", "PROGRAMS",
    "VERSION", "VERSIONS",
    "PACKAGE", "PACKAGES",
    "LIBRARY", "LIBRARIES",
    "DATABASE", "DATABASES",
    "ALGORITHM", "ALGORITHMS",
    "PARAMETER", "PARAMETERS",
    "VARIABLE", "VARIABLES",
    "FUNCTION", "FUNCTIONS",
    "MODEL", "MODELS",
    "SYSTEM", "SYSTEMS",
    "PROCESS", "PROCESSES",
    "STEP", "STEPS",
    "PHASE", "PHASES",
    "STAGE", "STAGES",
    "TYPE", "TYPES",
    "CLASS", "CLASSES",
    "CATEGORY", "CATEGORIES",
    "GROUP", "GROUPS",
    "SET", "SETS",
    "LIST", "LISTS",
    "TABLE", "TABLES",
    "FIGURE", "FIGURES",
    "CHART", "CHARTS",
    "GRAPH", "GRAPHS",
    "PLOT", "PLOTS",
    "IMAGE", "IMAGES",
    "PICTURE", "PICTURES",
    "PHOTO", "PHOTOS",
    "VIDEO", "VIDEOS",
    "AUDIO",
    "FILE", "FILES",
    "FOLDER", "FOLDERS",
    "DIRECTORY", "DIRECTORIES",
    "PATH", "PATHS",
    "URL", "URLS",
    "LINK", "LINKS",
    "BUTTON", "BUTTONS",
    "MENU", "MENUS",
    "WINDOW", "WINDOWS",
    "SCREEN", "SCREENS",
    "PAGE", "PAGES",
    "BOOK", "BOOKS",
    "CHAPTER", "CHAPTERS",
    "SECTION", "SECTIONS",
    "ARTICLE", "ARTICLES",
    "PAPER", "PAPERS",
    "JOURNAL", "JOURNALS",
    "BOOK", "BOOKS",
    "AUTHOR", "AUTHORS",
    "EDITOR", "EDITORS",
    "PUBLISHER", "PUBLISHERS",
    "YEAR", "YEARS",
    "MONTH", "MONTHS",
    "DAY", "DAYS",
    "HOUR", "HOURS",
    "MINUTE", "MINUTES",
    "SECOND", "SECONDS",
    "TIME", "TIMES",
    "DATE", "DATES",
    "NUMBER", "NUMBERS",
    "VOLUME", "VOLUMES",
    "ISSUE", "ISSUES",
    "PAGE", "PAGES",
    "LINE", "LINES",
    "COLUMN", "COLUMNS",
    "ROW", "ROWS",
    "CELL", "CELLS",
    "VALUE", "VALUES",
    "KEY", "KEYS",
    "NAME", "NAMES",
    "TITLE", "TITLES",
    "LABEL", "LABELS",
    "TEXT", "TEXTS",
    "NOTE", "NOTES",
    "COMMENT", "COMMENTS",
    "REVIEW", "REVIEWS",
    "TEST", "TESTS",
    "EXAM", "EXAMS",
    "QUIZ", "QUIZZES",
    "QUESTION", "QUESTIONS",
    "ANSWER", "ANSWERS",
    "PROBLEM", "PROBLEMS",
    "SOLUTION", "SOLUTIONS",
    "TASK", "TASKS",
    "JOB", "JOBS",
    "WORK", "WORKS",
    "PROJECT", "PROJECTS",
    "PLAN", "PLANS",
    "GOAL", "GOALS",
    "OBJECTIVE", "OBJECTIVES",
    "AIM", "AIMS",
    "PURPOSE", "PURPOSES",
    "REASON", "REASONS",
    "CAUSE", "CAUSES",
    "EFFECT", "EFFECTS",
    "RESULT", "RESULTS",
    "OUTCOME", "OUTCOMES",
    "CONSEQUENCE", "CONSEQUENCES",
    "IMPACT", "IMPACTS",
    "INFLUENCE", "INFLUENCES",
    "ROLE", "ROLES",
    "FUNCTION", "FUNCTIONS",
    "MECHANISM", "MECHANISMS",
    "PATHWAY", "PATHWAYS",
    "PROCESS", "PROCESSES",
    "ACTIVITY", "ACTIVITIES",
    "ACTION", "ACTIONS",
    "REACTION", "REACTIONS",
    "INTERACTION", "INTERACTIONS",
    "RELATIONSHIP", "RELATIONSHIPS",
    "ASSOCIATION", "ASSOCIATIONS",
    "CORRELATION", "CORRELATIONS",
    "DIFFERENCE", "DIFFERENCES",
    "SIMILARITY", "SIMILARITIES",
    "COMPARISON", "COMPARISONS",
    "CONTRAST", "CONTRASTS",
    "CHANGE", "CHANGES",
    "VARIATION", "VARIATIONS",
    "MODIFICATION", "MODIFICATIONS",
    "ADDITION", "ADDITIONS",
    "REMOVAL", "REMOVALS",
    "INCREASE", "INCREASES",
    "DECREASE", "DECREASES",
    "REDUCTION", "REDUCTIONS",
    "IMPROVEMENT", "IMPROVEMENTS",
    "ENHANCEMENT", "ENHANCEMENTS",
    "SUPPRESSION", "SUPPRESSIONS",
    "INHIBITION", "INHIBITIONS",
    "ACTIVATION", "ACTIVATIONS",
    "EXPRESSION", "EXPRESSIONS",
    "PRODUCTION", "PRODUCTIONS",
    "SECRETION", "SECRETIONS",
    "RELEASE", "RELEASES",
    "ABSORPTION", "ABSORPTIONS",
    "DISTRIBUTION", "DISTRIBUTIONS",
    "METABOLISM", "METABOLISMS",
    "EXCRETION", "EXCRETIONS",
    "TRANSPORT", "TRANSPORTS",
    "TRAFFICKING",
    "LOCALIZATION",
    "TRANSLOCATION",
    "DEGRADATION",
    "CLEAVAGE",
    "PHOSPHORYLATION",
    "UBIQUITINATION",
    "ACETYLATION",
    "METHYLATION",
    "GLYCOSYLATION",
    "SUMOYLATION",
    "NEDDYLATION",
    "PALMITOYLATION",
    "MYRISTOYLATION",
    "ISOPRENYLATION",
    "CARBOXYLATION",
    "HYDROXYLATION",
    "OXIDATION",
    "REDUCTION",
    "NITRATION",
    "SULFATION",
    "ADP",
    "RIBOSYLATION",
    "AUTOPHAGY",
    "APOPTOSIS",
    "NECROSIS",
    "FERROPTOSIS",
    "PYROPTOSIS",
    "NECROPTOSIS",
    "PROLIFERATION",
    "DIFFERENTIATION",
    "MIGRATION",
    "INVASION",
    "METASTASIS",
    "ANGIOGENESIS",
    "EMT",
    "MET",
    "CSC",
    "TME",
    "ECM",
    "BM",
    "TJ",
    "AJ",
    "GJ",
    "FA",
    "EC",
    "SMC",
    "CM",
    "NM",
    "PM",
    "ER",
    "GA",
    "LY",
    "EN",
    "NU",
    "CY",
    "MI",
    "PE",
    "CE",
    "SE",
    "RE",
    "LE",
    "PC",
    "PV",
    "SV",
    "CV",
    "TV",
    "AV",
    "DV",
    "LV",
    "RV",
    "LA",
    "RA",
    "SA",
    "AV",
    "MV",
    "TV",
    "PV",
}


def _check_figure_subfigure_references(segments: List[Dict],
                                        result: QualityGateResult):
    """检查图注定义了子图但正文 Results 未逐个引用。"""
    # 收集图注中定义的子图
    defined_subfigures = {}  # {figure_num: set of subfigure letters}
    figure_legend_re = re.compile(
        r'\(([A-Z](?:,\s*[A-Z])*)\)\s+', re.IGNORECASE
    )
    figure_num_re = re.compile(r'[Ff]igure\s+(\d+)')

    for seg in segments:
        section = seg.get("section", "")
        if "Figure Legend" not in section and "图注" not in section:
            continue
        text = strip_tokens(seg.get("translated_text", ""))
        fig_m = figure_num_re.search(text)
        if fig_m:
            fig_num = fig_m.group(1)
            for sm in figure_legend_re.finditer(text):
                letters = re.findall(r'[A-Z]', sm.group(1), re.IGNORECASE)
                if fig_num not in defined_subfigures:
                    defined_subfigures[fig_num] = set()
                defined_subfigures[fig_num].update(letters)

    # 检查 Results 部分是否引用了子图
    for seg in segments:
        section = seg.get("section", "")
        if section != "Results" and section != "结果":
            continue
        text = strip_tokens(seg.get("translated_text", ""))

        for fig_num, letters in defined_subfigures.items():
            referenced = set()
            for letter in letters:
                # 检查 (A), (B) 等引用模式
                ref_re = re.compile(
                    rf'\([Ff]igure\s+{fig_num}{letter}\)|'
                    rf'[Ff]ig\.?\s*{fig_num}{letter}|'
                    rf'\({letter}\)'
                )
                if ref_re.search(text):
                    referenced.add(letter)

            unreferenced = letters - referenced
            if unreferenced and len(letters) > 1:
                result.add_review(
                    "figure_subfigure_reference",
                    f"段落 {seg['id']} 图 {fig_num} 定义了子图 {sorted(letters)} "
                    f"但 Results 中未引用 {sorted(unreferenced)}",
                    segment_id=seg["id"],
                    suggestion=f"在 Results 中补充对图 {fig_num} 子图 "
                               f"{sorted(unreferenced)} 的引用",
                    severity="info"
                )


def _check_format_details(segments: List[Dict], result: QualityGateResult):
    """检查格式细节：温度/离心力/范围/单位空格。"""
    fmt_cfg = QUALITY_GATES.get("format_details", {})

    temp_re = re.compile(fmt_cfg.get("temperature_pattern", r''))
    centrifuge_re = re.compile(fmt_cfg.get("centrifuge_pattern", r''))
    range_re = re.compile(fmt_cfg.get("range_pattern", r''))

    unit_cfg = fmt_cfg.get("unit_spacing", {})
    units = unit_cfg.get("units", [])
    # 构建单位匹配正则（按长度降序排列避免短单位先匹配）
    if units:
        sorted_units = sorted(units, key=len, reverse=True)
        unit_alt = "|".join(re.escape(u) for u in sorted_units)
        unit_spacing_re = re.compile(rf'(\d+(?:\.\d+)?)(?:\s*)({unit_alt})\b')

    for seg in segments:
        if seg.get("is_ref_section"):
            continue
        text = strip_tokens(seg.get("translated_text", ""))

        # 温度
        for m in temp_re.finditer(text):
            result.add_review(
                "format_temperature",
                f"段落 {seg['id']} 温度缺少空格: {m.group(0)}",
                segment_id=seg["id"],
                snippet=m.group(0),
                suggestion=f"改为 {m.group(1)} °C",
                severity="info"
            )

        # 离心力
        for m in centrifuge_re.finditer(text):
            if "×" not in m.group(0) or " " not in m.group(0):
                result.add_review(
                    "format_centrifuge",
                    f"段落 {seg['id']} 离心力格式不规范: {m.group(0)}",
                    segment_id=seg["id"],
                    snippet=m.group(0),
                    suggestion=f"改为 {m.group(1)} × g",
                    severity="info"
                )

        # 范围 en-dash
        for m in range_re.finditer(text):
            # 排除参考文献区的引用范围
            context = text[max(0, m.start()-5):m.end()+5]
            if "[" in context or "]" in context:
                continue
            result.add_review(
                "format_range",
                f"段落 {seg['id']} 数值范围使用连字符: {m.group(0)}",
                segment_id=seg["id"],
                snippet=m.group(0),
                suggestion=f"改为 {m.group(1)}–{m.group(2)} (en-dash)",
                severity="info"
            )

        # 单位空格
        if units:
            for m in unit_spacing_re.finditer(text):
                if m.group(0) == f"{m.group(1)} {m.group(2)}":
                    continue  # 已有空格
                # 排除一些不需要空格的情况
                full_match = m.group(0)
                # 排除版本号、型号等
                if re.match(r'\d+v\d', full_match, re.IGNORECASE):
                    continue
                result.add_review(
                    "format_unit_spacing",
                    f"段落 {seg['id']} 数值与单位间缺少空格: {full_match}",
                    segment_id=seg["id"],
                    snippet=full_match,
                    suggestion=f"改为 {m.group(1)} {m.group(2)}",
                    severity="info"
                )


def _check_template_phrases(segments: List[Dict], result: QualityGateResult):
    """检查模板句模式：重复/拟人化/过度因果/段首模板。"""
    review_cfg = QUALITY_GATES.get("review", {})
    threshold = review_cfg.get("template_phrase_threshold", 3)
    template_phrases = review_cfg.get("template_phrases", [])
    anthropomorphic_patterns = [
        re.compile(p) for p in review_cfg.get("anthropomorphic_patterns", [])
    ]
    causal_overstatements = review_cfg.get("causal_overstatement", [])
    figure_opener_re = re.compile(review_cfg.get("figure_opener_pattern", r''))
    figure_opener_threshold = review_cfg.get("figure_opener_threshold", 2)

    for seg in segments:
        if seg.get("is_ref_section"):
            continue
        text = strip_tokens(seg.get("translated_text", ""))

        # (a) 同段落内模板短语重复
        for phrase in template_phrases:
            count = len(re.findall(re.escape(phrase), text, re.IGNORECASE))
            if count >= threshold:
                result.add_review(
                    "template_phrase_repetition",
                    f"段落 {seg['id']} 模板短语 '{phrase}' 出现 {count} 次",
                    segment_id=seg["id"],
                    snippet=phrase,
                    suggestion=f"合并或改写重复的 '{phrase}' 表述",
                    severity="warning"
                )

        # (b) 拟人化主语
        for pat in anthropomorphic_patterns:
            for m in pat.finditer(text):
                result.add_review(
                    "anthropomorphic_subject",
                    f"段落 {seg['id']} 拟人化主语: {m.group(0)}",
                    segment_id=seg["id"],
                    snippet=m.group(0),
                    suggestion="将主语改为具体的研究对象（如 animals in the group）",
                    severity="warning"
                )

        # (c) 过度因果表述
        for phrase in causal_overstatements:
            if phrase.lower() in text.lower():
                result.add_review(
                    "causal_overstatement",
                    f"段落 {seg['id']} 过度因果表述: {phrase}",
                    segment_id=seg["id"],
                    snippet=phrase,
                    suggestion="使用更审慎的因果表述（如 is associated with）",
                    severity="warning"
                )

    # (d) Figure X showed that 段首模式
    figure_opener_count = 0
    for seg in segments:
        if seg.get("is_ref_section"):
            continue
        text = strip_tokens(seg.get("translated_text", ""))
        if figure_opener_re.search(text.strip()[:50]):  # 检查段首
            figure_opener_count += 1

    if figure_opener_count >= figure_opener_threshold:
        result.add_review(
            "figure_opener_pattern",
            f"'Figure X showed that' 用作段首 {figure_opener_count} 次",
            suggestion="多样化段首句式，避免重复使用 'Figure X showed that'",
            severity="warning"
        )


# ============================================================================
# 主入口
# ============================================================================

def run_quality_gates(segments: List[Dict],
                      rebuilt_docx_path: str,
                      source_stats: Dict) -> QualityGateResult:
    """运行双层质量门。

    Args:
        segments: 段对象列表
        rebuilt_docx_path: 重建后 DOCX 路径
        source_stats: 原文统计信息 (含 endnote_cite_count, is_chinese, ref_section_start)

    Returns:
        QualityGateResult: {blocking_issues, review_issues, passed, summary}
    """
    result = QualityGateResult()

    print("\n[质量门] 开始双层质量门检查...")

    # --- 阻断级检查 ---
    print("  [阻断级] 检查 EndNote 域丢失...")
    rebuilt_stats = _count_field_elements(Path(rebuilt_docx_path))
    _check_endnote_field_loss(source_stats, rebuilt_stats, result)

    print("  [阻断级] 检查参考文献区文本未被改动...")
    _check_ref_section_unchanged(segments, result)

    print("  [阻断级] 检查引用 token 完整性...")
    _check_citation_tokens_preserved(segments, result)

    print("  [阻断级] 检查 translated_text 已填充...")
    _check_translated_text_filled(segments, result)

    print("  [阻断级] 检查引用占位符残留...")
    _check_citation_placeholder_residue(rebuilt_docx_path, result)

    print("  [阻断级] 检查多余闭括号...")
    _check_extra_closing_bracket(segments, result)

    print("  [阻断级] 检查格式标记残留...")
    _check_format_marker_residue(rebuilt_docx_path, result)

    print("  [阻断级] 检查缩写定义...")
    _check_abbreviation_defined(segments, result)

    print("  [阻断级] 检查参考文献前中文字符...")
    _check_excessive_chinese_before_refs(segments, source_stats, result)

    # --- 审阅级检查 ---
    print("  [审阅级] 检查斜体缺失...")
    _check_italic_missing(segments, result)

    print("  [审阅级] 检查图注子图引用...")
    _check_figure_subfigure_references(segments, result)

    print("  [审阅级] 检查格式细节...")
    _check_format_details(segments, result)

    print("  [审阅级] 检查模板句模式...")
    _check_template_phrases(segments, result)

    # 汇总
    result.summary = {
        "blocking_count": len(result.blocking_issues),
        "review_count": len(result.review_issues),
        "source_endnote_count": source_stats.get("endnote_cite_count", 0),
        "rebuilt_endnote_count": rebuilt_stats.get("endnote_cite_count", 0),
        "passed": result.passed,
    }

    if result.passed:
        print(f"\n  [质量门] 通过: {len(result.review_issues)} 条审阅意见")
    else:
        print(f"\n  [质量门] 未通过: {len(result.blocking_issues)} 条阻断问题, "
              f"{len(result.review_issues)} 条审阅意见")

    return result


def format_gate_report(result: QualityGateResult) -> str:
    """将质量门结果格式化为文本报告。"""
    lines = []
    lines.append("=" * 60)
    lines.append("质量门检查报告")
    lines.append("=" * 60)

    if result.passed:
        lines.append(f"\n状态: 通过 (阻断级检查全部通过)")
    else:
        lines.append(f"\n状态: 未通过 ({len(result.blocking_issues)} 条阻断问题)")

    if result.blocking_issues:
        lines.append("\n--- 阻断级问题 ---")
        for iss in result.blocking_issues:
            loc = f"段落 {iss.segment_id}" if iss.segment_id is not None else "全局"
            lines.append(f"  [{iss.check_name}] {loc}")
            lines.append(f"    {iss.description}")
            if iss.snippet:
                lines.append(f"    涉及: {iss.snippet[:80]}")
            if iss.suggestion:
                lines.append(f"    建议: {iss.suggestion}")

    if result.review_issues:
        lines.append(f"\n--- 审阅级意见 ({len(result.review_issues)} 条) ---")
        for iss in result.review_issues:
            loc = f"段落 {iss.segment_id}" if iss.segment_id is not None else "全局"
            lines.append(f"  [{iss.check_name}] {loc}")
            lines.append(f"    {iss.description}")
            if iss.suggestion:
                lines.append(f"    建议: {iss.suggestion}")

    lines.append("\n" + "=" * 60)
    return "\n".join(lines)
