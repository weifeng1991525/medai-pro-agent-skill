#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
manuscript_reviewer.py — 八维度审稿引擎 (规则+LLM混合)

维度1-4,6-7: 规则引擎 (正则/规则表/检查清单)
维度5,8: LLM辅助 (提示词模板，由Agent执行后解析结果)

输出: issues.json + problems.docx
"""

import os
import re
import json
from datetime import datetime
from typing import List, Dict, Tuple, Optional, Any
from docx import Document
from config import (REVIEW_DIMENSIONS, QUALITY, DOC_ANALYSIS, SCORING, OUTPUT,
                        SEVERITY_CN, SECTION_NAME_CN, DIMENSION_NAME_CN)
from docx_formatter import (add_formatted_heading, add_formatted_paragraph,
                             apply_doc_standard_format)




# ============================================================================
# 报告中文化辅助函数
# ============================================================================
def _translate_location(loc: str) -> str:
    """将 location 字符串中的英文章节名翻译为中文"""
    if not loc:
        return loc
    # 按长度降序替换，避免短 key 误匹配（如 "Table" 先于 "Table 1"）
    for en in sorted(SECTION_NAME_CN.keys(), key=len, reverse=True):
        if en in loc:
            loc = loc.replace(en, SECTION_NAME_CN[en])
    return loc


def _dim_cn(code: str) -> str:
    """维度代码→中文名"""
    return DIMENSION_NAME_CN.get(code, code)


def _sev_cn(sev: str) -> str:
    """严重度→中文"""
    return SEVERITY_CN.get(sev, sev)

# ============================================================================
# 问题数据类
# ============================================================================

class ReviewIssue:
    """单个审稿问题"""
    def __init__(self, dimension: str, severity: str, location: str,
                 issue_type: str, description: str, suggestion: str,
                 para_index: int = -1, original_text: str = "",
                 auto_fixable: bool = False, old_text: str = "",
                 new_text: str = "", is_false_positive: bool = False,
                 issue_subtype: str = ""):
        self.dimension = dimension
        self.severity = severity          # fatal / medium / minor
        self.location = location          # 章节-段落-"原文关键句"
        self.issue_type = issue_type      # 问题类型
        self.description = description    # 具体问题
        self.suggestion = suggestion      # 修改建议
        self.para_index = para_index
        self.original_text = original_text
        self.auto_fixable = auto_fixable  # 是否可自动修改
        self.old_text = old_text          # 自动修改的原文片段
        self.new_text = new_text          # 自动修改的新文片段
        self.is_false_positive = is_false_positive  # 是否为误报
        self.issue_subtype = issue_subtype  # 子类型（如 needs_definition / context_inferable）

    def to_dict(self) -> Dict[str, Any]:
        return {
            "dimension": self.dimension,
            "severity": self.severity,
            "location": self.location,
            "issue_type": self.issue_type,
            "description": self.description,
            "suggestion": self.suggestion,
            "para_index": self.para_index,
            "original_text": self.original_text,
            "auto_fixable": self.auto_fixable,
            "old_text": self.old_text,
            "new_text": self.new_text,
            "is_false_positive": self.is_false_positive,
            "issue_subtype": self.issue_subtype,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ReviewIssue":
        return cls(
            dimension=data.get("dimension", ""),
            severity=data.get("severity", "medium"),
            location=data.get("location", ""),
            issue_type=data.get("issue_type", ""),
            description=data.get("description", ""),
            suggestion=data.get("suggestion", ""),
            para_index=data.get("para_index", -1),
            original_text=data.get("original_text", ""),
            auto_fixable=data.get("auto_fixable", False),
            old_text=data.get("old_text", ""),
            new_text=data.get("new_text", ""),
            is_false_positive=data.get("is_false_positive", False),
        )


# ============================================================================
# 文档结构分析
# ============================================================================

def _get_superscript_runs_text(para) -> List[str]:
    """提取段落中所有上标 run 的文本（vertAlign=superscript）。

    python-docx 的 para.text 虽然包含上标 run 文本，但无法区分哪些数字
    是上标引用、哪些是普通正文数字。本函数直接遍历 run 的 rPr/vertAlign
    来精确定位上标内容。
    """
    sups = []
    W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    for r in para.runs:
        rpr = r._element.find(f"{W}rPr")
        if rpr is None:
            continue
        va = rpr.find(f"{W}vertAlign")
        if va is None or va.get(f"{W}val") != "superscript":
            continue
        txt = (r.text or "").strip()
        if txt:
            sups.append(txt)
    return sups


_SUPERSCRIPT_REF_PAT = re.compile(r'^\d+(?:\s*[,，]\s*\d+)*(?:\s*[-–]\s*\d+)?$')
# 上标引用号上限：超过此值视为非引用（如基金年份 2023/2025、大数字编号），
# 避免把年份上标误识别为参考文献引用号。
_SUPERSCRIPT_REF_MAX = 200


def _parse_superscript_refs(sup_text: str) -> List[int]:
    """将单个上标文本解析为引用号列表。

    仅接受纯数字（可含逗号/范围）的上标，排除公式上标如 '−ΔΔCt'、'a,b' 等。
    超过 _SUPERSCRIPT_REF_MAX 的数字视为非引用（如基金年份），予以排除。
    返回解析出的引用号列表；若非合法引用格式则返回空列表。
    """
    if not _SUPERSCRIPT_REF_PAT.match(sup_text):
        return []
    refs = []
    for part in re.split(r'[,，]', sup_text):
        part = part.strip()
        if not part:
            continue
        if '-' in part or '–' in part:
            bounds = re.split(r'[-–]', part)
            try:
                lo, hi = int(bounds[0]), int(bounds[1])
                if lo > _SUPERSCRIPT_REF_MAX:
                    continue
                hi = min(hi, _SUPERSCRIPT_REF_MAX)
                for n in range(lo, hi + 1):
                    refs.append(n)
            except ValueError:
                pass
        else:
            try:
                n = int(part)
                if n <= _SUPERSCRIPT_REF_MAX:
                    refs.append(n)
            except ValueError:
                pass
    return refs


def analyze_document_structure(doc_path: str) -> Dict[str, Any]:
    """分析文档结构，提取段落、章节、引用等信息"""
    doc = Document(doc_path)
    paragraphs_info = []
    ref_section_start = -1
    inline_refs = {}
    ref_entries = {}

    ref_kws = DOC_ANALYSIS["ref_section_keywords"]
    inline_pat = re.compile(DOC_ANALYSIS["inline_ref_pattern"])
    entry_pat = re.compile(DOC_ANALYSIS["ref_entry_pattern"])
    superscript_ref_enabled = DOC_ANALYSIS.get("superscript_ref_enabled", True)

    for i, para in enumerate(doc.paragraphs):
        text = para.text.strip()
        style = para.style.name if para.style else ""

        # 检测参考文献段落起始
        if ref_section_start == -1:
            for kw in ref_kws:
                if text == kw or text.startswith(kw):
                    ref_section_start = i
                    break

        # 提取正文引用标记（跳过参考文献章节，避免年份被误识别为引用编号）
        refs_in_para = []
        is_in_ref_section = (ref_section_start != -1 and i >= ref_section_start)
        if not is_in_ref_section:
            # (a) 方括号/圆括号引用 [N] / (N)
            for m in inline_pat.finditer(text):
                raw = m.group(1)
                for part in re.split(r'[,，]', raw):
                    part = part.strip()
                    if '-' in part or '–' in part:
                        bounds = re.split(r'[-–]', part)
                        try:
                            for n in range(int(bounds[0]), int(bounds[1]) + 1):
                                refs_in_para.append(n)
                        except ValueError:
                            pass
                    else:
                        try:
                            refs_in_para.append(int(part))
                        except ValueError:
                            pass
            # (b) 上标数字引用（EndNote/Word 引用域常见样式）
            # 跳过 Front Matter（作者署名上标为单位编号，非引用）；
            # 章节映射在下方构建，此处先用粗略规则：作者列表区通常在文档最前
            # 且含人名。精确过滤交给 check_references 依据 ref_entries 范围判断。
            if superscript_ref_enabled:
                for sup_text in _get_superscript_runs_text(para):
                    refs_in_para.extend(_parse_superscript_refs(sup_text))
        if refs_in_para:
            inline_refs[i] = refs_in_para

        # 参考文献条目
        m_entry = entry_pat.match(text)
        if m_entry and ref_section_start != -1:
            ref_num = int(m_entry.group(1))
            ref_entries[ref_num] = i

        paragraphs_info.append({
            "index": i,
            "text": text,
            "style": style,
            "is_ref_section": (ref_section_start != -1 and i >= ref_section_start),
        })

    # 检测文档语言
    full_text = " ".join(p["text"] for p in paragraphs_info if p["text"])
    is_chinese = _detect_chinese(full_text)

    # 识别章节结构
    section_map = _build_section_map(paragraphs_info)

    # 扫描表格单元格段落，纳入 paragraphs_info
    body_para_count = len(doc.paragraphs)
    table_count = len(doc.tables)
    for t_idx, table in enumerate(doc.tables):
        for r_idx, row in enumerate(table.rows):
            for c_idx, cell in enumerate(row.cells):
                for para in cell.paragraphs:
                    text = para.text.strip()
                    if not text:
                        continue
                    paragraphs_info.append({
                        "index": body_para_count,
                        "text": text,
                        "style": para.style.name if para.style else "",
                        "is_ref_section": False,
                        "is_table_cell": True,
                        "table_index": t_idx,
                        "row_index": r_idx,
                        "col_index": c_idx,
                    })
                    body_para_count += 1

    # 检测文档类型（基金申请书 vs 论文稿件）
    doc_type = _detect_doc_type(paragraphs_info)

    return {
        "paragraphs": paragraphs_info,
        "ref_section_start": ref_section_start,
        "inline_refs": inline_refs,
        "ref_entries": ref_entries,
        "total_paragraphs": body_para_count,
        "body_paragraphs": len(doc.paragraphs),
        "table_count": table_count,
        "is_chinese": is_chinese,
        "section_map": section_map,
        "doc_type": doc_type,
    }


def _detect_chinese(text: str) -> bool:
    """检测文本是否主要为中文"""
    cn_chars = len(re.findall(r'[\u4e00-\u9fff]', text))
    en_chars = len(re.findall(r'[a-zA-Z]', text))
    if cn_chars + en_chars == 0:
        return False
    return cn_chars > en_chars


def _detect_doc_type(paragraphs_info: List[Dict]) -> str:
    """检测文档类型：基金申请书 vs 论文稿件。

    基于关键词匹配：统计 grant_keywords 和 manuscript_keywords 的命中数，
    返回 "grant" / "manuscript" / "unknown"。
    """
    from config import DOC_TYPE_DETECTION
    grant_kws = DOC_TYPE_DETECTION.get("grant_keywords", [])
    manuscript_kws = DOC_TYPE_DETECTION.get("manuscript_keywords", [])

    full_text = " ".join(p["text"] for p in paragraphs_info if p["text"])

    grant_hits = sum(1 for kw in grant_kws if kw in full_text)
    manuscript_hits = sum(1 for kw in manuscript_kws if kw in full_text)

    if grant_hits >= 3 and grant_hits > manuscript_hits:
        return "grant"
    if manuscript_hits >= 3 and manuscript_hits > grant_hits:
        return "manuscript"
    return "unknown"


def _build_section_map(paragraphs_info: List[Dict]) -> Dict[int, str]:
    """构建段落→章节映射"""
    section_map = {}
    current_section = "Front Matter"
    section_patterns = [
        ("Abstract", [r'^abstract$', r'^摘要$']),
        ("Keywords", [r'^keywords?', r'^关键词']),
        ("Introduction", [r'^1\.?\s*introduction', r'^引言$', r'^前言$']),
        ("Materials and Methods", [r'^2\.?\s*(?:materials?\s+and\s+)?methods?',
                                    r'^材料与方法', r'^方法$']),
        ("Results", [r'^3\.?\s*results?', r'^结果$']),
        ("Discussion", [r'^4\.?\s*discussion', r'^讨论$']),
        ("Conclusion", [r'^5\.?\s*conclusions?', r'^结论$']),
        ("References", [r'^references?$', r'^参考文献$']),
        ("Figure Legends", [r'^figure\s+legend', r'^图注$']),
    ]
    for pi, pinfo in enumerate(paragraphs_info):
        text = pinfo["text"].strip()
        detected = False
        for sec_name, patterns in section_patterns:
            for pat in patterns:
                if re.search(pat, text, re.IGNORECASE):
                    current_section = sec_name
                    detected = True
                    break
            if detected:
                break
        section_map[pi] = current_section
    return section_map


# ============================================================================
# 维度1: 描述性规范 (规则引擎)
# ============================================================================

def check_descriptive_norms(paragraphs_info: List[Dict],
                             section_map: Dict[int, str],
                             is_chinese: bool) -> List[ReviewIssue]:
    """检查描述性规范问题"""
    issues = []

    # 错别字/重复字
    duplicate_patterns = [
        ("的的", "重复'的'字"), ("了了", "重复'了'字"),
        ("是是", "重复'是'字"), ("在在", "重复'在'字"),
        ("和和", "重复'和'字"), ("了的了", "重复'了'"),
    ]

    # 标点规范
    mixed_punct_cn = re.compile(r'[\u4e00-\u9fff][,.][\u4e00-\u9fff]')
    mixed_punct_en = re.compile(r'[a-zA-Z][，。、；：！？][a-zA-Z]')

    # 图表编号连续性
    fig_nums = []
    table_nums = []
    fig_pat = re.compile(r'(?:Figure|Fig\.?|图)\s*(\d+)', re.IGNORECASE)
    table_pat = re.compile(r'(?:Table|Tab\.?|表)\s*(\d+)', re.IGNORECASE)

    # 斜体规范：基因名应为斜体（检测常见基因名格式）
    gene_name_pat = re.compile(r'\b([A-Z][A-Z0-9]{1,10})\b')

    # 数字与百分号
    percent_pat = re.compile(r'(\d)\s+％|(\d)％')
    space_percent = re.compile(r'(\d)\s+%')

    # SI单位检查 (pattern, description, replacement_map)
    si_issues = [
        (r'(\d+)\s*uL\b', 'uL→μL (微升)', 'uL', 'μL'),
        (r'(\d+)\s*ug\b', 'ug→μg (微克)', 'ug', 'μg'),
        (r'(\d+)\s*um\b', 'um→μm (微米)', 'um', 'μm'),
        (r'(\d+)\s*uM\b', 'uM→μM (微摩尔)', 'uM', 'μM'),
    ]

    for pi, pinfo in enumerate(paragraphs_info):
        text = pinfo["text"]
        if not text.strip():
            continue
        section = section_map.get(pi, "Unknown")

        # 重复字
        for pattern, desc in duplicate_patterns:
            if pattern in text:
                issues.append(ReviewIssue(
                    dimension="1_descriptive", severity="minor",
                    location=f'{section}-段落{pi+1}-"{_snippet(text, pattern)}"',
                    issue_type="错别字/重复字",
                    description=desc,
                    suggestion=f"删除重复字'{pattern}'",
                    para_index=pi, original_text=pattern,
                    auto_fixable=True, old_text=pattern,
                    new_text=pattern[0],
                ))

        # 中英文标点混用
        if is_chinese:
            for m in mixed_punct_cn.finditer(text):
                snippet = m.group(0)
                issues.append(ReviewIssue(
                    dimension="1_descriptive", severity="minor",
                    location=f'{section}-段落{pi+1}-"{snippet}"',
                    issue_type="标点混用",
                    description="中文语境中使用了英文标点",
                    suggestion="统一使用中文标点",
                    para_index=pi, original_text=snippet,
                ))
        else:
            for m in mixed_punct_en.finditer(text):
                snippet = m.group(0)
                issues.append(ReviewIssue(
                    dimension="1_descriptive", severity="minor",
                    location=f'{section}-段落{pi+1}-"{snippet}"',
                    issue_type="标点混用",
                    description="英文语境中使用了中文标点",
                    suggestion="统一使用英文标点",
                    para_index=pi, original_text=snippet,
                ))

        # 图表编号收集
        for m in fig_pat.finditer(text):
            fig_nums.append(int(m.group(1)))
        for m in table_pat.finditer(text):
            table_nums.append(int(m.group(1)))

        # SI单位问题
        for pat, desc, old_unit, new_unit in si_issues:
            for m in re.finditer(pat, text):
                issues.append(ReviewIssue(
                    dimension="1_descriptive", severity="medium",
                    location=f'{section}-段落{pi+1}-"{m.group(0)}"',
                    issue_type="单位规范",
                    description=desc,
                    suggestion=f"将{old_unit}替换为{new_unit}",
                    para_index=pi, original_text=m.group(0),
                    auto_fixable=True, old_text=old_unit,
                    new_text=new_unit,
                ))

        # 数字与百分号间距
        for m in space_percent.finditer(text):
            issues.append(ReviewIssue(
                dimension="1_descriptive", severity="minor",
                location=f'{section}-段落{pi+1}-"{m.group(0)}"',
                issue_type="数字百分号格式",
                description="数字与%之间不应有空格",
                suggestion="删除数字与%之间的空格",
                para_index=pi, original_text=m.group(0),
                auto_fixable=True, old_text=m.group(0),
                new_text=m.group(1) + "%",
            ))

    # 图表编号连续性检查
    for nums, label in [(sorted(set(fig_nums)), "Figure"), (sorted(set(table_nums)), "Table")]:
        if len(nums) > 1:
            for j in range(1, len(nums)):
                if nums[j] - nums[j-1] > 1:
                    issues.append(ReviewIssue(
                        dimension="1_descriptive", severity="medium",
                        location=f'{label}编号',
                        issue_type="编号连续性",
                        description=f"{label}编号不连续：{label} {nums[j-1]}后跳至{label} {nums[j]}",
                        suggestion=f"检查是否有遗漏的{label}",
                    ))

    return issues


# ============================================================================
# 维度2: 术语与缩写 (规则引擎)
# ============================================================================

def check_terminology(paragraphs_info: List[Dict],
                       section_map: Dict[int, str],
                       is_chinese: bool) -> List[ReviewIssue]:
    """检查术语与缩写问题"""
    issues = []

    # 缩写检测模式
    abbrev_pat = re.compile(r'\b([A-Z]{2,})\b')
    # 首次定义模式: Full Name (ABBREVIATION) — 限制全称最多6个词，且首字母须与缩写匹配
    define_pat = re.compile(r'([A-Za-z][a-z]+(?:\s+[A-Za-z][a-z]+){0,5})\s*[\(（]\s*([A-Z]{2,})\s*[\)）]')
    define_pat2 = re.compile(r'([A-Za-z][a-z]+(?:\s+[A-Za-z][a-z]+){0,5})\s*,\s*([A-Z]{2,})\s*[,;.]')

    # 常见应斜体的基因/蛋白名
    gene_abbrevs = set()  # 动态收集

    # 第一遍：收集所有缩写定义
    abbrev_defs = {}  # ABBR → (full_name, first_para_index)
    abbrev_usage = {}  # ABBR → [para_indices]

    for pi, pinfo in enumerate(paragraphs_info):
        text = pinfo["text"]
        if not text.strip():
            continue

        # 跳过参考文献章节（作者姓名首字母不是缩写）
        if pinfo.get("is_ref_section", False):
            continue

        # 检测缩写定义
        for m in define_pat.finditer(text):
            full_name, abbrev = m.group(1).strip(), m.group(2).strip()
            # 验证全称首字母与缩写匹配（减少误报）
            initials = ''.join(w[0].upper() for w in full_name.split() if w and w[0].isalpha())
            if not initials or initials != abbrev:
                continue  # 全称首字母不匹配缩写，跳过（非真正的定义）
            if abbrev not in abbrev_defs:
                abbrev_defs[abbrev] = (full_name, pi)
            elif abbrev_defs[abbrev][0].lower() != full_name.lower():
                # 同一缩写有不同定义
                issues.append(ReviewIssue(
                    dimension="2_terminology", severity="fatal",
                    location=f'{section_map.get(pi, "Unknown")}-段落{pi+1}-"{abbrev}"',
                    issue_type="缩写重复定义",
                    description=f"缩写{abbrev}已有定义'{abbrev_defs[abbrev][0]}'(段落{abbrev_defs[abbrev][1]+1})，此处定义为'{full_name}'",
                    suggestion="统一缩写定义，首次出现后一致使用缩写",
                    para_index=pi, original_text=m.group(0),
                ))

        for m in define_pat2.finditer(text):
            full_name, abbrev = m.group(1).strip(), m.group(2).strip()
            initials = ''.join(w[0].upper() for w in full_name.split() if w and w[0].isalpha())
            if initials and initials == abbrev and abbrev not in abbrev_defs:
                abbrev_defs[abbrev] = (full_name, pi)

        # 收集缩写使用
        for m in abbrev_pat.finditer(text):
            abbrev = m.group(1)
            if len(abbrev) >= 2 and abbrev.isupper():
                abbrev_usage.setdefault(abbrev, []).append(pi)

    # 第二遍：检查缩写是否首次出现时定义
    common_abbrevs = {
        # 通用科学缩写
        "DNA", "RNA", "mRNA", "siRNA", "miRNA", "circRNA", "lncRNA", "piRNA",
        "PCR", "RT", "qPCR", "RT-qPCR",
        "SDS", "PAGE", "SDS-PAGE",
        "PBS", "DMSO", "EDTA", "HEPES", "EGTA", "TRIS",
        "SD", "SE", "SEM", "CI", "OR", "HR", "RR",
        "ELISA", "IHC", "IF", "WB", "IP", "Co-IP",
        "FBS", "DMEM", "RPMI", "DEPC", "ECL", "HRP",
        "FITC", "DAPI", "PI", "DAB", "BCA", "PVDF",
        "NC", "CCK",
        "ANOVA", "ROC", "AUC", "IQR",
        # 常用试剂/缓冲液
        "BSA", "RIPA", "GAPDH", "TBS", "TBST", "HEPES",
        # 癌症缩写
        "NPC", "NSCLC", "HCC", "GBM", "CRC", "SCLC",
        "TNM", "AJCC", "WHO", "IARC",
        # 国家/地区
        "USA", "UK", "CA", "NY", "TX",
        # 出版物/数据库
        "PMID", "DOI", "URL",
        # 动物品系
        "NOD", "SCID", "BALB",
        # 报告规范
        "IRB", "CONSORT", "STROBE", "PRISMA", "ARRIVE", "MIQE",
        # 定性研究报告规范
        "COREQ", "SRQR", "ENTREQ", "JBI", "CASP", "SPIDER",
        # 临床指标
        "ICU", "OS", "PFS", "DFS", "RFS",
        # 信号通路/蛋白
        "CAMK1D", "MCU", "MICU1", "MICU2", "MICU",
        "ORF", "IRES", "UTR",
        "CD44", "CD133", "CD24", "CD29",
        "FLAG", "HA", "GFP", "RFP",
        "GST", "Myc",
        "IgG", "IgA", "IgM",
        "HE", "H&E",
        # 软件
        "SPSS",
        # 数据库
        "NCBI", "GEO", "TCGA",
        "KEGG", "GO", "GSEA",
        # 统计
        "FDR", "BH", "FC",
        # 实验操作
        "KO", "KD", "OE", "WT", "MUT",
        "CHX", "MG132",
        # 分子生物学术语
        "MMP", "TIMP",
        "EMT", "MET",
        "CSC",
        "ALDH",
        # 化合物/试剂
        "MTT", "MTS",
        # 常见英文缩写
        "VS", "CF", "FIG", "SUPP",
        "NS",
        # 基因/蛋白常见缩写
        "TP53", "BRCA", "EGFR", "KRAS", "PIK3CA",
        "AKT", "ERK", "JNK", "MAPK", "mTOR",
        "VEGF", "FGF", "EGF", "TGF", "PDGF",
        "IL1", "IL6", "IL10", "TNF", "IFN",
        "NF", "AP", "STAT",
        "PI3K",
        "Wnt", "Notch",
        "BMP", "SMAD",
        "HIF",
        "PD1", "PDL1", "CTLA4",
        "CAR", "TCR",
        "MHC", "HLA",
        "NK",
        "ECM",
        "EBV", "HPV", "HBV",
        "CMV", "HIV",
        # 更多常见缩写
        "ATP", "ADP", "AMP", "GTP", "GDP", "GMP",
        "NAD", "NADH", "NADP", "NADPH",
        "FAD", "FMN",
        "CoA", "CoQ",
        "cAMP", "cGMP",
        "PKA", "PKC", "PKB",
        "PLC", "PLD",
        "DAG", "IP3",
        "NO", "CO", "H2S",
        "ROS", "RNS",
        "SOD", "CAT", "GPX", "GR",
        "GSH", "GSSG",
        "NRF2", "KEAP1",
        # 常见单位缩写
        "KV", "MV", "UV",
        "KDA", "MDA",
        "RPM",
        "G", "KG", "MG", "NG", "PG",
        "ML", "DL", "NL",
        "MM", "CM", "DM", "M", "KM",
        "MS", "US", "NS", "PS", "FS",
        "HZ", "KHZ", "MHZ", "GHZ",
        "PA", "KPA", "MPA", "GPA",
        "V", "MV", "KV",
        "A", "MA", "UA",
        "W", "MW", "KW",
        "J", "KJ", "MJ",
        "CAL", "KCAL",
        "PH",
        "CPM", "DPM",
        "OD", "AU",
        "RFU", "LU",
        # 更多
        "CTRL", "EXP", "REP",
        "MAX", "MIN", "AVG",
        "STD", "VAR",
        "MED",
        "TTEST",
        "CHISQ",
        "CORR", "REG",
        "PCA", "PCOA",
        "UMAP", "TSNE",
        "DEG", "DEA",
        "GSEA", "ORA",
        "WGCNA",
        "PPI",
        "TF", "TFBS",
        "CHIP", "ATAC",
        "BS", "WGBS",
        "SNP", "INDEL", "SV", "CNV",
        "WES", "WGS",
        "SEQ",
        # 新增：常见生物医学缩写
        "IMRT", "EMRE", "CEA", "LASSO", "DCA",
        "APC", "FRET", "TEM", "CREB", "YAP", "AMPK",
        "IVIS", "SPF", "LLC", "STM", "SNL", "SHC", "SFM",
        "MEM", "BD", "AM",
        "JCI", "JC", "PARP",
        "VCA",
        # 常见缩写（补充）
        "AFP", "PSA", "CA125",
        "MRI", "CT", "PET",
        "EEG", "ECG",
        "BP",
        "WBC", "RBC", "PLT",
        "ALT", "AST", "ALP",
        "BUN",
        "TP", "ALB", "GLB",
        "GLU",
        "LDL", "HDL", "TG",
        "PT", "APTT", "INR",
        "ESR", "CRP",
        "IGF", "GH", "TSH",
        "LH", "FSH",
        "ACTH",
        "PTH",
        "Na", "K", "Cl",
        "SNP", "CNV",
        "CRISPR",
        "PFA",
        "DAPI",
        "TUNEL",
        "EdU", "BrdU", "Ki67",
        "MMP2", "MMP9",
        "CXCL", "CCL",
        "SDF1", "CXCR4",
        "Treg",
        "Th1", "Th2", "Th17",
        "NOD", "SCID",
        "BALB",
        "C57BL",
        "F12",
        "CCK8",
        "IC50", "EC50",
        "FC",
        "FACS",
        "MACS",
        "SC",
        "IP",
        "CHIP",
        "RIP",
        "CLIP",
        "HIC",
        "ATAC",
        "CUTRUN", "CUTTAG",
        "PLACSEQ", "CHIASEQ",
        "HI",
        "CAPSEQ",
        "GROSEQ",
        "PROSEQ",
        "RIBOSEQ",
        "CLIPSEQ",
    }

    # 罗马数字（I, II, III, IV等）不是缩写
    roman_numerals = {"I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X",
                      "XI", "XII", "XIII", "XIV", "XV", "XVI", "XVII", "XVIII",
                      "XIX", "XX"}

    # 供应商/公司缩写模式（2-4字母，出现在试剂描述中）
    supplier_abbrevs = {"ZSGB", "ZLI", "BIO", "TCS", "XPN", "HY", "KN", "HFK",
                        "ABG", "SBC", "CST", "SCB", "ABM", "GFC", "BBI", "MDB",
                        "PBL", "SHP", "JCB", "KGI", "BML", "ALEX", "ENZO",
                        "ABCAM", "SIGMA", "ALDRICH", "CALBIOCHEM"}

    # EndNote / Word 域代码关键词（不是缩写，不应触发缩写检测）
    endnote_keywords = {"ADDIN", "EN", "CITE", "DATA", "CITE.DATA", "EN.CITE",
                        "HYPERLINK", "REF", "SEQ", "TOC", "PAGEREF", "NOTEREF",
                        "XE", "TC", "STYLEREF", "SYMBOL", "EQ", "DATE", "TIME",
                        "USERNAME", "USERINITIALS", "USERADDRESS"}

    # 文献数据库缩写（非科学缩写，不需定义）
    database_abbrevs = {"SCI", "EI", "ISTP", "CSSCI", "CSCD", "SCIE", "SSCI",
                        "A&HCI", "CCR", "JCR", "CAS", "SCOPUS"}

    # 上下文可推断的常见缩写（广为人知，不需定义）
    well_known_abbrevs = {"PH", "ROS", "RNS", "NO", "CO", "DNA", "RNA",
                          "ATP", "ADP", "AMP", "GTP", "GDP", "GMP",
                          "NAD", "NADH", "NADP", "NADPH",
                          "GSH", "GSSG",
                          "CO2", "O2", "H2O2", "H2O",
                          "UV", "IR", "BMI",
                          "WBC", "RBC", "PLT",
                          "HE", "HR", "RR", "SD", "SE", "SEM",
                          "VS", "FIG", "SUPP", "NS"}

    for abbrev, para_indices in abbrev_usage.items():
        if abbrev in common_abbrevs:
            continue
        if abbrev in abbrev_defs:
            continue
        if abbrev in roman_numerals:
            continue
        if abbrev in supplier_abbrevs:
            continue
        if abbrev in endnote_keywords:
            continue
        # 文献数据库缩写（SCI/EI/CSSCI等）非科学缩写，不需定义
        if abbrev in database_abbrevs:
            continue
        # 上下文可推断的常见缩写（DNA/RNA/ATP等）广为人知，不需定义
        if abbrev in well_known_abbrevs:
            continue
        # 仅出现1次的2字母缩写很可能是误报（如随机大写），跳过
        if len(abbrev) == 2 and len(para_indices) <= 1:
            continue
        # 超长缩写（>8字母）通常不是真正的缩写
        if len(abbrev) > 8:
            continue
        # 缩写使用但未定义 — 区分 needs_definition vs context_inferable
        first_use = min(para_indices)
        use_count = len(para_indices)
        if use_count >= 2:
            # 多次使用的缩写更需要定义，因为读者会反复遇到
            issue_subtype = "needs_definition"
            severity = "medium"
            desc = f"缩写{abbrev}出现{use_count}次但首次出现时未给出全称定义"
        else:
            # 仅出现1次且>2字母的缩写，读者可从上下文推断
            issue_subtype = "context_inferable"
            severity = "low"
            desc = f"缩写{abbrev}仅出现1次，建议在首次使用处给出全称定义"
        issues.append(ReviewIssue(
            dimension="2_terminology", severity=severity,
            location=f'{section_map.get(first_use, "Unknown")}-段落{first_use+1}-"{abbrev}"',
            issue_type="缩写未定义",
            issue_subtype=issue_subtype,
            description=desc,
            suggestion=f"在{abbrev}首次出现处添加全称定义，格式：Full Name ({abbrev})",
            para_index=first_use, original_text=abbrev,
        ))

    return issues


# ============================================================================
# 维度3: 专业性与方法学 (规则引擎)
# ============================================================================

def check_methodology(paragraphs_info: List[Dict],
                       section_map: Dict[int, str],
                       is_chinese: bool) -> List[ReviewIssue]:
    """检查专业性与方法学问题"""
    issues = []

    # 试剂/试剂盒货号检测模式
    catalog_pat = re.compile(r'(?:catalog|cat|Cat|CAT|lot|Lot|LOT)[\s#:.\-]*(\w{3,}[\w\-]*)')
    # 常见试剂供应商关键词
    supplier_keywords = [
        "Sigma", "Invitrogen", "Thermo", "Abcam", "Cell Signaling",
        "CST", "Santa Cruz", "Proteintech", "Beyotime", "Dojindo",
        "BD", "Bio-Rad", "GE", "Roche", "Merck", "Millipore",
        "R&D Systems", "PeproTech", "Sino Biological", "CST",
        "Jackson", "Vector", "Dako", "Novus", "Origene",
        "CST", "Affinity", "Wanlei", "Boster", "ABclonal",
        "Servicebio", "Bioss", "Zsgb-Bio", "ZSGB-BIO",
    ]

    # 细胞系检测
    cell_line_pat = re.compile(r'\b([A-Z][A-Za-z0-9\-]+(?:cells?|cell line)?)\b')

    # 抗体检测
    antibody_pat = re.compile(r'anti[\-\s]([A-Za-z0-9]+)', re.IGNORECASE)

    # 动物品系检测
    animal_pat = re.compile(r'(?:nude\s+mouse|mice|rat|BALB/c|C57BL|NOD/SCID|Sprague[\-\s]Dawley|SD\s+rat)', re.IGNORECASE)

    # n值检测
    n_value_pat = re.compile(r'\bn\s*=\s*(\d+)', re.IGNORECASE)

    # 浓度/温度/时间参数检测
    concentration_pat = re.compile(r'(\d+(?:\.\d+)?)\s*(?:mg/mL|μg/mL|ng/mL|pg/mL|μM|mM|M|μmol/L|mmol/L|mol/L|μg/L|mg/L|g/L|nM|pM|fM|%|U/mL|IU/mL)')
    temperature_pat = re.compile(r'(\d+(?:\.\d+)?)\s*°C')
    time_pat = re.compile(r'(\d+(?:\.\d+)?)\s*(?:h|hr|hours|min|minutes|sec|seconds|d|days|wk|weeks|mo|months)')

    # 检查方法部分是否有试剂货号
    methods_paras = [p for p in paragraphs_info
                     if section_map.get(p["index"], "") == "Materials and Methods"
                     and p["text"].strip()]

    for pi, pinfo in enumerate(methods_paras):
        text = pinfo["text"]
        para_idx = pinfo["index"]

        # 检测提及供应商但缺少货号
        for supplier in supplier_keywords:
            if supplier in text:
                # 检查附近是否有货号
                if not catalog_pat.search(text):
                    issues.append(ReviewIssue(
                        dimension="3_methodology", severity="medium",
                        location=f'Materials and Methods-段落{para_idx+1}-"{_snippet(text, supplier)}"',
                        issue_type="试剂货号缺失",
                        description=f"提及供应商{supplier}但未提供货号/catalog number",
                        suggestion=f"补充{supplier}产品的catalog number",
                        para_index=para_idx, original_text=supplier,
                    ))
                break  # 每段只报一次

    # 检查动物实验是否有伦理声明
    has_animal = any(animal_pat.search(p["text"]) for p in paragraphs_info if p["text"])
    has_ethics = any("ethics" in p["text"].lower() or "伦理" in p["text"]
                     for p in paragraphs_info if p["text"])
    if has_animal and not has_ethics:
        issues.append(ReviewIssue(
            dimension="3_methodology", severity="fatal",
            location="Materials and Methods",
            issue_type="伦理声明缺失",
            description="涉及动物实验但未提及伦理审批",
            suggestion="补充动物实验伦理审批信息（审批机构、批号）",
        ))

    # 检查是否有n值
    results_paras = [p for p in paragraphs_info
                     if section_map.get(p["index"], "") == "Results"
                     and p["text"].strip()]
    for pinfo in results_paras:
        text = pinfo["text"]
        # 检查有实验描述但无n值
        if ("experiment" in text.lower() or "assay" in text.lower() or
            "test" in text.lower()) and not n_value_pat.search(text):
            # 不强制每段都有n值，仅标记
            pass

    return issues


# ============================================================================
# 维度4: 统计学规范 (规则引擎)
# ============================================================================

def check_statistics(paragraphs_info: List[Dict],
                     section_map: Dict[int, str],
                     is_chinese: bool) -> List[ReviewIssue]:
    """检查统计学规范问题"""
    issues = []

    # 统计方法检测
    stat_methods = [
        "t-test", "t test", "Student's t", "ANOVA", "chi-square",
        "Mann-Whitney", "Kruskal-Wallis", "Wilcoxon", "Fisher",
        "log-rank", "Kaplan-Meier", "Cox regression", "Cox proportional",
        "Pearson", "Spearman", "Kendall",
        "unpaired t", "paired t", "two-tailed", "one-tailed",
        "Bonferroni", "Tukey", "Dunnett", "Scheffe",
        "FDR", "Benjamini", "Holm", "Holm-Sidak",
        "mean ± SD", "mean ± SEM", "median", "IQR",
        "p < 0.05", "p < 0.01", "p < 0.001",
        "confidence interval", "CI",
        "GraphPad Prism", "SPSS", "R version",
    ]

    # 检查是否有统计方法段落
    has_stat_section = False
    stat_para_idx = -1
    for pi, pinfo in enumerate(paragraphs_info):
        text = pinfo["text"].lower()
        if ("statistical analysis" in text or "统计学分析" in text or
            "statistical methods" in text or "统计方法" in text):
            has_stat_section = True
            stat_para_idx = pi
            break

    if not has_stat_section:
        # 检查正文中是否使用了统计方法
        full_text = " ".join(p["text"] for p in paragraphs_info if p["text"])
        full_text_lower = full_text.lower()

        # 识别定性研究：若明确声明无推断统计检验，则跳过统计段落检查
        is_qualitative = (
            ("qualitative" in full_text_lower or "narrative inquiry" in full_text_lower
             or "thematic analysis" in full_text_lower or "phenomenolog" in full_text_lower
             or "grounded theory" in full_text_lower or "ethnograph" in full_text_lower
             or "定性研究" in full_text or "质性研究" in full_text)
            and ("no inferential" in full_text_lower or "no statistical" in full_text_lower
                 or "non-statistical" in full_text_lower or "descriptive statistics" in full_text_lower
                 or "无推断统计" in full_text or "不使用统计" in full_text
                 or "no inferential statistical tests" in full_text_lower)
        )
        if not is_qualitative:
            if any(m.lower() in full_text_lower for m in stat_methods[:10]):
                issues.append(ReviewIssue(
                    dimension="4_statistics", severity="fatal",
                    location="全文",
                    issue_type="统计方法段落缺失",
                    description="文中使用了统计检验但缺少专门的统计分析段落",
                    suggestion="添加Statistical Analysis段落，说明所有统计方法、软件版本及显著性阈值",
                ))

    # 检查统计方法段落的完整性
    if has_stat_section and stat_para_idx >= 0:
        # 统计标题段可能只是"Statistical Analysis"标题，实际内容在后续段。
        # 合并统计标题段及其后续段（直到遇到下一个章节标题或最多5段），
        # 避免把标题段误判为缺少软件/阈值。
        stat_text = paragraphs_info[stat_para_idx]["text"]
        next_section_kws = ["results", "结果", "discussion", "讨论",
                            "conclusion", "结论", "references", "参考文献",
                            "figure legends", "图注"]
        for j in range(stat_para_idx + 1, min(stat_para_idx + 6, len(paragraphs_info))):
            jtext = paragraphs_info[j]["text"].strip()
            if not jtext:
                continue
            jlow = jtext.lower()
            # 遇到下一个章节标题则停止
            if any(jlow == kw or jlow.startswith(kw) for kw in next_section_kws):
                break
            stat_text = stat_text + " " + jtext

        # 检查是否提及统计软件
        software_mentioned = any(s in stat_text for s in
                                 ["GraphPad", "SPSS", "R ", "SAS", "Stata", "MATLAB"])
        if not software_mentioned:
            issues.append(ReviewIssue(
                dimension="4_statistics", severity="medium",
                location=f'Statistical Analysis-段落{stat_para_idx+1}',
                issue_type="统计软件未注明",
                description="统计分析段落未注明使用的统计软件及版本",
                suggestion="补充统计软件名称及版本号（如GraphPad Prism 10.0）",
                para_index=stat_para_idx,
            ))

        # 检查是否提及显著性阈值（正则匹配，兼容 P<0.05 / P < 0.05 / P≤0.05 等变体）
        threshold_mentioned = bool(re.search(
            r'[pP]\s*[<≤]\s*0?\.\d+', stat_text
        )) or any(t in stat_text for t in
                  ["significance level", "alpha", "α ="])
        if not threshold_mentioned:
            issues.append(ReviewIssue(
                dimension="4_statistics", severity="medium",
                location=f'Statistical Analysis-段落{stat_para_idx+1}',
                issue_type="显著性阈值未注明",
                description="统计分析段落未注明显著性阈值",
                suggestion="补充显著性阈值（如P < 0.05 was considered statistically significant）",
                para_index=stat_para_idx,
            ))

        # 检查是否提及正态性检验
        normality_mentioned = any(n in stat_text.lower() for n in
                                  ["normality", "normal distribution", "shapiro",
                                   "kolmogorov", "正态", "正态性"])
        if not normality_mentioned:
            issues.append(ReviewIssue(
                dimension="4_statistics", severity="minor",
                location=f'Statistical Analysis-段落{stat_para_idx+1}',
                issue_type="正态性检验未注明",
                description="未提及是否检验了数据正态性分布",
                suggestion="补充正态性检验方法（如Shapiro-Wilk test）",
                para_index=stat_para_idx,
            ))

    # 检查结果中的统计表述
    for pi, pinfo in enumerate(paragraphs_info):
        text = pinfo["text"]
        section = section_map.get(pi, "Unknown")
        if section not in ("Results", "Discussion"):
            continue

        # 检查p值格式
        p_value_pat = re.compile(r'\bp\s*<\s*0\.[0-9]+', re.IGNORECASE)
        for m in p_value_pat.finditer(text):
            p_str = m.group(0)
            # p值应为斜体
            if "p" in p_str and not re.match(r'[Pp]\s*<', p_str):
                pass  # 格式检查在描述性规范维度

        # 检查mean±SD vs mean±SEM
        mean_sem_pat = re.compile(r'mean\s*±\s*SEM', re.IGNORECASE)
        for m in mean_sem_pat.finditer(text):
            issues.append(ReviewIssue(
                dimension="4_statistics", severity="minor",
                location=f'{section}-段落{pi+1}-"{m.group(0)}"',
                issue_type="统计表述",
                description="使用mean±SEM而非mean±SD，SEM不描述数据变异程度",
                suggestion="建议改用mean±SD描述数据离散程度，或在统计方法段落说明选择SEM的理由",
                para_index=pi, original_text=m.group(0),
            ))

    return issues


# ============================================================================
# 维度6: 文献与引用 (规则引擎)
# ============================================================================

def check_references(paragraphs_info: List[Dict],
                     doc_analysis: Dict,
                     section_map: Dict[int, str],
                     is_chinese: bool) -> List[ReviewIssue]:
    """检查文献与引用问题"""
    issues = []
    inline_refs = doc_analysis.get("inline_refs", {})
    ref_entries = doc_analysis.get("ref_entries", {})
    ref_section_start = doc_analysis.get("ref_section_start", -1)

    # 检查引用编号连续性
    if ref_entries:
        ref_nums = sorted(ref_entries.keys())
        for j in range(1, len(ref_nums)):
            if ref_nums[j] - ref_nums[j-1] > 1:
                issues.append(ReviewIssue(
                    dimension="6_references", severity="medium",
                    location="References",
                    issue_type="引用编号不连续",
                    description=f"参考文献编号不连续：[{ref_nums[j-1]}]后跳至[{ref_nums[j]}]",
                    suggestion="检查是否有遗漏的参考文献条目",
                ))

    # 检查正文引用与参考文献列表的对应
    # 排除 Front Matter 段落贡献的引用（作者署名上标为单位编号，非文献引用）；
    # 并排除超出参考文献列表编号范围的"引用"（如基金年份 [2023]/[2025]、
    # 文件编号等被方括号/上标误识别为引用号）。
    max_ref_num = max(ref_entries.keys()) if ref_entries else 0
    all_inline_refs = set()
    for para_idx, refs in inline_refs.items():
        sec = section_map.get(para_idx, "Unknown")
        if sec == "Front Matter":
            continue
        for r in refs:
            # 引用号远超参考文献列表最大号 → 视为非引用（年份/编号），排除
            if max_ref_num > 0 and r > max_ref_num + 5:
                continue
            all_inline_refs.add(r)
    all_ref_entries = set(ref_entries.keys())

    # 正文引用了但列表中没有
    missing_in_list = all_inline_refs - all_ref_entries
    if missing_in_list and ref_section_start >= 0:
        for ref_num in sorted(missing_in_list):
            issues.append(ReviewIssue(
                dimension="6_references", severity="fatal",
                location="References",
                issue_type="参考文献缺失",
                description=f"正文引用了[{ref_num}]但参考文献列表中无对应条目",
                suggestion=f"补充参考文献[{ref_num}]的完整条目",
            ))

    # 列表中有但正文未引用
    unused_refs = all_ref_entries - all_inline_refs
    if unused_refs:
        for ref_num in sorted(unused_refs)[:5]:  # 最多报5条
            issues.append(ReviewIssue(
                dimension="6_references", severity="minor",
                location="References",
                issue_type="未引用的参考文献",
                description=f"参考文献[{ref_num}]在正文中未被引用",
                suggestion=f"在正文相关位置添加引用[{ref_num}]，或从列表中删除该条目",
            ))
        if len(unused_refs) > 5:
            issues.append(ReviewIssue(
                dimension="6_references", severity="minor",
                location="References",
                issue_type="未引用的参考文献",
                description=f"另有{len(unused_refs)-5}条参考文献在正文中未被引用",
                suggestion="逐一核查并处理",
            ))

    # 检查"研究表明"等表述是否漏引
    claim_patterns = [
        (r'(?:studies\s+have\s+shown|research\s+has\s+shown|it\s+has\s+been\s+reported|previous\s+studies\s+have\s+demonstrated|evidence\s+suggests)',
         "英文'研究表明/已有报道'类表述"),
        (r'(?:研究表明|已有报道|已有研究|文献报道|既往研究|先前研究)',
         "中文'研究表明/已有报道'类表述"),
    ]
    for pi, pinfo in enumerate(paragraphs_info):
        text = pinfo["text"]
        section = section_map.get(pi, "Unknown")
        if section in ("References", "Figure Legends"):
            continue
        for pat, desc in claim_patterns:
            for m in re.finditer(pat, text, re.IGNORECASE):
                # 检查该句是否有引用标记
                sentence_start = max(0, m.start() - 20)
                sentence_end = min(len(text), m.end() + 100)
                sentence = text[sentence_start:sentence_end]
                if not re.search(r'\[\d+', sentence):
                    issues.append(ReviewIssue(
                        dimension="6_references", severity="medium",
                        location=f'{section}-段落{pi+1}-"{m.group(0)}"',
                        issue_type="可能漏引",
                        description=f"{desc}处可能缺少文献引用",
                        suggestion="在该表述后补充支持性文献引用",
                        para_index=pi, original_text=m.group(0),
                    ))

    return issues


# ============================================================================
# 维度7: 完整性与伦理 (规则引擎)
# ============================================================================

def check_completeness(paragraphs_info: List[Dict],
                        section_map: Dict[int, str],
                        is_chinese: bool,
                        doc_type: str = "unknown") -> List[ReviewIssue]:
    """检查完整性与伦理问题

    当 doc_type == "grant"（基金申请书）时，跳过利益冲突声明、
    数据可得性声明、致谢、作者贡献等论文专用检查项。
    """
    issues = []
    full_text = " ".join(p["text"] for p in paragraphs_info if p["text"])

    # 基金申请书跳过的检查项
    from config import DOC_TYPE_DETECTION
    grant_skip = set(DOC_TYPE_DETECTION.get("grant_skip_checks", []))
    is_grant = (doc_type == "grant")

    # 必需项检查清单
    required_items = [
        ("ethics_approval", ["ethics approval", "ethics committee", "institutional review board",
                             "IRB", "伦理审批", "伦理委员会", "伦理审查"],
         "伦理审批声明", "fatal"),
        ("informed_consent", ["informed consent", "consent to participate", "知情同意",
                              "知情同意书"],
         "知情同意声明", "medium"),
        ("animal_welfare", ["animal welfare", "animal care", "ARRIVE", "IACUC",
                            "动物福利", "动物护理", "动物伦理"],
         "动物福利声明", "medium"),
        ("competing_interests", ["competing interests", "conflict of interest", "conflicts of interest",
                                 "利益冲突", "竞争利益"],
         "利益冲突声明", "fatal"),
        ("funding", ["funding", "supported by", "grants", "基金资助", "资助", "经费"],
         "基金资助信息", "medium"),
        ("data_availability", ["data availability", "data sharing", "data accessible",
                               "数据可得性", "数据共享", "数据获取"],
         "数据可得性声明", "medium"),
        ("author_contributions", ["author contributions", "authors' contributions",
                                  "作者贡献", "贡献声明"],
         "作者贡献声明", "medium"),
        ("acknowledgements", ["acknowledgements", "acknowledgments", "致谢"],
         "致谢", "minor"),
    ]

    # 检测研究类型：人类研究 vs 动物研究
    full_text_lower = full_text.lower()
    human_keywords = ["participant", "patient", "human subject", "informed consent",
                      "受访者", "患者", "受试者", "知情同意"]
    animal_keywords = ["mice", "mouse", "rat", "animal", "in vivo", "in vitro",
                       "动物实验", "小鼠", "大鼠"]
    is_human_study = any(kw in full_text_lower for kw in human_keywords)
    # 使用词边界匹配避免子串误匹配（如"narrative"中的"rat"）
    is_animal_study = any(re.search(r'\b' + re.escape(kw) + r'\b', full_text_lower)
                          for kw in animal_keywords)

    for item_key, keywords, item_name, severity in required_items:
        # 基金申请书跳过论文专用检查项
        if is_grant and item_key in grant_skip:
            continue
        # 动物福利声明仅在动物研究中要求（人类研究不要求）
        if item_key == "animal_welfare" and not is_animal_study:
            continue
        found = any(kw.lower() in full_text_lower for kw in keywords)
        if not found:
            issues.append(ReviewIssue(
                dimension="7_completeness", severity=severity,
                location="全文",
                issue_type=f"{item_name}缺失",
                description=f"稿件缺少{item_name}",
                suggestion=f"补充{item_name}段落",
            ))

    # 检查创新点是否清晰（在Abstract/Introduction中）
    abstract_paras = [p for p in paragraphs_info
                      if section_map.get(p["index"], "") == "Abstract"]
    intro_paras = [p for p in paragraphs_info
                   if section_map.get(p["index"], "") == "Introduction"]

    innovation_keywords = ["novel", "first time", "first report", "previously unreported",
                           "innovative", "new finding", "新发现", "首次", "创新"]
    has_innovation = any(
        any(kw in p["text"].lower() for kw in innovation_keywords)
        for p in abstract_paras + intro_paras
        if p["text"]
    )
    if not has_innovation:
        issues.append(ReviewIssue(
            dimension="7_completeness", severity="medium",
            location="Abstract/Introduction",
            issue_type="创新点不明确",
            description="摘要或引言中未明确阐述研究的创新性",
            suggestion="在摘要和引言末段明确说明本研究的创新点",
        ))

    # 检查局限性讨论
    discussion_paras = [p for p in paragraphs_info
                        if section_map.get(p["index"], "") == "Discussion"]
    limitation_keywords = ["limitation", "limitation of", "several limitations",
                           "局限性", "不足之处", "研究不足"]
    has_limitations = any(
        any(kw in p["text"].lower() for kw in limitation_keywords)
        for p in discussion_paras if p["text"]
    )
    if not has_limitations:
        issues.append(ReviewIssue(
            dimension="7_completeness", severity="medium",
            location="Discussion",
            issue_type="局限性讨论缺失",
            description="讨论部分未坦诚讨论研究局限性",
            suggestion="在讨论末段补充研究局限性说明",
        ))

    return issues


# ============================================================================
# LLM辅助维度提示词模板
# ============================================================================

def build_scientific_review_prompt(paragraphs_text: List[str],
                                    section_labels: List[str],
                                    is_chinese: bool) -> str:
    """构建维度5(科学性与逻辑)的LLM审稿提示词"""
    lang_note = "中文" if is_chinese else "英文"
    prompt = f"""请以资深医学SCI审稿人与博导的双重视角，从科学性与逻辑维度审查以下论文段落。

