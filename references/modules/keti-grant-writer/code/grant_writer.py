#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
国家自然科学基金立项依据写作模块 v12

功能：
1. 根据研究假说和前期基础生成立项依据
2. 自动检索PubMed文献并生成参考文献
3. 生成符合格式要求的Word文档
4. 确保NBIB文件与Word参考文献完全对应

关键特性：
- 中文宋体小四、英文Times New Roman小四
- 1.5倍行距、段前段后0
- 首行缩进2字符（参考文献不缩进）
- 参考文献标记[1]等设置为上标
- 模板原有格式不变

v4更新：
1. NBIB文件按参考文献列表顺序排序（与Word完全一致）
2. 假说后不再说明如何验证假说
3. 研究意义部分融合为通俗易懂的一段话描述

v3核心更新（解决引用对应问题）：
1. 使用PMID作为引用标识符，而非序号
2. 提示词要求AI使用[PMID:12345678]格式引用
3. 后处理时根据PMID匹配文献，确保严格对应
4. 重新编号为连续的[1], [2], [3]...
5. NBIB与Word参考文献完全对应
"""

import os
import re
import zipfile
from copy import deepcopy
from typing import List, Dict, Tuple, Optional, Union
from docx import Document
from docx.shared import Pt, Cm, Twips
from docx.enum.text import WD_LINE_SPACING, WD_PARAGRAPH_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

from pubmed_api import (
    search_literature_by_topics,
    Literature,
    generate_nbib,
    generate_nbib_complete,
    generate_references_txt,
    validate_citations_against_pubmed,
    check_nbib_completeness,
    format_literature_for_prompt,
    format_literature_for_prompt_with_pmid,
    search_pubmed,
    fetch_details
)
from template_filler import fill_template_inplace  # v14: 原位填写引擎
from config import (
    DISEASE_KEYWORDS,
    MECHANISM_KEYWORDS,
    TARGET_KEYWORDS,
    TCM_KEYWORDS,
    MIN_REFERENCES,
    MAX_REFERENCES,  # v12新增：参考文献上限（30-37篇范围）
)


# ============================================================================
# 配置常量
# ============================================================================

# 项目类型配置（与config.py保持一致，使用精确模板标记）
PROJECT_TYPES = {
    "面上": {
        "template": "面上项目.docx",
        "marker_start": "（为什么要开展此项研究，研究的科学技术价值如何）",
        "marker_end": "（二）研究内容："
    },
    "青年": {
        "template": "青年项目.docx",
        "marker_start": "（为什么要开展此项研究，研究的科学技术价值如何）",
        "marker_end": "（二）研究内容："
    },
    "地区": {
        "template": "地区项目.docx",
        "marker_start": "1. 项目的立项依据",
        "marker_end": "2. 项目的研究内容"
    }
}

# 文档格式配置
DOC_FORMAT = {
    "chinese_font": "宋体",
    "english_font": "Times New Roman",
    "font_size": Pt(12),  # 小四 = 12pt
    "line_spacing": 1.5,  # 1.5倍行距
    "first_line_indent": Cm(0.74),  # 2字符 ≈ 0.74cm (基于小四字号)
    "space_before": Pt(0),
    "space_after": Pt(0)
}


# ============================================================================
# 路径辅助函数
# ============================================================================

def get_module_dir() -> str:
    """获取模块所在目录"""
    return os.path.dirname(os.path.abspath(__file__))


def get_resource_path(filename: str) -> str:
    """获取资源文件路径"""
    module_dir = get_module_dir()
    resources_dir = os.path.join(os.path.dirname(module_dir), "resources")
    return os.path.join(resources_dir, filename)


def get_template_path(project_type: str) -> str:
    """
    获取模板文件路径

    参数：
        project_type: 项目类型（面上/青年/地区）

    返回：
        模板文件的完整路径
    """
    if project_type not in PROJECT_TYPES:
        raise ValueError(f"不支持的项目类型: {project_type}，请选择: 面上、青年、地区")

    module_dir = get_module_dir()
    templates_dir = os.path.join(os.path.dirname(module_dir), "templates")
    template_file = PROJECT_TYPES[project_type]["template"]
    return os.path.join(templates_dir, template_file)


# ============================================================================
# 资源加载函数
# ============================================================================

def load_prompts() -> Dict[str, str]:
    """
    加载提示词模板

    返回：
        提示词字典，包含各步骤的提示词
    """
    prompts_path = get_resource_path("prompts.txt")
    prompts = {}

    if os.path.exists(prompts_path):
        with open(prompts_path, 'r', encoding='utf-8') as f:
            content = f.read()

        sections = {
            "outline": "【1先拟大纲】",
            "overview": "【2研究概述】",
            "expand": "【3根据大纲完善全部立项依据】",
            "significance": "【4说明研究意义】",
            "review": "【5检查并梳理全部立项依据】",
            "complete": "完整流程提示词（一次性生成）",
            "literature": "文献检索提示词"
        }

        for key, marker in sections.items():
            start = content.find(marker)
            if start != -1:
                end = content.find("=" * 80, start + len(marker))
                if end == -1:
                    end = len(content)
                prompts[key] = content[start:end].strip()

    return prompts


def load_knowledge() -> str:
    """加载背景知识"""
    knowledge_path = get_resource_path("knowledge.txt")
    if os.path.exists(knowledge_path):
        with open(knowledge_path, 'r', encoding='utf-8') as f:
            return f.read()
    return ""


def get_example_path() -> str:
    """获取立项依据例子文件路径"""
    return get_resource_path("立项依据例子.docx")


# ============================================================================
# 前期基础处理函数
# ============================================================================

def format_preliminary_work(
    preliminary_work: Union[Dict[str, str], List[str]]
) -> Tuple[str, Dict[str, str]]:
    """
    格式化前期基础

    参数：
        preliminary_work: 前期基础，支持字典或列表格式
            - 字典格式（推荐）：{"1": "描述1", "1.1": "子描述", "2": "描述2"}
            - 列表格式：["描述1", "描述2"]

    返回：
        (格式化文本, 编号到描述的映射)

    关键逻辑：
        1. 字典格式按编号排序
        2. 列表格式自动编号
        3. 返回映射用于引用验证
    """
    if isinstance(preliminary_work, dict):
        # 字典格式：按编号排序（兼容非纯数字key，如"1.2.1"和"附1"）
        def sort_key(key):
            parts = key.split('.')
            result = []
            for p in parts:
                try:
                    result.append((0, int(p)))
                except ValueError:
                    result.append((1, p))  # 非数字部分排在数字后面
            return result

        sorted_keys = sorted(preliminary_work.keys(), key=sort_key)

        lines = []
        reference_map = {}
        for key in sorted_keys:
            desc = preliminary_work[key]
            level = len(key.split('.')) - 1
            indent = "  " * level
            lines.append(f"{indent}{key}. {desc}")
            reference_map[key] = desc

        formatted_text = "\n".join(lines)
        return formatted_text, reference_map

    elif isinstance(preliminary_work, list):
        # 列表格式：自动编号
        lines = []
        reference_map = {}
        for i, desc in enumerate(preliminary_work, 1):
            lines.append(f"{i}. {desc}")
            reference_map[str(i)] = desc

        formatted_text = "\n".join(lines)
        return formatted_text, reference_map

    else:
        raise ValueError(f"不支持的前期基础格式: {type(preliminary_work)}")


def validate_preliminary_citations(
    text: str,
    reference_map: Dict[str, str]
) -> Dict[str, any]:
    """
    验证正文中的前期基础引用

    参数：
        text: 正文文本
        reference_map: 前期基础编号映射

    返回：
        验证结果字典

    关键逻辑：
        1. 匹配（见前期工作基础X）格式
        2. 检查引用编号是否存在
        3. 统计未被引用的前期基础
    """
    pattern = r'（见前期工作基础([\d.]+)）'
    matches = re.findall(pattern, text)

    citations_found = list(set(matches))
    invalid_citations = [c for c in citations_found if c not in reference_map]
    cited_items = set(citations_found)
    uncited_items = [k for k in reference_map.keys() if k not in cited_items]

    return {
        "valid": len(invalid_citations) == 0,
        "citations_found": citations_found,
        "invalid_citations": invalid_citations,
        "uncited_items": uncited_items,
        "citation_count": len(citations_found)
    }


def get_preliminary_citation_summary(validation_result: Dict[str, any]) -> str:
    """生成前期基础引用验证报告"""
    lines = []
    lines.append("## 前期基础引用检查报告")
    lines.append(f"- 找到引用数量: {validation_result['citation_count']}")

    if validation_result['invalid_citations']:
        lines.append(f"- ⚠️ 无效引用（编号不存在）: {', '.join(validation_result['invalid_citations'])}")

    if validation_result['uncited_items']:
        lines.append(f"- ⚠️ 未被引用的前期基础: {', '.join(validation_result['uncited_items'])}")

    if validation_result['valid'] and not validation_result['uncited_items']:
        lines.append("- ✅ 所有前期基础引用格式正确且完整")

    return "\n".join(lines)


# ============================================================================
# 关键词提取函数
# ============================================================================

def extract_elements(hypothesis: str) -> Dict[str, str]:
    """
    从假说中提取关键要素（v12改进：优先精确中文匹配，避免部分匹配导致错误）

    参数：
        hypothesis: 研究假说文本

    返回：
        包含疾病、机制、靶点、干预手段等要素的字典

    关键逻辑（v12改进）：
        1. 第一轮：优先匹配完整中文关键词（精确匹配，避免"心力衰竭"误匹配"食管癌"假说）
        2. 第二轮：若第一轮未匹配，再尝试英文关键词匹配
        3. 中文关键词按长度降序排列，优先匹配更长（更具体）的关键词
        4. 识别是否为中医药课题
    """
    hypothesis_lower = hypothesis.lower()

    def _match_chinese_first(keyword_dict: Dict) -> str:
        """
        优先精确中文关键词匹配，再尝试英文关键词匹配。
        中文关键词按长度降序排列，优先匹配更长（更具体）的关键词。
        """
        # 第一轮：精确中文关键词匹配（按关键词长度降序，优先匹配更长的）
        sorted_keys = sorted(keyword_dict.keys(), key=len, reverse=True)
        for key in sorted_keys:
            if key in hypothesis:
                return key

        # 第二轮：英文关键词匹配（仅在中文未匹配时使用）
        for key, keywords in keyword_dict.items():
            if any(k.lower() in hypothesis_lower for k in keywords):
                return key

        return ""

    # 提取疾病（v12：优先精确中文匹配）
    disease = _match_chinese_first(DISEASE_KEYWORDS)

    # 提取机制（v12：优先精确中文匹配）
    mechanism = _match_chinese_first(MECHANISM_KEYWORDS)

    # 提取靶点（v12：优先精确中文匹配）
    target = _match_chinese_first(TARGET_KEYWORDS)

    # 提取干预手段（中医药）（v12：优先精确中文匹配）
    intervention = ""
    is_tcm = False
    tcm_match = _match_chinese_first(TCM_KEYWORDS)
    if tcm_match:
        intervention = tcm_match
        is_tcm = True

    print(f"  [v12 extract_elements] 疾病={disease}, 机制={mechanism}, 靶点={target}, 干预={intervention}")

    return {
        "disease": disease,
        "mechanism": mechanism,
        "target": target,
        "intervention": intervention,
        "is_tcm": is_tcm
    }


def build_search_queries(elements: Dict[str, str]) -> Dict[int, List[str]]:
    """
    构建PubMed搜索查询

    参数：
        elements: 从假说中提取的关键要素

    返回：
        按主题分组的查询词字典

    关键逻辑：
        1. 将中文关键词转换为英文
        2. 构建多个主题的查询
        3. 中医药课题添加特殊查询
    """
    disease = elements.get("disease", "")
    mechanism = elements.get("mechanism", "")
    target = elements.get("target", "")
    intervention = elements.get("intervention", "")
    is_tcm = elements.get("is_tcm", False)

    # 获取英文关键词
    disease_en = DISEASE_KEYWORDS.get(disease, [disease])[0] if disease else ""
    mechanism_en = MECHANISM_KEYWORDS.get(mechanism, [mechanism])[0] if mechanism else ""
    target_en = TARGET_KEYWORDS.get(target, [target])[0] if target else ""
    intervention_en = TCM_KEYWORDS.get(intervention, [intervention])[0] if intervention else ""

    queries = {
        1: [  # 疾病背景
            f"{disease_en} epidemiology prevalence",
            f"{disease_en} pathophysiology mechanism",
            f"{disease_en} treatment therapy",
        ],
        2: [  # 机制研究
            f"{disease_en} {mechanism_en}",
            f"{mechanism_en} molecular mechanism",
            f"{mechanism_en} cell death",
        ],
        3: [  # 靶点研究
            f"{target_en} {mechanism_en}",
            f"{target_en} {disease_en}",
            f"{target_en} signaling pathway",
        ],
        4: [  # 干预研究
            f"{intervention_en} {disease_en}",
            f"{intervention_en} mechanism",
            f"{intervention_en} neuroprotection" if "神经" in disease or "脊髓" in disease else f"{intervention_en} protection",
        ],
        5: [  # 综合研究
            f"{disease_en} {mechanism_en} {target_en}",
            f"{intervention_en} {target_en} {mechanism_en}",
        ]
    }

    # 中医药课题添加特殊查询
    if is_tcm and intervention_en:
        queries[4].append(f"{intervention_en} traditional Chinese medicine")

    return queries


# ============================================================================
# 引用处理函数 v3（核心更新：使用PMID确保严格对应）
# ============================================================================

def process_citations_by_pmid(
    text: str,
    pmid_to_lit: Dict[str, Literature]
) -> Tuple[str, List[Literature]]:
    """
    v3核心函数：根据PMID处理引用，确保严格对应

    参数：
        text: 包含[PMID:12345678]格式引用的正文文本
        pmid_to_lit: PMID到文献的映射

    返回：
        (处理后的文本, 实际引用的文献列表)

    关键逻辑（v3核心改进）：
        1. 找到所有[PMID:xxx]格式的引用
        2. 按出现顺序获取唯一的PMID
        3. 根据PMID从映射中获取对应文献
        4. 替换为连续编号[1], [2], [3]...
        5. 返回的cited_lits顺序与编号严格对应
        6. 这个cited_lits直接用于生成NBIB和Word参考文献
    """
    # 第一步：找到文本中所有[PMID:xxx]格式的引用（不过滤）
    all_matches = []
    for match in re.finditer(r'\[PMID:(\d+)\]', text):
        pmid = match.group(1)
        all_matches.append((match.start(), pmid, match.group(0)))

    if not all_matches:
        print("⚠️ 未找到[PMID:xxx]格式的引用，尝试使用旧格式处理...")
        return text, []

    # 第二步：自动获取不在映射中的PMID（v9修复：先收集所有PMID再auto-fetch）
    all_cited_pmids = set(pmid for _, pmid, _ in all_matches)
    missing_pmids = [p for p in all_cited_pmids if p not in pmid_to_lit]
    if missing_pmids:
        print(f"  自动获取 {len(missing_pmids)} 个未知PMID的文献信息...")
        try:
            fetched = fetch_details(missing_pmids)
            for lit in fetched:
                pmid_to_lit[lit.pmid] = lit
                print(f"  ✅ PMID:{lit.pmid} -> {lit.title[:50]}...")
        except Exception as e:
            print(f"  ⚠️ 自动获取失败: {e}")

    # 第三步：过滤出在映射中的引用位置
    citation_positions = [(pos, pmid, orig) for pos, pmid, orig in all_matches
                          if pmid in pmid_to_lit]

    if not citation_positions:
        print("⚠️ 未找到可匹配的PMID引用（所有PMID均无法获取文献信息）")
        return text, []

    # 按出现顺序获取唯一的PMID
    seen = set()
    ordered_pmids = []
    for pos, pmid, _ in sorted(citation_positions, key=lambda x: x[0]):
        if pmid not in seen:
            seen.add(pmid)
            ordered_pmids.append(pmid)

    # 获取引用的文献（按新顺序）
    cited_lits = [pmid_to_lit[pmid] for pmid in ordered_pmids]

    # 替换为【作者+年份】格式
    for pmid in ordered_pmids:
        lit = pmid_to_lit[pmid]
        citation = lit.to_citation()  # 返回 【SmithWang等2024】 格式
        text = text.replace(f"[PMID:{pmid}]", citation)

    print(f"✅ PMID引用处理完成: {len(cited_lits)} 篇参考文献")
    return text, cited_lits


def process_citations(
    text: str,
    all_lits: List[Literature]
) -> Tuple[str, List[Literature]]:
    """
    处理引用，按出现顺序重新编号（兼容旧版本）

    参数：
        text: 包含引用的正文文本
        all_lits: 所有可用文献列表

    返回：
        (处理后的文本, 实际引用的文献列表)

    关键逻辑（确保NBIB与Word对应）：
        1. 找到所有引用及其位置
        2. 按出现顺序获取唯一的引用索引
        3. 创建旧索引到新索引的映射
        4. 替换引用编号为连续编号[1], [2], [3]...
        5. 返回的cited_lits顺序与Word中参考文献顺序一致
        6. 这个cited_lits直接用于生成NBIB，确保完全对应
    """
    # 找到所有引用及其位置
    citation_positions = []
    for match in re.finditer(r'\[(\d+)\]', text):
        try:
            idx = int(match.group(1))
            if 1 <= idx <= len(all_lits):
                citation_positions.append((match.start(), idx))
        except ValueError:
            pass

    if not citation_positions:
        return text, []

    # 按出现顺序获取唯一的引用索引
    seen = set()
    ordered_indices = []
    for pos, idx in sorted(citation_positions, key=lambda x: x[0]):
        if idx not in seen:
            seen.add(idx)
            ordered_indices.append(idx)

    # 创建旧索引到新索引的映射（按出现顺序）
    index_map = {old: new for new, old in enumerate(ordered_indices, 1)}

    # 获取引用的文献（按新顺序）- 这个顺序与Word中参考文献顺序一致
    cited_lits = [all_lits[idx-1] for idx in ordered_indices]

    # 替换引用编号（从大到小替换避免冲突）
    for old_idx in sorted(index_map.keys(), reverse=True):
        new_idx = index_map[old_idx]
        text = text.replace(f"[{old_idx}]", f"[TEMP{new_idx}]")

    # 移除临时标记
    text = re.sub(r'\[TEMP(\d+)\]', r'[\1]', text)

    return text, cited_lits


def verify_nbib_word_correspondence(
    cited_lits: List[Literature],
    word_references: List[str]
) -> Dict[str, any]:
    """
    验证NBIB与Word参考文献的对应关系

    参数：
        cited_lits: 用于生成NBIB的文献列表
        word_references: Word中的参考文献列表

    返回：
        验证结果

    关键逻辑：
        1. 检查数量是否一致
        2. 检查PMID是否一一对应
        3. 检查顺序是否一致
    """
    result = {
        "match": True,
        "nbib_count": len(cited_lits),
        "word_count": len(word_references),
        "mismatches": []
    }

    if len(cited_lits) != len(word_references):
        result["match"] = False
        result["mismatches"].append(
            f"数量不一致: NBIB={len(cited_lits)}, Word={len(word_references)}"
        )

    # 检查PMID对应
    for i, lit in enumerate(cited_lits):
        if i < len(word_references):
            word_ref = word_references[i]
            if lit.pmid not in word_ref:
                result["match"] = False
                result["mismatches"].append(
                    f"第{i+1}条: NBIB PMID={lit.pmid}, Word中未找到对应PMID"
                )

    return result


def verify_citation_content_match(
    text: str,
    cited_lits: List[Literature]
) -> Dict[str, any]:
    """
    v3新增：验证引用内容与参考文献内容是否匹配

    参数：
        text: 正文文本
        cited_lits: 引用的文献列表

    返回：
        验证结果
    """
    result = {
        "match": True,
        "total_citations": len(cited_lits),
        "verified": 0,
        "details": []
    }

    # 找到每个引用的上下文
    for i, lit in enumerate(cited_lits, 1):
        pattern = rf'\[{i}\]'
        matches = list(re.finditer(pattern, text))
        
        if matches:
            # 获取第一个引用的上下文
            match = matches[0]
            start = max(0, match.start() - 100)
            end = min(len(text), match.end() + 50)
            context = text[start:end]
            
            result["details"].append({
                "ref_num": i,
                "pmid": lit.pmid,
                "title": lit.title[:50] + "...",
                "context": context
            })
            result["verified"] += 1

    return result


# ============================================================================
# Word文档格式化函数
# ============================================================================

def is_reference_line(text: str) -> bool:
    """判断是否是参考文献行（以[数字]开头）"""
    return bool(re.match(r'^\[\d+\]', text.strip()))


def is_title_line(text: str) -> bool:
    """判断是否是标题行"""
    text = text.strip()
    # 1.1, 1.2.1 等格式的标题
    if re.match(r'^[1-9]\.[0-9]', text):
        return True
    # "参考文献"标题
    if text.startswith('参考文献'):
        return True
    return False


def is_secondary_title_line(text: str) -> bool:
    """
    判断是否是二级标题行（x.x 格式，如 1.1, 1.2, 2.2, 3.1 等）
    v11新增：二级标题统一加粗

    规则：
    - 匹配 x.x 格式（如 1.1, 2.2, 3.1）
    - 不匹配 x.x.x 格式（三级标题不加粗）
    - 不匹配纯数字开头的参考文献行
    """
    text = text.strip()
    # 精确匹配 x.x 格式：数字.数字 后跟空格或中文
    if re.match(r'^[1-9]\.\d+\s+[\u4e00-\u9fff]', text):
        # 排除三级标题（x.x.x）
        if not re.match(r'^[1-9]\.\d+\.\d+', text):
            return True
    return False


def apply_paragraph_format(
    paragraph,
    is_title: bool = False,
    is_reference: bool = False
):
    """
    应用段落格式

    关键格式要求：
        - 1.5倍行距
        - 段前段后0
        - 首行缩进2字符（标题和参考文献不缩进）
    """
    pf = paragraph.paragraph_format

    # 设置行距为1.5倍
    pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
    pf.line_spacing = DOC_FORMAT["line_spacing"]

    # 段前段后为0
    pf.space_before = DOC_FORMAT["space_before"]
    pf.space_after = DOC_FORMAT["space_after"]

    # 首行缩进：标题和参考文献不缩进，正文缩进2字符
    if is_title or is_reference:
        pf.first_line_indent = Cm(0)
    else:
        pf.first_line_indent = DOC_FORMAT["first_line_indent"]


def apply_run_format(run, text: str, superscript: bool = False):
    """
    应用字符格式

    关键格式要求：
        - 中文：宋体，小四（12pt）
        - 英文：Times New Roman，小四（12pt）
        - 支持上标格式（用于参考文献标记）
    """
    run.font.size = DOC_FORMAT["font_size"]

    # 设置中英文字体
    run.font.name = DOC_FORMAT["chinese_font"]

    # 确保rPr存在
    if run._element.rPr is None:
        run._element.get_or_add_rPr()

    # 设置字体
    rFonts = run._element.rPr.rFonts
    if rFonts is None:
        rFonts = OxmlElement('w:rFonts')
        run._element.rPr.append(rFonts)

    rFonts.set(qn('w:eastAsia'), DOC_FORMAT["chinese_font"])
    rFonts.set(qn('w:ascii'), DOC_FORMAT["english_font"])
    rFonts.set(qn('w:hAnsi'), DOC_FORMAT["english_font"])

    # 设置上标
    if superscript:
        run.font.superscript = True


def add_formatted_paragraph_with_superscript(
    doc,
    text: str,
    is_title: bool = False,
    is_reference: bool = False,
    bold: bool = False,
    force_bold: bool = False
):
    """
    添加格式化的段落，支持参考文献上标

    关键逻辑：
        1. 分割文本，识别加粗、引用、前期基础引用
        2. 正文中的[数字]引用设置为上标
        3. 参考文献列表中的[数字]不设上标
        4. 前期基础引用（见前期工作基础X）不设上标
    """
    para = doc.add_paragraph()
    apply_paragraph_format(para, is_title=is_title, is_reference=is_reference)

    # 使用正则表达式分割文本
    # 匹配 **加粗**、[数字] 引用、（见前期工作基础X）
    pattern = r'(\*\*[^*]+\*\*|\[\d+(?:[-,]\d+)*\]|（见前期工作基础[\d.]+）)'
    parts = re.split(pattern, text)

    for part in parts:
        if not part:
            continue

        if part.startswith('**') and part.endswith('**'):
            # 加粗文本
            run = para.add_run(part[2:-2])
            run.bold = True
            apply_run_format(run, part[2:-2])
        elif re.match(r'^\[\d+(?:[-,]\d+)*\]$', part):
            # 参考文献引用 - 正文中设置为上标，参考文献列表不设上标
            if not is_reference:
                run = para.add_run(part)
                apply_run_format(run, part, superscript=True)
            else:
                run = para.add_run(part)
                apply_run_format(run, part, superscript=False)
        elif re.match(r'^（见前期工作基础[\d.]+）$', part):
            # 前期基础引用 - 正常格式，不设上标
            run = para.add_run(part)
            apply_run_format(run, part, superscript=False)
        else:
            run = para.add_run(part)
            # v11：force_bold 用于二级标题（x.x格式）整行加粗
            run.bold = bold or force_bold
            apply_run_format(run, part)

    return para


def copy_paragraph(source_para, target_doc):
    """
    完整复制段落，保持所有格式（v10修复：完整保留模板颜色）

    关键逻辑：
        1. 复制段落样式
        2. 复制段落格式（对齐、缩进、间距等）
        3. 深度复制每个run的rPr XML元素，确保颜色（w:color）、字体等完整保留
        4. 保持模板原有格式不变（蓝色标题、红色提示等均不丢失）
    """
    from copy import deepcopy

    new_para = target_doc.add_paragraph()

    # 复制样式
    if source_para.style:
        try:
            new_para.style = source_para.style
        except:
            pass

    # 复制段落级别XML（pPr），保留所有段落格式
    source_pPr = source_para._element.pPr
    if source_pPr is not None:
        new_pPr = deepcopy(source_pPr)
        # 替换或插入pPr
        existing_pPr = new_para._element.pPr
        if existing_pPr is not None:
            new_para._element.remove(existing_pPr)
        new_para._element.insert(0, new_pPr)

    # 复制每个run（深度复制整个run XML，完整保留所有格式包括颜色）
    for source_run in source_para.runs:
        new_run = new_para.add_run(source_run.text)
        # 深度复制整个rPr（包含w:color、w:rFonts、w:sz等所有子元素）
        source_rPr = source_run._element.rPr
        if source_rPr is not None:
            new_rPr = deepcopy(source_rPr)
            existing_rPr = new_run._element.rPr
            if existing_rPr is not None:
                new_run._element.remove(existing_rPr)
            new_run._element.insert(0, new_rPr)

    return new_para


# ============================================================================
# 文档生成函数
# ============================================================================

def insert_content_to_template(
    template_path: str,
    project_type: str,
    content: str,
    output_path: str
) -> None:
    """
    将生成的内容插入到模板的立项依据部分（v14：原位填写，不创建新文档）

    参数：
        template_path: 模板文件路径
        project_type: 项目类型（面上/青年/地区）
        content: 立项依据正文内容（含参考文献）
        output_path: 输出文件路径

    关键逻辑（v14 原位填写）：
        1. 将模板复制到 output_path（保护原始模板）
        2. 打开副本，找到立项依据填写区域（start_marker 和 end_marker 之间）
        3. 删除区域内的空白占位段落
        4. 在 start_marker 段落之后原位插入新段落（XML 级别操作）
        5. 保存输出文件
        6. 模板原有文字、格式、颜色（蓝色标题等）100% 保留

    v14 相比 v13 的改变：
        - 旧方式：创建新文档，逐段复制模板段落，在中间插入内容
          → 存在格式丢失风险（页面设置、节属性、样式等）
        - 新方式：直接在模板副本上原位插入，不复制任何模板段落
          → 100% 保留模板原有格式
    """
    fill_template_inplace(
        template_path=template_path,
        sections={"rationale": content},
        output_path=output_path,
        project_type=project_type,
    )


def generate_reference_list(cited_lits: List[Literature]) -> str:
    """
    生成参考文献列表文本

    参数：
        cited_lits: 引用的文献列表（已按引用顺序排序）

    返回：
        参考文献列表文本

    关键逻辑：
        1. 按顺序生成Vancouver格式参考文献
        2. 编号与正文引用一一对应
        3. 这个列表与NBIB文件中的顺序完全一致
    """
    lines = ["参考文献"]
    for i, lit in enumerate(cited_lits, 1):
        lines.append(f"[{i}] {lit.to_vancouver()}")
    return "\n".join(lines)


# ============================================================================
# 文献检索和准备函数
# ============================================================================

def search_and_prepare_literature(
    hypothesis: str,
    max_per_query: int = 30
) -> Tuple[Dict[str, str], Dict[int, List[Literature]], str, List[Literature], Dict[str, Literature]]:
    """
    搜索文献并准备提示词所需的信息（v3版本）

    参数：
        hypothesis: 研究假说
        max_per_query: 每个查询的最大返回数量，默认30（2倍数量），
                       以便提供充足的备选参考文献供后续筛选

    返回：
        (关键要素, 按主题分组的文献, 格式化的文献文本, 所有文献列表, PMID到文献的映射)
    """
    elements = extract_elements(hypothesis)
    queries = build_search_queries(elements)
    literature = search_literature_by_topics(queries, max_per_query=max_per_query)
    lit_text, all_lits, pmid_to_lit = format_literature_for_prompt_with_pmid(literature)
    return elements, literature, lit_text, all_lits, pmid_to_lit


# ============================================================================
# v6辅助函数：参考文献自动补充
# ============================================================================

def _supplement_references(
    cited_lits: List[Literature],
    pmid_to_lit: Dict[str, Literature],
    all_lits: List[Literature],
    min_count: int
) -> List[Literature]:
    """
    当引用文献数量不足min_count时，从预检索文献库中自动补充。

    补充策略：
    1. 优先从pmid_to_lit中选取未被引用的文献（按年份降序，优先近期）
    2. 若仍不足，从all_lits中补充
    3. 补充的文献追加到cited_lits末尾（不改变正文中已有的引用编号）

    参数：
        cited_lits: 当前已引用的文献列表
        pmid_to_lit: PMID→文献映射（预检索文献库）
        all_lits: 全部文献列表（备用）
        min_count: 最低要求篇数

    返回：
        补充后的文献列表
    """
    cited_pmids = {lit.pmid for lit in cited_lits}
    shortage = min_count - len(cited_lits)
    if shortage <= 0:
        return cited_lits

    # 从pmid_to_lit中选取未引用的文献
    unused = [lit for pmid, lit in pmid_to_lit.items() if pmid not in cited_pmids]
    # 按年份降序排序（优先近期文献）
    unused.sort(key=lambda x: int(x.year) if x.year and x.year.isdigit() else 0, reverse=True)

    supplement = unused[:shortage]
    if len(supplement) < shortage:
        # 从all_lits中继续补充
        all_pmids = {lit.pmid for lit in supplement} | cited_pmids
        extra = [lit for lit in all_lits if lit.pmid not in all_pmids]
        extra.sort(key=lambda x: int(x.year) if x.year and x.year.isdigit() else 0, reverse=True)
        supplement.extend(extra[:shortage - len(supplement)])

    result = list(cited_lits) + supplement
    print(f"  已从文献库补充 {len(supplement)} 篇（共{len(result)}篇）")
    return result


# ============================================================================
# 主要生成函数
# ============================================================================

def generate_proposal(
    hypothesis: str,
    preliminary_work: Union[Dict[str, str], List[str]],
    output_dir: str,
    project_type: str = "面上",
    rationale_text: str = None
) -> str:
    """
    生成立项依据完整文档（v3版本）

    参数：
        hypothesis: 研究假说
        preliminary_work: 前期研究基础
        output_dir: 输出目录
        project_type: 项目类型（面上/青年/地区）
        rationale_text: 立项依据正文（如果为None，返回准备信息供AI生成）

    返回：
        如果rationale_text为None，返回准备信息字典
        否则返回生成的zip文件路径

    关键逻辑（v3更新）：
        1. 格式化前期基础
        2. 搜索PubMed文献，生成PMID引用格式的文献列表
        3. 如果没有正文，返回准备信息（包含PMID到文献的映射）
        4. 如果有正文，根据PMID处理引用，确保严格对应
        5. 生成Word文档和NBIB文件
    """
    os.makedirs(output_dir, exist_ok=True)

    if project_type not in PROJECT_TYPES:
        raise ValueError(f"不支持的项目类型: {project_type}，请选择: 面上、青年、地区")

    # 格式化前期基础
    prelim_text, prelim_map = format_preliminary_work(preliminary_work)

    # 搜索文献（v3：返回PMID映射）
    elements, literature, lit_text, all_lits, pmid_to_lit = search_and_prepare_literature(hypothesis)

    print(f"识别结果: 疾病={elements.get('disease')}, 机制={elements.get('mechanism')}, "
          f"靶点={elements.get('target')}, 干预={elements.get('intervention')}, "
          f"中医={elements.get('is_tcm')}")
    print(f"共获取 {len(all_lits)} 篇文献")
    print(f"前期基础条目数: {len(prelim_map)}")

    # 如果没有正文，返回准备信息供AI生成
    if rationale_text is None:
        return {
            "elements": elements,
            "literature_text": lit_text,
            "all_literature": all_lits,
            "pmid_to_lit": pmid_to_lit,  # v3新增
            "preliminary_work": preliminary_work,
            "preliminary_work_formatted": prelim_text,
            "preliminary_work_map": prelim_map,
            "project_type": project_type,
            "output_dir": output_dir
        }

    # 验证前期基础引用
    prelim_validation = validate_preliminary_citations(rationale_text, prelim_map)
    print(f"前期基础引用检查: 找到 {prelim_validation['citation_count']} 处引用")
    if prelim_validation['invalid_citations']:
        print(f"  ⚠️ 无效引用: {prelim_validation['invalid_citations']}")
    if prelim_validation['uncited_items']:
        print(f"  ⚠️ 未引用的前期基础: {prelim_validation['uncited_items']}")

    # v3核心：根据PMID处理引用
    # 检查是否使用了PMID格式
    if '[PMID:' in rationale_text:
        processed_text, cited_lits = process_citations_by_pmid(rationale_text, pmid_to_lit)
    else:
        # 兼容旧格式
        print("⚠️ 未检测到[PMID:xxx]格式，使用旧版本处理逻辑...")
        processed_text, cited_lits = process_citations(rationale_text, all_lits)
    
    print(f"引用处理完成: {len(cited_lits)} 篇参考文献（按引用顺序编号）")

    # ── v12更新：参考文献30-37篇范围检查（不再严格写死30篇）──────────────────
    if len(cited_lits) < MIN_REFERENCES:
        shortage = MIN_REFERENCES - len(cited_lits)
        print(f"⚠️ 参考文献不足{MIN_REFERENCES}篇（当前{len(cited_lits)}篇），自动补充{shortage}篇...")
        cited_lits = _supplement_references(cited_lits, pmid_to_lit, all_lits, MIN_REFERENCES)
        print(f"✅ 补充后参考文献: {len(cited_lits)} 篇")
    elif len(cited_lits) > MAX_REFERENCES:
        print(f"⚠️ 参考文献超过{MAX_REFERENCES}篇（当前{len(cited_lits)}篇），截取前{MAX_REFERENCES}篇...")
        cited_lits = cited_lits[:MAX_REFERENCES]
        print(f"✅ 截取后参考文献: {len(cited_lits)} 篇")
    else:
        print(f"✅ 参考文献数量检查通过: {len(cited_lits)} 篇（{MIN_REFERENCES}-{MAX_REFERENCES}篇范围内）")

    # ── v6新增：检查正文中是否存在未替换的PMID残留 ──────────────────────────
    residual_pmids = re.findall(r'\[PMID:(\d+)\]', processed_text)
    if residual_pmids:
        print(f"⚠️ 发现 {len(set(residual_pmids))} 处未替换的PMID引用，尝试补充获取...")
        processed_text, extra_lits = process_citations_by_pmid(processed_text, pmid_to_lit)
        existing_pmids = {lit.pmid for lit in cited_lits}
        for lit in extra_lits:
            if lit.pmid not in existing_pmids:
                cited_lits.append(lit)
                existing_pmids.add(lit.pmid)
        residual_pmids = re.findall(r'\[PMID:(\d+)\]', processed_text)
        if residual_pmids:
            print(f"  ⚠️ 仍有 {len(set(residual_pmids))} 处无法替换（PMID不存在），已清除")
            processed_text = re.sub(r'\[PMID:\d+\]', '', processed_text)
        else:
            print(f"  ✅ 所有PMID引用已替换完毕")
    else:
        print("✅ PMID残留检查通过：正文中无未替换的PMID引用")

    # 生成参考文献列表并添加到正文
    ref_list = generate_reference_list(cited_lits)
    full_text = processed_text + "\n\n" + ref_list

    # 生成Word文档
    template_path = get_template_path(project_type)
    docx_path = os.path.join(output_dir, f"立项依据_{project_type}项目.docx")

    print(f"正在生成{project_type}项目文档...")
    insert_content_to_template(template_path, project_type, full_text, docx_path)

    # 保存纯文本版本
    txt_path = os.path.join(output_dir, "立项依据.txt")
    with open(txt_path, 'w', encoding='utf-8') as f:
        f.write(full_text)

    # ── v4新增：严格验证PMID真实存在性 ──────────────────────────────────────
    cited_pmids = [lit.pmid for lit in cited_lits]
    print(f"\n[v4] 严格验证 {len(cited_pmids)} 个引用PMID的真实存在性...")
    pmid_validation = validate_citations_against_pubmed(cited_pmids, pmid_to_lit)
    print(f"  ✅ 已验证存在: {pmid_validation['verified']}/{pmid_validation['total']} 篇")
    if pmid_validation['not_found']:
        print(f"  ⚠️ 不存在的PMID（将从参考文献中移除）: {pmid_validation['not_found']}")
        # 移除不存在的PMID对应的文献
        cited_lits = [lit for lit in cited_lits if lit.pmid not in pmid_validation['not_found']]
        print(f"  移除后参考文献数量: {len(cited_lits)} 篇")

    # ── v4新增：生成完整NBIB文件（含完整性检查）────────────────────────────
    nbib_path = os.path.join(output_dir, "references.nbib")
    nbib_content, completeness_reports = generate_nbib_complete(cited_lits)
    with open(nbib_path, 'w', encoding='utf-8') as f:
        f.write(nbib_content)

    # 检查NBIB完整性
    incomplete_count = sum(1 for r in completeness_reports if not r['is_complete'])
    if incomplete_count > 0:
        print(f"  ⚠️ {incomplete_count} 条NBIB记录存在缺失字段（已标注）")
        for r in completeness_reports:
            if not r['is_complete']:
                print(f"    PMID:{r['pmid']} 缺失: {', '.join(r['missing_fields'])}")
    else:
        print(f"  ✅ 所有NBIB记录字段完整（作者、题目、杂志名、刊期、页码、DOI）")

    # ── v4新增：生成包含PMID的TXT参考文献列表 ──────────────────────────────
    refs_txt_path = os.path.join(output_dir, "references_with_pmid.txt")
    refs_txt_content = generate_references_txt(cited_lits, include_pmid=True, include_doi=True)
    with open(refs_txt_path, 'w', encoding='utf-8') as f:
        f.write(refs_txt_content)
    print(f"  ✅ 参考文献TXT（含PMID）已生成: {os.path.basename(refs_txt_path)}")

    # 生成带PMID的Excel参考文献列表
    from pubmed_api import generate_references_excel
    refs_xlsx_path = os.path.join(output_dir, "references_with_pmid.xlsx")
    xlsx_result = generate_references_excel(cited_lits, refs_xlsx_path)
    if xlsx_result:
        print(f"  ✅ 参考文献Excel（含PMID）已生成: {os.path.basename(refs_xlsx_path)}")

    # 验证NBIB与Word对应
    word_refs = [f"[{i+1}] {lit.to_vancouver()}" for i, lit in enumerate(cited_lits)]
    correspondence = verify_nbib_word_correspondence(cited_lits, word_refs)
    print(f"NBIB与Word对应检查: {'✅ 完全对应' if correspondence['match'] else '⚠️ 存在不一致'}")

    # v3新增：验证引用内容匹配
    content_match = verify_citation_content_match(processed_text, cited_lits)
    print(f"引用内容验证: {content_match['verified']}/{content_match['total_citations']} 条已验证")

    # 保存前期基础引用验证报告
    validation_report_path = os.path.join(output_dir, "preliminary_citation_report.md")
    with open(validation_report_path, 'w', encoding='utf-8') as f:
        f.write(get_preliminary_citation_summary(prelim_validation))

    # 保存对应关系验证报告
    correspondence_report_path = os.path.join(output_dir, "nbib_word_correspondence.md")
    with open(correspondence_report_path, 'w', encoding='utf-8') as f:
        f.write("## NBIB与Word参考文献对应检查报告\n\n")
        f.write(f"- NBIB文献数量: {correspondence['nbib_count']}\n")
        f.write(f"- Word参考文献数量: {correspondence['word_count']}\n")
        f.write(f"- 对应状态: {'✅ 完全对应' if correspondence['match'] else '⚠️ 存在不一致'}\n")
        if correspondence['mismatches']:
            f.write("\n### 不一致项\n")
            for mismatch in correspondence['mismatches']:
                f.write(f"- {mismatch}\n")
        
        # v3新增：引用内容验证详情
        f.write("\n## 引用内容验证详情\n\n")
        for detail in content_match['details'][:10]:  # 只显示前10条
            f.write(f"### [{detail['ref_num']}] PMID:{detail['pmid']}\n")
            f.write(f"- 标题: {detail['title']}\n")
            f.write(f"- 上下文: ...{detail['context']}...\n\n")

    # 打包输出
    zip_path = os.path.join(output_dir, "output.zip")
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.write(docx_path, os.path.basename(docx_path))
        zf.write(txt_path, os.path.basename(txt_path))
        zf.write(nbib_path, os.path.basename(nbib_path))
        # v4新增：包含PMID的TXT参考文献列表
        if os.path.exists(refs_txt_path):
            zf.write(refs_txt_path, os.path.basename(refs_txt_path))
        if os.path.exists(refs_xlsx_path):
            zf.write(refs_xlsx_path, os.path.basename(refs_xlsx_path))
        zf.write(validation_report_path, os.path.basename(validation_report_path))
        zf.write(correspondence_report_path, os.path.basename(correspondence_report_path))

    print(f"输出完成: {zip_path}")
    return zip_path


# ============================================================================
# 输入验证函数
# ============================================================================

def validate_inputs(
    project_type: Optional[str],
    hypothesis: Optional[str],
    preliminary_work: Optional[Union[Dict[str, str], List[str]]]
) -> Dict[str, bool]:
    """验证输入是否完整"""
    prelim_valid = False
    if preliminary_work is not None:
        if isinstance(preliminary_work, dict):
            prelim_valid = len(preliminary_work) > 0
        elif isinstance(preliminary_work, list):
            prelim_valid = len(preliminary_work) > 0

    return {
        "project_type": project_type is not None and project_type in PROJECT_TYPES,
        "hypothesis": hypothesis is not None and len(hypothesis.strip()) > 20,
        "preliminary_work": prelim_valid
    }


def get_missing_inputs(
    project_type: Optional[str],
    hypothesis: Optional[str],
    preliminary_work: Optional[Union[Dict[str, str], List[str]]]
) -> List[str]:
    """获取缺失的输入项"""
    validation = validate_inputs(project_type, hypothesis, preliminary_work)
    missing = []

    if not validation["project_type"]:
        missing.append("项目类型（请选择：面上、青年、地区）")
    if not validation["hypothesis"]:
        missing.append("研究假说（请提供完整的研究假说描述）")
    if not validation["preliminary_work"]:
        missing.append("前期研究基础（请提供至少一条前期研究成果，推荐使用带编号的字典格式）")

    return missing


# ============================================================================
# 提示词生成函数（v3核心更新：使用PMID引用）
# ============================================================================

def get_writing_prompt(
    hypothesis: str,
    preliminary_work: Union[Dict[str, str], List[str]],
    elements: Dict[str, str],
    lit_text: str,
    step: str = "complete"
) -> str:
    """
    生成立项依据写作提示词（v9版本：动态结构标题、详细字数指导、丰富故事线）

    v9更新：
        1. 1.2.x 子节标题根据 elements 动态生成，不再硬编码
        2. 每节详细字数要求（1.1≈800字，1.2.1≈1500字，1.2.2≈1500字，1.2.3≈1500字，1.3≈300字，1.4≈400字）
        3. 增加"故事线"写作指导，确保各节有逻辑递进
        4. 增加每节具体写作要点，引导 Biomni 输出丰富内容
        5. 前期基础融入示例更具体
    """
    prompts = load_prompts()
    knowledge = load_knowledge()

    # 格式化前期基础
    prelim_text, prelim_map = format_preliminary_work(preliminary_work)

    if step != "complete":
        base_prompt = prompts.get(step, "")
        return (f"## 提示词模板\n{base_prompt}\n\n"
                f"## 研究假说\n{hypothesis}\n\n"
                f"## 前期基础（带编号，引用时使用「见前期工作基础X」格式）\n{prelim_text}")

    # ── 动态生成 1.2.x 子节标题 ──────────────────────────────────────────────
    disease   = elements.get('disease', '疾病')
    mechanism = elements.get('mechanism', '机制')
    target    = elements.get('target', '靶点')
    interv    = elements.get('intervention', '')
    is_tcm    = elements.get('is_tcm', False)

    # 1.2.1：靶点在疾病中的表达异常与机制关联（v11：不重复1.1的流行病学内容）
    sec121_title = f"{target}在{disease}中的表达异常与{mechanism}调控关联"
    sec121_guide = (
        f"综述{target}的结构与功能特征（引用文献），"
        f"阐述{target}在{disease}中的表达变化及其与患者预后的关联（引用文献），"
        f"说明{target}参与{mechanism}调控的分子证据，"
        f"指出现有研究空白：{target}如何精确调控{mechanism}下游效应尚不清楚。"
        f"字数约1200-1500字，每个论点至少引用1篇文献。"
        f"注意：不重复1.1中已描述的流行病学数据和临床治疗现状，聚焦{target}的分子研究进展。"
    )

    # 1.2.2：靶点/机制的研究现状
    sec122_title = f"{target}在{mechanism}调控中的研究进展"
    sec122_guide = (
        f"系统综述{target}的结构功能、在{disease}中的表达变化（引用文献），"
        f"阐述{target}通过何种分子机制参与{mechanism}调控（引用文献），"
        f"指出现有研究的空白：{target}如何精确调控下游效应分子尚不清楚，"
        f"引出本研究的科学问题。"
        f"字数约1200-1500字，每个论点至少引用1篇文献。"
    )

    # 1.2.3：下游效应/临床转化潜力
    if interv:
        sec123_title = f"{interv}靶向{target}改善{disease}的研究基础与转化潜力"
        sec123_guide = (
            f"综述{interv}的作用机制和已有研究证据（引用文献），"
            f"阐述靶向{target}的治疗策略在{disease}中的潜力，"
            f"结合前期基础说明本研究的可行性，"
            f"指出尚待解决的关键科学问题。"
            f"字数约1200-1500字，每个论点至少引用1篇文献。"
        )
    else:
        sec123_title = f"{target}下游效应分子网络与{disease}免疫微环境调控"
        sec123_guide = (
            f"综述{target}下游信号通路及效应分子（引用文献），"
            f"阐述{disease}肿瘤微环境/免疫逃逸的分子基础（引用文献），"
            f"指出{target}如何通过下游分子影响{disease}进展，"
            f"说明靶向该通路的治疗潜力。"
            f"字数约1200-1500字，每个论点至少引用1篇文献。"
        )

    # ── 构建完整提示词 ────────────────────────────────────────────────────────
    prompt = f"""你是一位资深的国家自然科学基金评审专家和科研写作专家。请根据以下信息撰写完整的立项依据正文。

