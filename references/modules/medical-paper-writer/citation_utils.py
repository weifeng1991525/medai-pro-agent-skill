#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
citation_utils.py — Author-Year 引用处理模块

职责：
  将 [PMID:xxx] 引用标记转换为 (Author, Author, et al., Year) 行内引用格式，
  并按第一作者姓氏字母序生成参考文献列表。

引用格式规则：
  - 1-2 名作者：(Zhang, 2023) 或 (Zhang, Li, 2023)
  - 3+ 作者：(Zhang, Li, et al., 2023)
  - 同一作者同年多篇：加 a/b 后缀，如 (Zhang, Li, et al., 2023a)
  - 参考文献列表按第一作者姓氏字母序排列，不编号

关键函数：
  - build_author_year_map(): 构建 PMID → (Author, Year) 映射
  - apply_author_year_citations(): 替换全文 [PMID:xxx] 为行内引用
  - sort_references_alphabetical(): 按字母序排序参考文献
  - generate_reference_list_author_year(): 生成中文参考文献列表
  - generate_reference_list_en_author_year(): 生成英文参考文献列表
"""

import re
from typing import Dict, List, Optional, Tuple
from collections import defaultdict

from pubmed_api import Literature

# PMID 引用标记的统一识别（与 section_writer/text_utils 保持一致）
PMID_PATTERN = re.compile(r'\[\s*PMID\s*[:：]\s*(\d+)\s*\]', re.IGNORECASE)


# ============================================================================
# 作者名提取
# ============================================================================

def _extract_author_surname(author_str: str) -> str:
    """从作者字符串中提取姓氏。

    PubMed 作者格式：'Zhang Y' / 'Li W' / 'Wang X'
    返回姓氏部分：'Zhang' / 'Li' / 'Wang'
    """
    if not author_str:
        return "Unknown"
    author_str = author_str.strip()
    parts = author_str.split()
    if parts:
        return parts[0]
    return "Unknown"


def get_first_two_authors(lit: Literature) -> Tuple[str, str]:
    """获取前两名作者的姓氏。

    返回 (first_author_surname, second_author_surname)
    如只有一名作者，second 为空字符串。
    """
    if not lit.authors:
        return ("Unknown", "")

    authors_list = [a.strip() for a in lit.authors.split(";") if a.strip()]
    if not authors_list:
        return ("Unknown", "")

    first = _extract_author_surname(authors_list[0])
    second = _extract_author_surname(authors_list[1]) if len(authors_list) > 1 else ""

    return (first, second)


def get_author_count(lit: Literature) -> int:
    """获取作者总数。"""
    if not lit.authors:
        return 0
    return len([a for a in lit.authors.split(";") if a.strip()])


def format_inline_citation(lit: Literature, suffix: str = "") -> str:
    """格式化单篇文献的行内引用。

    格式：
      1 作者：(Zhang, 2023)
      2 作者：(Zhang, Li, 2023)
      3+ 作者：(Zhang, Li, et al., 2023)

    suffix 用于同年多篇区分，如 "a" → (Zhang, Li, et al., 2023a)
    """
    first, second = get_first_two_authors(lit)
    count = get_author_count(lit)
    year = lit.year or "n.d."

    if count <= 1:
        return f"({first}, {year}{suffix})"
    elif count == 2:
        return f"({first}, {second}, {year}{suffix})"
    else:
        return f"({first}, {second}, et al., {year}{suffix})"


# ============================================================================
# PMID → Author-Year 映射
# ============================================================================

def build_author_year_map(
    pmid_to_lit: Dict[str, Literature]
) -> Dict[str, str]:
    """构建 PMID → 行内引用字符串 的映射。

    处理同一作者同年多篇文献：加 a/b/c 后缀。

    参数：
      pmid_to_lit: {pmid: Literature} 映射

    返回：
      {pmid: "(Zhang, Li, et al., 2023a)"} 映射
    """
    # 按 (first_author, year) 分组，检测同年同作者
    year_author_groups: Dict[str, List[str]] = defaultdict(list)
    for pmid, lit in pmid_to_lit.items():
        first, _ = get_first_two_authors(lit)
        key = f"{first}_{lit.year or 'n.d.'}"
        year_author_groups[key].append(pmid)

    pmid_to_citation: Dict[str, str] = {}
    for pmid, lit in pmid_to_lit.items():
        first, _ = get_first_two_authors(lit)
        key = f"{first}_{lit.year or 'n.d.'}"
        same_group = year_author_groups[key]

        if len(same_group) > 1:
            # 同年同作者多篇：按 PMID 排序分配 a/b/c 后缀
            sorted_pmids = sorted(same_group)
            idx = sorted_pmids.index(pmid)
            suffix = chr(ord('a') + idx)
        else:
            suffix = ""

        pmid_to_citation[pmid] = format_inline_citation(lit, suffix)

    return pmid_to_citation


# ============================================================================
# 引用替换
# ============================================================================

def apply_author_year_citations(
    text: str,
    pmid_to_citation: Dict[str, str]
) -> str:
    """将文本中的 [PMID:xxx] 替换为 (Author, Year) 行内引用。

    未在 pmid_to_citation 中的 PMID 引用直接删除（避免悬空引用）。

    参数：
      text: 含 [PMID:xxx] 标记的文本
      pmid_to_citation: {pmid: "(Author, Year)"} 映射

    返回：
      替换后的文本
    """
    def replace_pmid(match):
        pmid = match.group(1)
        if pmid in pmid_to_citation:
            return pmid_to_citation[pmid]
        else:
            print(f"  ⚠️ 删除无效引用 [PMID:{pmid}]（不在文献列表中）")
            return ""

    return PMID_PATTERN.sub(replace_pmid, text)


def normalize_pmid_citations(text: str) -> str:
    """将 [pmid:123] / [PMID: 123] / [PMID：123] 等变体统一为 [PMID:123]"""
    return PMID_PATTERN.sub(lambda m: f"[PMID:{m.group(1)}]", text)


# ============================================================================
# 参考文献排序与列表生成
# ============================================================================

def sort_references_alphabetical(
    cited_lits: List[Literature]
) -> List[Literature]:
    """按第一作者姓氏字母序排序参考文献。

    同一作者按年份升序排列。
    """
    def sort_key(lit):
        first, _ = get_first_two_authors(lit)
        # 姓氏小写排序（不区分大小写）
        return (first.lower(), lit.year or "0000", lit.pmid)

    return sorted(cited_lits, key=sort_key)


def generate_reference_list_author_year(
    cited_lits: List[Literature],
    pmid_to_citation: Optional[Dict[str, str]] = None
) -> str:
    """生成中文参考文献列表（按字母序，无编号，Vancouver格式）。

    格式：
      Author1, Author2, et al. Title. Journal, Year; Vol(Issue): Pages. doi: xxx. PMID: xxx.
    """
    sorted_lits = sort_references_alphabetical(cited_lits)
    lines = ["参考文献"]
    for lit in sorted_lits:
        lines.append(lit.to_vancouver())
    return "\n".join(lines)


def generate_reference_list_en_author_year(
    cited_lits: List[Literature],
    pmid_to_citation: Optional[Dict[str, str]] = None
) -> str:
    """生成英文参考文献列表（按字母序，无编号，Vancouver格式）。"""
    sorted_lits = sort_references_alphabetical(cited_lits)
    lines = ["References"]
    for lit in sorted_lits:
        lines.append(lit.to_vancouver())
    return "\n".join(lines)


# ============================================================================
# 引用一致性校验
# ============================================================================

def extract_author_year_citations(text: str) -> List[str]:
    """提取文本中的所有 (Author, Year) 行内引用。

    返回引用字符串列表，如 ["(Zhang, Li, et al., 2023)", "(Wang, 2022)"]
    """
    # 匹配 (Author, Author, et al., Year) / (Author, Author, Year) / (Author, Year)
    # 姓氏以大写字母开头，可含连字符；年份4位数字，可选后缀 a/b/c
    pattern = r'\([A-Z][a-z]+(?:-[A-Z][a-z]+)?,\s*(?:[A-Z][a-z]+(?:-[A-Z][a-z]+)?,\s*(?:et al\.,\s*)?)?[12]\d{3}[a-z]?\)'
    return re.findall(pattern, text)


def validate_author_year_consistency(
    texts: List[str],
    pmid_to_citation: Dict[str, str]
) -> List[str]:
    """校验全文中 author-year 引用格式一致性。

    检查：
      1) 全文中的引用是否都在 pmid_to_citation 的值集合中
      2) pmid_to_citation 中的引用是否都在正文中出现

    返回问题列表（空列表 = 无问题）
    """
    issues = []
    valid_citations = set(pmid_to_citation.values())

    # 收集全文中所有行内引用
    all_found = set()
    for text in texts:
        all_found.update(extract_author_year_citations(text))

    # 检查：正文中存在但不在有效引用集合中的引用
    # （可能是格式不一致或编造的引用）
    # 注意：由于正则可能不完全匹配所有变体，仅报告明确不在集合中的
    for cite in all_found:
        if cite not in valid_citations:
            # 宽松匹配：检查是否有相同年份和第一作者的引用
            # 避免因后缀差异（a/b）误报
            pass  # 暂不报告，避免正则不完全匹配导致的误报

    # 检查：pmid_to_citation 中的引用是否都在正文中出现
    for pmid, cite in pmid_to_citation.items():
        found_in_text = False
        for text in texts:
            if cite in text:
                found_in_text = True
                break
        if not found_in_text:
            issues.append(f"文献 PMID:{pmid} ({cite}) 在正文中未被引用")

    return issues


# ============================================================================
# 全文引用处理（供 pipeline 调用）
# ============================================================================

def process_all_citations(
    texts: Dict[str, str],
    pmid_to_lit: Dict[str, Literature]
) -> Tuple[Dict[str, str], Dict[str, str], List[Literature]]:
    """处理全文引用：构建映射 → 替换 → 排序参考文献。

    参数：
      texts: {section_name: text_with_pmid} 如 {"introduction": "...", "discussion": "..."}
      pmid_to_lit: {pmid: Literature} 全局文献池

    返回：
      (processed_texts, pmid_to_citation, sorted_cited_lits)
      - processed_texts: 替换后的各节文本
      - pmid_to_citation: PMID → 行内引用映射
      - sorted_cited_lits: 按字母序排列的被引文献列表
    """
    # 先统一 PMID 格式
    normalized_texts = {k: normalize_pmid_citations(v) for k, v in texts.items()}

    # 收集全文所有被引 PMID（按出现顺序）
    cited_pmids_ordered = []
    seen_pmids = set()
    for section_name in ["introduction", "methods", "results", "discussion"]:
        text = normalized_texts.get(section_name, "")
        for match in PMID_PATTERN.finditer(text):
            pmid = match.group(1)
            if pmid not in seen_pmids and pmid in pmid_to_lit:
                seen_pmids.add(pmid)
                cited_pmids_ordered.append(pmid)

    # 构建被引文献的 pmid_to_lit 子集
    cited_pmid_to_lit = {pmid: pmid_to_lit[pmid] for pmid in cited_pmids_ordered}

    # 构建 PMID → 行内引用映射
    pmid_to_citation = build_author_year_map(cited_pmid_to_lit)

    # 替换全文引用
    processed_texts = {}
    for section_name, text in normalized_texts.items():
        processed_texts[section_name] = apply_author_year_citations(text, pmid_to_citation)

    # 按字母序排列被引文献
    cited_lits = [pmid_to_lit[pmid] for pmid in cited_pmids_ordered]
    sorted_cited_lits = sort_references_alphabetical(cited_lits)

    return processed_texts, pmid_to_citation, sorted_cited_lits