审查要点：
1. 是否符合医学科研公认常识与主流共识
2. 研究假设是否有充分文献依据
3. 因果与相关的区分是否恰当
4. 结果与结论的对应性
5. 是否存在过度推论或绝对化表述（如"prove""completely""necessarily"）
6. 是否存在未经证实的拼凑性论证
7. 是否客观陈述现有证据而非主观臆断
8. 逻辑链是否连贯无跳跃
9. 阴性结果是否被合理讨论

⚠ 内容安全红线（必须严格遵守）：
- 绝对不要修改研究数据：数字、测量值、统计结果（如mean、SD、p值、年龄、样本量、百分比）即使看似有误，也只标记为人工核实，不提供new_text
- 绝对不要删除参与者引用语（引号内的访谈内容、问卷回答）或研究结果，重复内容只标记为人工处理，不提供new_text
- 自动修改仅限于：标点符号、空格、拼写错误、术语一致性、格式规范等非实质性内容
- 涉及参考文献添加/删除/重新编号的问题，只标记为人工处理，不提供new_text

对每个发现的问题，严格按以下JSON格式输出（不要输出其他内容）：
```json
[
  {{
    "location": "章节-段落编号-原文关键句(20字以内)",
    "severity": "fatal/medium/minor",
    "issue_type": "问题类型(如:过度推论/因果混淆/逻辑跳跃等)",
    "description": "具体问题描述",
    "suggestion": "修改建议(给出可替换的句子或可操作步骤)",
    "old_text": "需要修改的原文片段(精确匹配,用于自动定位)",
    "new_text": "替换后的文本(若无法自动修改则留空)"
  }}
]
```

