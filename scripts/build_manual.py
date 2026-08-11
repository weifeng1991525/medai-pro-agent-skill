#!/usr/bin/env python3
"""Build a concise, professional Word manual for Med Science-skill."""

from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "references" / "Med Science-skill-manual.docx"


def set_run_font(run, size=None, bold=None, color=None, font="Microsoft YaHei"):
    run.font.name = font
    run._element.rPr.rFonts.set(qn("w:eastAsia"), font)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def shade(element, fill):
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    element.get_or_add_pPr().append(shd)


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_cell_margins(cell, top=100, start=120, bottom=100, end=120):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for m, v in {"top": top, "start": start, "bottom": bottom, "end": end}.items():
        node = tc_mar.find(qn(f"w:{m}"))
        if node is None:
            node = OxmlElement(f"w:{m}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(v))
        node.set(qn("w:type"), "dxa")


def build_manual():
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Inches(0.75)
    section.bottom_margin = Inches(0.75)
    section.left_margin = Inches(0.8)
    section.right_margin = Inches(0.8)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Microsoft YaHei"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    normal.font.size = Pt(10.5)
    normal.paragraph_format.space_after = Pt(5)
    normal.paragraph_format.line_spacing = 1.18

    for name, size, color, before, after in [
        ("Heading 1", 15, "1F4D78", 14, 7),
        ("Heading 2", 12.5, "2E74B5", 10, 5),
        ("Heading 3", 11, "1F4D78", 7, 3),
    ]:
        st = styles[name]
        st.font.name = "Microsoft YaHei"
        st._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        st.font.size = Pt(size)
        st.font.color.rgb = RGBColor.from_string(color)
        st.paragraph_format.space_before = Pt(before)
        st.paragraph_format.space_after = Pt(after)

    def para(text="", style=None, align=None, size=None, bold=None, color=None):
        p = doc.add_paragraph(style=style)
        if align is not None:
            p.alignment = align
        r = p.add_run(text)
        set_run_font(r, size=size, bold=bold, color=color)
        return p

    def bullet(text):
        p = para("- " + text)
        p.paragraph_format.left_indent = Inches(0.22)
        p.paragraph_format.first_line_indent = Inches(-0.12)
        return p

    def code(text):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.12)
        p.paragraph_format.right_indent = Inches(0.12)
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(7)
        r = p.add_run(text)
        set_run_font(r, size=8.7, font="Consolas")
        shade(p._p, "F4F6F9")
        return p

    def small_note(text):
        p = para(text)
        p.paragraph_format.left_indent = Inches(0.12)
        p.paragraph_format.right_indent = Inches(0.12)
        set_run_font(p.runs[0], size=9.8, color="555555")
        shade(p._p, "F8FAFC")
        return p

    def table(headers, rows, widths):
        tbl = doc.add_table(rows=1, cols=len(headers))
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.autofit = False
        hdr = tbl.rows[0].cells
        for i, text in enumerate(headers):
            hdr[i].width = Inches(widths[i])
            set_cell_shading(hdr[i], "E8EEF5")
            set_cell_margins(hdr[i])
            hdr[i].vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p = hdr[i].paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            r = p.add_run(text)
            set_run_font(r, bold=True, color="0B2545")
        for row in rows:
            cells = tbl.add_row().cells
            for i, text in enumerate(row):
                cells[i].width = Inches(widths[i])
                set_cell_margins(cells[i])
                cells[i].vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                p = cells[i].paragraphs[0]
                p.paragraph_format.space_after = Pt(0)
                r = p.add_run(text)
                set_run_font(r, size=9.5)
        doc.add_paragraph()
        return tbl

    # Cover
    para("Med Science-skill 操作手册", align=WD_ALIGN_PARAGRAPH.CENTER, size=20, bold=True, color="0B2545")
    para("MedAI Pro 网站 API 与 Agent 工具接入说明", align=WD_ALIGN_PARAGRAPH.CENTER, size=11, color="555555")
    para("适用于 MCP、HTTP API、OpenAPI、支持技能包的 Agent 平台", align=WD_ALIGN_PARAGRAPH.CENTER, size=9.5, color="777777")

    para("快速开始", style="Heading 1")
    bullet("登录 MedAI Pro 网站会员中心，生成个人 API ID 和 API Key。")
    bullet("绘图类功能会按这个账号读取额度并扣减次数。")
    bullet("首次接入先调用 list_tools，确认工具已连接。")
    small_note("MedAI Pro 网站：https://web.anernor.com    技能包下载：https://web.anernor.com/downloads/Med%20Science-skill.zip")

    para("一、选择接入方式", style="Heading 1")
    table(
        ["使用场景", "推荐方式", "说明"],
        [
            ["TraeWork 网页版、云端 MCP", "NPX MCP", "无需本地路径，从 GitHub 启动 MCP 服务。"],
            ["Trae 桌面版、本地 MCP 客户端", "本地 Python MCP", "客户端能访问本机文件时使用。"],
            ["不支持 MCP 或技能包的平台", "HTTP API / OpenAPI", "在智能体工具、插件、Actions 或工作流中配置。"],
        ],
        [2.0, 1.55, 3.25],
    )

    para("二、TraeWork 网页版配置", style="Heading 1")
    para("在 MCP 手动配置框粘贴以下内容，只替换 API ID 和 API Key。")
    code('''{
  "mcpServers": {
    "med-science-skill": {
      "command": "npx",
      "args": [
        "-y",
        "github:weifeng1991525/medai-pro-agent-skill"
      ],
      "env": {
        "MEDAI_API_ID": "替换成会员中心生成的 API ID",
        "MEDAI_API_KEY": "替换成会员中心生成的 API Key",
        "MEDAI_BASE_URL": "https://web.anernor.com"
      }
    }
  }
}''')
    para("保存后，在 Trae 对话里用下面的话测试：")
    code("请调用 MCP 工具 list_tools，查看 MedAI Pro 可用功能。")
    small_note("提示：不要说“使用 med-science-skill 技能”。在 Trae 中应按 MCP 工具名调用，例如 list_tools、drawing_quota、image_generate。")

    para("三、本地 MCP 配置", style="Heading 1")
    para("仅当客户端能访问本机文件时使用。先解压技能包，再把脚本路径改成本机真实路径。")
    code('''{
  "mcpServers": {
    "med-science-skill": {
      "command": "python",
      "args": [
        "D:\\\\Med Science-skill\\\\med-science-skill\\\\scripts\\\\medai_mcp_server.py"
      ],
      "env": {
        "MEDAI_API_ID": "替换成会员中心生成的 API ID",
        "MEDAI_API_KEY": "替换成会员中心生成的 API Key",
        "MEDAI_BASE_URL": "https://web.anernor.com"
      }
    }
  }
}''')

    para("四、HTTP API / OpenAPI", style="Heading 1")
    para("不能运行 MCP 的平台，使用网站 API。OpenAPI 文件在技能包的 references/openapi-schema.json。")
    code("POST https://web.anernor.com/server/api_agent_gateway.php")
    para("推荐请求头：")
    code("Content-Type: application/json\nX-MedAI-API-ID: 会员中心生成的 API ID\nX-MedAI-API-Key: 会员中心生成的 API Key")
    para("如果平台不方便填写请求头，可把 api_id 和 api_key 放入请求体：")
    code('''{
  "tool": "list_tools",
  "params": {},
  "api_id": "会员中心生成的 API ID",
  "api_key": "会员中心生成的 API Key"
}''')

    para("五、绘图扣次", style="Heading 1")
    bullet("假说图、技术路线图、自定义科研图、图片编辑都走网站绘图服务。")
    bullet("出图前先调用 drawing_quota；成功出图后按网站规则扣减免费体验或绘图次数。")
    bullet("不要使用平台自带 AI 生图代替网站绘图。")
    code("请先调用 MCP/API 工具 drawing_quota 检查 hypothesis 绘图额度，再调用 image_generate 生成假说图。")

    doc.add_section(WD_SECTION.NEW_PAGE)
    para("六、网站 API 工具速查", style="Heading 1")
    para("以下工具可通过 MCP 或 HTTP API 直接调用。")
    table(
        ["功能", "工具名", "调用说法"],
        [
            ["功能总览", "list_tools", "调用 list_tools 查看可用功能。"],
            ["知识库分类", "knowledge_categories", "查询 pathway_hotspots、flow_cytometry 或 paper_methods 的分类。"],
            ["知识库检索", "knowledge_search", "按分类或名称列关键词检索三个知识库。"],
            ["文字模板", "agent_prompt", "先取提示词模板，再由当前 Agent 生成正文。"],
            ["国自然预算", "nsfc_budget", "按项目类型、总经费和研究内容生成预算明细。"],
            ["序列转换", "sequence_convert", "输出正向、反向、互补、反向互补序列。"],
            ["试剂稀释", "reagent_calc", "按 C1V1=C2V2 计算体积。"],
            ["绘图额度", "drawing_quota", "检查免费体验和剩余绘图次数。"],
            ["科研绘图", "image_generate", "生成假说图、技术路线图或自定义科研图。"],
            ["图片编辑", "image_edit", "编辑或优化上传图片。"],
        ],
        [1.45, 1.75, 3.6],
    )

    para("知识库参数", style="Heading 2")
    bullet("通路与热点解析：dataset = pathway_hotspots")
    bullet("流式细胞术全面指南：dataset = flow_cytometry")
    bullet("论文常用方法文献：dataset = paper_methods")
    bullet("按分类查用 category；按名称列关键词查用 name 或 keyword。")

    para("文字模板 feature", style="Heading 2")
    table(
        ["功能", "feature"],
        [
            ["课题设计", "project_design"],
            ["课题前期基础", "project_prework"],
            ["国自然假说", "hypothesis_nsfc"],
            ["省课题假说", "hypothesis_province"],
            ["题目摘要生成", "abstract"],
            ["SCI 图题设计", "sci_figure_title"],
            ["SCI 投稿信", "cover_letter"],
            ["实验方案设计", "experiment_design"],
        ],
        [2.2, 4.4],
    )

    para("七、技能包内置模块", style="Heading 1")
    para("以下模块用于支持技能包的平台。若平台只能使用 HTTP API，则优先使用前面的 10 个网站 API 工具。")
    table(
        ["模块", "用途"],
        [
            ["文献检索", "检索 PubMed 并整理文献信息。"],
            ["开放全文查找", "按 DOI、PMID 或主题查找开放全文 PDF。"],
            ["基因蛋白数据库查询", "整合基因、蛋白、通路、互作、药物靶点等信息。"],
            ["医学论文撰写", "根据结果图和研究信息起草论文。"],
            ["科研绘图整理", "分析数据并生成论文级统计图。"],
            ["病理图像分析", "分析病理染色或电镜图像。"],
            ["课题标书撰写", "按课题模板辅助撰写申请书。"],
            ["稿件与课题修改", "根据审稿意见或修改要求润色文档。"],
            ["医学论文翻译", "将中文医学论文翻译为英文 SCI 风格。"],
        ],
        [2.2, 4.4],
    )

    para("常用示例", style="Heading 1")
    code('{"tool":"knowledge_search","params":{"dataset":"pathway_hotspots","category":"程序性细胞死亡通路","limit":50}}')
    code('{"tool":"knowledge_search","params":{"dataset":"paper_methods","name":"免疫组化","limit":20}}')
    code('{"tool":"drawing_quota","params":{"type":"hypothesis","count":1}}')
    code('{"tool":"image_generate","params":{"type":"hypothesis","prompt":"生成一张GPX4调控铁死亡的科研假说图","count":1}}')

    para("交流找韦峰，微信：29152039", align=WD_ALIGN_PARAGRAPH.CENTER, size=10.5, color="555555")
    doc.save(str(OUT))
    return OUT


if __name__ == "__main__":
    print(build_manual())