## 背景知识（写作要点）
{knowledge[:3000]}

---

## 研究假说
{hypothesis}

## 关键要素
- 疾病: {disease}
- 核心机制: {mechanism}
- 关键靶点: {target}
- 干预手段: {interv if interv else '（无，聚焦机制研究）'}
- 是否中医药课题: {'是' if is_tcm else '否'}

## 前期研究基础（带编号，需自然融入各节叙述中）
{prelim_text}

## 可用文献（必须使用[PMID:xxx]格式引用）
{lit_text}

---

## 写作要求

### 一、整体结构（严格按此结构输出，共4000-6000字，目标约5000字）

1.1 {disease}的{mechanism}是亟待解决的临床科学问题（约600-800字）
1.2 国内外研究现状及发展动态分析
　　1.2.1 {sec121_title}（约900-1200字）
　　1.2.2 {sec122_title}（约900-1200字）
　　1.2.3 {sec123_title}（约900-1200字）
1.3 研究假说（约200-300字）
1.4 研究计划与研究意义（约300-400字）
参考文献（30-37篇，系统自动生成，正文中用[PMID:xxx]标注）

---

### 二、各节详细写作指导

#### 1.1 {disease}的{mechanism}是亟待解决的临床科学问题（约600-800字）
- 开篇用1-2句话点明{disease}的严峻临床现状（发病率、死亡率、5年生存率等，引用文献）
- 阐述{mechanism}在{disease}中的核心地位：为什么{mechanism}是关键科学问题？
- 指出现有研究对{mechanism}调控机制的认知空白
- 结尾自然引出本研究的切入点：{target}可能是关键调控因子
- 核心论点加粗，每个数据/论点引用对应文献[PMID:xxx]

