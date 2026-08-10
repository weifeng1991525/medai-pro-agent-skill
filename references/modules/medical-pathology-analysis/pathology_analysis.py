#!/usr/bin/env python3
"""
医学病理图像分析自动化工具 (Medical Pathology Image Analysis Tool)
支持：透射电镜(TEM) + 18种常见病理染色分析

用法：
  python3 pathology_analysis.py --input <zip_or_folder> --stain <染色类型> --output <output_dir>
  python3 pathology_analysis.py --report --stain <染色类型> --data <analysis_json> --output <output_dir>

染色类型代码：TEM, HE, Masson, SiriusRed, Verhoeff, Weigert, PAS, ABPAS, OilRedO,
              Perls, ToluidineBlue, IHC, IF, TUNEL, TTC, vonKossa, AlizarinRed,
              Giemsa, WrightGiemsa
"""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

# Import stain knowledge base
try:
    from stain_knowledge import get_stain_info, get_ai_prompt, get_report_dimensions, list_stain_types
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from stain_knowledge import get_stain_info, get_ai_prompt, get_report_dimensions, list_stain_types

# Optional imports for report generation
try:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.cell.cell import MergedCell
    HAS_OPENPYXL = True
except ImportError:
    HAS_OPENPYXL = False

THIN_BORDER = Border(
    left=Side(style="thin", color="D9DEE7"),
    right=Side(style="thin", color="D9DEE7"),
    top=Side(style="thin", color="D9DEE7"),
    bottom=Side(style="thin", color="D9DEE7"),
)
HEADER_FILL = PatternFill(fill_type="solid", fgColor="D5E8F0")
GROUP1_FILL = PatternFill(fill_type="solid", fgColor="E8F5E9")
GROUP2_FILL = PatternFill(fill_type="solid", fgColor="FFEBEE")
ZEBRA_1 = PatternFill(fill_type="solid", fgColor="FFFFFF")
ZEBRA_2 = PatternFill(fill_type="solid", fgColor="F7F9FC")


def log(msg):
    print(f"[Pathology-Analysis] {msg}")


