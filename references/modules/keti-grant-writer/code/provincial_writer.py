#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Provincial grant support for the Hainan NSFC-style template.
"""

from __future__ import annotations

import json
import os
import re
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn

from grant_writer import extract_elements, format_preliminary_work, generate_proposal, get_writing_prompt
from research_content_writer import generate_research_content_prompts, process_and_write_research_content
from template_analyzer import analyze_and_generate_prompt
from template_filler import fill_template_inplace, verify_fill_result


PROVINCIAL_PROJECT_TYPE = "省课题"
PROVINCIAL_TEMPLATE_NAME = "海南省自然科学基金面上项目模板.docx"
REGIONAL_PROJECT_TYPE = "地区"

PROVINCIAL_REQUIRED_PROFILE_FIELDS = [
    "applicant_name",
    "applicant_phone",
    "applicant_email",
    "applicant_title",
    "host_institution",
    "unit_address",
    "postal_code",
    "unit_phone",
    "requested_funding",
    "total_funding",
]


def get_skill_root() -> Path:
    return Path(__file__).resolve().parent.parent


def get_provincial_template_path() -> str:
    return str(get_skill_root() / "templates" / PROVINCIAL_TEMPLATE_NAME)


def get_regional_template_path() -> str:
    return str(get_skill_root() / "templates" / "地区项目.docx")


def default_provincial_profile() -> Dict[str, Any]:
    _next_year = datetime.now().year + 1
    return {
        "project_name": "",
        "apply_date": "",
        "applicant_name": "",
        "applicant_phone": "",
        "applicant_email": "",
        "applicant_gender": "",
        "applicant_birthdate": "",
        "applicant_ethnicity": "",
        "applicant_id_type": "",
        "applicant_id_number": "",
        "applicant_title": "",
        "applicant_position": "",
        "applicant_major": "",
        "applicant_education": "",
        "applicant_degree": "",
        "applicant_specialty": "",
        "applicant_fax": "",
        "work_months_per_year": "",
        "research_field": "",
        "communication_address": "",
        "postal_code": "",
        "work_unit": "",
        "host_institution": "",
        "unit_address": "",
        "unit_phone": "",
        "unit_email": "",
        "unit_contact": "",
        "unit_contact_phone": "",
        "unit_contact_mobile": "",
        "unit_type": "",
        "research_period": f"{_next_year}年1月-{_next_year + 2}年12月",
        "research_attribute": "基础研究",
        "requested_funding": "",
        "total_funding": "",
        "keywords": [],
        "abstract": "",
        "team_overview": "",
        "team_members": [],
        "cooperative_units": [],
        "ongoing_projects": "",
        "previous_hainan_fund": "",
        "work_conditions": "",
        "organization_measures": "",
        "responsibility_and_budget": "",
        "site_and_scale": "",
        "budget_explanation": "",
        "attachment_list": [],
        "achievement_catalogs": {"papers": [], "patents": [], "awards": []},
        "performance_targets": {
            "output_indicator": "",
            "output_target": "",
            "effect_indicator": "",
            "effect_target": "",
        },
    }


def _normalize_profile(profile: Optional[Dict[str, Any]], project_title: str) -> Dict[str, Any]:
    merged = default_provincial_profile()
    if profile:
        for key, value in profile.items():
            if isinstance(value, dict) and isinstance(merged.get(key), dict):
                merged[key].update(value)
            else:
                merged[key] = value
    if not merged.get("project_name"):
        merged["project_name"] = project_title
    if not merged.get("work_unit") and merged.get("host_institution"):
        merged["work_unit"] = merged["host_institution"]
    if not merged.get("apply_date"):
        merged["apply_date"] = datetime.now().strftime("%Y年%m月%d日")
    return merged


def _write_text(path: str, text: str) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


def _write_json(path: str, payload: Dict[str, Any]) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return path


def _dedupe_keep_order(items: List[str]) -> List[str]:
    seen = set()
    result = []
    for item in items:
        clean = item.strip()
        if clean and clean not in seen:
            seen.add(clean)
            result.append(clean)
    return result


def _split_sentences(text: str) -> List[str]:
    parts = re.split(r"[。；;!?！？]\s*", text)
    return [p.strip(" \n\r\t。；;") for p in parts if p.strip(" \n\r\t。；;")]


def _summarize_preliminary_work(preliminary_work: Union[Dict[str, str], List[str]], limit: int = 4) -> List[str]:
    _, reference_map = format_preliminary_work(preliminary_work)
    values = list(reference_map.values())
    return values[:limit]


def _derive_keywords(project_title: str, hypothesis: str) -> List[str]:
    elements = extract_elements(hypothesis)
    keywords = [
        project_title,
        elements.get("disease", ""),
        elements.get("target", ""),
        elements.get("mechanism", ""),
        elements.get("intervention", ""),
    ]
    return _dedupe_keep_order([kw for kw in keywords if kw])[:5]


def _build_abstract_prompt(
    project_title: str,
    hypothesis: str,
    research_content_text: str,
    preliminary_work: Union[Dict[str, str], List[str]],
) -> str:
    """生成省课题项目摘要写作提示词"""
    prelim_points = _summarize_preliminary_work(preliminary_work, limit=3)
    prelim_text = "；".join(prelim_points) if prelim_points else "已形成与本项目相关的前期研究积累"

    return f"""请根据以下前期研究、假说、研究内容，生成研究摘要。

【摘要要求】
1. 摘要包含：存在的临床难点（具体一些，需要和课题相关）、我们前期研究、提出的假说、拟进行的研究内容（稍微多些说明本研究研究内容，列举特殊的实验方法）与研究意义。
2. 要求用一段连续的话描述，不要分点说明。
3. 摘要需要少于400字符的中文。
4. 英文与中文间不能有空格。
5. 摘要简洁清晰一些。

前期基础：{prelim_text}
假说：{hypothesis.strip()}
研究内容：{research_content_text.strip()[:500]}