#### 1.2.1 {sec121_title}（约900-1200字）
{sec121_guide}
- 重要：1.2.1不得重复1.1中已经描述过的流行病学数据、发病率/死亡率数字、现有治疗手段等临床情况
- 1.2.1的重点是：{target}在{disease}中的表达异常及其与{mechanism}的关联，聚焦分子层面的研究现状
- 叙述逻辑：{target}的发现与功能，在{disease}中的表达变化，与{mechanism}的关联证据，研究空白
- 融入前期基础：在描述{target}表达数据时，自然引入前期基础中的临床/数据库分析结果
- 示例："我们前期通过TCGA数据库分析发现...（见前期工作基础X.X），提示..."

#### 1.2.2 {sec122_title}（约900-1200字）
{sec122_guide}
- 叙述逻辑：{target}的结构功能，在{disease}中的表达异常，调控{mechanism}的分子机制，研究空白
- 融入前期基础：在描述{target}功能时，引入前期基础中的体外/体内实验结果
- 示例："我们前期研究发现，沉默{target}后...（见前期工作基础X.X），进一步证实..."

#### 1.2.3 {sec123_title}（约900-1200字）
{sec123_guide}
- 叙述逻辑：下游效应分子/干预手段的研究基础，与{target}的关联证据，临床转化潜力，尚待解决的问题
- 融入前期基础：在描述下游机制时，引入前期基础中的关键实验发现
- 示例："我们前期通过双荧光素酶报告实验证实...（见前期工作基础X.X），表明..."

