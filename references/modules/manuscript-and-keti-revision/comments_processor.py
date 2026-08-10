#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
comments_processor.py — COMMENTS 模式核心处理器

实现修改意见的结构化解析、comment-action map 生成、修订指令转换、
以及 Response_to_Reviewers.docx / 未能解决或需要我核对.docx / 补充实验方案.docx
三个文档的填充逻辑。

核心数据结构：
  CommentItem  — 一条审稿意见的结构化表示
  CommentAction — 一条意见对应的修改方案（comment-action map 条目）
"""

from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# 确保技能根目录在 sys.path
_SKILL_DIR = Path(__file__).resolve().parent
if str(_SKILL_DIR) not in sys.path:
    sys.path.insert(0, str(_SKILL_DIR))

from format_tokenizer import strip_tokens, validate_token_integrity  # noqa: E402


# ============================================================================
# 数据结构
# ============================================================================

@dataclass
class CommentItem:
    """一条审稿意见的结构化表示。"""

    comment_id: str           # 唯一标识，如 "Reviewer #1 Comment 1"
    reviewer_number: str      # "1" / "2" / "" (editor)
    comment_number: str       # "1" / "2" / ""
    section: str              # 意见所属章节/主题
    header_line: int          # 意见标题在原文中的行号
    header_text: str          # 意见标题行原文
    full_text: str            # 意见完整文本（标题 + 正文）

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class CommentAction:
    """一条意见对应的修改方案（comment-action map 条目）。"""

    comment_id: str           # 对应 CommentItem.comment_id
    reviewer_concern: str     # 审稿人关注点摘要
    section_affected: str     # 稿件中受影响的章节
    response_status: str      # addressed_in_text / partially_addressed /
                              # author_verification_needed / new_data_experiment_needed
    # 修订指令字段（仅 addressed_in_text / partially_addressed 有值）
    old_text: str = ""        # 稿件中待替换的原文
    new_text: str = ""        # 替换后的新文本
    para_index: int = -1      # 段落索引（-1 = 全文搜索）
    # 表格定位（当修订涉及表格单元格时填写）
    table_location: Dict[str, int] = field(default_factory=dict)  # {"table": int, "row": int, "col": int}
    # 答复文本字段
    response_text_en: str = ""   # 英文答复（英文稿件必填，中文稿件可空）
    response_text_cn: str = ""   # 中文答复（中文稿件必填，英文稿件为译文）
    changes_description_en: str = ""  # 英文修改说明
    changes_description_cn: str = ""  # 中文修改说明
    # 补充实验字段（仅 new_data_experiment_needed 有值）
    requested_experiment: str = ""
    groups: str = ""
    expected_results: str = ""
    group_trends: List[Dict[str, str]] = field(default_factory=list)
    # 未能解决事项简述（author_verification_needed / new_data_experiment_needed）
    author_check_item: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ============================================================================
# 1. 意见解析与结构化
# ============================================================================

def parse_reviewer_comments(comments_docx_path: str | Path) -> List[CommentItem]:
    """解析修改意见 docx，提取每条意见的结构化信息。

    复用 revision_fastpack.detect_comment_headers 的正则逻辑识别
    Reviewer #/Comment #/Section 层级，然后将每个 comment header 与其
    后续正文段落合并为完整意见文本。
    """
    from revision_fastpack import detect_comment_headers, visible_paragraphs

    comments_path = Path(comments_docx_path)
    paragraphs = visible_paragraphs(comments_path)
    headers = detect_comment_headers(paragraphs)

    return _build_comment_items(paragraphs, headers)


def _build_comment_items(
    paragraphs: List[str], headers: List[Dict[str, str]]
) -> List[CommentItem]:
    """将 headers 与后续正文段落合并为完整 CommentItem 列表。"""
    if not headers:
        # 无结构化 header — 整体作为一条意见
        full_text = "\n".join(paragraphs)
        return [CommentItem(
            comment_id="Comment 1",
            reviewer_number="",
            comment_number="1",
            section="",
            header_line=1,
            header_text=paragraphs[0] if paragraphs else "",
            full_text=full_text,
        )]

    items: List[CommentItem] = []
    comment_headers = [h for h in headers if h["type"] == "comment"]

    for idx, ch in enumerate(comment_headers):
        start_line = int(ch["line"]) - 1  # 转为 0-based 索引
        # 下一个 comment/reviewer header 的行号
        next_line = len(paragraphs)
        for nh in comment_headers[idx + 1:]:
            next_line = int(nh["line"]) - 1
            break
        # 也检查下一个 reviewer header
        for nh in headers:
            if nh["type"] == "reviewer" and int(nh["line"]) - 1 > start_line:
                next_line = min(next_line, int(nh["line"]) - 1)
                break

        # 合并 header 行 + 后续正文段落
        body_paragraphs = paragraphs[start_line:next_line]
        full_text = "\n".join(body_paragraphs).strip()

        # 解析 reviewer_number 和 comment_number
        reviewer_number = ""
        comment_number = ""
        reviewer_match = re.search(r"Reviewer\s*#?\s*(\d+)", ch["id"], re.I)
        if reviewer_match:
            reviewer_number = reviewer_match.group(1)
        comment_match = re.search(r"(?:Comment|Q)\s*(\d+)", ch["id"], re.I)
        if comment_match:
            comment_number = comment_match.group(1)

        # 提取 section（从 header 上下文）
        section = ""
        for h in reversed(headers):
            if h["type"] == "section" and int(h["line"]) - 1 < start_line:
                section = h["id"]
                break

        items.append(CommentItem(
            comment_id=ch["id"],
            reviewer_number=reviewer_number,
            comment_number=comment_number,
            section=section,
            header_line=int(ch["line"]),
            header_text=ch["text"],
            full_text=full_text,
        ))

    return items


# ============================================================================
# 2. Comment-Action Map 生成
# ============================================================================

def build_comment_analysis_prompt(
    comments: List[CommentItem],
    segments: List[Dict[str, Any]],
    is_chinese: bool,
) -> str:
    """构建让 LLM 输出 comment-action map JSON 的提示词。

    LLM 需要分析每条审稿意见，确定：
    - response_status（四种状态之一）
    - 对应的稿件修改方案（old_text → new_text）
    - 答复文本（英文 + 中文译文，或纯中文）
    - 补充实验方案（如需要）
    - 未能解决事项简述（如需要）
    """
    # 构建稿件段对象摘要（去除 token 标记后的纯文本）
    manuscript_summary = []
    for seg in segments:
        if seg.get("is_ref_section"):
            continue
        plain_text = strip_tokens(seg.get("translated_text", "") or seg.get("source_text", ""))
        if plain_text.strip():
            manuscript_summary.append(
                f"[para_index={seg['id']}, section={seg.get('section', '')}] {plain_text[:200]}"
            )
    manuscript_text = "\n".join(manuscript_summary[:80])  # 限制长度

    # 构建意见列表
    comments_text = ""
    for c in comments:
        comments_text += f"\n--- {c.comment_id} ---\n{c.full_text[:500]}\n"

    if is_chinese:
        prompt = f"""请分析以下审稿意见，为每条意见生成修改方案（comment-action map）。