def unzip_file(zip_path, extract_to):
    os.makedirs(extract_to, exist_ok=True)
    result = subprocess.run(
        ["unzip", "-o", zip_path, "-d", extract_to],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        log(f"解压失败: {result.stderr}")
        sys.exit(1)
    log(f"已解压至: {extract_to}")


def find_images(folder):
    exts = ('.tif', '.tiff', '.jpg', '.jpeg', '.png', '.bmp')
    images = []
    for root, _, files in os.walk(folder):
        for f in files:
            if f.lower().endswith(exts):
                images.append(os.path.join(root, f))
    return sorted(images)


def convert_tif_to_jpg(tif_path, output_dir, max_size_mb=10):
    os.makedirs(output_dir, exist_ok=True)
    fname = Path(tif_path).stem
    jpg_path = os.path.join(output_dir, f"{fname}.jpg")
    size_mb = os.path.getsize(tif_path) / (1024 * 1024)
    if size_mb > max_size_mb or tif_path.lower().endswith(('.tif', '.tiff')):
        cmd = [
            "convert", f"{tif_path}[0]",
            "-resize", "2048x2048>",
            "-quality", "85",
            jpg_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            log(f"转换失败 {tif_path}: {result.stderr}")
            return None
        log(f"已转换: {tif_path} -> {jpg_path}")
        return jpg_path
    return tif_path


def auto_group_by_prefix(image_paths):
    groups = {}
    for p in image_paths:
        basename = Path(p).stem
        m = re.match(r'^([^\-_]+)', basename)
        if m:
            prefix = m.group(1).lower()
        else:
            prefix = "unknown"
        if prefix not in groups:
            groups[prefix] = {"display": m.group(1) if m else "Unknown", "files": []}
        groups[prefix]["files"].append(p)
    return groups


def preprocess(input_path, output_dir):
    input_path = os.path.abspath(input_path)
    output_dir = os.path.abspath(output_dir)
    raw_dir = os.path.join(output_dir, "raw_images")
    converted_dir = os.path.join(output_dir, "converted_images")
    os.makedirs(output_dir, exist_ok=True)

    if input_path.lower().endswith('.zip'):
        unzip_file(input_path, raw_dir)
        source_dir = raw_dir
    elif os.path.isdir(input_path):
        source_dir = input_path
    else:
        source_dir = os.path.dirname(input_path)

    images = find_images(source_dir)
    log(f"发现 {len(images)} 张图片")

    converted = []
    for img in images:
        if img.lower().endswith(('.tif', '.tiff')):
            out = convert_tif_to_jpg(img, converted_dir)
            if out:
                converted.append(out)
        else:
            converted.append(img)

    groups = auto_group_by_prefix(converted)
    log(f"自动分组结果: {list(groups.keys())}")

    groups_json = os.path.join(output_dir, "groups.json")
    with open(groups_json, 'w', encoding='utf-8') as f:
        json.dump(groups, f, ensure_ascii=False, indent=2)
    log(f"分组清单已保存: {groups_json}")
    return groups


def generate_docx_report(analysis_data, output_path):
    js_code = f'''
const {{ Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell,
        AlignmentType, BorderStyle, WidthType, ShadingType, HeadingLevel }} = require('docx');
const fs = require('fs');

const border = {{ style: BorderStyle.SINGLE, size: 1, color: "999999" }};
const borders = {{ top: border, bottom: border, left: border, right: border }};

function cell(text, opts = {{}}) {{
  const {{ bold = false, fill = null, width = null }} = opts;
  const shading = fill ? {{ fill, type: ShadingType.CLEAR }} : undefined;
  const children = [new Paragraph({{
    alignment: AlignmentType.CENTER,
    children: [new TextRun({{ text, bold, font: {{ ascii: "Arial", hAnsi: "Arial", eastAsia: "Microsoft YaHei" }}, size: 21 }})]
  }})];
  const cellOpts = {{ borders, children }};
  if (shading) cellOpts.shading = shading;
  if (width) cellOpts.width = {{ size: width, type: WidthType.DXA }};
  return new TableCell(cellOpts);
}}

function bodyCell(text, opts = {{}}) {{
  const {{ bold = false, fill = null, width = null }} = opts;
  const shading = fill ? {{ fill, type: ShadingType.CLEAR }} : undefined;
  const children = [new Paragraph({{
    children: [new TextRun({{ text, bold, font: {{ ascii: "Arial", hAnsi: "Arial", eastAsia: "Microsoft YaHei" }}, size: 21 }})]
  }})];
  const cellOpts = {{ borders, children }};
  if (shading) cellOpts.shading = shading;
  if (width) cellOpts.width = {{ size: width, type: WidthType.DXA }};
  return new TableCell(cellOpts);
}}

const analysis = {json.dumps(analysis_data, ensure_ascii=False)};

const doc = new Document({{
  styles: {{
    default: {{
      document: {{
        run: {{
          font: {{ ascii: "Arial", hAnsi: "Arial", eastAsia: "Microsoft YaHei" }},
          size: 24
        }}
      }}
    }},
    paragraphStyles: [
      {{ id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: {{ size: 32, bold: true, font: {{ ascii: "Arial", hAnsi: "Arial", eastAsia: "Microsoft YaHei" }} }},
        paragraph: {{ spacing: {{ before: 240, after: 240 }}, outlineLevel: 0, keepNext: false, keepLines: false }} }},
      {{ id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: {{ size: 28, bold: true, font: {{ ascii: "Arial", hAnsi: "Arial", eastAsia: "Microsoft YaHei" }} }},
        paragraph: {{ spacing: {{ before: 180, after: 180 }}, outlineLevel: 1, keepNext: false, keepLines: false }} }},
    ]
  }},
  sections: [{{
    properties: {{
      page: {{
        size: {{ width: 11906, height: 16838 }},
        margin: {{ top: 1440, right: 1440, bottom: 1440, left: 1440 }}
      }}
    }},
    children: [
      new Paragraph({{
        alignment: AlignmentType.CENTER,
        heading: HeadingLevel.HEADING_1,
        children: [new TextRun({{ text: analysis.title || "病理分析报告", bold: true, size: 36, font: {{ ascii: "Arial", hAnsi: "Arial", eastAsia: "Microsoft YaHei" }} }})]
      }}),
      new Paragraph({{ children: [new TextRun("")] }}),
      new Paragraph({{ heading: HeadingLevel.HEADING_2, children: [new TextRun("一、实验概述")] }}),
      new Paragraph({{ children: [new TextRun({{ text: analysis.overview || "", size: 22 }})] }}),
      new Paragraph({{ children: [new TextRun("")] }}),
      new Paragraph({{ heading: HeadingLevel.HEADING_2, children: [new TextRun("二、分析维度详解")] }}),
      ...(analysis.dimensions || []).map(dim => new Paragraph({{
        heading: HeadingLevel.HEADING_2,
        children: [new TextRun(dim.name)]
      }})).flatMap((p, idx) => [
        p,
        new Paragraph({{
          children: [new TextRun({{ text: "分析要点：" + (analysis.dimensions[idx]?.desc || ""), size: 22, italics: true }})]
        }}),
        ...(analysis.dimensions[idx]?.groups || []).map(g => new Paragraph({{
          children: [new TextRun({{ text: g.name + "：", bold: true, size: 22 }})]
        }})).concat(
          (analysis.dimensions[idx]?.groups || []).map(g => new Paragraph({{
            children: [new TextRun({{ text: g.description, size: 22 }})]
          }}))
        ),
        new Paragraph({{ children: [new TextRun("")] }})
      ]),
      new Paragraph({{ heading: HeadingLevel.HEADING_2, children: [new TextRun("三、差异汇总表")] }}),
      new Table({{
        width: {{ size: 100, type: WidthType.PERCENTAGE }},
        columnWidths: [2200, 3500, 3500],
        rows: [
          new TableRow({{
            cantSplit: true,
            children: [
              cell("观察维度", {{ bold: true, fill: "D5E8F0", width: 2200 }}),
              cell(analysis.group_names?.[0] || "Group A", {{ bold: true, fill: "E8F5E9", width: 3500 }}),
              cell(analysis.group_names?.[1] || "Group B", {{ bold: true, fill: "FFEBEE", width: 3500 }})
            ]
          }}),
          ...(analysis.summary_table || []).map(row => new TableRow({{
            cantSplit: true,
            children: [
              bodyCell(row[0], {{ bold: true, fill: "F5F5F5", width: 2200 }}),
              bodyCell(row[1], {{ width: 3500 }}),
              bodyCell(row[2], {{ width: 3500 }})
            ]
          }}))
        ]
      }}),
      new Paragraph({{ children: [new TextRun("")] }}),
      new Paragraph({{ heading: HeadingLevel.HEADING_2, children: [new TextRun("四、专业结论")] }}),
      ...(analysis.conclusions || []).map(c => new Paragraph({{
        children: [new TextRun({{ text: "• " + c, size: 22 }})]
      }}))
    ]
  }}]
}});

Packer.toBuffer(doc).then(buffer => {{
  fs.writeFileSync("{output_path}", buffer);
  console.log("DOCX generated: {output_path}");
}});
'''
    js_path = output_path + ".tmp.js"
    with open(js_path, 'w', encoding='utf-8') as f:
        f.write(js_code)
    result = subprocess.run(["node", js_path], capture_output=True, text=True)
    if result.returncode != 0:
        log(f"DOCX生成失败: {result.stderr}")
    else:
        log(f"DOCX报告已生成: {output_path}")
    if os.path.exists(js_path):
        os.remove(js_path)


def generate_excel_report(analysis_data, output_path):
    if not HAS_OPENPYXL:
        log("缺少openpyxl，跳过EXCEL生成")
        return

    wb = Workbook()

    def set_cell(ws, row, col, value, bold=False, fill=None, align="left", wrap=True):
        c = ws.cell(row=row, column=col, value=value)
        c.font = Font(name="Microsoft YaHei", size=11, bold=bold)
        c.fill = fill if fill else ZEBRA_1
        c.alignment = Alignment(horizontal=align, vertical="top", wrap_text=wrap)
        c.border = THIN_BORDER
        return c

    def auto_width(ws, min_width=12):
        for col in ws.columns:
            max_length = 0
            first_cell = None
            for cell in col:
                if not isinstance(cell, MergedCell):
                    first_cell = cell
                    break
            if first_cell is None:
                continue
            column = first_cell.column_letter
            for cell in col:
                if isinstance(cell, MergedCell):
                    continue
                try:
                    if cell.value:
                        max_length = max(max_length, len(str(cell.value)))
                except:
                    pass
            adjusted_width = min(max_length + 2, 80)
            ws.column_dimensions[column].width = max(adjusted_width, min_width)

    # Sheet 1: 概览
    ws1 = wb.active
    ws1.title = "实验概览"
    set_cell(ws1, 1, 1, analysis_data.get("title", "病理分析概览"), bold=True, fill=HEADER_FILL, align="center")
    ws1.merge_cells(start_row=1, start_column=1, end_row=1, end_column=4)
    overview = analysis_data.get("overview_items", [])
    for i, (k, v) in enumerate(overview, 2):
        set_cell(ws1, i, 1, k, bold=True, fill=ZEBRA_2)
        set_cell(ws1, i, 2, v)
        ws1.merge_cells(start_row=i, start_column=2, end_row=i, end_column=4)
    auto_width(ws1)

    # Per-group sheets
    group_names = analysis_data.get("group_names", ["Group A", "Group B"])
    group_data = analysis_data.get("per_group_data", {})
    group_fills = [GROUP1_FILL, GROUP2_FILL]

    # Dynamic headers based on stain dimensions
    dimension_names = [d["name"] for d in analysis_data.get("stain_dimensions", [])]
    base_headers = ["图片编号", "放大倍数/标尺"] if analysis_data.get("stain_type") == "TEM" else ["图片编号", "视野描述"]
    headers = base_headers + dimension_names + ["其他显著结构/备注"]

    for gi, gname in enumerate(group_names):
        ws = wb.create_sheet(f"{gname}组逐图分析")
        for j, h in enumerate(headers, 1):
            set_cell(ws, 1, j, h, bold=True, fill=group_fills[gi % len(group_fills)], align="center")
        rows = group_data.get(gname, [])
        for ri, row in enumerate(rows, 2):
            fill = ZEBRA_1 if ri % 2 == 0 else ZEBRA_2
            for ci, val in enumerate(row, 1):
                set_cell(ws, ri, ci, val, fill=fill)
        auto_width(ws)

    # Summary sheet
    ws4 = wb.create_sheet("对比汇总")
    set_cell(ws4, 1, 1, f"{analysis_data.get('stain_name', '病理')}差异汇总", bold=True, fill=HEADER_FILL, align="center")
    ws4.merge_cells(start_row=1, start_column=1, end_row=1, end_column=3)
    summary_headers = ["观察维度", group_names[0] if len(group_names) > 0 else "Group A",
                       group_names[1] if len(group_names) > 1 else "Group B"]
    for j, h in enumerate(summary_headers, 1):
        set_cell(ws4, 2, j, h, bold=True, fill=HEADER_FILL, align="center")
    summary_table = analysis_data.get("summary_table", [])
    for i, row in enumerate(summary_table, 3):
        fill = ZEBRA_1 if i % 2 == 1 else ZEBRA_2
        for j, val in enumerate(row, 1):
            set_cell(ws4, i, j, val, fill=fill)
    start_row = 4 + len(summary_table)
    set_cell(ws4, start_row, 1, "专业结论", bold=True, fill=HEADER_FILL, align="center")
    ws4.merge_cells(start_row=start_row, start_column=1, end_row=start_row, end_column=3)
    conclusions = analysis_data.get("conclusions", [])
    for i, text in enumerate(conclusions, start_row + 1):
        set_cell(ws4, i, 1, f"• {text}")
        ws4.merge_cells(start_row=i, start_column=1, end_row=i, end_column=3)
    auto_width(ws4)

    wb.save(output_path)
    log(f"EXCEL报告已生成: {output_path}")


def generate_analysis_template(stain_type, output_path):
    """生成AI分析模板JSON，供用户/AI填写分析结果后生成报告"""
    info = get_stain_info(stain_type)
    if not info:
        log(f"未知染色类型: {stain_type}")
        sys.exit(1)

    dimensions = info.get("dimensions", [])
    template = {
        "stain_type": stain_type,
        "stain_name": info["name_cn"],
        "stain_name_en": info["name_en"],
        "title": f"{info['name_cn']}分析报告",
        "overview": f"本分析对{info['name_cn']}（{info['name_en']}）图像进行系统比较观察。{info['principle']}",
        "overview_items": [
            ("染色类型", f"{info['name_cn']} ({info['name_en']})"),
            ("染色原理", info['principle']),
            ("分析维度", "、".join([d['name'] for d in dimensions])),
        ],
        "ai_prompt": info["ai_prompt"],
        "stain_dimensions": [{"name": d["name"], "desc": d["desc"], "scoring": d["scoring"]} for d in dimensions],
        "group_names": ["Group A", "Group B"],
        "dimensions": [],
        "summary_table": [],
        "conclusions": [],
        "per_group_data": {},
        "filename_prefix": f"{stain_type}_病理分析"
    }

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(template, f, ensure_ascii=False, indent=2)
    log(f"分析模板已生成: {output_path}")
    return template


def generate_reports(analysis_json_path, output_dir):
    with open(analysis_json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    os.makedirs(output_dir, exist_ok=True)
    prefix = data.get("filename_prefix", "Pathology_Report")
    docx_path = os.path.join(output_dir, prefix + ".docx")
    xlsx_path = os.path.join(output_dir, prefix + ".xlsx")
    generate_docx_report(data, docx_path)
    generate_excel_report(data, xlsx_path)


def main():
    parser = argparse.ArgumentParser(description="Medical Pathology Image Analysis Tool")
    parser.add_argument("--input", help="输入ZIP文件或图片文件夹路径")
    parser.add_argument("--output", required=True, help="输出目录")
    parser.add_argument("--stain", default="TEM", help="染色类型代码（如HE, Masson, IHC, TEM等）")
    parser.add_argument("--report", action="store_true", help="生成报告模式")
    parser.add_argument("--data", help="分析结果JSON路径（报告模式使用）")
    parser.add_argument("--template", action="store_true", help="仅生成分析模板JSON")
    parser.add_argument("--list-stains", action="store_true", help="列出所有支持的染色类型")
    args = parser.parse_args()

    if args.list_stains:
        print("支持的染色类型：")
        for code, cn, en, cat in list_stain_types():
            print(f"  {code:15s} | {cn:20s} | {en:45s} | {cat}")
        sys.exit(0)

    info = get_stain_info(args.stain)
    if not info:
        log(f"错误：不支持染色类型 '{args.stain}'。使用 --list-stains 查看支持的类型。")
        sys.exit(1)

    log(f"当前染色类型: {info['name_cn']} ({info['name_en']})")
    log(f"AI分析Prompt: {get_ai_prompt(args.stain)}")

    if args.template:
        template_path = os.path.join(args.output, f"{args.stain}_analysis_template.json")
        os.makedirs(args.output, exist_ok=True)
        generate_analysis_template(args.stain, template_path)
        sys.exit(0)

    if args.report:
        if not args.data:
            log("报告模式需要 --data 参数指定分析结果JSON")
            sys.exit(1)
        generate_reports(args.data, args.output)
    else:
        if not args.input:
            log("预处理模式需要 --input 参数指定输入文件")
            sys.exit(1)
        groups = preprocess(args.input, args.output)
        # Also generate template for this stain
        template_path = os.path.join(args.output, f"{args.stain}_analysis_template.json")
        generate_analysis_template(args.stain, template_path)
        log("预处理完成。请使用Read工具对转换后的图片进行AI视觉分析。")
        log(f"分组结果: {json.dumps({k: len(v['files']) for k, v in groups.items()}, ensure_ascii=False)}")
        log(f"分析模板已生成，请根据模板填写分析结果后使用 --report 模式生成报告。")


if __name__ == "__main__":
    main()