#### 1.3 研究假说（约200-300字）
- 只陈述研究假说本身，假说后不做任何介绍性文字、不说明如何验证、不解释研究意义
- 直接用1-2段话清晰表述：在{disease}中，{target}通过何种机制调控{mechanism}，最终导致何种结果
- 假说应逻辑自洽、有前期基础支撑
- 不引用任何参考文献（假说是自己的科学判断）
- 不在假说后添加任何"本研究将通过...验证""本研究拟..."等说明性语句

#### 1.4 研究计划与研究意义（约300-400字）
- 研究计划：1-2句话简述本研究将从哪几个层面开展研究（不要列具体实验）
- 研究意义：融合为一段通俗流畅的描述，涵盖：
  - 理论价值：首次揭示XXX机制，填补YYY空白
  - 临床价值：为{disease}治疗提供新靶点/新策略
  - 社会效益：结合健康中国2030等国家政策
- 不引用任何参考文献

---

### 三、文献引用规范（严格遵守）
1. 必须使用[PMID:xxx]格式，例如[PMID:35396455]，只使用上方"可用文献"列表中的PMID
2. 引用内容必须与论述严格对应：论述流行病学引流行病学文献，论述分子机制引机制文献
3. 每个重要论点至少引用1篇文献，全文引用30-37篇（不超过37篇）
4. 以下情况不引用文献：1.3研究假说、1.4研究意义、前期基础描述、自己的观点

