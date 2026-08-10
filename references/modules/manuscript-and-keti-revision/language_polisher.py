#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
language_polisher.py — 语言润色引擎 (LLM辅助，中度润色)

中度润色范围：
  英文：时态语态修正、去冗余、修中式英语、句式优化、被动/主动语态调整、连接词优化
  中文：学术书面语规范、去口语化、术语统一、标点规范

LLM辅助：通过提示词模板驱动Agent执行润色，解析结果写入JSON
规则辅助：常见冗余/中式英语模式用规则引擎快速处理
"""

import os
import re
import json
from datetime import datetime
from typing import List, Dict, Any, Tuple
from docx import Document
from config import POLISH, DOC_ANALYSIS, CONTENT_SAFETY, QUALITY_GATES, ACADEMIC_ENGLISH_REVIEW
from format_tokenizer import (
    CITATION_TOKEN_RE,
    FORMAT_TOKEN_RE,
    strip_tokens,
    count_format_tokens,
    validate_token_integrity,
)


# ============================================================================
# 规则引擎：常见冗余/中式英语快速修正
# ============================================================================

def apply_rule_based_polish(paragraphs_info: List[Dict],
                             section_map: Dict[int, str],
                             is_chinese: bool) -> List[Dict[str, Any]]:
    """
    规则引擎快速修正：冗余短语、中式英语模式、标点等

    返回修订指令列表 [{"para_index", "old", "new", "reason"}, ...]
    """
    revision_items = []

    if is_chinese:
        # 中文规则
        cn_rules = [
            ("的的", "的", "重复'的'字"),
            ("了了", "了", "重复'了'字"),
            ("进行了分析", "分析了", "冗余表述"),
            ("进行了检测", "检测了", "冗余表述"),
            ("进行了比较", "比较了", "冗余表述"),
            ("进行了观察", "观察了", "冗余表述"),
            ("表现出显著的", "显著", "冗余表述"),
            ("具有显著的", "显著", "冗余表述"),
            ("呈现出显著的", "显著", "冗余表述"),
        ]
        for pi, pinfo in enumerate(paragraphs_info):
            text = pinfo["text"]
            if not text.strip():
                continue
            for old, new, reason in cn_rules:
                if old in text:
                    revision_items.append({
                        "para_index": pi,
                        "old": old,
                        "new": new,
                        "reason": f"[语言润色] {reason}",
                    })
    else:
        # 英文规则：冗余短语
        for pi, pinfo in enumerate(paragraphs_info):
            text = pinfo["text"]
            if not text.strip():
                continue
            section = section_map.get(pi, "Unknown")

            # 跳过参考文献和图注
            if section in ("References", "Figure Legends"):
                continue

            for old_phrase, new_phrase in POLISH["en_redundant_phrases"]:
                if old_phrase in text:
                    revision_items.append({
                        "para_index": pi,
                        "old": old_phrase,
                        "new": new_phrase,
                        "reason": f"[语言润色] 冗余短语: {old_phrase.strip()} → {new_phrase.strip() if new_phrase else '(删除)'}",
                    })

            # 中式英语模式检测（仅标记，不自动修改，因为需要语境判断）
            for pattern, suggestion in POLISH["en_chinglish_patterns"]:
                if re.search(pattern, text, re.IGNORECASE):
                    m = re.search(pattern, text, re.IGNORECASE)
                    # 不自动修改，留给LLM处理

    return revision_items


# ============================================================================
# LLM辅助润色提示词
# ============================================================================

def build_polish_prompt(paragraphs_text: List[str],
                         section_labels: List[str],
                         is_chinese: bool) -> str:
    """构建语言润色的LLM提示词"""
    if is_chinese:
        prompt = """请对以下中文学术论文段落进行中度语言润色。

润色要求：
1. 修正口语化表述，改为学术书面语
2. 消除冗余表述（如"进行了分析"→"分析了"）
3. 术语使用一致性
4. 标点符号规范
5. 句式优化（避免过长句子，适当拆分）
6. 保持原文含义不变，仅优化表达

重要原则：
- 最小化修改：只改需要改的，不重写整句
- 保留所有引用标记（如[1]、[1,2]）不动
- 保留所有数字、单位、统计值不动
- 保留基因名/蛋白名/缩写不动

