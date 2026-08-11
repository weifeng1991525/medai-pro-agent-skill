#!/usr/bin/env python3
"""Build the Med Science-skill user manual."""

from pathlib import Path

from docx import Document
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


def add_shading(paragraph, fill="F4F6F9"):
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), fill)
    paragraph._p.get_or_add_pPr().append(shading)


def build_manual():
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Inches(0.8)
    section.bottom_margin = Inches(0.8)
    section.left_margin = Inches(0.85)
    section.right_margin = Inches(0.85)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Microsoft YaHei"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    normal.font.size = Pt(10.5)
    normal.paragraph_format.space_after = Pt(5)
    normal.paragraph_format.line_spacing = 1.2

    for name, size, color, before, after in [
        ("Heading 1", 15, "1F4D78", 14, 7),
        ("Heading 2", 12.5, "2E74B5", 10, 5),
        ("Heading 3", 11, "1F4D78", 7, 3),
    ]:
        style = styles[name]
        style.font.name = "Microsoft YaHei"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor.from_string(color)
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)

    def para(text="", style=None):
        p = doc.add_paragraph(style=style)
        r = p.add_run(text)
        set_run_font(r)
        return p

    def bullet(text):
        p = para("- " + text)
        p.paragraph_format.left_indent = Inches(0.22)
        p.paragraph_format.first_line_indent = Inches(-0.12)
        return p

    def code(text):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.22)
        p.paragraph_format.space_after = Pt(4)
        r = p.add_run(text)
        set_run_font(r, size=9.2, font="Consolas")
        add_shading(p)
        return p

    def feature(title, usage, call):
        call = call.replace("请使用 $med-science-skill，", "请调用 MCP/API 工具，")
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(4)
        r = p.add_run(title + "：")
        set_run_font(r, bold=True, color="0B2545")
        r = p.add_run("用途：" + usage + " 调用：" + call)
        set_run_font(r)
        return p

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("Med Science-skill 操作手册")
    set_run_font(r, size=20, bold=True, color="0B2545")

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("MedAI Pro 网站 API 与 Agent 技能包统一使用说明")
    set_run_font(r, size=10.5, color="555555")

    para("一、统一怎么用", style="Heading 1")
    bullet("打开 MedAI Pro 网站 https://web.anernor.com，登录后进入会员中心，生成你自己的 API ID 和 API Key。")
    bullet("安装或导入技能包 Med Science-skill；下载地址为 https://web.anernor.com/downloads/Med%20Science-skill.zip。")
    bullet("把 API ID 填到 X-MedAI-API-ID，把 API Key 填到 X-MedAI-API-Key。这样网站才能识别会员账号、读取绘图额度，并在成功出图后同步扣减次数。")
    bullet("如果你的 Agent 支持环境变量，也可以填写 MEDAI_API_ID 和 MEDAI_API_KEY；如果是自定义 HTTP 工具，就填写下面的统一接口。")
    code("POST https://web.anernor.com/server/api_agent_gateway.php")
    code("Content-Type: application/json\nX-MedAI-API-ID: 你的 API ID\nX-MedAI-API-Key: 你的 API Key")
    para("第一次测试时，先让 Agent 调用功能总览：")
    code('{"tool":"list_tools","params":{}}')

    para("二、TraeWork 网页版 MCP 这样填", style="Heading 1")
    bullet("你截图里是 TraeWork 网页版，不能读取你电脑 D 盘里的本地 Python 文件，所以不要填 D:\\...\\medai_mcp_server.py。")
    bullet("打开 Trae 的 MCP 手动配置框，删除示例内容，直接粘贴下面这段 NPX 配置。")
    code('''{
  "mcpServers": {
    "med-science-skill": {
      "command": "npx",
      "args": [
        "-y",
        "github:weifeng1991525/medai-pro-agent-skill"
      ],
      "env": {
        "MEDAI_API_ID": "替换成你在会员中心生成的 API ID",
        "MEDAI_API_KEY": "替换成你在会员中心生成的 API Key",
        "MEDAI_BASE_URL": "https://web.anernor.com"
      }
    }
  }
}''')
    para("必须替换两处：")
    bullet("把 MEDAI_API_ID 改成会员中心生成的 API ID。")
    bullet("把 MEDAI_API_KEY 改成会员中心生成的 API Key。")
    para("如果你使用的是 Trae 桌面版，并且它能读取本机文件，也可以使用本地 Python 配置。此时才需要填写你电脑上的真实脚本路径：")
    code('''{
  "mcpServers": {
    "med-science-skill": {
      "command": "python",
      "args": [
        "D:\\\\Med Science-skill\\\\med-science-skill\\\\scripts\\\\medai_mcp_server.py"
      ],
      "env": {
        "MEDAI_API_ID": "替换成你在会员中心生成的 API ID",
        "MEDAI_API_KEY": "替换成你在会员中心生成的 API Key",
        "MEDAI_BASE_URL": "https://web.anernor.com"
      }
    }
  }
}''')
    para("配置成功后，在 Trae 对话里可以这样说：")
    code("请调用 MCP 工具 list_tools，查看 MedAI Pro 可用功能。")
    code("请先调用 MCP 工具 drawing_quota 检查 hypothesis 绘图额度，再调用 image_generate 生成假说图，不要使用 Trae 自带 AI 生图。")
    para("注意：在 Trae 里不要说“使用 med-science-skill 技能”。Trae 会把它当成平台内置技能名去找，所以会出现“不在当前可用的技能列表中”。")

    para("三、其他平台怎么接", style="Heading 1")
    bullet("能填写 MCP 配置的平台：优先使用上面的 mcpServers 配置，只需要把脚本路径、API ID、API Key 换成自己的。")
    bullet("不能运行本地技能包或 MCP 的平台：使用 HTTP API 或 OpenAPI。技能包里已放入 references\\openapi-schema.json，可复制到支持 OpenAPI 的智能体工具配置中。")
    bullet("如果平台支持自定义请求头，填写 X-MedAI-API-ID 和 X-MedAI-API-Key。")
    bullet("如果平台不方便填写请求头，也可以把 api_id 和 api_key 放进 JSON 请求体。")
    code('''{
  "tool": "list_tools",
  "params": {},
  "api_id": "你的 API ID",
  "api_key": "你的 API Key"
}''')
    para("普通聊天窗口如果不能添加外部工具，就不能直接调用网站 API；需要先进入该平台的智能体、工具、插件、工作流或 Actions 配置页面。")

    para("四、统一请求格式", style="Heading 1")
    para("所有 API 调用都使用同一种 JSON 结构。tool 写功能名，params 写这个功能需要的参数。")
    code('{\n  "tool": "tool_name",\n  "params": {}\n}')
    para("三个知识库的数据集名称固定如下：")
    bullet("通路与热点解析：pathway_hotspots")
    bullet("流式细胞术全面指南：flow_cytometry")
    bullet("论文常用方法文献：paper_methods")
    para("知识库按分类查询时使用 category；按名称列关键词查询时使用 name 或 keyword。")

    para("五、绘图计次说明", style="Heading 1")
    bullet("网页、API、技能包调用共用同一会员账号额度。")
    bullet("假说图、技术路线图、自定义科研图、图片编辑，都要先查 drawing_quota，再调用 image_generate 或 image_edit。")
    bullet("成功出图后，网站会按当前账号的免费体验或剩余绘图次数同步扣减。")
    bullet("让 Agent 画图时，请明确要求使用 MedAI Pro 网站绘图，不要使用 Agent 自带生图。")
    para("常用说法：")
    code("请调用 MCP/API 工具 drawing_quota 检查 hypothesis 绘图额度，再通过 image_generate 生成假说图，不要使用平台自带 AI 生图。")

    para("六、网站功能调用速查", style="Heading 1")
    para("下面每一项都可以直接复制“调用”这句话给 Agent。需要精准控制参数时，再补充工具名和 JSON。")

    para("知识库检索", style="Heading 2")
    feature("功能总览 list_tools", "查看网站 API 当前支持的功能清单。", "请使用 $med-science-skill，调用“功能总览”，查看可用功能。")
    feature("通路与热点分类 knowledge_categories", "列出通路与热点解析的全部分类。", "请使用 $med-science-skill，查询通路与热点解析的分类列表。")
    feature("通路与热点解析 knowledge_search", "按分类展示通路热点结果，也可按名称列关键词查询。", "请使用 $med-science-skill，查询通路与热点解析中“程序性细胞死亡通路”的全部结果。")
    feature("流式细胞术分类 knowledge_categories", "列出流式细胞术全面指南的全部分类。", "请使用 $med-science-skill，查询流式细胞术全面指南的分类列表。")
    feature("流式细胞术全面指南 knowledge_search", "按分类展示流式 Panel 和检测方案结果，也可按名称列关键词查询。", "请使用 $med-science-skill，查询流式细胞术全面指南中“T细胞Panel”的全部结果。")
    feature("论文常用方法文献分类 knowledge_categories", "列出论文常用方法文献的全部分类。", "请使用 $med-science-skill，查询论文常用方法文献的分类列表。")
    feature("论文常用方法文献 knowledge_search", "按名称列关键词检索常用实验方法和对应文献信息。", "请使用 $med-science-skill，在论文常用方法文献里按名称搜索“免疫组化”。")

    para("课题与论文文字功能", style="Heading 2")
    para("这些功能会先取网站提示词模板，再由当前 Agent 自己生成正文。")
    feature("课题设计 agent_prompt/project_design", "围绕研究方向生成课题设计思路。", "请使用 $med-science-skill，获取“课题设计”模板，并根据我的研究方向生成课题设计。")
    feature("课题前期基础 agent_prompt/project_prework", "整理课题申报所需的前期工作基础。", "请使用 $med-science-skill，获取“课题前期基础”模板，并帮我写前期基础。")
    feature("国自然假说 agent_prompt/hypothesis_nsfc", "把科学问题扩展为国自然研究假说和研究内容。", "请使用 $med-science-skill，获取“国自然假说”模板，并生成研究假说。")
    feature("省课题假说 agent_prompt/hypothesis_province", "把研究方向扩展为省级课题假说和研究内容。", "请使用 $med-science-skill，获取“省课题假说”模板，并生成省课题研究内容。")
    feature("题目摘要生成 agent_prompt/abstract", "根据项目说明生成题目、摘要和关键词。", "请使用 $med-science-skill，获取“题目摘要生成”模板，并生成中文题目、摘要和关键词。")
    feature("SCI 图题设计 agent_prompt/sci_figure_title", "根据假说、结果或研究内容设计 SCI 图题。", "请使用 $med-science-skill，获取“SCI图题设计”模板，并生成图题。")
    feature("SCI 投稿信 agent_prompt/cover_letter", "根据期刊、题目和摘要生成投稿 Cover Letter。", "请使用 $med-science-skill，获取“SCI投稿信”模板，并写一封英文投稿信。")
    feature("实验方案设计 agent_prompt/experiment_design", "根据研究目标设计实验分组、流程和检测指标。", "请使用 $med-science-skill，获取“实验方案设计”模板，并生成实验方案。")

    para("科研计算与工具", style="Heading 2")
    feature("国自然预算 nsfc_budget", "按项目类型、总经费和研究内容生成预算明细。", "请使用 $med-science-skill，调用“国自然预算”，按面上项目和总经费生成预算。")
    feature("序列转换 sequence_convert", "输出正向、反向、互补和反向互补核酸序列。", "请使用 $med-science-skill，调用“序列转换”，把这段 DNA 转成反向互补序列。")
    feature("试剂稀释计算 reagent_calc", "按 C1V1=C2V2 计算母液和稀释液体积。", "请使用 $med-science-skill，调用“试剂稀释计算”，计算从母液稀释到目标浓度需要多少体积。")
    feature("文献检索", "按研究主题检索 PubMed 文献，并整理标题、摘要、PMID 或导出列表。", "请使用 $med-science-skill，检索近5年关于“肝癌铁死亡”的 PubMed 文献并整理结果。")
    feature("样本量计算", "根据研究设计、效应量、显著性水平和把握度估算样本量。", "请使用 $med-science-skill，按两组均值比较帮我计算样本量。")
    feature("ELISA 计算", "根据标准品浓度和 OD 值拟合标准曲线并计算样本浓度。", "请使用 $med-science-skill，根据我提供的 ELISA 标准品和样本 OD 值计算浓度。")
    feature("引物设计", "根据目标序列或基因信息设计 PCR/qPCR 引物候选。", "请使用 $med-science-skill，根据这段序列设计 qPCR 引物并说明参数。")
    feature("siRNA 序列设计", "根据目标基因或转录本序列设计 siRNA 候选。", "请使用 $med-science-skill，根据目标序列设计 siRNA 候选并提示筛选注意点。")
    feature("sgRNA 序列设计", "根据目标基因或序列筛选 CRISPR sgRNA 候选。", "请使用 $med-science-skill，根据目标序列设计 sgRNA 候选并标注 PAM。")
    feature("FISH 探针设计", "根据目标序列设计 FISH 探针候选并给出基础参数。", "请使用 $med-science-skill，根据目标序列设计 FISH 探针候选。")

    para("绘图功能", style="Heading 2")
    feature("绘图额度检查 drawing_quota", "检查当前账号对应类型是否还有免费体验或剩余次数。", "请使用 $med-science-skill，先调用“绘图额度检查”，检查 hypothesis 是否还能出图。")
    feature("假说图 image_generate/hypothesis", "按研究机制生成科研假说图。", "请使用 $med-science-skill，先查 hypothesis 额度，再生成一张假说图。")
    feature("技术路线图 image_generate/roadmap", "按研究内容生成技术路线图。", "请使用 $med-science-skill，先查 roadmap 额度，再生成技术路线图。")
    feature("自定义科研图 image_generate/custom", "按自定义提示词生成科研示意图。", "请使用 $med-science-skill，先查 custom 额度，再生成自定义科研图。")
    feature("图片编辑 image_edit", "对上传图片进行科研风格优化或局部编辑。", "请使用 $med-science-skill，先查 image-edit 额度，再调用图片编辑优化这张图。")

    para("内置技能包模块", style="Heading 2")
    feature("基因蛋白数据库查询", "整合基因、蛋白、通路、互作、药物靶点等数据库信息。", "请使用 $med-science-skill，查询 TP53 的功能、通路、互作和药物靶点。")
    feature("开放全文查找", "按 DOI、PMID 或主题查找可合法获取的开放全文 PDF。", "请使用 $med-science-skill，查找这些 PMID 对应的开放全文 PDF。")
    feature("医学论文撰写", "根据结果图和研究信息起草医学论文。", "请使用 $med-science-skill，根据我上传的结果图和研究背景起草论文初稿。")
    feature("科研绘图整理", "分析数据并生成论文级统计图、图注和结果组织建议。", "请使用 $med-science-skill，根据这份数据生成适合论文发表的统计图。")
    feature("病理图像分析", "分析病理染色或电镜图像，比较组间差异并生成报告。", "请使用 $med-science-skill，分析这些病理图片并整理组间差异。")
    feature("课题标书撰写", "按国自然或省课题模板辅助撰写标书内容。", "请使用 $med-science-skill，根据模板和研究方向撰写课题申请书内容。")
    feature("稿件与课题修改", "根据审稿意见或修改要求润色论文、标书和回复信。", "请使用 $med-science-skill，根据审稿意见修改稿件并起草回复。")
    feature("医学论文翻译", "将中文医学论文翻译为英文 SCI 风格稿件。", "请使用 $med-science-skill，把这篇中文医学论文翻译成英文 SCI 风格。")

    para("七、常用 JSON 示例", style="Heading 1")
    para("查分类：")
    code('{"tool":"knowledge_categories","params":{"dataset":"pathway_hotspots"}}')
    para("按分类查结果：")
    code('{"tool":"knowledge_search","params":{"dataset":"pathway_hotspots","category":"程序性细胞死亡通路","limit":50}}')
    para("按名称列关键词查结果：")
    code('{"tool":"knowledge_search","params":{"dataset":"paper_methods","name":"免疫组化","limit":20}}')
    para("先查绘图额度：")
    code('{"tool":"drawing_quota","params":{"type":"hypothesis","count":1}}')
    para("再生成假说图：")
    code('{"tool":"image_generate","params":{"type":"hypothesis","prompt":"请生成一张GPX4调控铁死亡的科研假说图","count":1}}')

    para("交流找韦峰，微信：29152039")
    doc.save(str(OUT))
    return OUT


if __name__ == "__main__":
    print(build_manual())