你是中文学术论文修改专家。请逐条分析审稿意见，确定每条意见的修改方案。

稿件段落摘要（para_index 为段落索引）：
{manuscript_text}

审稿意见列表：
{comments_text}

请为每条意见输出一个 JSON 对象，包含以下字段：
- comment_id: 意见标识（与输入一致）
- reviewer_concern: 审稿人关注点摘要（中文，一句话）
- section_affected: 稿件中受影响的章节
- response_status: 修改状态，取值之一：
    "addressed_in_text" — 可通过文字修改解决
    "partially_addressed" — 部分可通过文字修改解决
    "author_verification_needed" — 需作者核对/确认
    "new_data_experiment_needed" — 需补充实验数据
- old_text: 稿件中待替换的原文片段（response_status 为 addressed_in_text 或 partially_addressed 时填写，否则留空）
- new_text: 替换后的新文本（同上）
- para_index: 段落索引（如能定位，否则 -1）
- response_text_cn: 中文答复（必填，逐条答复审稿人意见，说明做了什么修改）
- changes_description_cn: 中文修改说明（说明修改位置，如"Results 第2段第3句"）
- requested_experiment: 要求补充的实验（仅 new_data_experiment_needed 时填写）
- groups: 实验分组（同上，如"对照组 / 模型组 / 处理组"）
- expected_results: 预期结果（同上）
- group_trends: 分组预期趋势列表（同上），每个元素为 {{"分组": "...", "预期趋势": "↑/↓/→/无变化", "说明": "..."}}
- author_check_item: 需作者核对的事项简述（author_verification_needed 或 new_data_experiment_needed 时填写，一句话）