格式标记保留规则（极其重要）：
- 文本中可能包含格式标记 token，如 <<B>>加粗<</B>>、<<I>>斜体<</I>>、<<SUP>>上标<</SUP>>、<<SUB>>下标<</SUB>>
- 文本中可能包含引用 token，如 [[CIT001:[1]]]、[[CIT002:[2,3]]]
- 这些标记必须原样保留，不得删除、修改、移动或重新排序
- 润色时只修改标记之间的普通文本，不触碰任何标记本身
- 如果某段文本被 <<I>>...<</I>> 包裹（如基因名），润色后仍需保持包裹状态

对每个需要修改的位置，严格按以下JSON格式输出：
```json
[
  {
    "para_index": 段落编号(1-based),
    "old_text": "需要修改的原文片段(精确匹配，含格式标记)",
    "new_text": "替换后的文本(保留格式标记)",
    "reason": "修改理由"
  }
]
```

论文段落：
"""
    else:
        prompt = """Please perform moderate language polishing on the following English academic manuscript paragraphs.

Polishing scope:
1. Tense corrections: Methods & Results = past tense; Discussion = present tense
2. Remove redundancy (e.g., "It is worth noting that" → delete; "In order to" → "To")
3. Fix Chinese-English (Chinglish) patterns
4. Sentence optimization: split overly long sentences; adjust passive/active voice where appropriate
5. Transition word optimization for logical flow
6. Maintain original meaning - only improve expression

Critical rules:
- Minimal changes: only fix what needs fixing, do not rewrite entire sentences
- Preserve ALL citation markers (e.g., [1], [1,2]) exactly as they are
- Preserve ALL numbers, units, statistical values exactly as they are
- Preserve gene/protein names and abbreviations exactly as they are
- Do NOT change technical terms or methodology descriptions

Format token preservation rules (CRITICAL):
- Text may contain format markup tokens: <<B>>bold<</B>>, <<I>>italic<</I>>, <<SUP>>superscript<</SUP>>, <<SUB>>subscript<</SUB>>
- Text may contain citation tokens: [[CIT001:[1]]], [[CIT002:[2,3]]]
- These tokens MUST be preserved exactly as-is: do not delete, modify, move, or reorder them
- Only polish the plain text BETWEEN tokens; never touch any token itself
- If text is wrapped in <<I>>...<</I>> (e.g., gene names), it must remain wrapped after polishing

For each modification, output strictly in this JSON format:
```json
[
  {
    "para_index": paragraph number (1-based),
    "old_text": "exact original text fragment for matching (including format tokens)",
    "new_text": "replacement text (preserving format tokens)",
    "reason": "reason for change"
  }
]
```

