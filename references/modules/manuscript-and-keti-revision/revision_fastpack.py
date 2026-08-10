#!/usr/bin/env python
"""Fast starter kit for manuscript and keti (课题) revision tasks.

Supports two modes:
  - check   : only a manuscript/keti is provided. The skill self-reviews,
              generates an opinion list, then revises. Produces opinion list,
              clean, tracked, and author-check skeletons.
  - comments: a manuscript/keti plus reviewer/editor comments are provided.
              Comments are used as reference; the skill also runs other-issue
              checks, answers the comments, and revises. Produces bilingual
              response, supplementary-experiments, clean, tracked, author-check,
              and extra-issues skeletons.

Mode is auto-detected: --comments present -> comments; absent -> check.
Explicit --mode {check,comments,auto} overrides auto-detection.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET

# format_tokenizer 与 config 位于技能根目录，需加入 sys.path
_SKILL_DIR = Path(__file__).resolve().parent
if str(_SKILL_DIR) not in sys.path:
    sys.path.insert(0, str(_SKILL_DIR))
from format_tokenizer import extract_segments, save_segments  # noqa: E402

NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
CHINESE_CHECKLIST_NAME = "未能解决或需要我核对.docx"
SUPPLEMENTARY_EXPERIMENTS_NAME = "补充实验方案.docx"
OPINION_LIST_NAME = "审稿意见清单.docx"
EXTRA_ISSUES_NAME = "额外问题清单.docx"


def visible_paragraphs(docx_path: Path) -> list[str]:
    paragraphs: list[str] = []
    with zipfile.ZipFile(docx_path) as zf:
        if "word/document.xml" not in zf.namelist():
            return paragraphs
        root = ET.fromstring(zf.read("word/document.xml"))
    for paragraph in root.findall(".//w:p", NS):
        parts: list[str] = []
        for node in paragraph.iter():
            tag = node.tag.rsplit("}", 1)[-1]
            if tag == "t" and node.text:
                parts.append(node.text)
            elif tag == "tab":
                parts.append("\t")
            elif tag == "br":
                parts.append("\n")
        text = "".join(parts).strip()
        if text:
            paragraphs.append(text)
    return paragraphs


def write_indexed_text(paragraphs: list[str], output_path: Path) -> None:
    with output_path.open("w", encoding="utf-8", newline="\n") as f:
        for index, paragraph in enumerate(paragraphs, 1):
            f.write(f"{index:04d}: {paragraph}\n")


def count_revisions_with_word(docx_path: Path) -> int | None:
    try:
        import win32com.client as win32  # type: ignore
    except Exception:
        return None
    word = win32.Dispatch("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        doc = word.Documents.Open(FileName=str(docx_path), ConfirmConversions=False, ReadOnly=False, AddToRecentFiles=False)
        count = int(doc.Revisions.Count)
        doc.Close(False)
        return count
    finally:
        word.Quit()


def create_accepted_baseline(src: Path, dst: Path) -> tuple[Path, int | None, str]:
    shutil.copy2(src, dst)
    try:
        import win32com.client as win32  # type: ignore
    except Exception as exc:
        # COM 不可用（Linux 环境），降级到纯 Python OOXML 实现
        return _accept_baseline_via_ooxml(dst)
    word = win32.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        doc = word.Documents.Open(FileName=str(dst), ConfirmConversions=False, ReadOnly=False, AddToRecentFiles=False)
        original_revision_count = int(doc.Revisions.Count)
        doc.AcceptAllRevisions()
        doc.TrackRevisions = False
        doc.SaveAs2(str(dst))
        doc.Close(True)
        return dst, original_revision_count, "accepted_existing_revisions"
    except Exception as exc:
        # COM 调用失败，降级到纯 Python OOXML 实现
        return _accept_baseline_via_ooxml(dst)
    finally:
        word.Quit()


def _accept_baseline_via_ooxml(dst: Path) -> tuple[Path, int | None, str]:
    """纯 Python OOXML 降级：接受所有修订（不依赖 Word COM）。

    复用 word_reviser.accept_all_revisions 处理 w:ins/w:del/rPrChange/pPrChange。
    无法获取修订计数（返回 None），但能正确接受修订内容。
    """
    try:
        from word_reviser import accept_all_revisions
        # accept_all_revisions 内部会 copy2(src, dst)，源和目标不能相同
        tmp_path = dst.with_suffix('.tmp_ooxml.docx')
        accept_all_revisions(dst, tmp_path, remove_comments=False)
        shutil.move(str(tmp_path), str(dst))
        return dst, None, "accepted_via_python_ooxml"
    except Exception as exc:
        return dst, None, f"Python OOXML baseline acceptance failed; copied original only: {exc}"


def detect_comment_headers(paragraphs: list[str]) -> list[dict[str, str]]:
    headers: list[dict[str, str]] = []
    reviewer = ""
    section = ""
    reviewer_patterns = [
        re.compile(r"^\s*#*\s*Reviewer\s*#?\s*(\d+)", re.I),
        re.compile(r"^\s*#*\s*审稿人\s*(\d+)"),
    ]
    section_pattern = re.compile(r"^\s*##+\s*(.+)")
    comment_patterns = [
        re.compile(r"^\s*#*\s*Comment\s*(\d+)", re.I),
        re.compile(r"^\s*#*\s*Q\s*(\d+)", re.I),
    ]
    for index, paragraph in enumerate(paragraphs, 1):
        reviewer_match = reviewer_patterns[0].search(paragraph) or reviewer_patterns[1].search(paragraph)
        if reviewer_match:
            reviewer = f"Reviewer #{reviewer_match.group(1)}"
            section = ""
            headers.append({"type": "reviewer", "id": reviewer, "line": str(index), "text": paragraph})
            continue
        comment_match = comment_patterns[0].search(paragraph) or comment_patterns[1].search(paragraph)
        if comment_match:
            label = "Q" if re.search(r"\bQ\s*\d+", paragraph, re.I) else "Comment"
            context = f"{reviewer + ' ' if reviewer else ''}{section + ' ' if section else ''}"
            comment_id = f"{context}{label} {comment_match.group(1)}"
            headers.append({"type": "comment", "id": comment_id, "line": str(index), "text": paragraph})
            continue
        section_match = section_pattern.search(paragraph)
        if section_match and "comment" not in paragraph.lower() and "reviewer" not in paragraph.lower():
            section = re.sub(r"\s*/.*$", "", section_match.group(1)).strip()
            headers.append({"type": "section", "id": section, "line": str(index), "text": paragraph})
            continue
    return headers


def extract_full_comments(
    paragraphs: list[str], headers: list[dict[str, str]]
) -> list[dict[str, str]]:
    """将每个 comment header 与其后续正文段落合并，返回完整意见文本。

    返回列表中每个元素：
      {"comment_id": str, "reviewer_number": str, "comment_number": str,
       "section": str, "header_line": int, "header_text": str, "full_text": str}

    full_text 包含 header 行及其后到下一个 comment/reviewer header 之前的
    所有正文段落，用换行符连接。
    """
    if not headers:
        full_text = "\n".join(paragraphs)
        return [{
            "comment_id": "Comment 1",
            "reviewer_number": "",
            "comment_number": "1",
            "section": "",
            "header_line": 1,
            "header_text": paragraphs[0] if paragraphs else "",
            "full_text": full_text,
        }]

    comment_headers = [h for h in headers if h["type"] == "comment"]
    results: list[dict[str, str]] = []

    for idx, ch in enumerate(comment_headers):
        start_line = int(ch["line"]) - 1  # 0-based
        # 找到下一个 comment 或 reviewer header 的行号
        next_line = len(paragraphs)
        for nh in comment_headers[idx + 1:]:
            next_line = int(nh["line"]) - 1
            break
        for nh in headers:
            if nh["type"] == "reviewer" and int(nh["line"]) - 1 > start_line:
                next_line = min(next_line, int(nh["line"]) - 1)
                break

        body_paragraphs = paragraphs[start_line:next_line]
        full_text = "\n".join(body_paragraphs).strip()

        # 解析 reviewer_number
        reviewer_number = ""
        reviewer_match = re.search(r"Reviewer\s*#?\s*(\d+)", ch["id"], re.I)
        if reviewer_match:
            reviewer_number = reviewer_match.group(1)
        elif "审稿人" in ch["id"]:
            m = re.search(r"审稿人\s*(\d+)", ch["id"])
            if m:
                reviewer_number = m.group(1)

        # 解析 comment_number
        comment_number = ""
        comment_match = re.search(r"(?:Comment|Q)\s*(\d+)", ch["id"], re.I)
        if comment_match:
            comment_number = comment_match.group(1)

        # 提取 section
        section = ""
        for h in reversed(headers):
            if h["type"] == "section" and int(h["line"]) - 1 < start_line:
                section = h["id"]
                break

        results.append({
            "comment_id": ch["id"],
            "reviewer_number": reviewer_number,
            "comment_number": comment_number,
            "section": section,
            "header_line": int(ch["line"]),
            "header_text": ch["text"],
            "full_text": full_text,
        })

    return results


def detect_is_chinese(paragraphs: list[str]) -> bool:
    """检测稿件是否主要为中文。

    复用 manuscript_reviewer._detect_chinese 同款逻辑（中文字符数 > 英文字符数），
    避免循环依赖，直接内联正则。
    """
    full_text = "\n".join(paragraphs)
    cn_chars = len(re.findall(r"[\u4e00-\u9fff]", full_text))
    en_chars = len(re.findall(r"[a-zA-Z]", full_text))
    if cn_chars + en_chars == 0:
        return False
    return cn_chars > en_chars


def create_response_skeleton(
    headers: list[dict[str, str]], output_path: Path, is_chinese: bool = False
) -> None:
    from docx import Document  # type: ignore

    doc = Document()
    if is_chinese:
        # 中文稿件/课题：仅中文答复
        doc.add_heading("审稿意见答复", 0)
        doc.add_paragraph(
            "感谢编辑和审稿人的建设性意见。我们已修改稿件并逐条答复如下。"
            "每条意见给出原意见、答复及稿件修改说明。"
        )
        if not headers:
            doc.add_heading("审稿意见", level=1)
            doc.add_paragraph("原意见: ")
            doc.add_paragraph("答复: ")
        else:
            for item in headers:
                if item["type"] == "reviewer":
                    doc.add_heading(f"审稿人{item['id'].split('#')[-1]}", level=1)
                elif item["type"] == "section":
                    doc.add_heading(item["id"], level=2)
                else:
                    doc.add_heading(item["id"], level=3)
                    doc.add_paragraph(f"原意见位置：第 {item['line']} 行")
                    doc.add_paragraph("原意见: ")
                    doc.add_paragraph("答复: ")
                    doc.add_paragraph("稿件修改说明（说明修改位置）: ")
    else:
        # 英文稿件：中英文对照（保持原有规范）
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
        if not headers:
            doc.add_heading("Reviewer Comments / 审稿意见", level=1)
            doc.add_paragraph("Original Comment (英文原意见): ")
            doc.add_paragraph("Response (英文答复): ")
            doc.add_paragraph("原意见（中文译文）: ")
            doc.add_paragraph("答复（中文译文）: ")
        else:
            for item in headers:
                if item["type"] == "reviewer":
                    doc.add_heading(f"{item['id']} / 审稿人{item['id'].split('#')[-1]}", level=1)
                elif item["type"] == "section":
                    doc.add_heading(item["id"], level=2)
                else:
                    doc.add_heading(item["id"], level=3)
                    doc.add_paragraph(f"Original comment location: line {item['line']}")
                    doc.add_paragraph("Original Comment (英文原意见): ")
                    doc.add_paragraph("Response (英文答复): ")
                    doc.add_paragraph("Changes made in the manuscript (英文，说明修改位置): ")
                    doc.add_paragraph("原意见（中文译文）: ")
                    doc.add_paragraph("答复（中文译文）: ")
                    doc.add_paragraph("稿件修改说明（中文译文）: ")
    doc.save(output_path)


def create_supplementary_experiments_skeleton(
    headers: list[dict[str, str]], output_path: Path
) -> None:
    """Create 补充实验方案.docx skeleton for comments requiring new experiments.

    Each comment gets a level-2 section with: original comment, requested
    experiment, groups, expected results text, and a group expected-trend
    table (分组 | 预期趋势 | 说明) pre-filled with arrow symbols.
    """
    from docx import Document  # type: ignore

    doc = Document()
    doc.add_heading("补充实验方案 / Supplementary Experiments", 0)
    doc.add_paragraph(
        "本文件汇总审稿意见中需要补充实验的条目，列出原意见、要求补充的实验、"
        "分组设计、预期结果及各分组预期趋势。预期趋势为基于假说的规划性内容，"
        "请作者确认可行性并调整后再实施。"
    )
    comment_items = [h for h in headers if h["type"] == "comment"]
    if not comment_items:
        doc.add_heading("（暂无需要补充实验的意见）", level=2)
        doc.add_paragraph("若审稿意见中存在需要补做的实验，请在此处按下列格式逐条补充。")
    else:
        for idx, item in enumerate(comment_items, 1):
            doc.add_heading(f"{idx}. {item['id']}", level=2)
            doc.add_paragraph(f"原意见（Original Comment）: {item['text']}")
            doc.add_paragraph("要求补充的实验（Requested Experiment）: 待填写")
            doc.add_paragraph("分组（Groups）: 待填写（如：对照组 / 模型组 / 处理组）")
            doc.add_paragraph("预期结果（Expected Results）: 待填写")
            doc.add_paragraph("分组预期趋势（Group Expected Trend）:")
            table = doc.add_table(rows=1, cols=3)
            hdr = table.rows[0].cells
            hdr[0].text = "分组"
            hdr[1].text = "预期趋势"
            hdr[2].text = "说明"
            for group_name in ["对照组", "模型组", "处理组"]:
                row = table.add_row().cells
                row[0].text = group_name
                row[1].text = "→ / ↑ / ↓（待填写）"
                row[2].text = "待填写"
            doc.add_paragraph("")
    doc.save(output_path)


def create_chinese_checklist_skeleton(output_path: Path) -> None:
    from docx import Document  # type: ignore

    doc = Document()
    doc.add_heading("未能解决或需要我核对的事项", 0)
    doc.add_paragraph("以下为需要作者核对的关键事项，请逐项确认。详细原因与处理方式见答复信与补充实验方案。")
    table = doc.add_table(rows=1, cols=2)
    headers = ["序号", "需要核对的事项"]
    for cell, text in zip(table.rows[0].cells, headers):
        cell.text = text
    row = table.add_row().cells
    row[0].text = "1"
    row[1].text = "待填写（简洁关键事项，一句话描述）"
    doc.save(output_path)


def create_opinion_list_skeleton(output_path: Path) -> None:
    """Create 审稿意见清单.docx skeleton for check mode.

    The skill self-reviews the manuscript/keti and lists the opinions it
    generated, organized by the eight review dimensions. This is the
    check-mode counterpart of the reviewer-comments file: here the skill
    is the reviewer.
    """
    from docx import Document  # type: ignore

    doc = Document()
    doc.add_heading("审稿意见清单 / Review Opinion List", 0)
    doc.add_paragraph(
        "本清单由技能对稿件/课题自检生成，作为修订依据。请作者逐条确认后据此修改。"
        "意见按八维度审稿框架组织；可自动修改的条目将在 clean/tracked 版本中落实，"
        "需补实验或作者核对的事项见“未能解决或需要我核对.docx”。"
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
    for dim in dimensions:
        doc.add_heading(dim, level=1)
        table = doc.add_table(rows=1, cols=4)
        hdr = table.rows[0].cells
        hdr[0].text = "序号"
        hdr[1].text = "位置"
        hdr[2].text = "意见"
        hdr[3].text = "建议修改"
        row = table.add_row().cells
        row[0].text = "1"
        row[1].text = "待填写（段落/章节）"
        row[2].text = "待填写"
        row[3].text = "待填写"
        doc.add_paragraph("")
    doc.save(output_path)


def create_extra_issues_skeleton(output_path: Path) -> None:
    """Create 额外问题清单.docx skeleton for comments mode.

    Lists problems the skill found beyond the user-supplied comments, so the
    author can address issues the reviewers did not raise. Same eight-dimension
    structure as the opinion list.
    """
    from docx import Document  # type: ignore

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
    for dim in dimensions:
        doc.add_heading(dim, level=1)
        table = doc.add_table(rows=1, cols=4)
        hdr = table.rows[0].cells
        hdr[0].text = "序号"
        hdr[1].text = "位置"
        hdr[2].text = "问题"
        hdr[3].text = "建议修改"
        row = table.add_row().cells
        row[0].text = "1"
        row[1].text = "待填写（段落/章节）"
        row[2].text = "待填写"
        row[3].text = "待填写"
        doc.add_paragraph("")
    doc.save(output_path)


def resolve_mode(args_mode: str, comments: Path | None) -> str:
    if args_mode == "auto":
        return "comments" if comments else "check"
    return args_mode


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Prepare fast starter files for manuscript and keti revision tasks (check / comments modes)."
    )
    parser.add_argument("manuscript", type=Path, help="Manuscript/keti DOCX path.")
    parser.add_argument("--comments", type=Path, help="Reviewer/editor comments DOCX path (triggers comments mode).")
    parser.add_argument("--output", type=Path, default=None, help="Output directory.")
    parser.add_argument("--prefix", default=None, help="Optional output prefix.")
    parser.add_argument(
        "--mode",
        choices=["check", "comments", "auto"],
        default="auto",
        help="check = self-review then revise; comments = use comments as reference + other-issue check + reply; auto = infer from --comments.",
    )
    args = parser.parse_args()

    manuscript = args.manuscript.resolve()
    if not manuscript.exists() or manuscript.suffix.lower() != ".docx":
        raise SystemExit(f"Manuscript DOCX not found: {manuscript}")
    comments = args.comments.resolve() if args.comments else None
    if comments and (not comments.exists() or comments.suffix.lower() != ".docx"):
        raise SystemExit(f"Comments DOCX not found: {comments}")

    mode = resolve_mode(args.mode, comments)
    if mode == "comments" and not comments:
        raise SystemExit("comments mode requires --comments file.")
    if mode == "check" and comments:
        # Explicit check mode ignores the comments file.
        comments = None

    output_dir = (args.output or manuscript.with_name(f"{manuscript.stem}_revision_outputs")).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    prefix = args.prefix or manuscript.stem

    baseline = output_dir / f"{prefix}_baseline_accepted.docx"
    baseline, revision_count, baseline_status = create_accepted_baseline(manuscript, baseline)

    # 使用 format_tokenizer 提取带格式标记的段对象
    segments, source_stats = extract_segments(baseline)
    segments_file = output_dir / "manuscript_segments.json"
    save_segments(segments, source_stats, segments_file)

    # 保留纯文本索引文件供向后兼容
    manuscript_paragraphs = [seg.get("source_text", "") for seg in segments]
    # 去除 token 标记用于纯文本索引
    from format_tokenizer import strip_tokens
    plain_paragraphs = [strip_tokens(s) for s in manuscript_paragraphs]
    manuscript_text = output_dir / "manuscript_baseline_indexed.txt"
    write_indexed_text(plain_paragraphs, manuscript_text)
    is_chinese = source_stats.get("is_chinese", detect_is_chinese(plain_paragraphs))

    checklist = output_dir / CHINESE_CHECKLIST_NAME
    create_chinese_checklist_skeleton(checklist)

    comments_text = None
    response_skeleton = None
    supplementary_skeleton = None
    opinion_list = None
    extra_issues = None
    comment_headers: list[dict[str, str]] = []

    if mode == "comments":
        comments_paragraphs = visible_paragraphs(comments)
        comments_text = output_dir / "review_comments_indexed.txt"
        write_indexed_text(comments_paragraphs, comments_text)
        comment_headers = detect_comment_headers(comments_paragraphs)
        response_skeleton = output_dir / "Response_to_Reviewers.docx"
        create_response_skeleton(comment_headers, response_skeleton, is_chinese=is_chinese)
        supplementary_skeleton = output_dir / SUPPLEMENTARY_EXPERIMENTS_NAME
        create_supplementary_experiments_skeleton(comment_headers, supplementary_skeleton)
        extra_issues = output_dir / EXTRA_ISSUES_NAME
        create_extra_issues_skeleton(extra_issues)
    else:  # check mode
        opinion_list = output_dir / OPINION_LIST_NAME
        create_opinion_list_skeleton(opinion_list)

    manifest: dict = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "mode": mode,
        "manuscript": str(manuscript),
        "comments": str(comments) if comments else None,
        "is_chinese": is_chinese,
        "output_dir": str(output_dir),
        "baseline_accepted": str(baseline),
        "input_revision_count": revision_count,
        "baseline_status": baseline_status,
        "manuscript_indexed_text": str(manuscript_text),
        "segments_file": str(segments_file),
        "source_stats": source_stats,
        "comments_indexed_text": str(comments_text) if comments_text else None,
        "response_skeleton": str(response_skeleton) if response_skeleton else None,
        "supplementary_experiments_skeleton": str(supplementary_skeleton) if supplementary_skeleton else None,
        "chinese_author_checklist": str(checklist),
        "opinion_list": str(opinion_list) if opinion_list else None,
        "extra_issues": str(extra_issues) if extra_issues else None,
        "detected_comment_headers": comment_headers,
        "next_outputs": {
            "clean": str(output_dir / f"{prefix}_clean.docx"),
            "tracked": str(output_dir / f"{prefix}_tracked.docx"),
            "author_check": str(checklist),
        },
    }
    if mode == "comments":
        manifest["next_outputs"].update({
            "response": str(output_dir / "Response_to_Reviewers.docx"),
            "supplementary_experiments": str(output_dir / SUPPLEMENTARY_EXPERIMENTS_NAME),
            "extra_issues": str(output_dir / EXTRA_ISSUES_NAME),
        })
    else:
        manifest["next_outputs"].update({
            "opinion_list": str(output_dir / OPINION_LIST_NAME),
        })

    manifest_path = output_dir / "revision_task_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