论文段落（{lang_note}稿）：
"""
    for i, (text, section) in enumerate(zip(paragraphs_text, section_labels)):
        if text.strip():
            prompt += f"\n[{section}-段落{i+1}]: {text}"

    return prompt


def build_language_review_prompt(paragraphs_text: List[str],
                                  section_labels: List[str],
                                  is_chinese: bool) -> str:
    """构建维度8(语言表达)的LLM审稿提示词"""
    if is_chinese:
        prompt = """请以资深中文学术写作审稿人的视角，从语言表达维度审查以下论文段落。

审查要点：
1. 是否符合中文学术写作习惯
2. 避免口语化与冗余表述
3. 术语使用一致性
4. 标点符号规范
5. 句式多样性

⚠ 内容安全红线（必须严格遵守）：
- 绝对不要修改研究数据：数字、测量值、统计结果（如均值、标准差、p值、年龄、样本量、百分比）即使看似有误，也只标记为人工核实，不提供new_text
- 绝对不要删除参与者引用语（引号内的访谈内容、问卷回答）或研究结果，重复内容只标记为人工处理，不提供new_text
- 自动修改仅限于：标点符号、空格、拼写错误、术语一致性、格式规范等非实质性内容

对每个发现的问题，严格按以下JSON格式输出：
```json
[
  {
    "location": "章节-段落编号-原文关键句",
    "severity": "fatal/medium/minor",
    "issue_type": "问题类型",
    "description": "具体问题描述",
    "suggestion": "修改建议",
    "old_text": "需要修改的原文片段",
    "new_text": "替换后的文本"
  }
]
```