请直接输出摘要正文，不要输出任何其他内容。"""


def _fallback_abstract(
    project_title: str,
    hypothesis: str,
    research_content_text: str,
    preliminary_work: Union[Dict[str, str], List[str]],
    expected_outcomes_text: Optional[str],
) -> str:
    prelim_points = _summarize_preliminary_work(preliminary_work, limit=3)
    prelim_text = "；".join(prelim_points) if prelim_points else "已形成与本项目相关的前期研究积累"
    first_block = _split_sentences(research_content_text)
    research_summary = "；".join(first_block[:3]) if first_block else research_content_text.strip()
    expected_summary = "；".join(_split_sentences(expected_outcomes_text or "")[:2]) if expected_outcomes_text else "预期形成可验证的机制证据并产出论文、人才培养等成果"
    result = (
        f"本项目围绕“{project_title}”开展研究，基于研究假说“{hypothesis.strip()}”，"
        f"拟系统解析关键分子事件及其生物学效应。研究内容主要包括：{research_summary}。"
        f"申请人前期已取得如下基础：{prelim_text}。"
        f"项目拟在机制阐明、实验验证和转化价值评估三个层面形成连续证据链，"
        f"并实现如下预期结果：{expected_summary}。"
    )
    result = re.sub(r'\n{3,}', '\n\n', result)
    return result.strip()


def _fallback_research_objectives(project_title: str, hypothesis: str) -> str:
    return (
        f"围绕“{project_title}”所对应的核心科学问题，明确关键分子事件与疾病表型之间的因果联系；"
        f"阐明研究假说“{hypothesis.strip()}”涉及的分子调控链条及关键作用环节；"
        f"形成具有可重复性和可转化潜力的实验依据，为后续临床或应用研究提供理论基础。"
    )


def _fallback_key_questions(hypothesis: str) -> str:
    return (
        f"1. 研究假说中涉及的核心分子是否直接介导关键生物学过程变化；"
        f"2. 上下游信号网络如何共同支撑该假说所描述的致病或保护效应；"
        f"3. 针对该调控轴的干预是否能够在体内外模型中产生稳定、可验证的生物学获益。"
    )


def _fallback_technical_roadmap(research_content_text: str) -> str:
    return ""


def _fallback_key_technologies(research_content_text: str) -> str:
    keywords = []
    for term in ["Co-IP", "ChIP", "流式细胞术", "动物模型", "免疫组化", "蛋白组学", "转录组测序", "单细胞测序"]:
        if term.lower() in research_content_text.lower():
            keywords.append(term)
    keywords = keywords[:3] if keywords else ["分子互作验证", "表型功能评估", "体内模型验证"]
    lines = []
    for idx, term in enumerate(keywords, 1):
        lines.append(
            f"{idx}. {term}：用于完成本项目关键证据获取，重点解决机制链条确认、功能验证或体内外一致性评价中的技术难点。"
        )
    return "\n".join(lines)


def _normalize_innovation_text(innovation_text: str) -> str:
    text = innovation_text.strip()
    if not text:
        return text
    if "4.1" in text or "特色之处" in text:
        return text

    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    if len(paragraphs) >= 2:
        feature_text = paragraphs[0]
        innovation_body = "\n\n".join(paragraphs[1:])
    else:
        feature_text = text
        innovation_body = text

    result = f"4.1 特色之处\n{feature_text}\n\n4.2 创新之处\n{innovation_body}"
    # 消除多余空行（连续3个以上换行替换为2个）
    result = re.sub(r'\n{3,}', '\n\n', result)
    return result.strip()


def _fallback_expected_outcomes(project_title: str) -> str:
    return (
        f"项目预计围绕{project_title}形成较系统的机制性研究成果；"
        "发表SCI收录论文1篇，形成可进一步延伸的后续课题和数据资源。"
    )


def _fallback_work_conditions(research_content_text: str) -> str:
    platforms = ["分子生物学实验平台", "细胞功能实验平台", "动物实验平台"]
    if "单细胞" in research_content_text:
        platforms.append("高通量测序与生物信息分析平台")
    return (
        "申请人所在单位已具备开展本项目所需的基本实验条件，"
        f"包括{'、'.join(platforms)}，可满足样本处理、分子检测、功能实验和数据分析等需求。"
        "对于个别需进一步完善的专用条件，可通过校院共享平台和合作单位协同解决。"
    )


def _fallback_team_profile(profile: Dict[str, Any], hypothesis: str) -> str:
    team_members = profile.get("team_members") or []
    if team_members:
        member_parts = []
        for member in team_members[:4]:
            member_parts.append(f"{member.get('name', '成员')}主要承担{member.get('role', '相关研究任务')}")
        member_text = "；".join(member_parts)
    else:
        member_text = "项目组拟围绕临床样本、分子机制和体内外验证三个方向进行分工协作"
    return (
        f"申请人长期围绕“{hypothesis.strip()}”所涉及研究方向开展工作，"
        "具备本项目所需的课题设计、实验组织和结果整合能力。"
        f"{member_text}。团队结构可覆盖样本获取、基础实验和数据分析等主要工作环节。"
    )


def _fallback_org_measures() -> str:
    return (
        "项目实行申请人负责制，在依托单位科研管理部门指导下建立阶段检查、节点汇报、数据归档和经费执行联动机制。"
        "对关键实验节点、样本质量控制和阶段成果产出进行动态管理，确保项目按计划推进。"
    )


def _fallback_responsibility_and_budget(profile: Dict[str, Any]) -> str:
    cooperators = profile.get("cooperative_units") or []
    if cooperators:
        co_text = "；".join(
            f"{item.get('name', '合作单位')}承担{item.get('responsibility', '协作研究任务')}"
            for item in cooperators
        )
    else:
        co_text = "如涉及合作研究单位，将围绕样本来源、关键实验和数据共享明确责任分工"
    requested = profile.get("requested_funding") or "待补充"
    total = profile.get("total_funding") or "待补充"
    return (
        f"依托单位负责项目总体组织实施、经费统筹和质量控制；{co_text}。"
        f"项目计划总经费暂按{total}测算，其中申请海南省自然科学基金资助经费为{requested}，"
        "具体分配将按照研究任务、样本与平台使用需求据实完善。"
    )


def _fallback_site_and_scale(profile: Dict[str, Any]) -> str:
    institution = profile.get("host_institution") or "申请人所在单位"
    return (
        f"项目主要在{institution}及其共享科研平台实施，研究规模与样本量将按照项目研究内容和伦理规范有序推进，"
        "确保体外、体内及数据分析工作在同一质量体系下完成。"
    )


def _fallback_budget_explanation(profile: Dict[str, Any]) -> str:
    requested = profile.get("requested_funding") or "待补充"
    total = profile.get("total_funding") or "待补充"
    return (
        f"项目计划总经费为{total}，其中申请海南省自然科学基金资助经费{requested}。"
        "除申请资助经费外，其他经费拟由依托单位配套支持、平台共享减免及相关合作资源共同保障，"
        "用于补充样本采集、平台检测、数据分析和研究生培养等支出。"
    )


def _fallback_attachment_list(profile: Dict[str, Any]) -> str:
    attachments = profile.get("attachment_list") or []
    if attachments:
        return "\n".join(f"{idx}. {item}" for idx, item in enumerate(attachments, 1))
    return "1. 团队主要成就证明材料；\n2. 如涉及合作研究单位，附合作协议；\n3. 其他与项目实施条件相关的支撑材料。"


def _split_annual_plan_years(annual_plan_text: str) -> Tuple[str, str, str]:
    cleaned = annual_plan_text.replace("\r", "\n").strip()
    _y0 = datetime.now().year + 1
    _y1 = _y0 + 1
    _y2 = _y0 + 2
    pattern = re.compile(
        rf"({_y0}年[^：:]*[：:]\s*)(.*?)(?={_y1}年[^：:]*[：:]|$)"
        rf"(?:{_y1}年[^：:]*[：:]\s*)(.*?)(?={_y2}年[^：:]*[：:]|$)"
        rf"(?:{_y2}年[^：:]*[：:]\s*)(.*)",
        re.S,
    )
    match = pattern.search(cleaned)
    if match:
        return tuple(part.strip() for part in match.groups()[1:4])

    sentences = _split_sentences(cleaned)
    if not sentences:
        return ("", "", "")
    chunks = ["", "", ""]
    for idx, sentence in enumerate(sentences):
        chunks[min(idx % 3, 2)] += sentence + "。"
    return tuple(chunk.strip() for chunk in chunks)


def _estimate_statistics(expected_outcomes_text: str) -> Dict[str, str]:
    """预期研究成果统计：省课题固定填写发表论文1篇、国外发表1篇、SCI收录1篇，其余为0"""
    return {
        "books": "0",
        "papers": "1",
        "domestic_core": "0",
        "overseas": "1",
        "sci": "1",
        "ei": "0",
        "istp": "0",
        "patents": "0",
        "invention_patents": "0",
        "utility_patents": "0",
        "talents": "0",
        "postdocs": "0",
        "phd_students": "0",
        "masters": "0",
    }


def _build_project_summary_fields(
    project_title: str,
    hypothesis: str,
    research_content_text: str,
    research_objectives_text: Optional[str],
    expected_outcomes_text: Optional[str],
    preliminary_work: Union[Dict[str, str], List[str]],
) -> Dict[str, Any]:
    abstract_prompt = _build_abstract_prompt(
        project_title=project_title,
        hypothesis=hypothesis,
        research_content_text=research_content_text,
        preliminary_work=preliminary_work,
    )
    abstract = _fallback_abstract(
        project_title=project_title,
        hypothesis=hypothesis,
        research_content_text=research_content_text,
        preliminary_work=preliminary_work,
        expected_outcomes_text=expected_outcomes_text,
    )
    goals = research_objectives_text.strip() if research_objectives_text else _fallback_research_objectives(project_title, hypothesis)
    keywords = _derive_keywords(project_title, hypothesis)
    outcomes = expected_outcomes_text.strip() if expected_outcomes_text else _fallback_expected_outcomes(project_title)
    statistics = _estimate_statistics(outcomes)
    return {
        "abstract": abstract,
        "abstract_prompt": abstract_prompt,
        "keywords": keywords,
        "summary_research_content": research_content_text.strip(),
        "summary_goals": goals,
        "summary_indicators": outcomes,
        "statistics": statistics,
    }


def _province_template_analysis() -> Dict[str, Any]:
    return {
        "template_name": PROVINCIAL_TEMPLATE_NAME,
        "paragraph_sections": [
            {"key": "rationale", "title": "六（一）1 项目的立项依据", "source": "AI撰写，复用地区基金立项依据逻辑"},
            {"key": "research_content", "title": "六（一）2.1 研究内容", "source": "研究内容原文"},
            {"key": "research_objectives", "title": "六（一）2.2 研究目标", "source": "AI撰写或自动兜底"},
            {"key": "key_questions", "title": "六（一）2.3 拟解决的关键科学问题", "source": "AI撰写或自动兜底"},
            {"key": "research_scheme", "title": "六（一）3.1 实验方法", "source": "AI撰写"},
            {"key": "technical_roadmap", "title": "六（一）3.2 技术路线", "source": "默认留空，供申请人自行绘图"},
            {"key": "key_technologies", "title": "六（一）3.3 关键技术说明", "source": "AI撰写或自动兜底"},
            {"key": "feasibility", "title": "六（一）3.4 可行性分析", "source": "AI撰写或自动兜底"},
            {"key": "innovation", "title": "六（一）4 本项目的特色与创新之处", "source": "AI撰写，内部需拆成“特色之处/创新之处”两部分"},
            {"key": "annual_plan_year1", "title": "六（一）5 年度研究计划 2026", "source": "年度计划拆分"},
            {"key": "annual_plan_year2", "title": "六（一）5 年度研究计划 2027", "source": "年度计划拆分"},
            {"key": "annual_plan_year3", "title": "六（一）5 年度研究计划 2028", "source": "年度计划拆分"},
            {"key": "expected_outcomes", "title": "六（一）6 预期研究结果", "source": "AI撰写或自动兜底"},
            {"key": "work_achievements", "title": "六（二）1 已取得的研究工作成绩", "source": "前期基础自动整合"},
            {"key": "preliminary_work", "title": "六（二）1 与本项目相关的研究工作积累", "source": "前期基础自动整合"},
            {"key": "work_conditions", "title": "六（二）2 工作条件", "source": "自动兜底或 profile 覆盖"},
            {"key": "team_profile", "title": "六（二）3 项目组人员简介", "source": "自动兜底或 profile 覆盖"},
            {"key": "ongoing_projects", "title": "六（二）4 承担科研项目情况", "source": "profile 优先"},
            {"key": "previous_hainan_fund", "title": "六（二）5 完成海南省自然科学基金项目情况", "source": "profile 优先"},
            {"key": "organization_measures", "title": "六（三）1 项目的组织管理措施", "source": "自动兜底或 profile 覆盖"},
            {"key": "responsibility_and_budget", "title": "六（三）2 责任分工和经费分配", "source": "自动兜底或 profile 覆盖"},
            {"key": "site_and_scale", "title": "六（三）3 项目实施地点及规模", "source": "自动兜底或 profile 覆盖"},
            {"key": "budget_explanation", "title": "六（四）经费预算说明", "source": "自动兜底或 profile 覆盖"},
            {"key": "attachment_list", "title": "六（五）其他附件清单", "source": "profile 优先，缺省给出通用清单"},
        ],
        "tables": [
            {"index": 0, "title": "封面信息", "fields": ["项目名称", "申请人", "电话", "依托单位", "单位地址", "邮政编码", "单位电话", "电子邮箱", "申报日期"]},
            {"index": 1, "title": "基本信息表", "fields": ["项目名称", "项目计划总经费", "申请海南省自然科学基金资助经费", "研究期限", "研究属性", "摘要", "关键词", "申请人信息", "依托单位信息", "合作研究单位信息"]},
            {"index": 2, "title": "人员信息表", "fields": ["总人数", "高级", "中级", "初级", "博士", "硕士", "学士", "其他", "项目组主要参与者"]},
            {"index": 3, "title": "项目简介", "fields": ["研究内容", "研究目标", "考核指标"]},
            {"index": 4, "title": "预期成果统计", "fields": ["论文", "SCI", "专利", "人才培养"]},
            {"index": 5, "title": "项目计划进度", "fields": ["起止时间", "主要工作内容"]},
            {"index": 6, "title": "成果目录（论文等）", "fields": ["专著、论文或其他成果标题"]},
            {"index": 7, "title": "成果目录（专利）", "fields": ["专利名称"]},
            {"index": 8, "title": "成果目录（奖励）", "fields": ["成果名称"]},
            {"index": 9, "title": "绩效目标表", "fields": ["产出指标", "成效指标"]},
            {"index": 10, "title": "附件清单固定表", "fields": ["附件类型", "是否必需"]},
        ],
        "required_profile_fields_for_direct_submit": PROVINCIAL_REQUIRED_PROFILE_FIELDS,
    }


def write_provincial_analysis_files(output_dir: str) -> Dict[str, str]:
    analysis = _province_template_analysis()
    json_path = _write_json(os.path.join(output_dir, "province_template_requirements.json"), analysis)

    lines = [f"模板文件: {PROVINCIAL_TEMPLATE_NAME}", "", "一、正文填充区"]
    for item in analysis["paragraph_sections"]:
        lines.append(f"- {item['title']} | key={item['key']} | 来源: {item['source']}")
    lines.append("")
    lines.append("二、表格区")
    for item in analysis["tables"]:
        lines.append(f"- Table {item['index']}: {item['title']} | 字段: {', '.join(item['fields'])}")
    lines.append("")
    lines.append("三、若要达到可直接提交状态，建议至少提供以下 profile 字段")
    for field in analysis["required_profile_fields_for_direct_submit"]:
        lines.append(f"- {field}")

    md_path = _write_text(os.path.join(output_dir, "province_template_requirements.md"), "\n".join(lines))
    return {"json_path": json_path, "md_path": md_path}


def write_provincial_profile_template(output_dir: str, project_title: str) -> str:
    profile = default_provincial_profile()
    profile["project_name"] = project_title
    return _write_json(os.path.join(output_dir, "province_profile_template.json"), profile)


def _get_provincial_review_prompt() -> str:
    """生成省课题全文完成后检查提示词"""
    return """请对以下海南省自然科学基金面上项目申请书全文进行全面审核，逐项检查并直接给出修改后的完整版本。