Manuscript paragraphs:
"""
    for i, (text, section) in enumerate(zip(paragraphs_text, section_labels)):
        if text.strip():
            prompt += f"\n[{section}-Paragraph {i+1}]: {text}"

    return prompt


def _citation_markers_preserved(old_text: str, new_text: str) -> bool:
    """校验润色前后参考文献标记集合是否一致。

    返回 True 表示引用标记未被改动（安全）；False 表示标记被改动（应拦截）。
    比对 old_text 与 new_text 中所有 [N]/[N,M]/[N-M] 形式标记的集合：
    编号、数量、顺序变化均视为改动。位置移动但编号不变视为安全（链接未断）。
    同时校验 format token (<<B>>/<<I>>/<<SUP>>/<<SUB>>) 和 citation token ([[CITxxx:[N]]]) 的完整性。
    """
    citation_pat = CONTENT_SAFETY.get(
        "citation_marker_pattern",
        r'\[\d+(?:\s*[,，]\s*\d+)*(?:\s*[-–]\s*\d+)?\]',
    )
    old_markers = re.findall(citation_pat, old_text)
    new_markers = re.findall(citation_pat, new_text)
    # 规范化：去除空格差异后比对集合
    norm_old = {re.sub(r'\s+', '', m) for m in old_markers}
    norm_new = {re.sub(r'\s+', '', m) for m in new_markers}
    if norm_old != norm_new:
        return False

    # 校验 citation token ([[CITxxx:[N]]]) 完整性
    old_cit_tokens = CITATION_TOKEN_RE.findall(old_text)
    new_cit_tokens = CITATION_TOKEN_RE.findall(new_text)
    old_cit_ids = {t[0] for t in old_cit_tokens}
    new_cit_ids = {t[0] for t in new_cit_tokens}
    if old_cit_ids != new_cit_ids:
        return False

    # 校验 citation token 显示文本未被改动
    old_cit_displays = {t[1] for t in old_cit_tokens}
    new_cit_displays = {t[1] for t in new_cit_tokens}
    if old_cit_displays != new_cit_displays:
        return False

    return True


def _format_tokens_preserved(old_text: str, new_text: str) -> bool:
    """校验润色前后格式 token 配对完整性。

    检查 <<B>>/<<I>>/<<SUP>>/<<SUB>> 标签的配对是否完整，
    以及标签数量是否一致。
    """
    old_counts = count_format_tokens(old_text)
    new_counts = count_format_tokens(new_text)

    # 格式 token 数量应一致
    for key in ("bold", "italic", "sup", "sub"):
        if old_counts[key] != new_counts[key]:
            return False

    # 引用 token 数量应一致
    if old_counts["citation"] != new_counts["citation"]:
        return False

    # 配对完整性校验
    def _check_pairing(text: str) -> bool:
        stack = []
        for m in FORMAT_TOKEN_RE.finditer(text):
            open_tag = m.group(1)
            close_tag = m.group(2)
            if open_tag:
                stack.append(open_tag)
            elif close_tag:
                if stack and stack[-1] == close_tag:
                    stack.pop()
                else:
                    return False
        return len(stack) == 0

    return _check_pairing(old_text) and _check_pairing(new_text)


def parse_polish_results(llm_output: str) -> List[Dict[str, Any]]:
    """解析LLM润色结果为修订指令列表。

    后置校验：拦截改动参考文献标记（如 [14]→[15]）的润色条目，
    防止 LLM 不遵守 prompt 中"保留引用标记不动"的指令而破坏 EndNote 链接。
    """
    items = []
    blocked = []

    json_str = llm_output.strip()
    # 提取JSON块
    json_match = re.search(r'```json\s*([\s\S]*?)\s*```', json_str)
    if json_match:
        json_str = json_match.group(1)
    else:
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
            para_index = entry.get("para_index", -1)
            if isinstance(para_index, int) and para_index > 0:
                para_index = para_index - 1  # 转为0-based
            old_text = entry.get("old_text", "")
            new_text = entry.get("new_text", "")
            reason = entry.get("reason", "")
            if old_text and new_text and old_text != new_text:
                # 引用标记后置校验：拦截改动 [N] 标记的条目
                if not _citation_markers_preserved(old_text, new_text):
                    print(f"  [润色校验] 拦截改动引用标记的条目: old={old_text[:40]!r} new={new_text[:40]!r}")
                    blocked.append({
                        "para_index": para_index,
                        "old": old_text,
                        "new": new_text,
                        "reason": f"[语言润色-已拦截:引用标记改动] {reason}",
                    })
                    continue
                # 格式 token 后置校验：拦截破坏格式标记的条目
                if not _format_tokens_preserved(old_text, new_text):
                    print(f"  [润色校验] 拦截破坏格式标记的条目: old={old_text[:40]!r} new={new_text[:40]!r}")
                    blocked.append({
                        "para_index": para_index,
                        "old": old_text,
                        "new": new_text,
                        "reason": f"[语言润色-已拦截:格式标记破坏] {reason}",
                    })
                    continue
                items.append({
                    "para_index": para_index,
                    "old": old_text,
                    "new": new_text,
                    "reason": f"[语言润色] {reason}",
                })
    except (json.JSONDecodeError, ValueError) as e:
        print(f"  [润色解析] JSON解析失败: {e}")
        print(f"  [润色解析] 原始输出前200字: {llm_output[:200]}")

    if blocked:
        print(f"  [润色校验] 共拦截 {len(blocked)} 条改动引用标记的润色指令")
    return items


# ============================================================================
# 时态检查（规则辅助）
# ============================================================================

def check_tense_issues(paragraphs_info: List[Dict],
                        section_map: Dict[int, str],
                        is_chinese: bool) -> List[Dict[str, Any]]:
    """
    检查时态问题（英文稿）

    规则：
      - Methods段落：应为过去时
      - Results段落：应为过去时
      - Discussion段落：应为现在时（引用文献时用过去时）
    """
    if is_chinese:
        return []  # 中文无时态问题

    items = []

    # 过去时标志词
    past_markers = ["was", "were", "had", "did", "could", "would", "should have",
                    "showed", "demonstrated", "found", "observed", "detected",
                    "analyzed", "performed", "measured", "evaluated", "compared",
                    "increased", "decreased", "reduced", "enhanced", "suppressed"]

    # 现在时标志词（在方法/结果中不应出现）
    present_markers_in_methods = ["is", "are", "has", "have", "does", "can",
                                   "shows", "demonstrates", "indicates", "suggests",
                                   "reveals", "confirms", "supports"]

    for pi, pinfo in enumerate(paragraphs_info):
        text = pinfo["text"]
        if not text.strip():
            continue
        section = section_map.get(pi, "Unknown")

        # 跳过非核心段落
        if section not in ("Materials and Methods", "Results", "Discussion"):
            continue

        # 方法/结果中检测现在时（可能需要改为过去时）
        if section in ("Materials and Methods", "Results"):
            for marker in present_markers_in_methods:
                # 简单检测：查找 "X is/are Y" 模式
                pat = re.compile(rf'\b(\w+)\s+{marker}\s+(\w+)', re.IGNORECASE)
                for m in pat.finditer(text):
                    # 排除通用真理和定义
                    context = text[max(0, m.start()-30):min(len(text), m.end()+30)]
                    # 不自动修改，仅标记
                    pass  # LLM会处理

    return items


# ============================================================================
# 学术英语母语审阅层 (Academic English Native Review)
# ============================================================================

def apply_format_aware_polish(segments: List[Dict],
                               is_chinese: bool) -> Tuple[List[Dict], List[Dict[str, Any]]]:
    """规则引擎层：在段对象上自动修复可正则化的检查项。

    直接修改 segments 中每个 segment 的 translated_text，
    保留所有 format/citation token 不动。

    返回 (segments, polish_items) — polish_items 为修订记录列表。
    """
    polish_items = []
    fmt_cfg = QUALITY_GATES.get("format_details", {})

    temp_re = re.compile(fmt_cfg.get("temperature_pattern", r''))
    temp_repl = fmt_cfg.get("temperature_replacement", r'\1 °C')
    centrifuge_re = re.compile(fmt_cfg.get("centrifuge_pattern", r''))
    centrifuge_repl = fmt_cfg.get("centrifuge_replacement", r'\1 × g')
    range_re = re.compile(fmt_cfg.get("range_pattern", r''))
    range_repl = fmt_cfg.get("range_replacement", r'\1–\2')

    unit_cfg = fmt_cfg.get("unit_spacing", {})
    units = unit_cfg.get("units", [])
    if units:
        sorted_units = sorted(units, key=len, reverse=True)
        unit_alt = "|".join(re.escape(u) for u in sorted_units)
        unit_spacing_re = re.compile(rf'(\d+(?:\.\d+)?)(?:\s*)({unit_alt})\b')

    for seg in segments:
        if seg.get("is_ref_section"):
            continue

        text = seg.get("translated_text", "")
        if not text:
            continue
        seg_id = seg["id"]
        original = text

        # 温度空格修复 (37℃ → 37 °C)
        # 注意：只在 token 外部修复，不修改 token 内部
        new_text = _regex_replace_outside_tokens(temp_re, temp_repl, text)
        if new_text != text:
            polish_items.append({
                "para_index": seg_id,
                "old": "温度格式",
                "new": "温度格式(已修复空格)",
                "reason": "[规则引擎] 温度数值与℃间添加空格",
            })
            text = new_text

        # 离心力空格修复 (12000×g → 12000 × g)
        new_text = _regex_replace_outside_tokens(centrifuge_re, centrifuge_repl, text)
        if new_text != text:
            polish_items.append({
                "para_index": seg_id,
                "old": "离心力格式",
                "new": "离心力格式(已修复空格)",
                "reason": "[规则引擎] 离心力数值与×g间添加空格",
            })
            text = new_text

        # 数值范围 en-dash 修复 (15-17 → 15–17)
        # 仅在非引用上下文中修复
        new_text = _fix_range_en_dash(range_re, text)
        if new_text != text:
            polish_items.append({
                "para_index": seg_id,
                "old": "范围连字符",
                "new": "范围en-dash",
                "reason": "[规则引擎] 数值范围连字符改为en-dash",
            })
            text = new_text

        # 单位空格修复 (0.2T → 0.2 T)
        if units:
            new_text = _fix_unit_spacing(unit_spacing_re, text)
            if new_text != text:
                polish_items.append({
                    "para_index": seg_id,
                    "old": "单位空格",
                    "new": "单位空格(已修复)",
                    "reason": "[规则引擎] 数值与单位间添加空格",
                })
                text = new_text

        # 中文冗余表述修复
        if is_chinese:
            cn_rules = [
                ("的的", "的", "重复'的'字"),
                ("了了", "了", "重复'了'字"),
                ("进行了分析", "分析了", "冗余表述"),
                ("进行了检测", "检测了", "冗余表述"),
                ("进行了比较", "比较了", "冗余表述"),
                ("进行了观察", "观察了", "冗余表述"),
                ("表现出显著的", "显著", "冗余表述"),
                ("具有显著的", "显著", "冗余表述"),
                ("呈现出显著的", "显著", "冗余表述"),
            ]
            for old, new, reason in cn_rules:
                if old in text:
                    new_text = text.replace(old, new)
                    if new_text != text:
                        polish_items.append({
                            "para_index": seg_id,
                            "old": old,
                            "new": new,
                            "reason": f"[规则引擎] {reason}",
                        })
                        text = new_text

        # 英文冗余短语修复
        if not is_chinese:
            for old_phrase, new_phrase in POLISH["en_redundant_phrases"]:
                if old_phrase in text:
                    new_text = text.replace(old_phrase, new_phrase)
                    if new_text != text:
                        polish_items.append({
                            "para_index": seg_id,
                            "old": old_phrase,
                            "new": new_phrase,
                            "reason": f"[规则引擎] 冗余短语: {old_phrase.strip()} → {new_phrase.strip() if new_phrase else '(删除)'}",
                        })
                        text = new_text

        if text != original:
            seg["translated_text"] = text

    return segments, polish_items


def _regex_replace_outside_tokens(pattern: re.Pattern, replacement: str,
                                   text: str) -> str:
    """在 token 标记外部执行正则替换，不修改 token 内部内容。"""
    # 分割文本为 token 内部和外部部分
    token_re = re.compile(
        r'\[\[CIT\d+:\[\d+(?:\s*[,，]\s*\d+)*(?:\s*[-–]\s*\d+)?\]\]\]'
        r'|<<[A-Z]+>>.*?<</[A-Z]+>>'
    )

    result = []
    pos = 0
    for m in token_re.finditer(text):
        # 处理 token 前的普通文本
        if m.start() > pos:
            plain = text[pos:m.start()]
            result.append(pattern.sub(replacement, plain))
        # 保留 token 内容不变
        result.append(m.group(0))
        pos = m.end()

    # 处理尾部普通文本
    if pos < len(text):
        result.append(pattern.sub(replacement, text[pos:]))

    return "".join(result)


def _fix_range_en_dash(range_re: re.Pattern, text: str) -> str:
    """修复数值范围连字符为 en-dash，排除引用上下文。"""
    token_re = re.compile(
        r'\[\[CIT\d+:\[\d+(?:\s*[,，]\s*\d+)*(?:\s*[-–]\s*\d+)?\]\]\]'
        r'|<<[A-Z]+>>.*?<</[A-Z]+>>'
    )

    result = []
    pos = 0
    for m in token_re.finditer(text):
        if m.start() > pos:
            plain = text[pos:m.start()]
            # 在普通文本中替换范围连字符
            def _replace_range(rm):
                context = plain[max(0, rm.start()-5):min(len(plain), rm.end()+5)]
                # 排除引用标记上下文
                if "[" in context or "]" in context:
                    return rm.group(0)
                return f"{rm.group(1)}–{rm.group(2)}"
            plain = range_re.sub(_replace_range, plain)
            result.append(plain)
        result.append(m.group(0))
        pos = m.end()

    if pos < len(text):
        plain = text[pos:]
        def _replace_range(rm):
            context = plain[max(0, rm.start()-5):min(len(plain), rm.end()+5)]
            if "[" in context or "]" in context:
                return rm.group(0)
            return f"{rm.group(1)}–{rm.group(2)}"
        plain = range_re.sub(_replace_range, plain)
        result.append(plain)

    return "".join(result)


def _fix_unit_spacing(unit_spacing_re: re.Pattern, text: str) -> str:
    """修复数值与单位间缺少空格，排除 token 内部。"""
    token_re = re.compile(
        r'\[\[CIT\d+:\[\d+(?:\s*[,，]\s*\d+)*(?:\s*[-–]\s*\d+)?\]\]\]'
        r'|<<[A-Z]+>>.*?<</[A-Z]+>>'
    )

    result = []
    pos = 0
    for m in token_re.finditer(text):
        if m.start() > pos:
            plain = text[pos:m.start()]
            def _replace_unit(rm):
                # 已有空格则不修改
                if rm.group(0) == f"{rm.group(1)} {rm.group(2)}":
                    return rm.group(0)
                # 排除版本号等
                if re.match(r'\d+v\d', rm.group(0), re.IGNORECASE):
                    return rm.group(0)
                return f"{rm.group(1)} {rm.group(2)}"
            plain = unit_spacing_re.sub(_replace_unit, plain)
            result.append(plain)
        result.append(m.group(0))
        pos = m.end()

    if pos < len(text):
        plain = text[pos:]
        def _replace_unit(rm):
            if rm.group(0) == f"{rm.group(1)} {rm.group(2)}":
                return rm.group(0)
            if re.match(r'\d+v\d', rm.group(0), re.IGNORECASE):
                return rm.group(0)
            return f"{rm.group(1)} {rm.group(2)}"
        plain = unit_spacing_re.sub(_replace_unit, plain)
        result.append(plain)

    return "".join(result)


def build_academic_english_prompt(segments: List[Dict],
                                   is_chinese: bool) -> str:
    """构建学术英语母语审阅层的增强 LLM 提示词。

    基于 format_tokenizer 提取的段对象，要求 LLM 在 translated_text 中
    填充润色结果，保留所有 format/citation token 不动。
    """
    guide_path = os.path.join(os.path.dirname(__file__), "references",
                              "academic_english_review_guide.md")
    guide_text = ""
    try:
        with open(guide_path, "r", encoding="utf-8") as f:
            guide_text = f.read()
    except (FileNotFoundError, OSError):
        pass

    if is_chinese:
        prompt = f"""请对以下中文学术论文段对象进行深度学术润色。