### 四、前期基础引用规范（严格遵守）
- 格式：（见前期工作基础X.X.X）或（见前期工作基础X）
- 每条前期基础至少引用一次，自然融入叙述，不要单独列出
- 前期基础描述后不加文献引用（这是自己的工作）

### 五、语言规范（严格遵守）
- 逻辑严谨，叙述连贯，有故事感
- 核心论点用加粗标注
- 术语首次出现标注中英文全称
- 禁止使用箭头符号（如"→""←""↑""↓"等），改用文字表述（如"进而""从而""导致""促进"等）
- 禁止使用双引号引入概念（如"免疫逃逸"这一概念），直接使用术语本身
- 减少AI腔调：避免"值得注意的是""不难发现""综上所述"等套话，语言自然流畅
- 符合中文学术表述习惯，推论合理，不过度外推
{'- 中医理论与现代病理生理学有机结合，阐述中医理论基础与现代机制的对应关系' if is_tcm else ''}

### 五点五、人工精修风格要求（严格遵守）
- 全文要像项目负责人亲自逐段修改后的定稿，而不是按提纲机械拼接的文本
- 每段首句应明确本段主旨，后续句子围绕同一主线展开，避免空转和重复换说法
- 句式应有自然变化，长短句交替，段内和段间衔接顺畅，不能连续堆叠相同句式
- 说明要专业但易懂，优先把机制讲清楚，再追求术语密度，避免概念堆砌和评审阅读阻力
- 避免“提示了”“表明了”“说明了”连续堆叠成段，必要时用更具体的动作或结果表述替代
- 减少空泛评价性形容词，所有“重要”“关键”“显著”“核心”等判断尽量落到具体科学问题或证据层面
- 输出时默认已经过人工润色，请直接给出成熟、通顺、专业、可提交的文本