论文段落：
"""
    else:
        prompt = """Please review the following manuscript paragraphs from a language expression perspective, as a senior SCI reviewer.

Review focus:
1. Conformity to English academic writing conventions
2. Avoid Chinese-English (Chinglish) patterns
3. Tense/voice norms: Methods & Results = past tense; Discussion = present tense
4. Avoid colloquialisms and redundancy
5. Sentence variety and clarity
6. Proper use of passive/active voice

⚠ CONTENT SAFETY RULES (must strictly follow):
- NEVER modify research data: numbers, measurements, statistical results (e.g., mean, SD, p-values, ages, sample sizes, percentages). Even if a number seems wrong, only flag it for manual verification — do NOT provide new_text.
- NEVER delete participant quotes (text inside quotation marks) or research findings. For duplicated content, only flag as manual — do NOT provide new_text.
- Auto-fixes are limited to: punctuation, spacing, spelling errors, terminology consistency, formatting norms — non-substantive changes only.
- For reference list additions/deletions/renumbering, only flag as manual — do NOT provide new_text.

For each issue found, output strictly in this JSON format:
```json
[
  {
    "location": "Section-Paragraph#-key phrase",
    "severity": "fatal/medium/minor",
    "issue_type": "issue type (e.g., tense error/Chinglish/redundancy)",
    "description": "specific problem description",
    "suggestion": "revision suggestion with replacement text",
    "old_text": "exact original text fragment for auto-location",
    "new_text": "replacement text (leave empty if cannot auto-fix)"
  }
]
```