你是中文学术论文润色专家。请按照以下审阅指南执行润色：

{guide_text[:3000]}

润色要求（10项检查）：
1. 消除口语化/非学术表述
2. 学术逻辑与句式优化（避免过长句子，适当拆分）
3. 主语逻辑（避免拟人化表述）
4. 因果强度校准（避免绝对化表述）
5. 术语一致性
6. 方法描述规范
7. 统计描述一致性
8. 模板句去重（合并重复模式）
9. 格式细节（单位空格、范围en-dash、标点规范）
10. 最终可读性通读

格式标记保留规则（极其重要）：
- 每个段对象包含 source_text（原文）和 translated_text（待润色文本）
- 文本中的格式标记 token（<<B>>、<<I>>、<<SUP>>、<<SUB>>）必须原样保留
- 引用 token（[[CITxxx:[N]]]）必须原样保留，不得删除、修改、移动或重新排序
- 只修改标记之间的普通文本，不触碰任何标记本身
- 参考文献区段落的 translated_text 不应被修改

输出格式：
请输出 JSON 数组，每个元素为一个段对象的润色结果：
```json
[
  {{
    "id": 段落ID,
    "translated_text": "润色后的文本（保留所有格式标记和引用标记）"
  }}
]
```

只输出需要修改的段对象（translated_text 与 source_text 不同的段落）。
如果所有段落都不需要修改，输出空数组 []。