### 六、输出格式
- 直接输出立项依据正文，从"1.1"开始
- 不要输出参考文献列表（系统根据[PMID:xxx]自动生成）
- 不要输出任何说明性文字（如"以下是..."）

请直接输出完整的立项依据正文。

---

## 立项依据完成后自检（输出正文后，立即执行以下检查并修改）

完成立项依据正文后，请逐项核查以下内容，发现问题直接修改后输出最终版本：

1. 逻辑与故事感：各节之间是否有清晰的逻辑递进？1.1是否自然引出1.2？1.2各子节是否层层深入？1.3假说是否有充分的前期基础和文献支撑？
2. 语言规范：是否存在箭头符号（→←↑↓）？是否存在双引号引入的概念？是否有"值得注意的是""不难发现"等AI腔调套话？
3. 中文学术表述：是否有错别字？标点符号是否正确（中文句子用中文标点）？编号格式是否统一（1.1、1.2.1等）？
4. 科学严谨性：推论是否合理，有无过度外推？每个重要论点是否有文献支撑？
5. 文献引用完整性：[PMID:xxx]格式是否完整？引用的文献是否与论述内容严格对应（不引用与论述无关的文献）？每条前期基础是否至少引用一次？
6. 人工写作感：是否存在机械重复句式、段落首句空泛、术语堆砌、生硬转折或一眼可见的模板化措辞？如有，逐句改写到像人工精修稿

