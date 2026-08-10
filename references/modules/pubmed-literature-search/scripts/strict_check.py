#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""严格检查脚本：校验 PubMed 导出结果，并可对比两次运行结果。"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Dict, List, Tuple

try:
    import openpyxl

    HAS_OPENPYXL = True
except ImportError:
    HAS_OPENPYXL = False

try:
    from docx import Document

    HAS_DOCX = True
except ImportError:
    HAS_DOCX = False

REQUIRED_COLUMNS = [
    "文献库",
    "记录ID",
    "作者",
    "论文题目",
    "杂志名",
    "GB/T 7714-2015参考文献",
    "摘要",
]

CLAIM_SECTION_TITLE = "文献支持论点（仅基于摘要直接信息，不标注推测/总结句）："
REFERENCE_SECTION_TITLE = "参考文献（按正文出现顺序）："
SPECULATIVE_MARKERS = (
    "in conclusion",
    "overall",
    "suggest",
    "may",
    "might",
    "could",
    "综上",
    "总之",
    "可能",
    "提示",
    "推测",
)


def load_json(path: Path) -> Dict:
    return json.loads(path.read_text(encoding="utf-8"))


def get_column_values(ws, headers: List[str], column_name: str) -> List[str]:  # type: ignore[no-untyped-def]
    if column_name not in headers:
        return []
    idx = headers.index(column_name) + 1
    values: List[str] = []
    for row in range(2, ws.max_row + 1):
        value = ws.cell(row=row, column=idx).value
        values.append("" if value is None else str(value).strip())
    return values


def validate_xlsx(path: Path, expected_count: int, provider: str) -> Tuple[List[str], Dict[str, object]]:
    errors: List[str] = []
    metrics: Dict[str, object] = {}

    if not HAS_OPENPYXL:
        return ["缺少 openpyxl，无法执行 xlsx 校验"], metrics
    if not path.exists():
        return [f"xlsx 文件不存在: {path}"], metrics

    wb = openpyxl.load_workbook(path)
    ws = wb.active
    headers = [str(c.value).strip() if c.value is not None else "" for c in ws[1]]

    missing = [c for c in REQUIRED_COLUMNS if c not in headers]
    if missing:
        errors.append(f"xlsx 缺少必要列: {missing}")

    row_count = max(0, ws.max_row - 1)
    metrics["xlsx_row_count"] = row_count
    metrics["expected_count"] = expected_count
    if row_count != expected_count:
        errors.append(f"xlsx 行数与 manifest 不一致: xlsx={row_count}, manifest={expected_count}")

    provider_values = [v.lower() for v in get_column_values(ws, headers, "文献库") if v]
    metrics["xlsx_provider_values"] = sorted(set(provider_values))
    if provider and provider != "mixed" and provider_values and any(v != provider for v in provider_values):
        errors.append(f"xlsx 文献库列与 manifest provider 不一致: manifest={provider}, xlsx={sorted(set(provider_values))}")

    record_ids = [v for v in get_column_values(ws, headers, "记录ID") if v]
    metrics["xlsx_unique_record_ids"] = len(set(record_ids))
    if len(set(record_ids)) != row_count:
        errors.append(f"xlsx 记录ID 存在重复或空值: unique={len(set(record_ids))}, rows={row_count}")

    if provider == "pubmed" and "PubMed ID" in headers:
        pmids = [v for v in get_column_values(ws, headers, "PubMed ID") if v]
        metrics["xlsx_unique_pmids"] = len(set(pmids))
        if len(set(pmids)) != row_count:
            errors.append(f"xlsx PubMed ID 存在重复或空值: unique={len(set(pmids))}, rows={row_count}")


    if "GB/T 7714-2015参考文献" in headers:
        values = get_column_values(ws, headers, "GB/T 7714-2015参考文献")
        empty_count = sum(1 for v in values if not v)
        metrics["gbt_empty_count"] = empty_count
        if row_count > 0 and empty_count > 0:
            errors.append(f"GB/T 7714 字段存在空值: {empty_count}")

    wb.close()
    return errors, metrics