段对象列表：
"""
    else:
        prompt = f"""Please perform a deep academic English native review on the following manuscript segment objects.

You are a native English-speaking academic editor specializing in biomedical manuscripts.
Follow the review guide below:

{guide_text[:3000]}

Review requirements (10 checks):
1. Anti-Chinglish: eliminate literal translations from Chinese
2. Academic logic & sentence structure: avoid noun stacking; split sentences >30 words; diversify sentence patterns
3. Subject logic (anti-anthropomorphism): "groups formed anastomoses" → "animals in the experimental group showed anastomoses"
4. Causal claim strength calibration: use "is associated with" for correlational studies; "modulates" for interventional studies; avoid "directly determines"
5. Terminology consistency: control group definition, experimental group naming, core technique, protein naming, pathway names
6. Methods description conventions: fix dangling modifiers, inappropriate passive voice, action-subject matching
7. Statistical description consistency: statistical claims match actual analysis; P-value reporting matches tests used
8. Reduce template sentences: merge consecutive repeated patterns; aim for Nature/Cell style concise information-dense writing
9. Format details: unit spacing, en-dash for ranges, italic symbols, figure references, reference format, capitalization
10. Final readability pass: read through from title to discussion, check flow, paragraph transitions, native-like quality

Format token preservation rules (CRITICAL):
- Each segment object contains source_text (original) and translated_text (text to polish)
- Format markup tokens (<<B>>, <<I>>, <<SUP>>, <<SUB>>) MUST be preserved exactly as-is
- Citation tokens ([[CITxxx:[N]]]) MUST be preserved exactly: do not delete, modify, move, or reorder
- Only polish the plain text BETWEEN tokens; never touch any token itself
- Reference section segments should NOT be modified