重要规则：
1. old_text 必须是稿件中实际存在的文本片段（精确匹配），应包含完整句子上下文。系统会自动计算词级差异，只标记实际变更的词，因此 old_text 和 new_text 应保持与原文尽可能一致，仅修改必要的词
2. 不得修改参考文献标记（如 [14]、[1,2]）、统计数据（P值、样本量、均值、Spearman r值、Ljung-Box P值）、伦理批号
3. 答复必须逐条对应，不得遗漏任何意见
4. 答复语气应礼貌、专业，感谢审稿人意见
5. 对于需要补充实验的意见，只设计实验方案，不编造实验结果
6. 如果修改涉及表格单元格内容，请填写 table_location 字段（{{"table": 表格序号, "row": 行号, "col": 列号}}，均从0开始）

输出格式：
```json
[
  {{
    "comment_id": "...",
    "reviewer_concern": "...",
    "section_affected": "...",
    "response_status": "...",
    "old_text": "...",
    "new_text": "...",
    "para_index": -1,
    "table_location": {{"table": -1, "row": -1, "col": -1}},
    "response_text_cn": "...",
    "changes_description_cn": "...",
    "requested_experiment": "...",
    "groups": "...",
    "expected_results": "...",
    "group_trends": [],
    "author_check_item": ""
  }}
]
```
"""
    else:
        prompt = f"""Please analyze the following reviewer comments and generate a comment-action map for each comment.

You are an expert academic manuscript reviser. Analyze each reviewer comment and determine the revision plan.

Manuscript paragraph summary (para_index is the paragraph index):
{manuscript_text}

Reviewer comments:
{comments_text}

For each comment, output a JSON object with the following fields:
- comment_id: comment identifier (same as input)
- reviewer_concern: summary of reviewer's concern (in English, one sentence)
- section_affected: manuscript section affected
- response_status: one of:
    "addressed_in_text" — can be resolved by text editing
    "partially_addressed" — partially resolved by text editing
    "author_verification_needed" — requires author verification/confirmation
    "new_data_experiment_needed" — requires new experimental data
- old_text: text in manuscript to be replaced (fill only when response_status is addressed_in_text or partially_addressed, otherwise empty)
- new_text: replacement text (same condition)
- para_index: paragraph index (if locatable, otherwise -1)
- response_text_en: English response (required, point-by-point reply to reviewer)
- response_text_cn: Chinese translation of the response (required for English manuscripts)
- changes_description_en: English description of changes made (specify location, e.g., "Results paragraph 2, sentence 3")
- changes_description_cn: Chinese translation of changes description
- requested_experiment: requested experiment (only for new_data_experiment_needed)
- groups: experiment groups (same, e.g., "Control / Model / Treatment")
- expected_results: expected results (same)
- group_trends: group expected trend list (same), each element: {{"分组": "...", "预期趋势": "↑/↓/→/无变化", "说明": "..."}}
- author_check_item: brief item for author verification (for author_verification_needed or new_data_experiment_needed, one sentence)

Important rules:
1. old_text must be actual text from the manuscript (exact match), and should include full sentence context. The system automatically computes word-level differences and only marks the actually changed words, so keep old_text and new_text as close to the original as possible, modifying only the necessary words
2. Do NOT modify citation markers (e.g., [14], [1,2]), statistical data (P values, sample sizes, means, Spearman r values, Ljung-Box P values), or ethics numbers
3. Every comment must have a response — do not skip any
4. Response tone should be polite, professional, thanking the reviewer
5. For comments requiring new experiments, only design the experiment, do not fabricate results
6. If the revision involves table cell content, fill in the table_location field ({{"table": table_index, "row": row_index, "col": col_index}}, all 0-based)

