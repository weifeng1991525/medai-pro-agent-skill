#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
word_reviser.py — Track Changes修订引擎 (适配稿件完善技能)

核心功能：
  - 以Track Changes（修订模式）写入修改，严格保留原始格式
  - 接受所有修订生成清洁版
  - 生成修改摘要

基于 word-revision skill 的 OOXML Track Changes 引擎，简化接口。
"""

import os
import re
import json
import copy
import shutil
import difflib
from datetime import datetime
from typing import List, Dict, Tuple, Optional, Any
from lxml import etree

from docx import Document
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from docx.shared import Pt, RGBColor

from config import REVISION, OUTPUT, SEVERITY_CN, DIMENSION_NAME_CN, CONTENT_SAFETY


# ============================================================================
# OOXML 命名空间
# ============================================================================
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _w(tag: str) -> str:
    return f"{{{W_NS}}}{tag}"


RSID_ATTRS = [
    _w("rsidR"), _w("rsidRPr"), _w("rsidDel"), _w("rsidRDefault"),
    _w("rsidTr"), _w("rsidSect"),
]

# 特殊空格字符集
_SPECIAL_SPACES = {
    '\u202f', '\u2009', '\u00a0', '\u2002', '\u2003',
    '\u2004', '\u2005', '\u2006', '\u2007', '\u2008',
    '\u200b', '\ufeff',
}


def _normalize_spaces(text: str) -> str:
    for sp in _SPECIAL_SPACES:
        text = text.replace(sp, ' ')
    return text


# ============================================================================
# 修订ID计数器
# ============================================================================
_rev_id_counter = [int(datetime.utcnow().timestamp() * 1000) % 900000 + 100000]


def _get_revision_id() -> str:
    _rev_id_counter[0] += 1
    return str(_rev_id_counter[0])


# ============================================================================
# rPr处理函数
# ============================================================================

def _clean_rpr_for_new_run(rpr_elem):
    if rpr_elem is None:
        return None
    new_rpr = copy.deepcopy(rpr_elem)
    for tag in [_w("rPrChange"), _w("ins"), _w("del")]:
        for elem in new_rpr.findall(tag):
            new_rpr.remove(elem)
    return new_rpr


def _clean_rpr_for_ins_run(rpr_elem, old_text_is_bold=False, old_text_is_italic=False):
    if rpr_elem is None:
        return None
    new_rpr = copy.deepcopy(rpr_elem)
    for tag in [_w("rPrChange"), _w("ins"), _w("del")]:
        for elem in new_rpr.findall(tag):
            new_rpr.remove(elem)
    if not old_text_is_bold:
        for tag in [_w("b"), _w("bCs")]:
            for elem in new_rpr.findall(tag):
                new_rpr.remove(elem)
    if not old_text_is_italic:
        for tag in [_w("i"), _w("iCs")]:
            for elem in new_rpr.findall(tag):
                new_rpr.remove(elem)
    return new_rpr


def _rpr_has_bold(rpr_elem):
    if rpr_elem is None:
        return False
    b_elem = rpr_elem.find(_w("b"))
    if b_elem is None:
        return False
    val = b_elem.get(_w("val"), "true")
    return val.lower() not in ("0", "false")


def _rpr_has_italic(rpr_elem):
    if rpr_elem is None:
        return False
    i_elem = rpr_elem.find(_w("i"))
    if i_elem is None:
        return False
    val = i_elem.get(_w("val"), "true")
    return val.lower() not in ("0", "false")


def _is_special_run(run_elem):
    special_tags = [
        _w("endnoteReference"), _w("footnoteReference"),
        _w("fldChar"), _w("instrText"),
        _w("endnoteRef"), _w("footnoteRef"),
        _w("separator"), _w("continuationSeparator"),
    ]
    for tag in special_tags:
        if run_elem.find(tag) is not None:
            return True
    # 上标/下标 run（如 EndNote 上标引用号）视为特殊 run：
    # 当 old_text 跨越此类 run 时，保留其原位而不拉平为普通文本，
    # 避免上标引用格式丢失。
    rpr = run_elem.find(_w("rPr"))
    if rpr is not None:
        va = rpr.find(_w("vertAlign"))
        if va is not None and va.get(_w("val")) in ("superscript", "subscript"):
            return True
    t_elems = run_elem.findall(_w("t"))
    has_text = any(t.text for t in t_elems)
    if not has_text:
        for child in run_elem:
            child_local = child.tag.split("}")[1] if "}" in child.tag else child.tag
            if child_local not in ("rPr", "t"):
                return True
    return False


# ============================================================================
# OOXML元素构建
# ============================================================================

def _make_clean_run(text, rpr_elem):
    run = OxmlElement("w:r")
    if rpr_elem is not None:
        run.append(_clean_rpr_for_new_run(rpr_elem))
    t_elem = OxmlElement("w:t")
    t_elem.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    t_elem.text = text
    run.append(t_elem)
    return run


def _make_del_run(text, rpr_elem, rev_id, author, date):
    del_elem = OxmlElement("w:del")
    del_elem.set(_w("id"), rev_id)
    del_elem.set(_w("author"), author)
    del_elem.set(_w("date"), date)
    run = OxmlElement("w:r")
    if rpr_elem is not None:
        run.append(_clean_rpr_for_new_run(rpr_elem))
    del_text = OxmlElement("w:delText")
    del_text.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    del_text.text = text
    run.append(del_text)
    del_elem.append(run)
    return del_elem


def _make_ins_run(text, rpr_elem, rev_id, author, date,
                  rpr_already_cleaned=False):
    ins_elem = OxmlElement("w:ins")
    ins_elem.set(_w("id"), rev_id)
    ins_elem.set(_w("author"), author)
    ins_elem.set(_w("date"), date)
    run = OxmlElement("w:r")
    if rpr_elem is not None:
        if rpr_already_cleaned:
            run.append(copy.deepcopy(rpr_elem))
        else:
            run.append(_clean_rpr_for_new_run(rpr_elem))
    t_elem = OxmlElement("w:t")
    t_elem.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    t_elem.text = text
    run.append(t_elem)
    ins_elem.append(run)
    return ins_elem


def _get_paragraph_default_rpr(para):
    p_elem = para._p
    ppr = p_elem.find(_w("pPr"))
    if ppr is not None:
        rpr = ppr.find(_w("rPr"))
        if rpr is not None:
            return copy.deepcopy(rpr)
    return None


# ============================================================================
# Track Changes核心：段落级替换
# ============================================================================

def _get_paragraph_visible_runs(para):
    """Get all visible runs in a paragraph, including those inside w:ins.

    Returns a list of (run_element, text) tuples. Excludes runs inside w:del
    elements (deleted text is not part of the accepted/visible text).

    This is critical for sequential revisions to the same paragraph: after the
    first Track Change wraps inserted text in w:ins > w:r, para.runs (which only
    returns direct w:r children of w:p) cannot see the inserted text. This
    function traverses w:ins elements to include them.
    """
    para_elem = para._p
    runs = []

    for child in para_elem:
        tag = child.tag
        if tag == _w("r"):
            # Direct run - get text from w:t
            text = ""
            for t_elem in child.findall(_w("t")):
                text += t_elem.text or ""
            runs.append((child, text))
        elif tag == _w("ins"):
            # Inserted run - get text from w:ins > w:r > w:t
            for r_elem in child.findall(_w("r")):
                text = ""
                for t_elem in r_elem.findall(_w("t")):
                    text += t_elem.text or ""
                runs.append((r_elem, text))
        # Skip w:del elements - deleted text is not visible/accepted

    return runs


def _get_paragraph_full_text(para):
    """Get the full visible text of a paragraph, including inserted text from Track Changes.

    This returns the text as it would appear if all Track Changes were accepted:
    includes unchanged text (w:r > w:t) and inserted text (w:ins > w:r > w:t),
    excludes deleted text (w:del > w:r > w:delText).
    """
    runs = _get_paragraph_visible_runs(para)
    return "".join(text for _, text in runs)


def _run_is_superscript(run_elem) -> bool:
    """判断 run 是否为上标/下标 run（vertAlign=superscript/subscript）。"""
    rpr = run_elem.find(_w("rPr"))
    if rpr is None:
        return False
    va = rpr.find(_w("vertAlign"))
    if va is None:
        return False
    return va.get(_w("val")) in ("superscript", "subscript")


def _apply_track_change_around_superscripts(para, visible_runs, char_to_run,
                                             full_text, pos, end_pos,
                                             old_text, new_text,
                                             sup_run_indices, author, date):
    """当 old_text 跨越上标 run 时，按上标 run 边界拆分替换。

    策略：上标 run（如引用号 15）原位保留不动；把 old_text 切成
    [上标前段][上标文本][上标后段][上标文本]... 的序列，对每个普通文本段
    生成 del（删除原文该段）+ 必要的 ins；new_text 作为整体 ins 插入到
    第一个上标 run 之前（即前段替换处）。这样上标引用格式完整保留。

    简化实现：将 old_text 按上标 run 切分为若干普通文本片段，对每个片段
    单独做 del；new_text 整体作为一次 ins 插入到首个被删片段的位置。
    上标 run 不删除、不改动。
    """
    para_elem = para._p
    para_default_rpr = _get_paragraph_default_rpr(para)

    # 计算每个上标 run 在 full_text 中的字符区间
    sup_spans = []  # [(start_char, end_char, run_elem)]
    for ri in sup_run_indices:
        run_start = sum(len(visible_runs[i][1]) for i in range(ri))
        run_len = len(visible_runs[ri][1])
        sup_spans.append((run_start, run_start + run_len, visible_runs[ri][0]))

    # 按 sup_spans 把 [pos, end_pos) 切成普通文本段（上标段跳过）
    segments = []  # [(seg_start, seg_end, seg_text)]
    cursor = pos
    for sp_start, sp_end, _ in sup_spans:
        if sp_start > cursor:
            segments.append((cursor, sp_start, full_text[cursor:sp_start]))
        cursor = max(cursor, sp_end)
    if cursor < end_pos:
        segments.append((cursor, end_pos, full_text[cursor:end_pos]))

    if not segments:
        # old_text 全部落在上标 run 内（罕见），不处理
        return False

    # 收集要删除的普通 run（各段覆盖的 run，排除上标 run）
    runs_to_del = []
    for seg_start, seg_end, seg_text in segments:
        for ci in range(seg_start, seg_end):
            if ci < len(char_to_run):
                ri = char_to_run[ci][0]
                if not _run_is_superscript(visible_runs[ri][0]):
                    runs_to_del.append(visible_runs[ri][0])
    runs_to_del = list(dict.fromkeys(runs_to_del))  # 去重保序

    # 第一个被删 run 的插入位置（用于放置 del + ins）
    first_del_run = runs_to_del[0] if runs_to_del else None
    if first_del_run is None:
        return False
    insert_position = _find_run_anchor_position(para_elem, first_del_run)
    if insert_position == -1:
        return False

    first_rpr = first_del_run.find(_w("rPr"))
    if first_rpr is None:
        first_rpr = para_default_rpr
    orig_first_rpr = first_del_run.find(_w("rPr"))
    old_text_is_bold = _rpr_has_bold(orig_first_rpr)
    old_text_is_italic = _rpr_has_italic(orig_first_rpr)

    rev_id = _get_revision_id()
    rev_id2 = _get_revision_id()

    # 先删除普通文本 run（上标 run 保留）
    for re_elem in runs_to_del:
        _remove_run_from_paragraph(para_elem, re_elem)

    insert_idx = insert_position

    def insert_at(elem):
        nonlocal insert_idx
        para_elem.insert(insert_idx, elem)
        insert_idx += 1

    # 删除标记：删除 old_text 中除上标外的普通文本拼接
    deleted_plain = "".join(seg_text for _, _, seg_text in segments)
    if deleted_plain:
        insert_at(_make_del_run(deleted_plain, first_rpr, rev_id, author, date))

    # 插入标记：new_text 整体插入到上标 run 之前
    if new_text:
        ins_rpr = _clean_rpr_for_ins_run(
            first_rpr,
            old_text_is_bold=old_text_is_bold,
            old_text_is_italic=old_text_is_italic,
        )
        insert_at(_make_ins_run(new_text, ins_rpr, rev_id2, author, date,
                                rpr_already_cleaned=True))

    return True


def _find_run_anchor_position(para_elem, run_elem):
    """Find the position of a run element within the paragraph's direct children.

    If the run is a direct child of w:p, return its index.
    If the run is nested inside w:ins (from a previous Track Change), return
    the index of its parent w:ins element instead.

    Returns -1 if the element cannot be located.
    """
    para_children = list(para_elem)
    # Case 1: run is a direct child of paragraph
    try:
        return para_children.index(run_elem)
    except ValueError:
        pass
    # Case 2: run is nested inside w:ins - find the parent w:ins
    parent = run_elem.getparent()
    while parent is not None and parent is not para_elem:
        if parent.tag == _w("ins"):
            try:
                return para_children.index(parent)
            except ValueError:
                pass
        parent = parent.getparent()
    return -1


def _remove_run_from_paragraph(para_elem, run_elem):
    """Remove a run element from the paragraph, handling nested w:ins.

    If the run is a direct child, remove it directly.
    If the run is inside w:ins, remove it from the w:ins element.
    If the w:ins becomes empty after removal, remove the w:ins too.
    """
    parent = run_elem.getparent()
    if parent is para_elem:
        # Direct child - remove directly
        para_elem.remove(run_elem)
    elif parent is not None and parent.tag == _w("ins"):
        # Nested in w:ins - remove from w:ins
        parent.remove(run_elem)
        # If w:ins is now empty, remove it from paragraph
        if len(parent) == 0:
            para_elem.remove(parent)


# ============================================================================
# 词级 diff：将整句替换降级为词级 Track Changes
# ============================================================================

def _is_chinese_text(text: str) -> bool:
    """检测文本是否主要为中文（中文字符占比 > 30%）。"""
    if not text:
        return False
    cn_chars = len(re.findall(r'[\u4e00-\u9fff]', text))
    total_chars = len(text.strip())
    if total_chars == 0:
        return False
    return cn_chars / total_chars > 0.3


def _compute_word_diff(old_text: str, new_text: str) -> list:
    """将 old_text 和 new_text 分解为公共/删除/插入片段序列。

    基于 difflib.SequenceMatcher 按词对齐，生成最小修订单元。
    公共片段 → clean run（不标记修订）
    删除片段 → w:del（红色删除线）
    插入片段 → w:ins（红色下划线）

    返回: [{"type": "equal"|"delete"|"insert", "text": "..."}, ...]
    短文本（old_text < 8字符）回退为整句替换（返回 None）。

    中文文本特殊处理：中文字符级 diff 容易产生字符顺序错误
    （如"催化失活"变成"失催化活"），因此对中文文本：
    - 短文本（<50字符）直接回退整句替换
    - 长文本按中文标点切分为子句级 token 后做 diff
    """
    if not old_text or not new_text:
        return None  # 纯删除/纯插入，走原逻辑
    if len(old_text) < 8:
        return None  # 短文本跳过 diff，避免碎片化

    # 中文文本特殊处理：避免字符级 diff 产生顺序错误
    if _is_chinese_text(old_text) or _is_chinese_text(new_text):
        if len(old_text) < 50 or len(new_text) < 50:
            return None  # 短中文文本回退整句替换
        # 长中文文本：按标点/分句切分为子句级 token
        # 使用中英文标点作为切分点，保留标点在 token 中
        clause_re = re.compile(r'[^，。；！？、,;!?.\n]+[，。；！？、,;!?.\n]?')
        old_tokens = clause_re.findall(old_text)
        new_tokens = clause_re.findall(new_text)
        if not old_tokens or not new_tokens:
            return None  # 切分失败，回退整句替换
    else:
        # 英文文本：按词切分（保留空格作为独立 token）
        old_tokens = re.findall(r'\S+|\s+', old_text)
        new_tokens = re.findall(r'\S+|\s+', new_text)

    matcher = difflib.SequenceMatcher(None, old_tokens, new_tokens, autojunk=False)
    opcodes = matcher.get_opcodes()

    # 将 opcode 转换为片段列表，合并相邻同类型片段
    segments = []
    for tag, i1, i2, j1, j2 in opcodes:
        if tag == 'equal':
            text = ''.join(old_tokens[i1:i2])
            if text:
                segments.append({"type": "equal", "text": text})
        elif tag == 'replace':
            del_text = ''.join(old_tokens[i1:i2])
            ins_text = ''.join(new_tokens[j1:j2])
            if del_text:
                segments.append({"type": "delete", "text": del_text})
            if ins_text:
                segments.append({"type": "insert", "text": ins_text})
        elif tag == 'delete':
            del_text = ''.join(old_tokens[i1:i2])
            if del_text:
                segments.append({"type": "delete", "text": del_text})
        elif tag == 'insert':
            ins_text = ''.join(new_tokens[j1:j2])
            if ins_text:
                segments.append({"type": "insert", "text": ins_text})

    # 合并相邻同类型片段
    merged = []
    for seg in segments:
        if merged and merged[-1]["type"] == seg["type"]:
            merged[-1]["text"] += seg["text"]
        else:
            merged.append(dict(seg))

    # 如果只有 equal（完全相同）或 equal 部分仅含空格（完全不同），回退整句替换
    has_meaningful_equal = any(
        s["type"] == "equal" and s["text"].strip() for s in merged
    )
    has_change = any(s["type"] in ("delete", "insert") for s in merged)
    if not has_meaningful_equal or not has_change:
        return None  # 回退整句替换

    return merged


def _apply_word_diff_track_change(para, old_text, new_text,
                                   first_rpr, last_rpr, para_default_rpr,
                                   author, date, insert_position,
                                   old_text_is_bold=False,
                                   old_text_is_italic=False):
    """用词级 diff 在段落中应用 Track Change，只标记变更的词。

    遍历 _compute_word_diff 结果：
    - equal → clean run（不标记修订）
    - delete → w:del
    - insert → w:ins
    """
    diff_segments = _compute_word_diff(old_text, new_text)
    if diff_segments is None:
        return False  # 回退整句替换

    para_elem = para._p
    rev_id = _get_revision_id()

    ins_rpr = _clean_rpr_for_ins_run(
        first_rpr,
        old_text_is_bold=old_text_is_bold,
        old_text_is_italic=old_text_is_italic,
    )

    insert_idx = insert_position

    def insert_at(elem):
        nonlocal insert_idx
        para_elem.insert(insert_idx, elem)
        insert_idx += 1

    for seg in diff_segments:
        if seg["type"] == "equal":
            insert_at(_make_clean_run(seg["text"], first_rpr))
        elif seg["type"] == "delete":
            insert_at(_make_del_run(seg["text"], first_rpr, rev_id, author, date))
        elif seg["type"] == "insert":
            insert_at(_make_ins_run(seg["text"], ins_rpr, rev_id, author, date,
                                    rpr_already_cleaned=True))

    return True


def _apply_track_change_to_paragraph(para, old_text, new_text,
                                      author, date,
                                      use_direct_xml=False):
    """在单个段落中应用Track Change替换。

    若 old_text 跨越上标/下标 run（如 EndNote 上标引用号），自动按上标 run
    边界拆分替换：上标 run 原位保留，其前后的普通文本分别做 del/ins，
    避免上标引用格式被拉平丢失。

    当 use_direct_xml=True 时，跳过词级 diff，直接用整句 del+ins 替换，
    避免跨字段文本替换时的字符错位（适用于单位/温度等简单格式修复）。
    """
    # Use visible runs (includes w:ins text) instead of para.runs
    # This enables sequential revisions to the same paragraph
    visible_runs = _get_paragraph_visible_runs(para)
    if not visible_runs:
        return False

    full_text = ""
    char_to_run = []
    for ri, (run_elem, text) in enumerate(visible_runs):
        for ci, ch in enumerate(text):
            full_text += ch
            char_to_run.append((ri, ci))

    pos = full_text.find(old_text)
    if pos == -1:
        norm_full = _normalize_spaces(full_text)
        norm_old = _normalize_spaces(old_text)
        pos = norm_full.find(norm_old)
        if pos == -1:
            return False
        old_text = norm_old

    end_pos = pos + len(old_text)
    para_default_rpr = _get_paragraph_default_rpr(para)

    # 双保险：若 old_text 含参考文献标记（如 [14]、[1,2]、[3-5]），
    # 拒绝执行替换。引用标记承载 EndNote/域链接，当普通文字 del/ins 会丢失链接。
    # revision_planner 已拦截，此处防止 LLM 润色结果绕过 planner 直接调用。
    citation_pat = CONTENT_SAFETY.get(
        "citation_marker_pattern",
        r'\[\d+(?:\s*[,，]\s*\d+)*(?:\s*[-–]\s*\d+)?\]',
    )
    if re.search(citation_pat, old_text):
        return False

    affected_run_indices = set()
    for ci in range(pos, end_pos):
        if ci < len(char_to_run):
            affected_run_indices.add(char_to_run[ci][0])

    if not affected_run_indices:
        return False

    min_ri = min(affected_run_indices)
    max_ri = max(affected_run_indices)

    # 检测 old_text 是否跨越上标/下标 run。若跨越，走拆分路径：
    # 上标 run（如引用号）原位保留，其前后普通文本分别替换。
    superscript_runs_in_range = [
        ri for ri in range(min_ri, max_ri + 1)
        if _is_special_run(visible_runs[ri][0])
        and _run_is_superscript(visible_runs[ri][0])
    ]
    if superscript_runs_in_range:
        return _apply_track_change_around_superscripts(
            para, visible_runs, char_to_run, full_text,
            pos, end_pos, old_text, new_text,
            superscript_runs_in_range, author, date,
        )

    first_run_elem = visible_runs[min_ri][0]
    last_run_elem = visible_runs[max_ri][0]
    first_rpr = first_run_elem.find(_w("rPr"))
    last_rpr = last_run_elem.find(_w("rPr"))

    if first_rpr is None:
        first_rpr = para_default_rpr
    if last_rpr is None:
        last_rpr = para_default_rpr

    orig_first_rpr = first_run_elem.find(_w("rPr"))
    old_text_is_bold = _rpr_has_bold(orig_first_rpr)
    old_text_is_italic = _rpr_has_italic(orig_first_rpr)

    rev_id = _get_revision_id()
    rev_id2 = _get_revision_id()

    para_elem = para._p
    run_elems = [elem for elem, _ in visible_runs]

    first_affected_run_elem = run_elems[min_ri]
    insert_position = _find_run_anchor_position(para_elem, first_affected_run_elem)
    if insert_position == -1:
        return False

    first_run_start_char = sum(len(visible_runs[i][1]) for i in range(min_ri))
    prefix_in_first_run = full_text[first_run_start_char:pos]

    last_run_end_char = sum(len(visible_runs[i][1]) for i in range(max_ri + 1))
    suffix_in_last_run = full_text[end_pos:last_run_end_char]

    # 识别特殊run
    special_runs_in_range = []
    text_runs_to_remove = []
    for ri in range(min_ri, max_ri + 1):
        re_elem = run_elems[ri]
        if _is_special_run(re_elem):
            xml_pos = _find_run_anchor_position(para_elem, re_elem)
            if xml_pos >= 0:
                special_runs_in_range.append((xml_pos, re_elem))
        else:
            text_runs_to_remove.append(re_elem)

    for re_elem in text_runs_to_remove:
        _remove_run_from_paragraph(para_elem, re_elem)

    if special_runs_in_range:
        first_special_elem = special_runs_in_range[0][1]
        sp_pos = _find_run_anchor_position(para_elem, first_special_elem)
        if sp_pos >= 0:
            insert_position = sp_pos

    insert_idx = insert_position

    def insert_at(elem):
        nonlocal insert_idx
        para_elem.insert(insert_idx, elem)
        insert_idx += 1

    if prefix_in_first_run:
        insert_at(_make_clean_run(prefix_in_first_run, first_rpr))

    # 词级 diff：尝试只标记变更的词，未变部分保留为 clean run
    # 如果 diff 不适用（短文本/完全相同/完全不同），回退整句 del+ins
    # 当 use_direct_xml=True 时，跳过词级 diff，直接整句 del+ins
    # （避免跨字段文本替换时的字符错位）
    diff_applied = False
    if old_text and new_text and not use_direct_xml:
        diff_applied = _apply_word_diff_track_change(
            para, old_text, new_text,
            first_rpr, last_rpr, para_default_rpr,
            author, date, insert_idx,
            old_text_is_bold=old_text_is_bold,
            old_text_is_italic=old_text_is_italic,
        )

    if not diff_applied:
        # 回退：整句 del + 整句 ins
        if old_text:
            insert_at(_make_del_run(old_text, first_rpr, rev_id, author, date))

        if new_text:
            ins_rpr = _clean_rpr_for_ins_run(
                first_rpr,
                old_text_is_bold=old_text_is_bold,
                old_text_is_italic=old_text_is_italic,
            )
            insert_at(_make_ins_run(new_text, ins_rpr, rev_id2, author, date,
                                    rpr_already_cleaned=True))

    if suffix_in_last_run:
        insert_at(_make_clean_run(suffix_in_last_run, last_rpr))

    return True


# ============================================================================
# 段落锚点索引（加速定位）
# ============================================================================

def _build_paragraph_anchor_index(normalized_paragraphs):
    idx = {}
    for pi, text in enumerate(normalized_paragraphs):
        if not text:
            continue
        for n in (8, 6, 4):
            if len(text) < n:
                continue
            starts = {0, max(0, len(text) - n)}
            starts.update(range(0, max(1, len(text) - n + 1), 16))
            for st in starts:
                key = text[st:st + n]
                if len(key) != n:
                    continue
                idx.setdefault(key, []).append(pi)
    return idx


def _candidate_indices_for_old_text(old_text, anchor_index):
    candidates = []
    seen = set()
    for n in (8, 6, 4):
        if len(old_text) >= n:
            key = old_text[:n]
            for pi in anchor_index.get(key, []):
                if pi not in seen:
                    seen.add(pi)
                    candidates.append(pi)
    return candidates


# ============================================================================
# 批量修订应用
# ============================================================================

def _get_all_paragraphs(doc) -> list:
    """返回文档中所有段落（正文 + 表格单元格），带位置信息。

    返回: [(paragraph_obj, global_index, table_info), ...]
    table_info: None（正文段落）或 (table_idx, row_idx, col_idx)（表格单元格段落）
    """
    result = []
    idx = 0
    for para in doc.paragraphs:
        result.append((para, idx, None))
        idx += 1
    for t_idx, table in enumerate(doc.tables):
        for r_idx, row in enumerate(table.rows):
            for c_idx, cell in enumerate(row.cells):
                for para in cell.paragraphs:
                    result.append((para, idx, (t_idx, r_idx, c_idx)))
                    idx += 1
    return result


def apply_revisions(doc_path, revision_items, output_tracked_path,
                    use_direct_xml=False):
    """
    对Word文档应用修订列表，生成带Track Changes的文档

    revision_items: [{"para_index": int, "old": str, "new": str, "reason": str,
                       "table_info": None|(t,r,c)}, ...]
    返回: (applied_list, failed_list)

    遍历正文段落和表格单元格段落，确保表格内修订也能体现。

    当 use_direct_xml=True 时，所有替换跳过词级 diff，直接整句 del+ins，
    避免跨字段文本替换时的字符错位（适用于单位/温度等简单格式修复）。
    """
    shutil.copy2(doc_path, output_tracked_path)
    doc = Document(output_tracked_path)

    author = REVISION["author"]
    date = datetime.utcnow().strftime(REVISION["date_fmt"])

    applied = []
    failed = []

    # 获取所有段落（正文 + 表格单元格）
    all_paras = _get_all_paragraphs(doc)
    paragraphs = [p for p, _, _ in all_paras]
    table_infos = [t for _, _, t in all_paras]
    normalized_paragraphs = [_normalize_spaces(_get_paragraph_full_text(p)) for p in paragraphs]
    anchor_index = _build_paragraph_anchor_index(normalized_paragraphs)

    for item in revision_items:
        old_text = item.get("old", "")
        new_text = item.get("new", "")
        reason = item.get("reason", "")
        para_index = item.get("para_index", -1)
        item_table_info = item.get("table_info", None)

        if not old_text:
            continue

        normalized_old = _normalize_spaces(old_text)
        success = False

        if para_index >= 0 and para_index < len(paragraphs):
            para = paragraphs[para_index]
            success = _apply_track_change_to_paragraph(
                para, normalized_old, new_text, author, date,
                use_direct_xml=use_direct_xml
            )
            if success:
                applied.append({"item": item, "para_index": para_index,
                                "table_info": table_infos[para_index]})
                normalized_paragraphs[para_index] = _normalize_spaces(_get_paragraph_full_text(para))
            else:
                failed.append({"item": item, "reason": f"段落{para_index}中未找到原文"})
        else:
            # 全文搜索（含表格单元格段落）
            candidates = _candidate_indices_for_old_text(normalized_old, anchor_index)
            for pi in candidates:
                if pi < len(normalized_paragraphs) and normalized_old in normalized_paragraphs[pi]:
                    para = paragraphs[pi]
                    success = _apply_track_change_to_paragraph(
                        para, normalized_old, new_text, author, date,
                        use_direct_xml=use_direct_xml
                    )
                    if success:
                        applied.append({"item": item, "para_index": pi,
                                        "table_info": table_infos[pi]})
                        normalized_paragraphs[pi] = _normalize_spaces(_get_paragraph_full_text(para))
                        break

            if not success:
                for pi, norm_para in enumerate(normalized_paragraphs):
                    if normalized_old in norm_para:
                        para = paragraphs[pi]
                        success = _apply_track_change_to_paragraph(
                            para, normalized_old, new_text, author, date,
                            use_direct_xml=use_direct_xml
                        )
                        if success:
                            applied.append({"item": item, "para_index": pi,
                                            "table_info": table_infos[pi]})
                            normalized_paragraphs[pi] = _normalize_spaces(_get_paragraph_full_text(para))
                            break

            if not success:
                failed.append({"item": item, "reason": "全文未找到原文片段"})

    doc.save(output_tracked_path)
    # 统计表格修订
    table_applied = sum(1 for a in applied if a.get("table_info") is not None)
    if table_applied > 0:
        print(f"  [修订] 成功应用 {len(applied)} 条（含表格 {table_applied} 条），失败 {len(failed)} 条")
    else:
        print(f"  [修订] 成功应用 {len(applied)} 条，失败 {len(failed)} 条")
    return applied, failed


# ============================================================================
# 接受所有修订
# ============================================================================

def accept_all_revisions(tracked_path, clean_path, remove_comments=True):
    """接受所有修订，生成清洁版文档"""
    shutil.copy2(tracked_path, clean_path)
    doc = Document(clean_path)

    for para in doc.paragraphs:
        _process_revision_elements(para._p)

    doc.save(clean_path)
    print(f"  [清洁版] 已生成: {clean_path}")


def _process_revision_elements(elem):
    """递归处理修订元素"""
    children = list(elem)
    for child in children:
        tag = child.tag
        if tag == _w("ins"):
            parent = child.getparent()
            if parent is not None:
                idx = list(parent).index(child)
                for grandchild in list(child):
                    parent.insert(idx, grandchild)
                    idx += 1
                parent.remove(child)
        elif tag == _w("del"):
            parent = child.getparent()
            if parent is not None:
                parent.remove(child)
        elif tag in (_w("rPrChange"), _w("pPrChange")):
            parent = child.getparent()
            if parent is not None:
                parent.remove(child)
        else:
            _process_revision_elements(child)



def _translate_reason(reason: str) -> str:
    """将 reason 字符串中的维度代码和严重度翻译为中文"""
    if not reason:
        return reason
    # 翻译 [dimension_code]（形如 1_descriptive）
    def _dim_repl(m):
        code = m.group(1)
        return f"[{DIMENSION_NAME_CN.get(code, code)}]"
    reason = re.sub(r'\[(\d_\w+)\]', _dim_repl, reason)
    # 翻译 [severity]
    def _sev_repl(m):
        sev = m.group(1)
        return f"[{SEVERITY_CN.get(sev, sev)}]"
    reason = re.sub(r'\[(fatal|medium|minor)\]', _sev_repl, reason)
    return reason


# ============================================================================
# 生成修改摘要
# ============================================================================

def generate_revision_summary(applied, failed, manual_items,
                               summary_path, is_chinese):
    """生成修改摘要DOCX"""
    from docx_formatter import (add_formatted_heading, add_formatted_paragraph,
                                 apply_doc_standard_format)

    doc = Document()

    add_formatted_heading(doc, "修改摘要", level=1)
    add_formatted_paragraph(doc, f"修改时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}")

    add_formatted_heading(doc, "自动修改统计", level=2)
    add_formatted_paragraph(doc, f"成功应用：{len(applied)} 条")
    add_formatted_paragraph(doc, f"未能定位：{len(failed)} 条")
    add_formatted_paragraph(doc, f"需人工处理：{len(manual_items)} 条")

    if applied:
        add_formatted_heading(doc, "已应用的修改", level=2)
        for i, entry in enumerate(applied[:30], 1):  # 最多显示30条
            item = entry.get("item", {})
            para_idx = entry.get("para_index", -1)
            old = item.get("old", "")[:60]
            new = item.get("new", "")[:60]
            reason = _translate_reason(item.get("reason", "")[:80])
            add_formatted_paragraph(doc, f"{i}. [段落{para_idx+1}] {old} → {new}")
            if reason:
                add_formatted_paragraph(doc, f"   理由：{reason}")
        if len(applied) > 30:
            add_formatted_paragraph(doc, f"...（其余 {len(applied)-30} 条已省略）")

    if manual_items:
        add_formatted_heading(doc, "需人工处理的问题", level=2)
        for i, item in enumerate(manual_items[:20], 1):
            desc = item.get("description", "")[:80]
            suggestion = item.get("suggestion", "")[:80]
            sev_cn = SEVERITY_CN.get(item.get('severity', ''), item.get('severity', ''))
            add_formatted_paragraph(doc, f"{i}. [{sev_cn}] {desc}")
            if suggestion:
                add_formatted_paragraph(doc, f"   建议：{suggestion}")
        if len(manual_items) > 20:
            add_formatted_paragraph(doc, f"...（其余 {len(manual_items)-20} 条已省略）")

    if failed:
        add_formatted_heading(doc, "未能定位的修改", level=2)
        for entry in failed[:10]:
            item = entry.get("item", {})
            reason = entry.get("reason", "")
            add_formatted_paragraph(doc, f"原文：{item.get('old', '')[:50]}")
            add_formatted_paragraph(doc, f"原因：{reason}")

    apply_doc_standard_format(doc)
    doc.save(summary_path)
    print(f"  [修改摘要] 已生成: {summary_path}")