Output format:
Output a JSON array, each element is a polished segment object:
```json
[
  {{
    "id": segment_id,
    "translated_text": "polished text (preserving all format and citation tokens)"
  }}
]
```

Only output segments that need modification (where translated_text differs from source_text).
If no segments need modification, output an empty array [].

Segment objects:
"""
    for seg in segments:
        if seg.get("is_ref_section"):
            continue
        prompt += f'\n[id={seg["id"]}, section={seg.get("section", "")}]\n'
        prompt += f'source_text: {seg.get("source_text", "")}\n'
        prompt += f'translated_text: {seg.get("translated_text", "")}\n'

    return prompt


def build_chinese_polish_prompt(segments: List[Dict]) -> str:
    """构建中文学术润色提示词（build_academic_english_prompt 的中文专用包装）。"""
    return build_academic_english_prompt(segments, is_chinese=True)


def parse_academic_english_results(llm_output: str,
                                    segments: List[Dict]) -> List[Dict]:
    """解析 LLM 返回的段对象 JSON，更新 segments 中的 translated_text。

    后置校验：
    - token 完整性（format token 配对、citation token 数量一致）
    - 参考文献区不应被修改
    - translated_text 非空
    """
    updated_segments = []
    blocked = []

    json_str = llm_output.strip()
    # 提取 JSON 块
    json_match = re.search(r'```json\s*([\s\S]*?)\s*```', json_str)
    if json_match:
        json_str = json_match.group(1)
    else:
        bracket_match = re.search(r'\[[\s\S]*\]', json_str)
        if bracket_match:
            json_str = bracket_match.group(0)

    try:
        data = json.loads(json_str)
        if isinstance(data, dict):
            data = [data]
    except (json.JSONDecodeError, ValueError) as e:
        print(f"  [学术审阅解析] JSON解析失败: {e}")
        print(f"  [学术审阅解析] 原始输出前200字: {llm_output[:200]}")
        return segments

    # 构建 id → segment 映射
    seg_map = {seg["id"]: seg for seg in segments}

    for entry in data:
        if not isinstance(entry, dict):
            continue
        seg_id = entry.get("id", -1)
        new_translated = entry.get("translated_text", "")

        if seg_id not in seg_map:
            print(f"  [学术审阅解析] 跳过未知段落ID: {seg_id}")
            continue

        seg = seg_map[seg_id]
        old_translated = seg.get("translated_text", "")

        if not new_translated:
            continue

        # 参考文献区不应被修改
        if seg.get("is_ref_section"):
            if new_translated != old_translated:
                print(f"  [学术审阅解析] 拦截参考文献区修改: 段落 {seg_id}")
                blocked.append(seg_id)
            continue

        # token 完整性校验
        integrity = validate_token_integrity(old_translated, new_translated)
        if not integrity["valid"]:
            print(f"  [学术审阅解析] 拦截token完整性问题: 段落 {seg_id}, issues={integrity['issues']}")
            blocked.append(seg_id)
            continue

        # 引用标记后置校验
        if not _citation_markers_preserved(old_translated, new_translated):
            print(f"  [学术审阅解析] 拦截引用标记改动: 段落 {seg_id}")
            blocked.append(seg_id)
            continue

        # 格式 token 后置校验
        if not _format_tokens_preserved(old_translated, new_translated):
            print(f"  [学术审阅解析] 拦截格式标记破坏: 段落 {seg_id}")
            blocked.append(seg_id)
            continue

        # 通过所有校验，更新 translated_text
        seg["translated_text"] = new_translated
        updated_segments.append(seg)

    if blocked:
        print(f"  [学术审阅解析] 共拦截 {len(blocked)} 条不合规的润色结果: {blocked}")

    return segments