def validate_nbib(path: Path, expected_count: int) -> Tuple[List[str], Dict[str, object]]:
    errors: List[str] = []
    metrics: Dict[str, object] = {}

    if not path.exists():
        return [f"nbib 文件不存在: {path}"], metrics

    text = path.read_text(encoding="utf-8", errors="ignore")
    pmid_lines = re.findall(r"^PMID-\s+.+$", text, flags=re.MULTILINE)
    pmid_count = len(pmid_lines)
    metrics["nbib_pmid_count"] = pmid_count
    if pmid_count != expected_count:
        errors.append(f"nbib PMID 数与 manifest 不一致: nbib={pmid_count}, manifest={expected_count}")

    # NBIB 字段完整性校验：逐条检查必要字段
    records = text.strip().split("\n\n")
    required_fields = {"AU": "作者", "TI": "标题", "VI": "卷", "IP": "期", "PG": "页码"}
    empty_field_count = 0
    field_check_results: Dict[str, object] = {}
    for rec_idx, rec in enumerate(records, start=1):
        pmid_match = re.search(r"^PMID-\s+(.+)", rec, re.MULTILINE)
        rec_label = pmid_match.group(1) if pmid_match else str(rec_idx)
        missing = []
        for field_key, field_name in required_fields.items():
            found = re.search(rf"^{field_key}\s+-\s+\S+", rec, re.MULTILINE)
            if not found:
                missing.append(field_name)
        if missing:
            empty_field_count += 1
            field_check_results[rec_label] = missing
            errors.append(f"nbib 记录 {rec_label} 缺失字段: {', '.join(missing)}")
    metrics["nbib_incomplete_record_count"] = empty_field_count
    metrics["nbib_field_check"] = field_check_results

    return errors, metrics


def ordered_unique(nums: List[int]) -> List[int]:
    seen = set()
    out = []
    for n in nums:
        if n in seen:
            continue
        seen.add(n)
        out.append(n)
    return out


def is_continuous_from_one(nums: List[int]) -> bool:
    return bool(nums) and nums == list(range(1, len(nums) + 1))