【一、描述性问题】
1. 前后表述一致性：检查全文中同一概念、同一数据、同一术语是否前后表述一致，有无自相矛盾。
2. 错别字与标点：逐字检查是否有错别字、多字、漏字；中文文本中使用中文标点，英文文本中使用英文标点。
3. 语句通顺性：检查是否存在语病、长句不通、主谓宾不搭配、逻辑连词使用不当等问题。
4. 图表编号：检查全文中图表编号是否连续、正确，正文引用是否与图表编号对应。
5. 概念表达清晰度：检查专业概念是否表述清晰准确，是否存在歧义或模糊表达。
6. 逻辑跳跃：检查段落之间、章节之间是否存在逻辑断层，过渡是否自然。

【二、专业性问题】
1. 专业术语规范：检查各部分的专业术语使用是否准确规范，中英文术语是否对应正确。
2. 研究方法细节：检查实验方法描述是否包含必要的细节（样本量、分组方式、关键参数、检测指标、统计方法等）。
3. 实验技术参数：检查实验技术参数是否合理（如药物剂量、处理时间、培养条件等是否在合理范围内）。
4. 统计学方法：检查统计学方法说明是否规范（是否说明统计软件、检验方法选择依据、P值标准、样本量估算等）。
5. 专业表达准确性：检查是否有外行化的表述或不准确的专业描述。