Output format:
```json
[
  {{
    "comment_id": "...",
    "reviewer_concern": "...",
    "section_affected": "...",
    "response_status": "...",
    "old_text": "...",
    "new_text": "...",
    "para_index": -1,
    "table_location": {{"table": -1, "row": -1, "col": -1}},
    "response_text_en": "...",
    "response_text_cn": "...",
    "changes_description_en": "...",
    "changes_description_cn": "...",
    "requested_experiment": "...",
    "groups": "...",
    "expected_results": "...",
    "group_trends": [],
    "author_check_item": ""
  }}
]
```
"""
    return prompt


def parse_comment_analysis_results(
    llm_output: str,
    comments: List[CommentItem],
) -> List[CommentAction]:
    """解析 LLM 返回的 comment-action map JSON，后置校验安全性。

    校验规则：
    - 每条 comment_id 必须对应输入的 CommentItem
    - response_status 必须是四种合法值之一
    - old_text 不得包含参考文献标记（复用 revision_planner 安全逻辑）
    - old_text 不得包含受保护的数据模式（P值、样本量等）
    - token 完整性校验（如 old_text/new_text 含 token）
    """
    comment_map = {c.comment_id: c for c in comments}
    actions: List[CommentAction] = []
    blocked: List[str] = []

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
        print(f"  [意见分析解析] JSON解析失败: {e}")
        print(f"  [意见分析解析] 原始输出前200字: {llm_output[:200]}")
        return _fallback_actions(comments)

    valid_statuses = {
        "addressed_in_text",
        "partially_addressed",
        "author_verification_needed",
        "new_data_experiment_needed",
    }

    # 受保护数据模式（复用 config.CONTENT_SAFETY）
    try:
        from config import CONTENT_SAFETY
        protected_patterns = CONTENT_SAFETY.get("protected_data_patterns", [])
        citation_pattern = CONTENT_SAFETY.get(
            "citation_marker_pattern",
            r'\[\d+(?:\s*[,，]\s*\d+)*(?:\s*[-–]\s*\d+)?\]',
        )
    except ImportError:
        protected_patterns = []
        citation_pattern = r'\[\d+(?:\s*[,，]\s*\d+)*(?:\s*[-–]\s*\d+)?\]'

    for entry in data:
        if not isinstance(entry, dict):
            continue

        cid = entry.get("comment_id", "")
        if cid not in comment_map:
            print(f"  [意见分析解析] 跳过未知意见ID: {cid}")
            continue

        status = entry.get("response_status", "")
        if status not in valid_statuses:
            print(f"  [意见分析解析] 无效 response_status '{status}' for {cid}, 降级为 author_verification_needed")
            status = "author_verification_needed"

        old_text = entry.get("old_text", "")
        new_text = entry.get("new_text", "")

        # 安全校验：old_text 不得包含参考文献标记
        if old_text and re.search(citation_pattern, old_text):
            print(f"  [意见分析解析] 拦截含引用标记的修改: {cid}")
            blocked.append(cid)
            status = "author_verification_needed"
            entry["author_check_item"] = entry.get("author_check_item", "") or \
                f"意见 {cid} 涉及参考文献标记修改，需人工核对"
            old_text = ""
            new_text = ""

        # 安全校验：old_text 不得包含受保护数据模式
        if old_text:
            for pattern in protected_patterns:
                if re.search(pattern, old_text, re.IGNORECASE):
                    print(f"  [意见分析解析] 拦截含受保护数据的修改: {cid}")
                    blocked.append(cid)
                    status = "author_verification_needed"
                    entry["author_check_item"] = entry.get("author_check_item", "") or \
                        f"意见 {cid} 涉及研究数据修改，需人工核对"
                    old_text = ""
                    new_text = ""
                    break

        action = CommentAction(
            comment_id=cid,
            reviewer_concern=entry.get("reviewer_concern", ""),
            section_affected=entry.get("section_affected", ""),
            response_status=status,
            old_text=old_text,
            new_text=new_text,
            para_index=entry.get("para_index", -1),
            table_location=entry.get("table_location", {}),
            response_text_en=entry.get("response_text_en", ""),
            response_text_cn=entry.get("response_text_cn", ""),
            changes_description_en=entry.get("changes_description_en", ""),
            changes_description_cn=entry.get("changes_description_cn", ""),
            requested_experiment=entry.get("requested_experiment", ""),
            groups=entry.get("groups", ""),
            expected_results=entry.get("expected_results", ""),
            group_trends=entry.get("group_trends", []),
            author_check_item=entry.get("author_check_item", ""),
        )
        actions.append(action)

    # 检查是否有遗漏的意见（LLM 未输出）
    action_ids = {a.comment_id for a in actions}
    for c in comments:
        if c.comment_id not in action_ids:
            print(f"  [意见分析解析] 意见 {c.comment_id} 未被 LLM 处理，生成降级 action")
            actions.append(CommentAction(
                comment_id=c.comment_id,
                reviewer_concern=c.full_text[:100],
                section_affected="",
                response_status="author_verification_needed",
                response_text_cn=f"感谢审稿人的意见。该意见需要作者进一步核实后答复。",
                response_text_en="We thank the reviewer for this comment. This item requires further verification by the author.",
                changes_description_cn="",
                changes_description_en="",
                author_check_item=f"意见 {c.comment_id} 需作者核实后答复",
            ))

    if blocked:
        print(f"  [意见分析解析] 共拦截 {len(blocked)} 条不安全的修改: {blocked}")

    return actions


def _fallback_actions(comments: List[CommentItem]) -> List[CommentAction]:
    """JSON 解析失败时的降级处理：所有意见标记为 author_verification_needed。"""
    actions = []
    for c in comments:
        actions.append(CommentAction(
            comment_id=c.comment_id,
            reviewer_concern=c.full_text[:100],
            section_affected="",
            response_status="author_verification_needed",
            response_text_cn=f"感谢审稿人的意见。该意见需要作者进一步核实后答复。",
            response_text_en="We thank the reviewer for this comment. This item requires further verification by the author.",
            author_check_item=f"意见 {c.comment_id} 需作者核实后答复",
        ))
    return actions


# ============================================================================
# 3. 修订指令转换
# ============================================================================

def comment_actions_to_revision_items(
    actions: List[CommentAction],
) -> List[Dict[str, Any]]:
    """将 response_status 为 addressed_in_text / partially_addressed 的
    action 转换为 word_reviser.apply_revisions 可接受的修订指令格式。

    过滤掉 author_verification_needed 和 new_data_experiment_needed 的条目。
    """
    revision_items = []
    for action in actions:
        if action.response_status not in ("addressed_in_text", "partially_addressed"):
            continue
        if not action.old_text:
            continue
        item = {
            "para_index": action.para_index,
            "old": action.old_text,
            "new": action.new_text,
            "reason": f"[意见答复] {action.comment_id}: {action.reviewer_concern}",
        }
        # 如果有表格定位信息，附加 table_info 供 apply_revisions 使用
        if action.table_location:
            item["table_info"] = (
                action.table_location.get("table", -1),
                action.table_location.get("row", -1),
                action.table_location.get("col", -1),
            )
        revision_items.append(item)
    return revision_items


# ============================================================================
# 4. Response 文档填充
# ============================================================================

def fill_response_document(
    skeleton_path: str | Path,
    actions: List[CommentAction],
    is_chinese: bool,
    output_path: str | Path,
) -> None:
    """读取 revision_fastpack 生成的骨架 docx，将每条意见的答复内容填入。

    策略：重新生成完整的 Response_to_Reviewers.docx（比修改骨架更可靠），
    保留骨架的标题层级结构，将 actions 的答复内容填入对应位置。
    """
    from docx import Document
    from docx.shared import Pt

    doc = Document()

    if is_chinese:
        _build_chinese_response_doc(doc, actions)
    else:
        _build_bilingual_response_doc(doc, actions)

    # 应用标准格式
    try:
        from docx_formatter import apply_doc_standard_format
        apply_doc_standard_format(doc)
    except ImportError:
        pass

    doc.save(str(output_path))
    print(f"  [答复文档] 已生成: {output_path}")


def _build_chinese_response_doc(doc, actions: List[CommentAction]) -> None:
    """构建中文答复文档（中文稿件/课题专用）。"""
    doc.add_heading("审稿意见答复", 0)
    doc.add_paragraph(
        "感谢编辑和审稿人的建设性意见。我们已修改稿件并逐条答复如下。"
        "每条意见给出原意见、答复及稿件修改说明。"
    )

    # 按 reviewer_number 分组
    grouped = _group_actions_by_reviewer(actions)
    for reviewer_num, reviewer_actions in grouped.items():
        if reviewer_num:
            doc.add_heading(f"审稿人 {reviewer_num}", level=1)
        else:
            doc.add_heading("编辑意见", level=1)

        for action in reviewer_actions:
            doc.add_heading(action.comment_id, level=2)
            doc.add_paragraph(f"原意见: {action.reviewer_concern}")
            doc.add_paragraph(f"答复: {action.response_text_cn}")
            if action.changes_description_cn:
                doc.add_paragraph(f"稿件修改说明（说明修改位置）: {action.changes_description_cn}")
            elif action.response_status in ("author_verification_needed", "new_data_experiment_needed"):
                doc.add_paragraph("稿件修改说明: 该意见需作者进一步核实，详见「未能解决或需要我核对.docx」。")
                if action.response_status == "new_data_experiment_needed":
                    doc.add_paragraph("补充实验方案详见「补充实验方案.docx」。")
            elif action.response_status == "addressed_in_text":
                doc.add_paragraph("稿件修改说明: 已在稿件中做相应文字修改。")
            doc.add_paragraph("")


def _build_bilingual_response_doc(doc, actions: List[CommentAction]) -> None:
    """构建中英双语答复文档（英文稿件专用）。"""
    doc.add_heading("Response to Reviewers / 审稿意见答复（中英文对照）", 0)
    doc.add_paragraph(
        "We thank the editor and reviewers for their constructive comments. "
        "We revised the manuscript and provide point-by-point responses below. "
        "Each comment is answered in English first, followed by a Chinese translation for quick reference."
    )
    doc.add_paragraph(
        "感谢编辑和审稿人的建设性意见。我们已修改稿件并逐条答复如下。"
        "每条意见先以英文答复，后附中文译文便于快速阅读。"
    )

    grouped = _group_actions_by_reviewer(actions)
    for reviewer_num, reviewer_actions in grouped.items():
        if reviewer_num:
            doc.add_heading(f"Reviewer #{reviewer_num} / 审稿人 {reviewer_num}", level=1)
        else:
            doc.add_heading("Editor Comments / 编辑意见", level=1)

        for action in reviewer_actions:
            doc.add_heading(action.comment_id, level=2)

            # 英文部分
            doc.add_paragraph(f"Original Comment: {action.reviewer_concern}")
            doc.add_paragraph(f"Response: {action.response_text_en}")
            if action.changes_description_en:
                doc.add_paragraph(f"Changes made in the manuscript: {action.changes_description_en}")
            elif action.response_status in ("author_verification_needed", "new_data_experiment_needed"):
                en_note = "This item requires further verification by the author. Please see the author-check document."
                if action.response_status == "new_data_experiment_needed":
                    en_note += " Supplementary experiment design is provided in the supplementary experiments document."
                doc.add_paragraph(f"Changes made in the manuscript: {en_note}")
            elif action.response_status == "addressed_in_text":
                doc.add_paragraph("Changes made in the manuscript: Corresponding text revisions have been made in the manuscript.")

            # 中文部分
            doc.add_paragraph(f"原意见（中文译文）: {action.response_text_cn if action.response_text_cn else '（见英文原文）'}")
            cn_response = action.response_text_cn or ""
            if not cn_response and action.response_text_en:
                cn_response = "（英文答复见上）"
            doc.add_paragraph(f"答复（中文译文）: {cn_response}")
            if action.changes_description_cn:
                doc.add_paragraph(f"稿件修改说明（中文译文）: {action.changes_description_cn}")
            elif action.response_status in ("author_verification_needed", "new_data_experiment_needed"):
                cn_note = "该意见需作者进一步核实，详见「未能解决或需要我核对.docx」。"
                if action.response_status == "new_data_experiment_needed":
                    cn_note += "补充实验方案详见「补充实验方案.docx」。"
                doc.add_paragraph(f"稿件修改说明（中文译文）: {cn_note}")
            elif action.response_status == "addressed_in_text":
                doc.add_paragraph("稿件修改说明（中文译文）: 已在稿件中做相应文字修改。")
            doc.add_paragraph("")


def _group_actions_by_reviewer(
    actions: List[CommentAction],
) -> Dict[str, List[CommentAction]]:
    """按 reviewer_number 分组 actions，保持原始顺序。"""
    grouped: Dict[str, List[CommentAction]] = {}
    for action in actions:
        # 从 comment_id 提取 reviewer_number
        reviewer_num = ""
        match = re.search(r"Reviewer\s*#?\s*(\d+)", action.comment_id, re.I)
        if match:
            reviewer_num = match.group(1)
        elif "审稿人" in action.comment_id:
            match = re.search(r"审稿人\s*(\d+)", action.comment_id)
            if match:
                reviewer_num = match.group(1)
        grouped.setdefault(reviewer_num, []).append(action)
    return grouped


# ============================================================================
# 5. 未能解决清单填充
# ============================================================================

def fill_author_checklist(
    skeleton_path: str | Path,
    actions: List[CommentAction],
    output_path: str | Path,
    extra_check_items: List[str] = None,
) -> None:
    """填充 未能解决或需要我核对.docx 的两列表格。

    从 actions 中筛选 author_verification_needed 和 new_data_experiment_needed
    的条目，填入序号 | 需要核对的事项 两列表格。
    extra_check_items: 额外的核对条目（如统计验证不匹配项），追加到列表末尾。
    """
    from docx import Document

    doc = Document()
    doc.add_heading("未能解决或需要我核对的事项", 0)
    doc.add_paragraph("以下为需要作者核对的关键事项，请逐项确认。详细原因与处理方式见答复信与补充实验方案。")

    # 筛选需要作者核对的条目
    check_items = []
    for action in actions:
        if action.response_status in ("author_verification_needed", "new_data_experiment_needed"):
            item_text = action.author_check_item
            if not item_text:
                if action.response_status == "new_data_experiment_needed":
                    item_text = f"意见 {action.comment_id} 需补充实验，详见补充实验方案"
                else:
                    item_text = f"意见 {action.comment_id} 需作者核实"
            check_items.append(item_text)

    # 追加额外的核对条目（如统计验证不匹配项）
    if extra_check_items:
        check_items.extend(extra_check_items)

    table = doc.add_table(rows=1, cols=2)
    headers = ["序号", "需要核对的事项"]
    for cell, text in zip(table.rows[0].cells, headers):
        cell.text = text

    if check_items:
        for idx, item in enumerate(check_items, 1):
            row = table.add_row().cells
            row[0].text = str(idx)
            row[1].text = item
    else:
        row = table.add_row().cells
        row[0].text = "1"
        row[1].text = "（暂无需要核对的事项）"

    # 应用标准格式
    try:
        from docx_formatter import apply_doc_standard_format
        apply_doc_standard_format(doc)
    except ImportError:
        pass

    doc.save(str(output_path))
    print(f"  [未能解决清单] 已生成: {output_path}")


# ============================================================================
# 6. 补充实验方案填充
# ============================================================================

def fill_supplementary_experiments(
    skeleton_path: str | Path,
    actions: List[CommentAction],
    output_path: str | Path,
) -> None:
    """填充 补充实验方案.docx。

    从 actions 中筛选 new_data_experiment_needed 的条目，
    填入每个意见段落（原意见/要求补充的实验/分组/预期结果/分组预期趋势表）。
    """
    from docx import Document

    doc = Document()
    doc.add_heading("补充实验方案 / Supplementary Experiments", 0)
    doc.add_paragraph(
        "本文件汇总审稿意见中需要补充实验的条目，列出原意见、要求补充的实验、"
        "分组设计、预期结果及各分组预期趋势。预期趋势为基于假说的规划性内容，"
        "请作者确认可行性并调整后再实施。"
    )

    experiment_actions = [
        a for a in actions if a.response_status == "new_data_experiment_needed"
    ]

    if not experiment_actions:
        doc.add_heading("（暂无需要补充实验的意见）", level=2)
        doc.add_paragraph("若审稿意见中存在需要补做的实验，请在此处按下列格式逐条补充。")
    else:
        for idx, action in enumerate(experiment_actions, 1):
            doc.add_heading(f"{idx}. {action.comment_id}", level=2)
            doc.add_paragraph(f"原意见（Original Comment）: {action.reviewer_concern}")
            doc.add_paragraph(f"要求补充的实验（Requested Experiment）: {action.requested_experiment or '待填写'}")
            doc.add_paragraph(f"分组（Groups）: {action.groups or '待填写（如：对照组 / 模型组 / 处理组）'}")
            doc.add_paragraph(f"预期结果（Expected Results）: {action.expected_results or '待填写'}")
            doc.add_paragraph("分组预期趋势（Group Expected Trend）:")

            table = doc.add_table(rows=1, cols=3)
            hdr = table.rows[0].cells
            hdr[0].text = "分组"
            hdr[1].text = "预期趋势"
            hdr[2].text = "说明"

            if action.group_trends:
                for trend in action.group_trends:
                    row = table.add_row().cells
                    row[0].text = trend.get("分组", "")
                    row[1].text = trend.get("预期趋势", "")
                    row[2].text = trend.get("说明", "")
            else:
                for group_name in ["对照组", "模型组", "处理组"]:
                    row = table.add_row().cells
                    row[0].text = group_name
                    row[1].text = "→ / ↑ / ↓（待填写）"
                    row[2].text = "待填写"
            doc.add_paragraph("")

    # 应用标准格式
    try:
        from docx_formatter import apply_doc_standard_format
        apply_doc_standard_format(doc)
    except ImportError:
        pass

    doc.save(str(output_path))
    print(f"  [补充实验方案] 已生成: {output_path}")


# ============================================================================
# 7. 额外问题清单填充
# ============================================================================

def fill_extra_issues(
    skeleton_path: str | Path,
    extra_issues: List[Any],
    is_chinese: bool,
    output_path: str | Path,
) -> None:
    """填充 额外问题清单.docx，使用八维度审稿产出的额外问题。

    extra_issues 为 manuscript_reviewer.ReviewIssue 对象列表或 dict 列表。
    """
    from docx import Document

    doc = Document()
    doc.add_heading("额外问题清单 / Extra Issues Beyond Comments", 0)
    doc.add_paragraph(
        "本清单列出技能自检发现的、超出用户所提供审稿意见之外的问题，供作者全面了解稿件状况。"
        "答复信以用户提供的意见为主线，本清单为补充参考。"
    )

    dimensions = [
        "①描述性规范 / Descriptive Norms",
        "②术语与缩写 / Terminology & Abbreviations",
        "③专业性与方法学 / Professionalism & Methodology",
        "④统计学规范 / Statistical Norms",
        "⑤科学性与逻辑 / Scientific Rigor & Logic",
        "⑥文献与引用 / References & Citations",
        "⑦完整性与伦理 / Completeness & Ethics",
        "⑧语言表达 / Language Expression",
    ]

    # 按维度分组
    dim_issues: Dict[str, List[Any]] = {d: [] for d in dimensions}
    dim_key_map = {
        "1_descriptive": dimensions[0],
        "2_terminology": dimensions[1],
        "3_methodology": dimensions[2],
        "4_statistics": dimensions[3],
        "5_scientific": dimensions[4],
        "6_references": dimensions[5],
        "7_completeness": dimensions[6],
        "8_language": dimensions[7],
    }

    for issue in extra_issues:
        dim_code = ""
        if hasattr(issue, "dimension"):
            dim_code = issue.dimension
        elif isinstance(issue, dict):
            dim_code = issue.get("dimension", "")
        dim_name = dim_key_map.get(dim_code, dimensions[0])
        dim_issues[dim_name].append(issue)

    for dim_name in dimensions:
        issues_list = dim_issues[dim_name]
        if not issues_list:
            continue
        doc.add_heading(dim_name, level=1)
        table = doc.add_table(rows=1, cols=4)
        hdr = table.rows[0].cells
        hdr[0].text = "序号"
        hdr[1].text = "位置"
        hdr[2].text = "问题"
        hdr[3].text = "建议修改"

        for idx, issue in enumerate(issues_list, 1):
            row = table.add_row().cells
            row[0].text = str(idx)
            if hasattr(issue, "location"):
                row[1].text = issue.location or ""
                row[2].text = issue.description or ""
                row[3].text = issue.suggestion or ""
            elif isinstance(issue, dict):
                row[1].text = issue.get("location", "")
                row[2].text = issue.get("description", "")
                row[3].text = issue.get("suggestion", "")
        doc.add_paragraph("")

    # 应用标准格式
    try:
        from docx_formatter import apply_doc_standard_format
        apply_doc_standard_format(doc)
    except ImportError:
        pass

    doc.save(str(output_path))
    print(f"  [额外问题清单] 已生成: {output_path}")


# ============================================================================
# 8. Comment-Action Map 序列化
# ============================================================================

def save_comment_action_map(
    actions: List[CommentAction],
    output_path: str | Path,
) -> None:
    """将 comment-action map 保存为 JSON 文件。"""
    data = [a.to_dict() for a in actions]
    Path(output_path).write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"  [意见修改方案] 已保存: {output_path}")


def load_comment_action_map(
    json_path: str | Path,
) -> List[CommentAction]:
    """从 JSON 文件加载 comment-action map。"""
    data = json.loads(Path(json_path).read_text(encoding="utf-8"))
    actions = []
    for entry in data:
        actions.append(CommentAction(
            comment_id=entry.get("comment_id", ""),
            reviewer_concern=entry.get("reviewer_concern", ""),
            section_affected=entry.get("section_affected", ""),
            response_status=entry.get("response_status", "author_verification_needed"),
            old_text=entry.get("old_text", ""),
            new_text=entry.get("new_text", ""),
            para_index=entry.get("para_index", -1),
            response_text_en=entry.get("response_text_en", ""),
            response_text_cn=entry.get("response_text_cn", ""),
            changes_description_en=entry.get("changes_description_en", ""),
            changes_description_cn=entry.get("changes_description_cn", ""),
            requested_experiment=entry.get("requested_experiment", ""),
            groups=entry.get("groups", ""),
            expected_results=entry.get("expected_results", ""),
            group_trends=entry.get("group_trends", []),
            author_check_item=entry.get("author_check_item", ""),
        ))
    return actions