def validate_docx(path: Path) -> Tuple[List[str], Dict[str, object]]:
    errors: List[str] = []
    metrics: Dict[str, object] = {}

    p = Path(path)
    if not p.exists():
        return [f"docx 文件不存在: {p}"], metrics
    if not HAS_DOCX:
        return ["缺少 python-docx，无法执行 docx 样式校验"], metrics

    doc = Document(str(p))
    normal = doc.styles["Normal"]
    font_size = normal.font.size.pt if normal.font.size else None
    metrics["docx_normal_font_name"] = normal.font.name or ""
    metrics["docx_normal_font_size_pt"] = font_size
    if font_size is None or abs(float(font_size) - 12.0) > 0.2:
        errors.append(f"docx Normal 字号非小四(12pt): {font_size}")

    has_valid_paragraph = False
    for para in doc.paragraphs:
        text = (para.text or "").strip()
        if not text:
            continue
        pf = para.paragraph_format
        line_spacing = pf.line_spacing
        first_indent = pf.first_line_indent.pt if pf.first_line_indent else 0.0
        space_before = pf.space_before.pt if pf.space_before else 0.0
        space_after = pf.space_after.pt if pf.space_after else 0.0
        line_ok = line_spacing in (1.5, 1.5)
        indent_ok = abs(float(first_indent) - 24.0) < 1.0 or abs(float(first_indent)) < 1.0
        space_ok = abs(float(space_before)) < 0.2 and abs(float(space_after)) < 0.2
        if line_ok and indent_ok and space_ok:
            has_valid_paragraph = True
            break

    metrics["docx_has_valid_paragraph"] = has_valid_paragraph
    if not has_valid_paragraph:
        errors.append("docx 未检测到符合 1.5 倍行距/段前段后 0 的段落")

    paragraphs = list(doc.paragraphs)
    para_texts = [((x.text or "").strip()) for x in paragraphs]
    try:
        claim_idx = next(i for i, t in enumerate(para_texts) if t == CLAIM_SECTION_TITLE)
    except StopIteration:
        claim_idx = -1
        errors.append("docx 缺少“文献支持论点”章节")
    try:
        ref_idx = next(i for i, t in enumerate(para_texts) if t == REFERENCE_SECTION_TITLE)
    except StopIteration:
        ref_idx = -1
        errors.append("docx 缺少“参考文献（按正文出现顺序）”章节")

    if claim_idx >= 0 and ref_idx >= 0 and ref_idx <= claim_idx:
        errors.append("docx 章节顺序错误：参考文献章节应位于论点章节之后")

    claim_nums: List[int] = []
    ref_nums: List[int] = []
    claim_superscript_bad = 0
    ref_superscript_bad = 0
    speculative_cited_lines = 0

    if claim_idx >= 0 and ref_idx > claim_idx:
        claim_paragraphs = paragraphs[claim_idx + 1 : ref_idx]
        ref_paragraphs = paragraphs[ref_idx + 1 :]

        for para in claim_paragraphs:
            text = (para.text or "").strip()
            if not text:
                continue
            nums = [int(x) for x in re.findall(r"\[(\d+)\]", text)]
            claim_nums.extend(nums)
            text_wo_citation = re.sub(r"\[\d+\]", "", text).lower()
            if nums and any(marker in text_wo_citation for marker in SPECULATIVE_MARKERS):
                speculative_cited_lines += 1
            for run in para.runs:
                run_text = (run.text or "").strip()
                if re.fullmatch(r"\[\d+\]", run_text) and not run.font.superscript:
                    claim_superscript_bad += 1

        for para in ref_paragraphs:
            text = (para.text or "").strip()
            if not text:
                continue
            m = re.match(r"^\[(\d+)\]", text)
            if m:
                ref_nums.append(int(m.group(1)))
            for run in para.runs:
                run_text = (run.text or "").strip()
                if re.fullmatch(r"\[\d+\]", run_text) and run.font.superscript:
                    ref_superscript_bad += 1

        claim_order = ordered_unique(claim_nums)
        metrics["docx_claim_citation_order"] = claim_order
        metrics["docx_reference_ids"] = ref_nums
        metrics["docx_claim_superscript_bad"] = claim_superscript_bad
        metrics["docx_reference_superscript_bad"] = ref_superscript_bad
        metrics["docx_speculative_cited_lines"] = speculative_cited_lines

        if not claim_order:
            errors.append("docx 正文未检测到任何引用编号")
        elif not is_continuous_from_one(claim_order):
            errors.append(f"正文引用编号不连续或非从[1]开始: {claim_order}")
        if not ref_nums:
            errors.append("docx 参考文献列表未检测到编号")
        elif not is_continuous_from_one(ref_nums):
            errors.append(f"参考文献编号不连续或非从[1]开始: {ref_nums}")
        if claim_order and ref_nums and claim_order != ref_nums:
            errors.append(f"正文引用顺序与参考文献编号不一致: 引用={claim_order}, 参考文献={ref_nums}")
        if claim_superscript_bad > 0:
            errors.append(f"正文存在未上标的引用编号 run: {claim_superscript_bad}")
        if ref_superscript_bad > 0:
            errors.append(f"参考文献列表存在上标编号（应为非上标）: {ref_superscript_bad}")
        if speculative_cited_lines > 0:
            errors.append(f"检测到疑似推测/总结句携带引用: {speculative_cited_lines} 处")

    return errors, metrics


def report_id_set(report: Dict) -> set[str]:
    provider = str(report.get("provider", ""))
    values = report.get("record_ids") or report.get("pmids") or []
    return {f"{provider}:{x}" for x in values if x}