【三、科学性问题】
1. 方法与结果对应：检查研究方法是否能够支撑预期结果，是否存在方法与目标不匹配的情况。
2. 技术路线逻辑：检查技术路线是否存在逻辑矛盾或循环论证，各步骤之间是否有因果关系。
3. 科研基本规律：检查是否违反科研基本规律（如样本量过小却期望得到显著结论、实验周期不合理等）。
4. 因果关系论证：检查因果关系的论证是否充分，相关性与因果性是否混淆。
5. 研究假设依据：检查研究假设是否有充分的前期数据和文献支撑。

【四、可行性问题】
1. 实施条件：检查研究方案在现有条件下是否可行，是否缺少关键设备或技术条件说明。
2. 时间安排：检查年度研究计划的时间安排是否合理，各阶段工作量是否均衡。
3. 技术难度匹配：检查技术难度是否与团队能力和前期基础匹配。
4. 前期实验支撑：检查前期实验数据是否足以支撑研究假说。
5. 经费预算：检查经费预算是否与研究内容匹配，是否存在明显不合理之处。
6. 风险预案：检查是否对可能遇到的困难和风险有充分的预案说明。

【五、完整性问题】
1. 关键要素：检查是否缺失关键研究要素（如对照组设置、样本量估算、伦理审查等）。
2. 创新点阐述：检查创新点是否阐述充分，是否有实质性创新而非表面创新。
3. 文献综述：检查文献综述是否全面，是否遗漏重要文献或过度依赖少数文献。
4. 目标与内容对应：检查研究目标是否与研究内容一一对应，有无目标过大或内容不足。
5. 技术路线完整性：检查技术路线是否完整，有无遗漏关键步骤。
6. 预期成果描述：检查预期成果描述是否具体、可衡量，而非空泛描述。
7. 伦理审查：检查涉及人体或动物实验时是否有伦理审查说明。

【六、格式与语言规范】
1. 禁止箭头符号（→←↑↓），改为文字表述。
2. 禁止使用双引号引入概念，直接使用术语本身。
3. 禁止"值得注意的是""不难发现""综上所述"等AI腔调套话。
4. 编号格式统一。
5. 消除多余空行，段落间最多保留一个空行。
6. 英文与中文之间不留空格。

【待审核全文】
（请将完整申请书全文粘贴于此）