Manuscript paragraphs:
"""
    for i, (text, section) in enumerate(zip(paragraphs_text, section_labels)):
        if text.strip():
            prompt += f"\n[{section}-Paragraph {i+1}]: {text}"

    return prompt


def parse_llm_review_results(llm_output: str, dimension: str) -> List[ReviewIssue]:
    """解析LLM审稿结果为ReviewIssue列表"""
    issues = []

    # 提取JSON部分
    json_str = llm_output.strip()
    # 尝试提取```json ... ```块
    json_match = re.search(r'```json\s*([\s\S]*?)\s*```', json_str)
    if json_match:
        json_str = json_match.group(1)
    else:
        # 尝试提取 [ ... ] 块
        bracket_match = re.search(r'\[[\s\S]*\]', json_str)
        if bracket_match:
            json_str = bracket_match.group(0)

    try:
        data = json.loads(json_str)
        if isinstance(data, dict):
            data = [data]
        for entry in data:
            if not isinstance(entry, dict):
                continue
            issue = ReviewIssue(
                dimension=dimension,
                severity=entry.get("severity", "medium"),
                location=entry.get("location", ""),
                issue_type=entry.get("issue_type", ""),
                description=entry.get("description", ""),
                suggestion=entry.get("suggestion", ""),
                para_index=-1,
                original_text=entry.get("old_text", ""),
                auto_fixable=bool(entry.get("new_text", "")),
                old_text=entry.get("old_text", ""),
                new_text=entry.get("new_text", ""),
            )
            issues.append(issue)
    except (json.JSONDecodeError, ValueError) as e:
        print(f"  [LLM解析] JSON解析失败: {e}")
        print(f"  [LLM解析] 原始输出前200字: {llm_output[:200]}")

    return issues


# ============================================================================
# 辅助函数
# ============================================================================

def _snippet(text: str, keyword: str, context: int = 20) -> str:
    """提取关键词周围的文本片段"""
    idx = text.find(keyword)
    if idx == -1:
        return keyword
    start = max(0, idx - context)
    end = min(len(text), idx + len(keyword) + context)
    return text[start:end]


# ============================================================================
# 规则引擎总入口
# ============================================================================

def run_rule_based_review(doc_path: str,
                           doc_analysis: Dict) -> List[ReviewIssue]:
    """运行所有规则引擎维度的审稿"""
    paragraphs_info = doc_analysis["paragraphs"]
    section_map = doc_analysis["section_map"]
    is_chinese = doc_analysis["is_chinese"]
    doc_type = doc_analysis.get("doc_type", "unknown")

    all_issues = []

    if doc_type != "unknown":
        print(f"  文档类型: {doc_type}")

    print("  [维度1] 描述性规范检查...")
    issues_1 = check_descriptive_norms(paragraphs_info, section_map, is_chinese)
    all_issues.extend(issues_1)
    print(f"    发现 {len(issues_1)} 个问题")

    print("  [维度2] 术语与缩写检查...")
    issues_2 = check_terminology(paragraphs_info, section_map, is_chinese)
    all_issues.extend(issues_2)
    print(f"    发现 {len(issues_2)} 个问题")

    print("  [维度3] 专业性与方法学检查...")
    issues_3 = check_methodology(paragraphs_info, section_map, is_chinese)
    all_issues.extend(issues_3)
    print(f"    发现 {len(issues_3)} 个问题")

    print("  [维度4] 统计学规范检查...")
    issues_4 = check_statistics(paragraphs_info, section_map, is_chinese)
    all_issues.extend(issues_4)
    print(f"    发现 {len(issues_4)} 个问题")

    print("  [维度6] 文献与引用检查...")
    issues_6 = check_references(paragraphs_info, doc_analysis, section_map, is_chinese)
    all_issues.extend(issues_6)
    print(f"    发现 {len(issues_6)} 个问题")

    print("  [维度7] 完整性与伦理检查...")
    issues_7 = check_completeness(paragraphs_info, section_map, is_chinese, doc_type)
    all_issues.extend(issues_7)
    print(f"    发现 {len(issues_7)} 个问题")

    # 安全网：过滤已知误报模式
    all_issues = _filter_false_positives(all_issues, doc_analysis)

    return all_issues


def _filter_false_positives(issues: List[ReviewIssue],
                             doc_analysis: Dict) -> List[ReviewIssue]:
    """Safety net: mark/filter known false positive patterns.

    Rule engine checks are designed to be precise, but edge cases can still
    produce false positives for specific manuscripts. This function acts as a
    last line of defense, marking known false positive patterns as
    is_false_positive=True so they are excluded from scoring and labeled
    [疑似误报] in the problem list.
    """
    paragraphs_info = doc_analysis.get("paragraphs", [])
    # 构建 full_text / full_text_lower（doc_analysis 未直接提供，此处补建）
    full_text = " ".join(p["text"] for p in paragraphs_info if p["text"])
    full_text_lower = full_text.lower()

    # Build paragraph index -> paragraph info mapping
    para_map = {p["index"]: p for p in paragraphs_info if "index" in p}

    # 动物实验关键词（用于判断是否为纯动物研究）
    animal_kws = ["animal experiment", "animal model", "animals were",
                  "rat model", "mouse model", "sprague-dawley", "sd rats",
                  "c57bl", "balb/c", "wistar", "icr mice",
                  "动物实验", "动物模型", "大鼠", "小鼠", "sd大鼠",
                  "sprague dawley"]
    # 人类受试者研究关键词（仅方法学性表述，排除背景/展望/参考文献中
    # 偶现的 'patient'/'clinical trial' 等非受试者描述，避免把纯动物
    # 实验误判为人类研究）
    human_kws = ["informed consent", "consent to participate",
                 "participants were enrolled", "participants were recruited",
                 "human subjects approval", "human subject",
                 "enrolled patients", "patient cohort",
                 "知情同意", "受试者纳入", "受试者招募", "人类受试者"]

    is_animal_study = any(kw in full_text_lower for kw in animal_kws)
    has_human_subject = any(kw in full_text_lower for kw in human_kws)

    for issue in issues:
        # Pattern 1: Author name initials in reference entries flagged as
        # undefined abbreviations (e.g. "PL, IK, MA" in References)
        if issue.dimension == "2_terminology" and issue.issue_type == "缩写未定义":
            pinfo = para_map.get(issue.para_index)
            if pinfo and pinfo.get("is_ref_section", False):
                issue.is_false_positive = True
                continue

        # Pattern 2: Qualitative study flagged for missing statistics paragraph
        if issue.dimension == "4_statistics" and "统计方法段落缺失" in issue.description:
            qualitative_kws = ["qualitative", "narrative inquiry", "thematic analysis",
                               "phenomenolog", "grounded theory", "ethnograph",
                               "定性研究", "质性研究"]
            if any(kw in full_text_lower for kw in qualitative_kws):
                issue.is_false_positive = True
                continue

        # Pattern 3: Human study flagged for missing animal ethics statement
        if issue.dimension == "7_completeness" and "动物伦理" in issue.description:
            if any(kw in full_text_lower for kw in human_kws):
                issue.is_false_positive = True
                continue

        # Pattern 4: Qualitative research reporting standard abbreviations
        # flagged as undefined (COREQ, SRQR, ENTREQ, JBI, CASP, SPIDER)
        if issue.dimension == "2_terminology" and issue.issue_type == "缩写未定义":
            qualitative_abbrevs = {"coreq", "srqr", "entreq", "jbi", "casp", "spider"}
            if issue.description:
                desc_lower = issue.description.lower()
                if any(abbr in desc_lower for abbr in qualitative_abbrevs):
                    issue.is_false_positive = True
                    continue

        # Pattern 5: 纯动物实验研究误报"知情同意缺失"
        # 若全文为动物实验（含动物关键词）且无人类受试者，则知情同意不适用
        if (issue.dimension == "7_completeness" and
                ("知情同意" in issue.description or "informed consent" in issue.description.lower())):
            if is_animal_study and not has_human_subject:
                issue.is_false_positive = True
                continue

        # Pattern 6: 局限性讨论实际存在却误报缺失
        if (issue.dimension == "7_completeness" and
                ("局限" in issue.description or "limitation" in issue.description.lower())):
            limitation_kws = ["limitation", "limitations", "a major limitation",
                              "several limitations", "局限", "局限性", "不足之处",
                              "本研究存在"]
            if any(kw in full_text_lower for kw in limitation_kws):
                issue.is_false_positive = True
                continue

        # Pattern 7: 统计软件/显著性阈值已注明却误报缺失（兜底）
        # check_statistics 已改进为合并统计标题后续段，此处再兜底：
        # 若全文含统计软件名 + 阈值表述，则该类误报标记为疑似误报
        if (issue.dimension == "4_statistics" and
                issue.issue_type in ("统计软件未注明", "显著性阈值未注明")):
            has_software = any(s in full_text for s in
                               ["GraphPad", "SPSS", "SAS", "Stata", "MATLAB", "R version"])
            import re as _re
            has_threshold = bool(_re.search(r'[pP]\s*[<≤]\s*0?\.\d+', full_text))
            if issue.issue_type == "统计软件未注明" and has_software:
                issue.is_false_positive = True
                continue
            if issue.issue_type == "显著性阈值未注明" and has_threshold:
                issue.is_false_positive = True
                continue

    return issues


# ============================================================================
# 评分计算
# ============================================================================

def calculate_scores(all_issues: List[ReviewIssue]) -> Dict[str, int]:
    """计算四维评分（创新性/科学性/写作与规范/逻辑，各100分）

    排除is_false_positive=True的误报问题，避免评分虚低。
    """
    # 过滤误报
    valid_issues = [i for i in all_issues if not i.is_false_positive]

    # 按维度归类问题
    dim_issues = {}
    for issue in valid_issues:
        dim_issues.setdefault(issue.dimension, []).append(issue)

    # 基础分100，按问题扣分（每个维度最多扣50分，保底50）
    severity_deduction = {"fatal": 15, "medium": 5, "minor": 2}
    max_deduction = 50  # 每个评分维度最多扣50分

    def _calc_score(dims):
        score = 100
        for dim in dims:
            for issue in dim_issues.get(dim, []):
                score -= severity_deduction.get(issue.severity, 2)
        return max(50, score)  # 保底50分

    # 写作与规范：维度1+2+4+6
    writing_score = _calc_score(["1_descriptive", "2_terminology", "4_statistics", "6_references"])

    # 科学性：维度3+5
    scientific_score = _calc_score(["3_methodology", "5_scientific"])

    # 逻辑：维度5
    logic_score = _calc_score(["5_scientific"])

    # 创新性：维度7中的创新点相关
    innovation_score = 100
    for issue in dim_issues.get("7_completeness", []):
        if "创新" in issue.issue_type or "innovation" in issue.issue_type.lower():
            innovation_score -= severity_deduction.get(issue.severity, 2)
    if not any("创新" in i.issue_type for i in dim_issues.get("7_completeness", [])):
        innovation_score = 85  # 默认中等偏上
    innovation_score = max(50, innovation_score)

    return {
        "innovation": innovation_score,
        "scientific": scientific_score,
        "writing_norms": writing_score,
        "logic": logic_score,
    }


# ============================================================================
# 生成问题清单DOCX
# ============================================================================

def generate_problems_docx(all_issues: List[ReviewIssue],
                            scores: Dict[str, int],
                            output_path: str,
                            is_chinese: bool):
    """生成八维度问题清单DOCX"""
    doc = Document()

    # 标题
    add_formatted_heading(doc, "稿件审稿问题清单", level=1)

    # 评分
    add_formatted_heading(doc, "稿件评分", level=2)
    score_labels = [
        ("创新性", scores["innovation"]),
        ("科学性", scores["scientific"]),
        ("写作与规范", scores["writing_norms"]),
        ("逻辑", scores["logic"]),
    ]
    for label, score in score_labels:
        add_formatted_paragraph(doc, f"{label}: {score}/100")

    # 综合分
    total = (scores["innovation"] * SCORING["innovation_weight"] +
             scores["scientific"] * SCORING["scientific_weight"] +
             scores["writing_norms"] * SCORING["writing_weight"] +
             scores["logic"] * SCORING["logic_weight"])
    add_formatted_paragraph(doc, f"综合评分：{total:.1f}/100", bold=True)

    # 问题状态统计摘要
    add_formatted_heading(doc, "问题状态统计", level=2)
    auto_fixed = sum(1 for i in all_issues if i.auto_fixable and i.old_text and i.new_text and not i.is_false_positive)
    manual = sum(1 for i in all_issues if not (i.auto_fixable and i.old_text and i.new_text) and not i.is_false_positive)
    false_pos = sum(1 for i in all_issues if i.is_false_positive)
    add_formatted_paragraph(doc, f"已自动修改：{auto_fixed} 条")
    add_formatted_paragraph(doc, f"需人工处理：{manual} 条")
    add_formatted_paragraph(doc, f"疑似误报（已忽略）：{false_pos} 条")

    # 全部问题按严重度统一排序（fatal→medium→minor），明显错误置顶
    severity_icons = {"fatal": "🔴", "medium": "🟡", "minor": "🟢"}
    status_labels = {
        "auto": "[已自动修改]",
        "manual": "[需人工处理]",
        "false_positive": "[疑似误报]",
    }
    # 严重度排序键；同级内按维度顺序（DIMENSION_NAME_CN 的插入顺序）保持稳定
    _dim_order = {dk: oi for oi, dk in enumerate(DIMENSION_NAME_CN)}
    _sev_order = {"fatal": 0, "medium": 1, "minor": 2}

    valid_issues = [i for i in all_issues if not i.is_false_positive]
    fp_issues = [i for i in all_issues if i.is_false_positive]
    valid_issues.sort(key=lambda x: (_sev_order.get(x.severity, 3),
                                     _dim_order.get(x.dimension, 99)))

    def _render_issue(idx, issue):
        icon = severity_icons.get(issue.severity, "⚪")
        sev_cn = _sev_cn(issue.severity)
        loc_cn = _translate_location(issue.location)
        dim_cn = _dim_cn(issue.dimension)
        if issue.is_false_positive:
            status = status_labels["false_positive"]
        elif issue.auto_fixable and issue.old_text and issue.new_text:
            status = status_labels["auto"]
        else:
            status = status_labels["manual"]
        line = (f"{idx}. {icon} {status} [{dim_cn}] 【定位：{loc_cn}】"
                f"【严重度：{icon}{sev_cn}】"
                f"【{issue.issue_type}】"
                f"{issue.description}")
        add_formatted_paragraph(doc, line)
        if issue.suggestion:
            add_formatted_paragraph(doc, f"  → 修改建议：{issue.suggestion}")

    # 致命问题（最前）
    fatal_list = [i for i in valid_issues if i.severity == "fatal"]
    if fatal_list:
        add_formatted_heading(doc, f"致命问题（{len(fatal_list)} 条）", level=2)
        for idx, issue in enumerate(fatal_list, 1):
            _render_issue(idx, issue)

    # 中等问题
    medium_list = [i for i in valid_issues if i.severity == "medium"]
    if medium_list:
        add_formatted_heading(doc, f"中等问题（{len(medium_list)} 条）", level=2)
        for idx, issue in enumerate(medium_list, 1):
            _render_issue(idx, issue)

    # 轻微问题
    minor_list = [i for i in valid_issues if i.severity == "minor"]
    if minor_list:
        add_formatted_heading(doc, f"轻微问题（{len(minor_list)} 条）", level=2)
        for idx, issue in enumerate(minor_list, 1):
            _render_issue(idx, issue)

    if not valid_issues:
        add_formatted_heading(doc, "问题清单", level=2)
        add_formatted_paragraph(doc, "✓ 未发现问题")

    # 疑似误报（最后，单独分区，不计入评分）
    if fp_issues:
        add_formatted_heading(doc, f"疑似误报（{len(fp_issues)} 条，已忽略）", level=2)
        for idx, issue in enumerate(fp_issues, 1):
            _render_issue(idx, issue)

    # 应用标准格式
    apply_doc_standard_format(doc)

    doc.save(output_path)
    print(f"  [问题清单] 已生成: {output_path}")


# ============================================================================
# 保存issues JSON
# ============================================================================

def save_issues_json(all_issues: List[ReviewIssue], scores: Dict[str, int],
                      output_path: str):
    """保存结构化问题数据为JSON"""
    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "total_issues": len(all_issues),
        "fatal_count": sum(1 for i in all_issues if i.severity == "fatal"),
        "medium_count": sum(1 for i in all_issues if i.severity == "medium"),
        "minor_count": sum(1 for i in all_issues if i.severity == "minor"),
        "scores": scores,
        "issues": [i.to_dict() for i in all_issues],
    }
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"  [Issues JSON] 已生成: {output_path}")