def compare_manifests(manifest_a: Dict, manifest_b: Dict, min_overlap: float) -> Tuple[List[str], Dict[str, object]]:
    errors: List[str] = []
    metrics: Dict[str, object] = {}

    reports_a = {r["query"]: report_id_set(r) for r in manifest_a.get("reports", [])}
    reports_b = {r["query"]: report_id_set(r) for r in manifest_b.get("reports", [])}

    common_queries = sorted(set(reports_a.keys()) & set(reports_b.keys()))
    metrics["common_queries"] = common_queries
    overlap_info = {}

    for q in common_queries:
        sa = reports_a[q]
        sb = reports_b[q]
        union = sa | sb
        inter = sa & sb
        overlap = 1.0 if not union else len(inter) / len(union)
        overlap_info[q] = {
            "overlap": overlap,
            "count_a": len(sa),
            "count_b": len(sb),
            "intersection": len(inter),
            "union": len(union),
        }
        if overlap < min_overlap:
            errors.append(f"查询“{q}”的记录重叠率过低: {overlap:.3f} < {min_overlap:.3f}")

    metrics["overlap"] = overlap_info
    if not common_queries:
        errors.append("两个 manifest 没有可对比的同名查询")
    return errors, metrics


def main() -> int:
    parser = argparse.ArgumentParser(description="严格检查 PubMed 检索输出")
    parser.add_argument("--manifest", required=True, help="主 manifest 路径")
    parser.add_argument("--compare-manifest", help="用于对比的另一份 manifest 路径")
    parser.add_argument("--min-overlap", type=float, default=0.7, help="重复运行最小记录重叠率")
    parser.add_argument("--report", help="检查报告输出路径（json）")
    args = parser.parse_args()

    manifest_path = Path(args.manifest)
    if not manifest_path.exists():
        raise SystemExit(f"manifest 不存在: {manifest_path}")

    manifest = load_json(manifest_path)
    reports = manifest.get("reports", [])

    all_errors: List[str] = []
    detail_metrics: Dict[str, object] = {}
    for idx, report in enumerate(reports, start=1):
        query = report.get("query", "")
        provider = str(report.get("provider", ""))
        expected_count = int(report.get("article_count", 0))
        files = report.get("output_files", {})

        prefix = f"report_{idx}"
        detail_metrics[prefix] = {"query": query, "provider": provider}
        if expected_count <= 0:
            all_errors.append(f"查询“{query}”未检索到文献")

        xlsx_path = Path(files.get("xlsx", ""))
        nbib_path = Path(files.get("nbib", ""))
        docx_path = files.get("docx", "")

        e1, m1 = validate_xlsx(xlsx_path, expected_count, provider)
        e2, m2 = validate_nbib(nbib_path, expected_count)
        e3, m3 = validate_docx(docx_path) if docx_path else ([], {})

        all_errors.extend([f"{query} | {e}" for e in e1 + e2 + e3])
        detail_metrics[prefix].update(m1)
        detail_metrics[prefix].update(m2)
        detail_metrics[prefix].update(m3)

    compare_metrics = {}
    if args.compare_manifest:
        compare_path = Path(args.compare_manifest)
        if not compare_path.exists():
            all_errors.append(f"compare manifest 不存在: {compare_path}")
        else:
            compare_manifest = load_json(compare_path)
            e_cmp, m_cmp = compare_manifests(manifest, compare_manifest, args.min_overlap)
            all_errors.extend(e_cmp)
            compare_metrics = m_cmp

    passed = len(all_errors) == 0
    output = {
        "passed": passed,
        "checked_manifest": str(manifest_path.resolve()),
        "compare_manifest": str(Path(args.compare_manifest).resolve()) if args.compare_manifest else "",
        "errors": all_errors,
        "metrics": detail_metrics,
        "compare_metrics": compare_metrics,
    }

    report_path = Path(args.report) if args.report else manifest_path.with_name(manifest_path.stem + "_strict_check.json")
    report_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(output, ensure_ascii=False, indent=2))
    print(f"[INFO] 严格检查报告: {report_path.resolve()}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