请逐项核查上述问题，发现问题直接修改，输出修改后的完整版本。如某部分无需修改，保持原文不变。最后附一份简要的修改清单，列出所有修改的位置和修改内容。"""


def generate_provincial_prompts(
    project_title: str,
    hypothesis: str,
    preliminary_work: Union[Dict[str, str], List[str]],
    research_content_text: str,
    output_dir: str = "./output",
) -> Dict[str, Any]:
    os.makedirs(output_dir, exist_ok=True)

    print("\n" + "=" * 60)
    print("Step 1: 生成省课题提示词与模板分析")
    print("=" * 60)

    prep_info = generate_proposal(
        hypothesis=hypothesis,
        preliminary_work=preliminary_work,
        output_dir=os.path.join(output_dir, "province_rationale_prep"),
        project_type=REGIONAL_PROJECT_TYPE,
        rationale_text=None,
    )
    abstract_prompt = _build_abstract_prompt(
        project_title=project_title,
        hypothesis=hypothesis,
        research_content_text=research_content_text,
        preliminary_work=preliminary_work,
    )
    rationale_prompt = get_writing_prompt(
        hypothesis=hypothesis,
        preliminary_work=preliminary_work,
        elements=prep_info["elements"],
        lit_text=prep_info["literature_text"],
        step="complete",
    )
    research_prep_info = generate_research_content_prompts(
        hypothesis=hypothesis,
        research_content_text=research_content_text,
        project_type=PROVINCIAL_PROJECT_TYPE,
        search_literature=True,
    )

    template_analysis = analyze_and_generate_prompt(
        template_path=get_provincial_template_path(),
        hypothesis=hypothesis,
        preliminary_work=preliminary_work,
        lit_text=prep_info.get("literature_text", ""),
        output_dir=os.path.join(output_dir, "province_template_analysis"),
    )
    analysis_files = write_provincial_analysis_files(output_dir)
    profile_template_path = write_provincial_profile_template(output_dir, project_title)

    prompt_lines = [
        "=" * 80,
        "【省课题模式说明】",
        f"项目题目: {project_title}",
        f"模板: {get_provincial_template_path()}",
        "",
        "本模式默认复用立项依据文献处理逻辑，并按海南省自然科学基金面上项目模板装配全文。",
        "请优先完成以下科学正文：",
        "1. 立项依据",
        "2. 2.2 研究目标",
        "3. 2.3 拟解决的关键科学问题",
        "4. 3.1 实验方法",
        "5. 3.2 技术路线（本技能默认留空，供申请人自行绘图）",
        "6. 3.3 关键技术说明",
        "7. 3.4 可行性分析",
        "8. 4 本项目的特色与创新之处（需拆分为特色之处与创新之处）",
        "9. 5 年度研究计划",
        "10. 6 预期研究结果",
        "",
        "前期基础区默认按用户提供内容原样整理编号，不再做摘要式压缩；其余摘要、关键词、项目简介、组织实施、预算说明等版块可由技能自动兜底；若提供 province_profile_template.json 中的行政信息，则可进一步接近直接提交版。",
        "",
        "=" * 80,
        "【项目摘要提示词】",
        "",
        "请根据以下提示词生成项目摘要（400字符以内），完成后将摘要文本填入省课题模板基本信息表中的摘要栏。",
        "",
        abstract_prompt,
        "",
        "=" * 80,
        "【立项依据提示词】",
        rationale_prompt,
        "",
        "=" * 80,
        "【研究方案提示词】",
        research_prep_info["scheme_prompt"],
        "",
        "=" * 80,
        "【研究目标提示词】",
        research_prep_info.get("research_objectives_prompt", ""),
        "",
        "=" * 80,
        "【关键科学问题提示词】",
        research_prep_info.get("key_questions_prompt", ""),
        "",
        "=" * 80,
        "【技术路线提示词】",
        research_prep_info.get("technical_roadmap_prompt", ""),
        "",
        "=" * 80,
        "【关键技术说明提示词】",
        research_prep_info.get("key_technologies_prompt", ""),
        "",
        "=" * 80,
        "【可行性分析提示词】",
        research_prep_info.get("feasibility_prompt", ""),
        "",
        "=" * 80,
        "【特色与创新提示词】",
        research_prep_info["innovation_prompt"],
        "",
        "=" * 80,
        "【年度计划提示词】",
        research_prep_info["annual_plan_prompt"],
        "",
        "=" * 80,
        "【预期研究结果提示词】",
        research_prep_info.get("expected_outcomes_prompt", ""),
        "",
        "=" * 80,
        "【模板字段通用提示词】",
        template_analysis["writing_prompt"],
        "",
        "=" * 80,
        "【全文完成后检查提示词（所有部分撰写完毕后使用）】",
        "=" * 80,
        _get_provincial_review_prompt(),
    ]
    prompts_txt = _write_text(os.path.join(output_dir, "step1_provincial_prompts.txt"), "\n".join(prompt_lines))

    return {
        "project_title": project_title,
        "template_path": get_provincial_template_path(),
        "prompts_txt": prompts_txt,
        "rationale_prompt": rationale_prompt,
        "research_prep_info": research_prep_info,
        "prep_info": prep_info,
        "template_analysis_dir": os.path.join(output_dir, "province_template_analysis"),
        "template_requirements_json": analysis_files["json_path"],
        "template_requirements_md": analysis_files["md_path"],
        "profile_template_path": profile_template_path,
        "abstract_prompt": abstract_prompt,
    }


def _missing_profile_fields(profile: Dict[str, Any]) -> List[str]:
    missing = []
    for field in PROVINCIAL_REQUIRED_PROFILE_FIELDS:
        value = profile.get(field)
        if value in (None, "", [], {}):
            missing.append(field)
    return missing


def _set_cell_text(cell, text: str) -> None:
    cell.text = ""
    paragraph = cell.paragraphs[0]
    run = paragraph.add_run(text)
    run.font.name = "宋体"
    run.font.size = Pt(10.5)
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    run._element.rPr.rFonts.set(qn("w:ascii"), "Times New Roman")
    run._element.rPr.rFonts.set(qn("w:hAnsi"), "Times New Roman")


def _safe_set_cell(cell, value: Any) -> None:
    if value is None:
        return
    text = str(value).strip()
    if not text:
        return
    _set_cell_text(cell, text)


def _fill_cover_table(doc: Document, profile: Dict[str, Any]) -> None:
    table = doc.tables[0]
    _safe_set_cell(table.cell(0, 1), profile.get("project_name"))
    _safe_set_cell(table.cell(1, 1), profile.get("applicant_name"))
    _safe_set_cell(table.cell(1, 3), profile.get("applicant_phone"))
    _safe_set_cell(table.cell(2, 1), profile.get("host_institution"))
    _safe_set_cell(table.cell(3, 1), profile.get("unit_address"))
    _safe_set_cell(table.cell(4, 1), profile.get("postal_code"))
    _safe_set_cell(table.cell(4, 3), profile.get("unit_phone"))
    _safe_set_cell(table.cell(5, 1), profile.get("applicant_email"))
    _safe_set_cell(table.cell(6, 1), profile.get("apply_date"))


def _fill_basic_info_table(doc: Document, profile: Dict[str, Any], summary: Dict[str, Any]) -> None:
    table = doc.tables[1]
    mapping = {
        (0, 3): profile.get("project_name"),
        (1, 3): profile.get("total_funding") or "待补充",
        (1, 7): profile.get("requested_funding") or "待补充",
        (2, 3): profile.get("research_period"),
        (2, 7): profile.get("research_attribute"),
        (3, 2): profile.get("applicant_name"),
        (3, 5): profile.get("applicant_gender"),
        (3, 7): profile.get("applicant_birthdate"),
        (4, 2): profile.get("applicant_ethnicity"),
        (4, 5): profile.get("applicant_id_type"),
        (4, 7): profile.get("applicant_id_number"),
        (5, 2): profile.get("applicant_title"),
        (5, 5): profile.get("applicant_position"),
        (5, 7): profile.get("applicant_major"),
        (6, 2): profile.get("applicant_education"),
        (6, 5): profile.get("applicant_degree"),
        (6, 7): profile.get("applicant_specialty"),
        (7, 2): profile.get("applicant_phone"),
        (7, 5): profile.get("applicant_phone"),
        (7, 7): profile.get("applicant_email"),
        (8, 2): profile.get("applicant_fax"),
        (8, 7): profile.get("work_months_per_year"),
        (9, 2): profile.get("research_field"),
        (10, 2): profile.get("communication_address"),
        (10, 7): profile.get("postal_code"),
        (11, 2): profile.get("work_unit"),
        (13, 2): profile.get("host_institution"),
        (14, 2): profile.get("unit_address"),
        (14, 7): profile.get("postal_code"),
        (15, 2): profile.get("unit_contact"),
        (15, 7): profile.get("unit_email"),
        (16, 2): profile.get("unit_contact_phone"),
        (16, 7): profile.get("unit_contact_mobile"),
        (17, 2): profile.get("unit_type"),
    }
    for (row, col), value in mapping.items():
        _safe_set_cell(table.cell(row, col), value)

    cooperative_units = profile.get("cooperative_units") or []
    if cooperative_units:
        names = "；".join(unit.get("name", "") for unit in cooperative_units if unit.get("name"))
        _safe_set_cell(table.cell(18, 1), names)

    _safe_set_cell(table.cell(19, 1), profile.get("abstract") or summary["abstract"])
    _safe_set_cell(table.cell(20, 2), "；".join(profile.get("keywords") or summary["keywords"]))


def _fill_team_table(doc: Document, profile: Dict[str, Any]) -> None:
    table = doc.tables[2]
    members = profile.get("team_members") or []
    headcount = len(members) + (1 if profile.get("applicant_name") else 0)
    counts = {
        "总人数": str(headcount) if headcount else "",
        "高级": str(sum(1 for m in members if "高级" in m.get("title", ""))),
        "中级": str(sum(1 for m in members if "中级" in m.get("title", ""))),
        "初级": str(sum(1 for m in members if "初级" in m.get("title", ""))),
        "博士": str(sum(1 for m in members if "博士" in m.get("degree", ""))),
        "硕士": str(sum(1 for m in members if "硕士" in m.get("degree", ""))),
        "学士": str(sum(1 for m in members if "学士" in m.get("degree", ""))),
        "其他": "",
    }
    top_cells = {
        (1, 1): counts["总人数"],
        (1, 3): counts["高级"],
        (1, 5): counts["中级"],
        (1, 8): counts["初级"],
        (1, 10): counts["博士"],
        (1, 12): counts["硕士"],
        (1, 15): counts["学士"],
        (1, 17): counts["其他"],
    }
    for (row, col), value in top_cells.items():
        _safe_set_cell(table.cell(row, col), value)

    roster = []
    if profile.get("applicant_name"):
        roster.append(
            {
                "name": profile.get("applicant_name"),
                "id_number": profile.get("applicant_id_number", ""),
                "age": profile.get("applicant_age", ""),
                "gender": profile.get("applicant_gender", ""),
                "title": profile.get("applicant_title", ""),
                "degree": profile.get("applicant_degree", ""),
                "specialty": profile.get("applicant_specialty", ""),
                "unit_name": profile.get("host_institution", ""),
                "phone": profile.get("applicant_phone", ""),
                "email": profile.get("applicant_email", ""),
                "role": "项目负责人",
                "months": profile.get("work_months_per_year", ""),
            }
        )
    roster.extend(members[:10 - len(roster)])

    for idx, member in enumerate(roster, start=0):
        row = 4 + idx
        _safe_set_cell(table.cell(row, 1), member.get("name", ""))
        _safe_set_cell(table.cell(row, 3), member.get("id_number", ""))
        _safe_set_cell(table.cell(row, 5), member.get("age", ""))
        _safe_set_cell(table.cell(row, 6), member.get("gender", ""))
        _safe_set_cell(table.cell(row, 8), member.get("title", ""))
        _safe_set_cell(table.cell(row, 10), member.get("degree", ""))
        _safe_set_cell(table.cell(row, 11), member.get("specialty", ""))
        _safe_set_cell(table.cell(row, 12), member.get("unit_name", ""))
        _safe_set_cell(table.cell(row, 13), member.get("phone", ""))
        _safe_set_cell(table.cell(row, 15), member.get("email", ""))
        _safe_set_cell(table.cell(row, 16), member.get("role", ""))
        _safe_set_cell(table.cell(row, 18), member.get("months", ""))


def _fill_summary_tables(
    doc: Document,
    summary: Dict[str, Any],
    annual_plans: Tuple[str, str, str],
    performance_rows: Dict[str, str],
) -> None:
    intro_table = doc.tables[3]
    _safe_set_cell(intro_table.cell(1, 0), summary["summary_research_content"])
    _safe_set_cell(intro_table.cell(3, 0), summary["summary_goals"])
    _safe_set_cell(intro_table.cell(5, 0), summary["summary_indicators"])

    stats = summary["statistics"]
    stats_table = doc.tables[4]
    value_cells = {
        (2, 0): stats["books"],
        (2, 1): stats["papers"],
        (2, 2): stats["domestic_core"],
        (2, 4): stats["overseas"],
        (2, 5): stats["sci"],
        (2, 7): stats["ei"],
        (2, 9): stats["istp"],
        (5, 0): stats["patents"],
        (5, 2): stats["invention_patents"],
        (5, 6): stats["utility_patents"],
        (8, 0): stats["talents"],
        (8, 2): stats["postdocs"],
        (8, 4): stats["phd_students"],
        (8, 6): stats["masters"],
    }
    for (row, col), value in value_cells.items():
        _safe_set_cell(stats_table.cell(row, col), value)

    schedule_table = doc.tables[5]
    _y0 = datetime.now().year + 1
    periods = [
        f"{_y0}年1月-{_y0}年12月",
        f"{_y0+1}年1月-{_y0+1}年12月",
        f"{_y0+2}年1月-{_y0+2}年12月",
    ]
    for idx, period in enumerate(periods, start=1):
        _safe_set_cell(schedule_table.cell(idx, 0), period)
        _safe_set_cell(schedule_table.cell(idx, 1), annual_plans[idx - 1])

    perf_table = doc.tables[9]
    _safe_set_cell(perf_table.cell(2, 1), performance_rows["output_indicator"])
    _safe_set_cell(perf_table.cell(2, 2), performance_rows["output_target"])
    _safe_set_cell(perf_table.cell(3, 1), performance_rows["effect_indicator"])
    _safe_set_cell(perf_table.cell(3, 2), performance_rows["effect_target"])


def _fill_achievement_tables(doc: Document, profile: Dict[str, Any]) -> None:
    catalogs = profile.get("achievement_catalogs") or {}

    papers = catalogs.get("papers") or []
    table = doc.tables[6]
    for idx, item in enumerate(papers[:9], start=1):
        row = idx
        _safe_set_cell(table.cell(row, 1), item.get("title", ""))
        _safe_set_cell(table.cell(row, 2), item.get("authors", ""))
        _safe_set_cell(table.cell(row, 3), item.get("rank", ""))
        _safe_set_cell(table.cell(row, 4), item.get("year", ""))
        _safe_set_cell(table.cell(row, 5), item.get("index_type", ""))
        _safe_set_cell(table.cell(row, 6), item.get("citations", ""))
        _safe_set_cell(table.cell(row, 7), item.get("remark", ""))

    patents = catalogs.get("patents") or []
    table = doc.tables[7]
    for idx, item in enumerate(patents[:8], start=1):
        row = idx
        _safe_set_cell(table.cell(row, 1), item.get("name", ""))
        _safe_set_cell(table.cell(row, 2), item.get("authors", ""))
        _safe_set_cell(table.cell(row, 3), item.get("rank", ""))
        _safe_set_cell(table.cell(row, 4), item.get("type", ""))
        _safe_set_cell(table.cell(row, 5), item.get("year", ""))
        _safe_set_cell(table.cell(row, 6), item.get("remark", ""))

    awards = catalogs.get("awards") or []
    table = doc.tables[8]
    for idx, item in enumerate(awards[:6], start=1):
        row = idx
        _safe_set_cell(table.cell(row, 1), item.get("name", ""))
        _safe_set_cell(table.cell(row, 2), item.get("authors", ""))
        _safe_set_cell(table.cell(row, 3), item.get("rank", ""))
        _safe_set_cell(table.cell(row, 4), item.get("year", ""))
        _safe_set_cell(table.cell(row, 5), item.get("category", ""))
        _safe_set_cell(table.cell(row, 6), item.get("remark", ""))


def _build_performance_rows(summary: Dict[str, Any], project_title: str) -> Dict[str, str]:
    stats = summary["statistics"]
    return {
        "output_indicator": f"围绕“{project_title}”完成预定研究任务，形成论文、专利和人才培养等产出。",
        "output_target": f"完成SCI论文{stats['sci']}篇左右，申请专利{stats['patents']}项左右，培养研究生{stats['talents']}人左右。",
        "effect_indicator": "形成可验证的机制证据链，并为后续高水平项目申报或临床转化提供基础。",
        "effect_target": "项目实施后可提升相关方向研究基础，支撑后续成果产出、平台建设和学术影响力提升。",
    }


def _build_provincial_sections(
    project_title: str,
    hypothesis: str,
    preliminary_work: Union[Dict[str, str], List[str]],
    research_content_text: str,
    rationale_full_text: str,
    research_scheme_text: str,
    innovation_text: str,
    annual_plan_text: str,
    profile: Dict[str, Any],
    research_objectives_text: Optional[str],
    key_questions_text: Optional[str],
    technical_roadmap_text: Optional[str],
    key_technologies_text: Optional[str],
    feasibility_text: Optional[str],
    expected_outcomes_text: Optional[str],
) -> Tuple[Dict[str, str], Dict[str, Any]]:
    summary = _build_project_summary_fields(
        project_title=project_title,
        hypothesis=hypothesis,
        research_content_text=research_content_text,
        research_objectives_text=research_objectives_text,
        expected_outcomes_text=expected_outcomes_text,
        preliminary_work=preliminary_work,
    )
    if not profile.get("abstract"):
        profile["abstract"] = summary["abstract"]
    if not profile.get("keywords"):
        profile["keywords"] = summary["keywords"]

    prelim_formatted, _ = format_preliminary_work(preliminary_work)
    annual_plan_year1, annual_plan_year2, annual_plan_year3 = _split_annual_plan_years(annual_plan_text)
    normalized_innovation = _normalize_innovation_text(innovation_text)

    # 研究方案等非立项依据部分：[PMID:xxx] 或 PMID: xxx -> 参考文献：PMID
    import re as _re
    research_scheme_text = _re.sub(r"\[PMID:\s*(\d+)\]", "参考文献：\1", research_scheme_text)
    research_scheme_text = _re.sub(r"PMID:\s*(\d+)", "参考文献：\1", research_scheme_text)
    key_technologies_text = _re.sub(r"\[PMID:\s*(\d+)\]", "参考文献：\1", key_technologies_text)
    key_technologies_text = _re.sub(r"PMID:\s*(\d+)", "参考文献：\1", key_technologies_text)
    feasibility_text = _re.sub(r"\[PMID:\s*(\d+)\]", "参考文献：\1", feasibility_text)
    feasibility_text = _re.sub(r"PMID:\s*(\d+)", "参考文献：\1", feasibility_text)
    innovation_text = _re.sub(r"\[PMID:\s*(\d+)\]", "参考文献：\1", innovation_text)
    innovation_text = _re.sub(r"PMID:\s*(\d+)", "参考文献：\1", innovation_text)
    research_content_text = _re.sub(r"\[PMID:\s*(\d+)\]", "参考文献：\1", research_content_text)
    research_content_text = _re.sub(r"PMID:\s*(\d+)", "参考文献：\1", research_content_text)
    # 同步更新 normalized_innovation
    normalized_innovation = _normalize_innovation_text(innovation_text)
    normalized_innovation = _normalize_innovation_text(innovation_text)

    sections = {
        "rationale": rationale_full_text.strip(),
        "research_content": research_content_text.strip(),
        "research_objectives": (research_objectives_text or _fallback_research_objectives(project_title, hypothesis)).strip(),
        "key_questions": (key_questions_text or _fallback_key_questions(hypothesis)).strip(),
        "research_scheme": research_scheme_text.strip(),
        "technical_roadmap": (technical_roadmap_text.strip() if technical_roadmap_text else _fallback_technical_roadmap(research_content_text)),
        "key_technologies": (key_technologies_text or _fallback_key_technologies(research_content_text)).strip(),
        "feasibility": (feasibility_text or _fallback_work_conditions(research_content_text)).strip(),
        "innovation": normalized_innovation.strip(),
        "annual_plan_year1": annual_plan_year1.strip(),
        "annual_plan_year2": annual_plan_year2.strip(),
        "annual_plan_year3": annual_plan_year3.strip(),
        "expected_outcomes": (expected_outcomes_text or _fallback_expected_outcomes(project_title)).strip(),
        "work_achievements": prelim_formatted.strip(),
        "preliminary_work": prelim_formatted.strip(),
        "work_conditions": (profile.get("work_conditions") or _fallback_work_conditions(research_content_text)).strip(),
        "team_profile": (profile.get("team_overview") or _fallback_team_profile(profile, hypothesis)).strip(),
        "ongoing_projects": (profile.get("ongoing_projects") or "待根据申请人及项目组在研项目情况据实补充。").strip(),
        "previous_hainan_fund": (profile.get("previous_hainan_fund") or "如无前一项已结题海南省自然科学基金项目，请填写“无”；如有，请据实补充项目完成情况、后续进展及与本项目关系。").strip(),
        "organization_measures": (profile.get("organization_measures") or _fallback_org_measures()).strip(),
        "responsibility_and_budget": (profile.get("responsibility_and_budget") or _fallback_responsibility_and_budget(profile)).strip(),
        "site_and_scale": (profile.get("site_and_scale") or _fallback_site_and_scale(profile)).strip(),
        "budget_explanation": (profile.get("budget_explanation") or _fallback_budget_explanation(profile)).strip(),
        "attachment_list": _fallback_attachment_list(profile).strip(),
    }
    # 去除与模板标题重复的内容标题
    title_patterns = {
        "research_objectives": [r"^2\.2\s*研究目标"],
        "key_questions": [r"^2\.3\s*(拟解决\s*的\s*)?关键科学问题"],
        "research_scheme": [r"^3\.1\s*(研究方案|实验方法)"],
        "key_technologies": [r"^3\.3\s*关键技术说明"],
        "feasibility": [r"^3\.4\s*可行性分析"],
        "innovation": [r"^4[\.\s].*特色.*创新"],
    }
    for key, patterns in title_patterns.items():
        if key in sections and isinstance(sections[key], str):
            lines = sections[key].split('\n')
            if lines:
                first_line = lines[0].strip()
                for pat in patterns:
                    if re.match(pat, first_line):
                        sections[key] = '\n'.join(lines[1:]).strip()
                        break

    # 消除所有section中的多余空行
    for key in sections:
        if isinstance(sections[key], str):
            sections[key] = sections[key].replace('\r\n', '\n')
            sections[key] = re.sub(r'\n{3,}', '\n\n', sections[key])
            # 清理**加粗标记
            sections[key] = re.sub(r'\*\*([^*\n]+?)\*\*', r'\1', sections[key])
            sections[key] = sections[key].strip()
    return sections, summary


def generate_provincial_final_doc(
    project_title: str,
    hypothesis: str,
    preliminary_work: Union[Dict[str, str], List[str]],
    research_content_text: str,
    rationale_text: str,
    research_scheme_text: str,
    innovation_text: str,
    annual_plan_text: str,
    output_dir: str = "./output",
    province_profile: Optional[Dict[str, Any]] = None,
    prep_info: Optional[Dict[str, Any]] = None,
    research_prep_info: Optional[Dict[str, Any]] = None,
    research_objectives_text: Optional[str] = None,
    key_questions_text: Optional[str] = None,
    technical_roadmap_text: Optional[str] = None,
    key_technologies_text: Optional[str] = None,
    feasibility_text: Optional[str] = None,
    expected_outcomes_text: Optional[str] = None,
) -> str:
    os.makedirs(output_dir, exist_ok=True)
    bridge_dir = os.path.join(output_dir, "province_bridge")
    os.makedirs(bridge_dir, exist_ok=True)

    profile = _normalize_profile(province_profile, project_title)
    if prep_info is None:
        prep_info = generate_proposal(
            hypothesis=hypothesis,
            preliminary_work=preliminary_work,
            output_dir=os.path.join(bridge_dir, "prep"),
            project_type=REGIONAL_PROJECT_TYPE,
            rationale_text=None,
        )
    if research_prep_info is None:
        research_prep_info = generate_research_content_prompts(
            hypothesis=hypothesis,
            research_content_text=research_content_text,
            project_type=PROVINCIAL_PROJECT_TYPE,
            search_literature=True,
        )

    rationale_tmp_dir = os.path.join(bridge_dir, "rationale_tmp")
    generate_proposal(
        hypothesis=hypothesis,
        preliminary_work=preliminary_work,
        output_dir=rationale_tmp_dir,
        project_type=REGIONAL_PROJECT_TYPE,
        rationale_text=rationale_text,
    )
    rationale_txt_path = os.path.join(rationale_tmp_dir, "立项依据.txt")
    with open(rationale_txt_path, "r", encoding="utf-8") as f:
        rationale_full_text = f.read().strip()

    region_tmp_doc = os.path.join(bridge_dir, "region_research.docx")
    process_and_write_research_content(
        template_path=get_regional_template_path(),
        project_type=REGIONAL_PROJECT_TYPE,
        research_content_text=research_content_text,
        research_scheme_text=research_scheme_text,
        innovation_text=innovation_text,
        annual_plan_text=annual_plan_text,
        pmid_to_lit=research_prep_info.get("pmid_to_lit", {}),
        output_path=region_tmp_doc,
        rationale_docx_path=None,
        research_objectives_text=research_objectives_text,
        key_questions_text=key_questions_text,
        technical_roadmap_text=technical_roadmap_text,
        key_technologies_text=key_technologies_text,
        feasibility_text=feasibility_text,
        expected_outcomes_text=expected_outcomes_text,
    )

    # 处理所有文本中的PMID引用（研究内容、实验方法等）
    def _replace_pmids_in_text(text: str, pmid_cache: dict) -> str:
        """将文本中的[PMID:xxx]替换为【作者等年份】格式"""
        if '[PMID:' not in text:
            return text
        from pubmed_api import fetch_details
        import re as _re
        pmids = list(set(_re.findall(r'\[PMID:(\d+)\]', text)))
        new_pmids = [p for p in pmids if p not in pmid_cache]
        if new_pmids:
            try:
                lits = fetch_details(new_pmids)
                for lit in (lits or []):
                    if lit and hasattr(lit, 'pmid') and lit.pmid:
                        pmid_cache[str(lit.pmid)] = lit
            except:
                pass
        for pmid in pmids:
            lit = pmid_cache.get(pmid)
            if lit and hasattr(lit, 'to_citation'):
                citation = lit.to_citation()
                text = text.replace(f"[PMID:{pmid}]", citation)
        return text

    pmid_cache = {}
    research_content_text = _replace_pmids_in_text(research_content_text, pmid_cache)
    research_scheme_text = _replace_pmids_in_text(research_scheme_text, pmid_cache)
    key_technologies_text = _replace_pmids_in_text(key_technologies_text, pmid_cache)
    feasibility_text = _replace_pmids_in_text(feasibility_text, pmid_cache)
    innovation_text = _replace_pmids_in_text(innovation_text, pmid_cache)

    sections, summary = _build_provincial_sections(
        project_title=project_title,
        hypothesis=hypothesis,
        preliminary_work=preliminary_work,
        research_content_text=research_content_text,
        rationale_full_text=rationale_full_text,
        research_scheme_text=research_scheme_text,
        innovation_text=innovation_text,
        annual_plan_text=annual_plan_text,
        profile=profile,
        research_objectives_text=research_objectives_text,
        key_questions_text=key_questions_text,
        technical_roadmap_text=technical_roadmap_text,
        key_technologies_text=key_technologies_text,
        feasibility_text=feasibility_text,
        expected_outcomes_text=expected_outcomes_text,
    )
    performance_rows = _build_performance_rows(summary, project_title)
    annual_plans = (sections["annual_plan_year1"], sections["annual_plan_year2"], sections["annual_plan_year3"])

    output_docx = os.path.join(output_dir, f"申请书_{PROVINCIAL_PROJECT_TYPE}项目.docx")
    fill_template_inplace(
        template_path=get_provincial_template_path(),
        sections=sections,
        output_path=output_docx,
        project_type=PROVINCIAL_PROJECT_TYPE,
    )

    doc = Document(output_docx)
    _fill_cover_table(doc, profile)
    _fill_basic_info_table(doc, profile, summary)
    _fill_team_table(doc, profile)
    _fill_summary_tables(doc, summary, annual_plans, performance_rows)
    _fill_achievement_tables(doc, profile)
    doc.save(output_docx)

    verify = verify_fill_result(output_docx, PROVINCIAL_PROJECT_TYPE)
    verify_path = _write_json(os.path.join(output_dir, "province_fill_verify.json"), verify)

    missing = _missing_profile_fields(profile)
    missing_lines = ["以下字段缺失时，技能会使用空白或兜底文本，因此文档更接近“可编辑提交版”而非最终完全提交版："]
    if missing:
        missing_lines.extend(f"- {field}" for field in missing)
    else:
        missing_lines.append("- 无")
    missing_report_path = _write_text(os.path.join(output_dir, "province_missing_fields.txt"), "\n".join(missing_lines))

    profile_dump_path = _write_json(os.path.join(output_dir, "province_profile_used.json"), profile)
    summary_dump_path = _write_json(
        os.path.join(output_dir, "province_auto_generated_summary.json"),
        {"project_summary": summary, "performance_rows": performance_rows, "annual_plan_years": annual_plans},
    )

    # 生成Excel参考文献列表（基于已有的TXT文件）
    refs_xlsx_path = os.path.join(output_dir, "references_with_pmid.xlsx")
    try:
        import openpyxl
        from openpyxl.styles import Font, Alignment, Border, Side
        refs_txt_path = os.path.join(rationale_tmp_dir, "references_with_pmid.txt")
        if os.path.exists(refs_txt_path):
            # 读取TXT解析文献信息生成Excel
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "参考文献列表"
            headers = ["序号", "PMID", "完整引用"]
            for col, h in enumerate(headers, 1):
                ws.cell(row=1, column=col, value=h).font = Font(bold=True)
            with open(refs_txt_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            row_idx = 2
            for line in lines:
                line = line.strip()
                if not line or line.startswith('=') or line.startswith('参考文献') or line.startswith('共'):
                    continue
                if line.startswith('['):
                    ws.cell(row=row_idx, column=1, value=row_idx - 1)
                    # 提取PMID
                    pmid_match = re.search(r'PMID:\s*(\d+)', line)
                    ws.cell(row=row_idx, column=2, value=pmid_match.group(1) if pmid_match else "")
                    ws.cell(row=row_idx, column=3, value=line)
                    row_idx += 1
            for i, w in enumerate([6, 12, 80], 1):
                ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w
            wb.save(refs_xlsx_path)
            print(f"  ✅ 参考文献Excel已生成")
    except ImportError:
        print("  openpyxl未安装，跳过Excel生成")

    zip_path = os.path.join(output_dir, f"申请书_{PROVINCIAL_PROJECT_TYPE}项目.zip")
    files_to_zip = [
        (output_docx, os.path.basename(output_docx)),
        (rationale_txt_path, "立项依据.txt"),
        (os.path.join(rationale_tmp_dir, "references.nbib"), "立项依据_references.nbib"),
        (os.path.join(rationale_tmp_dir, "references_with_pmid.txt"), "立项依据_参考文献含PMID.txt"),
        (refs_xlsx_path, "references_with_pmid.xlsx"),
        (verify_path, os.path.basename(verify_path)),
        (missing_report_path, os.path.basename(missing_report_path)),
        (profile_dump_path, os.path.basename(profile_dump_path)),
        (summary_dump_path, os.path.basename(summary_dump_path)),
    ]
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for src_path, arc_name in files_to_zip:
            if os.path.exists(src_path):
                zf.write(src_path, arc_name)

    print(f"\n✅ 省课题申请书已生成: {zip_path}")
    return zip_path