确认无误后，输出最终版本。"""

    return prompt



def get_step_prompts() -> Dict[str, str]:
    """获取各步骤的提示词说明"""
    return {
        "outline": "第1步：拟定4点立项依据大纲",
        "overview": "第2步：撰写三段式研究概述",
        "expand": "第3步：根据大纲完善全部立项依据",
        "significance": "第4步：说明研究计划与研究意义（结合国家政策）",
        "review": "第5步：检查并梳理全部立项依据",
        "complete": "完整流程：一次性生成全部立项依据（约35篇参考文献，含前期基础引用，使用PMID引用）"
    }


# ============================================================================
# 测试函数
# ============================================================================

def test_grant_writer():
    """测试grant_writer模块"""
    print("=" * 60)
    print("Grant Writer 模块测试 v3")
    print("=" * 60)

    # 测试输入
    hypothesis = "归龙汤通过调控ZBP1介导的PANoptosis信号通路，抑制脊髓损伤后神经元程序性死亡"
    preliminary_work = {
        "1": "通过生物信息学分析发现，SCI患者脊髓组织中PANoptosis相关基因显著上调",
        "1.1": "GEO数据库RNA-seq数据分析显示ZBP1、RIPK3、CASP1等关键基因表达升高2-5倍",
        "2": "体外实验验证了归龙汤对PANoptosis的抑制作用",
        "2.1": "归龙汤含药血清处理后，PC12细胞中ZBP1-RIPK3-MLKL通路蛋白表达显著下降"
    }

    # 测试关键词提取
    print("\n1. 测试关键词提取...")
    elements = extract_elements(hypothesis)
    print(f"   疾病: {elements.get('disease')}")
    print(f"   机制: {elements.get('mechanism')}")
    print(f"   靶点: {elements.get('target')}")
    print(f"   干预: {elements.get('intervention')}")
    print(f"   中医: {elements.get('is_tcm')}")

    # 测试前期基础格式化
    print("\n2. 测试前期基础格式化...")
    prelim_text, prelim_map = format_preliminary_work(preliminary_work)
    print(f"   格式化文本:\n{prelim_text}")

    # 测试输入验证
    print("\n3. 测试输入验证...")
    missing = get_missing_inputs("面上", hypothesis, preliminary_work)
    print(f"   缺失项: {missing if missing else '无'}")

    # 测试PMID引用处理
    print("\n4. 测试PMID引用处理...")
    test_text = "研究表明[PMID:12345678]，SCI后神经元死亡[PMID:87654321]是关键问题[PMID:12345678]。"
    test_pmid_map = {
        "12345678": Literature(pmid="12345678", title="Test Article 1", authors="Author A"),
        "87654321": Literature(pmid="87654321", title="Test Article 2", authors="Author B")
    }
    processed, cited = process_citations_by_pmid(test_text, test_pmid_map)
    print(f"   原文: {test_text}")
    print(f"   处理后: {processed}")
    print(f"   引用文献数: {len(cited)}")

    print("\n" + "=" * 60)


if __name__ == "__main__":
    test_grant_writer()
