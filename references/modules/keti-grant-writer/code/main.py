#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
国家自然科学基金申请书全文生成 - 主入口 v14

功能：
    输入：研究假说 + 前期基础 + 研究内容 + Biomni撰写的各部分文本
    输出：单一完整申请书docx（立项依据 + 研究内容合并为一个文件）

使用方式（Biomni直接撰写模式）：
    Step 1: 运行 step1_search_and_get_prompts() 获取提示词和文献库
    Step 2: Biomni根据提示词直接撰写各部分内容（无需调用外部LLM API）
    Step 3: 运行 step3_generate_final_doc() 生成最终文档

v14变更（在v13基础上）：
    - 核心重构：模板填写方式从"创建新文档+逐段复制"改为"原位填写"
    - 新增 template_filler.py：原位填写引擎，100%保留模板原有文字与格式
    - insert_content_to_template() 和 insert_research_content_to_template()
      均改为调用 fill_template_inplace()，不再创建新文档
    - 严格遵守"不能改变模版的任何文字与格式，只在模版中进行填写"原则
    - 支持2026年新版模板（0314版）

v13变更（在v12基础上）：
    - 新增 custom_template 模式：兼容用户提供的任意申请书模板（如梧州市课题可行性报告）
    - 新增 step1_custom_template()：分析自定义模板，生成对应写作提示词
    - 新增 step3_custom_template()：将AI生成内容填入自定义模板
    - 参考文献严格核对PubMed真实存在性（validate_citations_against_pubmed）
    - 输出TXT（含PMID，方便对应参考文献）和完整NBIB文件
    - NBIB文件完整性检查（作者、题目、杂志名、刊期、页码、DOI）
    - 国自然模式保持原有功能（明确说明国自然时调用）

v9变更（在v8基础上）：
    - 地区项目新增7个部分的提示词生成：
        2.2 研究目标、2.3 关键科学问题、3.1 研究方案（原2.2）、
        3.2 技术路线、3.3 关键技术说明、3.4 可行性分析、5.2 预期研究成果
    - step1 返回地区项目的9个提示词（面上/青年保持4个）
    - step3 接受地区项目的7个新增参数
    - 面上/青年项目保持v7完全兼容
"""

import argparse
import os
import sys
import json
import zipfile
from typing import Dict, List, Optional, Union

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from grant_writer import (
    generate_proposal,
    get_writing_prompt,
    format_preliminary_work,
    extract_elements,
    search_and_prepare_literature,
    process_citations_by_pmid,
    generate_reference_list,
    insert_content_to_template,
    get_template_path,
    validate_inputs,
    get_missing_inputs,
)
from research_content_writer import (
    generate_research_content_prompts,
    process_and_write_research_content,
    get_research_content_integration_prompt,
)
from config import PROJECT_TYPES
from template_analyzer import analyze_and_generate_prompt
from provincial_writer import generate_provincial_final_doc, generate_provincial_prompts


# ============================================================================
# 路径辅助
# ============================================================================

def get_skill_root() -> str:
    """获取skill根目录"""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_template_path_v9(project_type: str) -> str:
    """获取模板文件路径"""
    root = get_skill_root()
    config = PROJECT_TYPES[project_type]
    return os.path.join(root, "templates", config["template"])


# ============================================================================
# Step 1: 搜索文献，生成所有提示词
# ============================================================================

def step1_search_and_get_prompts(
    hypothesis: str,
    preliminary_work: Union[Dict[str, str], List[str]],
    research_content_text: str,
    project_type: str = "地区",
    output_dir: str = "./output"
) -> Dict:
    """
    Step 1: 搜索文献，生成立项依据和研究内容的写作提示词

    参数：
        hypothesis: 研究假说
        preliminary_work: 前期研究基础（字典格式，带编号）
        research_content_text: 研究内容原文（2.1部分）
        project_type: 项目类型（面上/青年/地区）
        output_dir: 输出目录

    返回（地区项目）：
        {
            "rationale_prompt": 立项依据写作提示词,
            "scheme_prompt": 研究方案提示词（3.1）,
            "innovation_prompt": 特色与创新点提示词（4.）,
            "annual_plan_prompt": 年度研究计划提示词（5.1）,
            "research_objectives_prompt": 研究目标提示词（2.2）,  # v9新增
            "key_questions_prompt": 关键科学问题提示词（2.3）,    # v9新增
            "technical_roadmap_prompt": 技术路线提示词（3.2）,    # v9新增
            "key_technologies_prompt": 关键技术说明提示词（3.3）, # v9新增
            "feasibility_prompt": 可行性分析提示词（3.4）,        # v9新增
            "expected_outcomes_prompt": 预期研究成果提示词（5.2）,# v9新增
            "prep_info": 立项依据准备信息（含文献映射）,
            "research_prep_info": 研究内容准备信息（含文献映射）,
        }

    返回（面上/青年项目）：
        {
            "rationale_prompt": 立项依据写作提示词,
            "scheme_prompt": 研究方案提示词（2.2）,
            "innovation_prompt": 特色与创新点提示词（2.3）,
            "annual_plan_prompt": 年度研究计划提示词（2.4）,
            "prep_info": 立项依据准备信息,
            "research_prep_info": 研究内容准备信息,
        }
    """
    os.makedirs(output_dir, exist_ok=True)

    missing = get_missing_inputs(project_type, hypothesis, preliminary_work)
    if missing:
        raise ValueError(f"缺少必要输入: {', '.join(missing)}")

    print(f"\n{'='*60}")
    print(f"Step 1: 搜索文献并生成提示词 (v9)")
    print(f"项目类型: {project_type}")
    print(f"{'='*60}")

    # ---- 立项依据文献检索 ----
    print("\n[1/2] 检索立项依据相关文献...")
    prep_info = generate_proposal(
        hypothesis=hypothesis,
        preliminary_work=preliminary_work,
        output_dir=output_dir,
        project_type=project_type,
        rationale_text=None
    )

    rationale_prompt = get_writing_prompt(
        hypothesis=hypothesis,
        preliminary_work=preliminary_work,
        elements=prep_info["elements"],
        lit_text=prep_info["literature_text"],
        step="complete"
    )

    # ---- 研究内容文献检索 ----
    print("\n[2/2] 检索研究内容相关文献...")
    research_prep_info = generate_research_content_prompts(
        hypothesis=hypothesis,
        research_content_text=research_content_text,
        project_type=project_type,
        search_literature=True
    )

    # ---- 保存提示词到文件 ----
    prompts_output = {
        "rationale_prompt": rationale_prompt,
        "scheme_prompt": research_prep_info["scheme_prompt"],
        "innovation_prompt": research_prep_info["innovation_prompt"],
        "annual_plan_prompt": research_prep_info["annual_plan_prompt"],
    }

    # v9：地区项目额外提示词
    if project_type == "地区":
        prompts_output.update({
            "research_objectives_prompt": research_prep_info.get("research_objectives_prompt", ""),
            "key_questions_prompt": research_prep_info.get("key_questions_prompt", ""),
            "technical_roadmap_prompt": research_prep_info.get("technical_roadmap_prompt", ""),
            "key_technologies_prompt": research_prep_info.get("key_technologies_prompt", ""),
            "feasibility_prompt": research_prep_info.get("feasibility_prompt", ""),
            "expected_outcomes_prompt": research_prep_info.get("expected_outcomes_prompt", ""),
        })

    prompts_file = os.path.join(output_dir, "step1_prompts.json")
    with open(prompts_file, 'w', encoding='utf-8') as f:
        json.dump(prompts_output, f, ensure_ascii=False, indent=2)

    # 保存为txt格式（更易阅读）
    prompts_txt = os.path.join(output_dir, "step1_prompts.txt")
    with open(prompts_txt, 'w', encoding='utf-8') as f:
        f.write("=" * 80 + "\n")
        f.write("【立项依据写作提示词】\n")
        f.write("=" * 80 + "\n")
        f.write(rationale_prompt)

        if project_type == "地区":
            # v10：地区项目按模板顺序输出提示词
            _write_diqv_prompts_to_file(f, research_prep_info)
        else:
            # 面上/青年项目：v7格式
            f.write("\n\n" + "=" * 80 + "\n")
            f.write("【研究方案写作提示词（2.2）】\n")
            f.write("=" * 80 + "\n")
            f.write(research_prep_info["scheme_prompt"])
            f.write("\n\n" + "=" * 80 + "\n")
            f.write("【特色与创新点写作提示词（2.3）】\n")
            f.write("=" * 80 + "\n")
            f.write(research_prep_info["innovation_prompt"])
            f.write("\n\n" + "=" * 80 + "\n")
            f.write("【年度研究计划写作提示词（2.4）】\n")
            f.write("=" * 80 + "\n")
            f.write(research_prep_info["annual_plan_prompt"])

        # v10：全文完成后检查提示词（所有项目类型通用）
        f.write("\n\n" + "=" * 80 + "\n")
        f.write("【全文完成后检查提示词（所有部分撰写完毕后使用）】\n")
        f.write("=" * 80 + "\n")
        f.write(_get_full_doc_review_prompt(project_type))

    print(f"\n✅ Step 1 完成!")
    print(f"   提示词已保存到: {prompts_txt}")

    if project_type == "地区":
        print(f"\n下一步（地区项目 v9 - Biomni直接撰写模式）：")
        print(f"   1. 打开 {prompts_txt}，查看各部分写作要求和可用文献")
        print(f"   2. Biomni根据提示词直接撰写以下9个部分：")
        print(f"      - 立项依据（含参考文献≥30篇）")
        print(f"      - 2.2 研究目标（4个目标）")
        print(f"      - 2.3 拟解决的关键科学问题（3个问题）")
        print(f"      - 3.1 研究方案（详细实验步骤）")
        print(f"      - 3.2 技术路线（文字描述）")
        print(f"      - 3.3 关键技术说明（3个技术）")
        print(f"      - 3.4 可行性分析（3个方面）")
        print(f"      - 4. 特色与创新之处")
        print(f"      - 5.1 年度研究计划")
        print(f"      - 5.2 预期研究成果（3条成果）")
        print(f"   3. 将撰写的内容传入 step3_generate_final_doc()")
    else:
        print(f"\n下一步（{project_type}项目 - Biomni直接撰写模式）：")
        print(f"   1. 打开 {prompts_txt}，查看各部分写作要求和可用文献")
        print(f"   2. Biomni根据提示词直接撰写：立项依据、研究方案、特色创新、年度计划")
        print(f"   3. 将撰写的内容传入 step3_generate_final_doc()")

    result = {
        "rationale_prompt": rationale_prompt,
        "scheme_prompt": research_prep_info["scheme_prompt"],
        "innovation_prompt": research_prep_info["innovation_prompt"],
        "annual_plan_prompt": research_prep_info["annual_plan_prompt"],
        "prep_info": prep_info,
        "research_prep_info": research_prep_info,
        "prompts_file": prompts_file,
        "prompts_txt": prompts_txt,
    }

    # v9：地区项目额外返回值
    if project_type == "地区":
        result.update({
            "research_objectives_prompt": research_prep_info.get("research_objectives_prompt", ""),
            "key_questions_prompt": research_prep_info.get("key_questions_prompt", ""),
            "technical_roadmap_prompt": research_prep_info.get("technical_roadmap_prompt", ""),
            "key_technologies_prompt": research_prep_info.get("key_technologies_prompt", ""),
            "feasibility_prompt": research_prep_info.get("feasibility_prompt", ""),
            "expected_outcomes_prompt": research_prep_info.get("expected_outcomes_prompt", ""),
        })

    return result


def _get_full_doc_review_prompt(project_type: str) -> str:
    """
    v10：生成全文完成后的检查提示词（所有项目类型通用）

    在所有部分（立项依据 + 研究内容各节）均撰写完毕后，
    将全文内容粘贴给 Biomni，使用此提示词进行最终审核。
    """
    if project_type == "省课题":
        sections_desc = "立项依据、研究内容（2.1）、研究目标（2.2）、关键科学问题（2.3）、实验方法（3.1）、技术路线（3.2）、关键技术说明（3.3）、可行性分析（3.4）、特色与创新之处（4.）、年度研究计划（5.）、预期研究结果（6.）、已取得成绩与研究工作积累、工作条件、项目组人员简介、组织管理措施、经费预算说明"
    elif project_type == "地区":
        sections_desc = "立项依据（1.1-1.4）、研究内容（2.1）、研究目标（2.2）、关键科学问题（2.3）、研究方案（3.1）、技术路线（3.2）、关键技术说明（3.3）、可行性分析（3.4）、特色与创新之处（4.）、年度研究计划（5.1）、预期研究成果（5.2）"
    else:
        sections_desc = "立项依据（1.1-1.4）、研究内容（2.1）、研究方案（2.2）、特色与创新点（2.3）、年度研究计划（2.4）"

    return f"""请对以下国家自然科学基金申请书全文（{sections_desc}）进行最终审核，逐项检查并直接给出修改后的完整版本。

【审核要点】

一、逻辑与故事感
1. 立项依据各节之间是否有清晰的逻辑递进？1.1是否自然引出1.2？1.2各子节是否层层深入？
2. 立项依据与研究内容之间是否衔接自然？研究内容是否直接回应立项依据提出的科学问题？
3. 研究目标、关键科学问题、研究方案之间是否逻辑一致？
4. 全文是否有完整的故事线：问题提出、研究现状、科学假说、研究方案、预期成果？

二、语言规范
1. 是否存在箭头符号（→←↑↓）？如有，改为文字表述（进而、从而、导致、促进等）
2. 是否存在双引号引入的概念（如"免疫逃逸"这一概念）？如有，直接使用术语本身
3. 是否有"值得注意的是""不难发现""综上所述""总体而言"等AI腔调套话？如有，删除或改写
4. 是否有错别字？标点符号是否正确（中文句子用中文标点）？
5. 编号格式是否统一（1.1、1.2.1、2.1等）？

三、中文学术表述
1. 语言是否通顺流畅，符合中文学术写作习惯？
2. 专业术语首次出现是否标注中英文全称？
3. 数据描述是否准确（百分比、倍数、统计量等）？

四、科学严谨性
1. 推论是否合理，有无过度外推或夸大结论？
2. 研究假说是否有充分的前期基础和文献支撑？
3. 研究方案是否与研究内容高度对应，有无出现研究内容中没有的实验？

五、文献引用完整性（仅针对立项依据部分）
1. [PMID:xxx]格式是否完整，有无格式错误？
2. 引用的文献是否与论述内容严格对应（不引用与论述无关的文献）？
3. 每条前期基础（见前期工作基础X.X.X）是否至少引用一次？
4. 1.3研究假说和1.4研究意义部分是否未引用文献（这两节不应有文献引用）？

【待审核全文】
（请将完整申请书全文粘贴于此）

请逐项核查上述问题，发现问题直接修改，输出修改后的完整版本。如某部分无需修改，保持原文不变。"""


def _write_diqv_prompts_to_file(f, research_prep_info: Dict) -> None:
    """v10：将地区项目提示词按模板顺序写入文件"""
    sections = [
        ("【研究目标写作提示词（2.2）】", "research_objectives_prompt"),
        ("【拟解决的关键科学问题写作提示词（2.3）】", "key_questions_prompt"),
        ("【研究方案写作提示词（3.1）】", "scheme_prompt"),
        ("【技术路线写作提示词（3.2）】", "technical_roadmap_prompt"),
        ("【关键技术说明写作提示词（3.3）】", "key_technologies_prompt"),
        ("【可行性分析写作提示词（3.4）】", "feasibility_prompt"),
        ("【特色与创新之处写作提示词（4.）】", "innovation_prompt"),
        ("【年度研究计划写作提示词（5.1）】", "annual_plan_prompt"),
        ("【预期研究成果写作提示词（5.2）】", "expected_outcomes_prompt"),
    ]

    for title, key in sections:
        content = research_prep_info.get(key, "")
        if content:
            f.write("\n\n" + "=" * 80 + "\n")
            f.write(f"{title}\n")
            f.write("=" * 80 + "\n")
            f.write(content)


# ============================================================================
# v13新增：自定义模板支持（梧州市课题等地方项目）
# ============================================================================

def step1_custom_template(
    template_path: str,
    hypothesis: str,
    preliminary_work: Union[Dict[str, str], List[str]],
    output_dir: str = "./output"
) -> Dict:
    """
    v13新增：Step 1（自定义模板模式）
    分析用户提供的申请书模板，生成对应的写作提示词

    适用场景：
        - 梧州市课题可行性报告
        - 其他地方科研项目申报书
        - 任何有固定模板的申请书（模板经常变化时自动适应）

    参数：
        template_path: 模板文件路径（.doc或.docx）
        hypothesis: 研究假说
        preliminary_work: 前期研究基础
        output_dir: 输出目录

    返回：
        {
            "writing_prompt": 写作提示词（包含所有字段的填写指导）,
            "fields": 识别出的字段列表,
            "field_count": 字段数量,
            "template_summary": 模板摘要,
            "prep_info": 文献检索准备信息（含pmid_to_lit）,
            "prompts_txt": 提示词文件路径,
        }

    关键逻辑：
        1. 读取并解析模板文件（支持.doc和.docx）
        2. 自动识别需要填写的字段（字数限制、括号说明等）
        3. 检索PubMed文献（用于立项依据部分的引用）
        4. 生成包含所有字段写作指导的提示词
        5. 保存提示词到文件
    """
    os.makedirs(output_dir, exist_ok=True)

    print(f"\n{'='*60}")
    print(f"Step 1（自定义模板模式）: 分析模板并生成提示词 (v13)")
    print(f"模板文件: {os.path.basename(template_path)}")
    print(f"{'='*60}")

    # ---- 检索文献（用于立项依据部分）----
    print("\n[1/2] 检索立项依据相关文献...")
    prep_info = {}
    lit_text = ""
    try:
        prep_info = generate_proposal(
            hypothesis=hypothesis,
            preliminary_work=preliminary_work,
            output_dir=output_dir,
            project_type="地区",  # 使用地区项目的文献检索策略
            rationale_text=None
        )
        lit_text = prep_info.get("literature_text", "")
        pmid_count = len(prep_info.get("pmid_to_lit", {}))
        print(f"  ✅ 检索到 {pmid_count} 篇文献（pmid_to_lit）")
        if pmid_count == 0:
            print("  ⚠️ 未检索到文献，step3时将从PubMed在线获取引用文献详情")
    except Exception as e:
        print(f"  ⚠️ 文献检索失败: {e}")
        print("  ⚠️ 将继续生成提示词，step3时将从PubMed在线获取引用文献详情")
        prep_info = {"pmid_to_lit": {}, "literature_text": ""}

    # ---- 分析模板并生成提示词 ----
    print("\n[2/2] 分析模板结构并生成写作提示词...")
    analysis_result = analyze_and_generate_prompt(
        template_path=template_path,
        hypothesis=hypothesis,
        preliminary_work=preliminary_work,
        lit_text=lit_text,
        output_dir=output_dir
    )

    # ---- 保存完整提示词到step1_prompts.txt ----
    prompts_txt = os.path.join(output_dir, "step1_prompts.txt")
    with open(prompts_txt, 'w', encoding='utf-8') as f:
        f.write("=" * 80 + "\n")
        f.write("【自定义模板写作提示词】\n")
        f.write(f"模板文件: {os.path.basename(template_path)}\n")
        f.write(f"识别字段数: {analysis_result['field_count']}\n")
        f.write("=" * 80 + "\n\n")
        f.write(analysis_result['writing_prompt'])
        f.write("\n\n" + "=" * 80 + "\n")
        f.write("【参考文献写作提示词（立项依据部分使用）】\n")
        f.write("=" * 80 + "\n")
        f.write(f"可用文献列表（使用[PMID:xxx]格式引用）：\n\n{lit_text}\n\n")
        f.write("引用规范：\n")
        f.write("1. 在立项依据/项目意义部分使用[PMID:xxx]格式引用\n")
        f.write("2. 每个重要论点至少引用1篇文献\n")
        f.write("3. 只使用上方列表中的PMID\n")
        f.write("4. 系统会自动验证PMID真实存在性并生成完整参考文献\n")

    print(f"\n✅ Step 1（自定义模板）完成!")
    print(f"   提示词已保存到: {prompts_txt}")
    print(f"   字段分析报告: {analysis_result.get('fields_report_path', '')}")
    print(f"\n下一步：")
    print(f"   1. 打开 {prompts_txt}，查看各字段写作要求")
    print(f"   2. Biomni根据提示词撰写各字段内容")
    print(f"   3. 运行 step3_custom_template() 生成最终文档和参考文献")

    return {
        "writing_prompt": analysis_result['writing_prompt'],
        "fields": analysis_result['fields'],
        "field_count": analysis_result['field_count'],
        "template_summary": analysis_result['template_summary'],
        "prep_info": prep_info,
        "prompts_txt": prompts_txt,
        "fields_report_path": analysis_result.get('fields_report_path', ''),
    }


def step3_custom_template(
    template_path: str,
    hypothesis: str,
    preliminary_work: Union[Dict[str, str], List[str]],
    filled_content: str,
    output_dir: str = "./output",
    prep_info: Optional[Dict] = None,
) -> str:
    """
    v13新增：Step 3（自定义模板模式）
    处理AI填写的内容，验证PMID，生成TXT和NBIB参考文献文件

    参数：
        template_path: 模板文件路径
        hypothesis: 研究假说
        preliminary_work: 前期研究基础
        filled_content: AI填写的完整内容（包含[PMID:xxx]引用）
        output_dir: 输出目录
        prep_info: Step 1返回的准备信息（含pmid_to_lit，传入可避免重复检索）

    返回：
        输出zip文件路径

    关键逻辑：
        1. 提取filled_content中的所有[PMID:xxx]引用
        2. 严格验证每个PMID真实存在于PubMed
        3. 生成包含PMID的TXT参考文献列表
        4. 生成完整的NBIB文件（含作者、题目、杂志名、刊期、页码、DOI）
        5. 检查NBIB完整性并报告
        6. 打包输出
    """
    import re
    from pubmed_api import (
        fetch_details, generate_nbib_complete, generate_references_txt,
        validate_citations_against_pubmed, Literature
    )

    os.makedirs(output_dir, exist_ok=True)

    print(f"\n{'='*60}")
    print(f"Step 3（自定义模板模式）: 处理引用并生成参考文献 (v13)")
    print(f"{'='*60}")

    # ---- 获取pmid_to_lit ----
    if prep_info is None:
        print("\n重新检索文献...")
        prep_info = generate_proposal(
            hypothesis=hypothesis,
            preliminary_work=preliminary_work,
            output_dir=output_dir,
            project_type="地区",
            rationale_text=None
        )
    pmid_to_lit = prep_info.get("pmid_to_lit", {})

    # ---- 提取所有引用的PMID ----
    cited_pmids_raw = re.findall(r'\[PMID:(\d+)\]', filled_content)
    cited_pmids_unique = list(dict.fromkeys(cited_pmids_raw))  # 保持顺序去重
    print(f"\n[1/4] 提取到 {len(cited_pmids_unique)} 个唯一PMID引用")

    # ---- 严格验证PMID真实存在性 ----
    print(f"\n[2/4] 严格验证PMID真实存在性...")
    pmid_validation = validate_citations_against_pubmed(cited_pmids_unique, pmid_to_lit)
    print(f"  ✅ 已验证存在: {pmid_validation['verified']}/{pmid_validation['total']} 篇")

    if pmid_validation['not_found']:
        print(f"  ⚠️ 不存在的PMID（将从参考文献中移除）: {pmid_validation['not_found']}")
        # 从内容中清除不存在的PMID引用
        for bad_pmid in pmid_validation['not_found']:
            filled_content = filled_content.replace(f"[PMID:{bad_pmid}]", "")
        cited_pmids_unique = [p for p in cited_pmids_unique if p not in pmid_validation['not_found']]

    # ---- 获取所有引用文献的详细信息 ----
    print(f"\n[3/4] 获取引用文献详细信息...")
    cited_lits = []
    for pmid in cited_pmids_unique:
        if pmid in pmid_to_lit:
            cited_lits.append(pmid_to_lit[pmid])
        else:
            # 尝试在线获取
            try:
                lits = fetch_details([pmid])
                if lits:
                    cited_lits.append(lits[0])
                    pmid_to_lit[pmid] = lits[0]
            except Exception as e:
                print(f"  ⚠️ 获取PMID {pmid} 失败: {e}")

    print(f"  获取到 {len(cited_lits)} 篇文献详情")

    # ---- 生成参考文献文件 ----
    print(f"\n[4/4] 生成参考文献文件...")

    # 生成TXT（含PMID，方便对应）
    refs_txt_content = generate_references_txt(cited_lits, include_pmid=True, include_doi=True)
    refs_txt_path = os.path.join(output_dir, "references_with_pmid.txt")
    with open(refs_txt_path, 'w', encoding='utf-8') as f:
        f.write(refs_txt_content)
    print(f"  ✅ TXT参考文献（含PMID）: {os.path.basename(refs_txt_path)}")

    # 生成完整NBIB（含完整性检查）
    nbib_content, completeness_reports = generate_nbib_complete(cited_lits)
    nbib_path = os.path.join(output_dir, "references.nbib")
    with open(nbib_path, 'w', encoding='utf-8') as f:
        f.write(nbib_content)

    # 检查NBIB完整性
    incomplete_count = sum(1 for r in completeness_reports if not r['is_complete'])
    if incomplete_count > 0:
        print(f"  ⚠️ {incomplete_count} 条NBIB记录存在缺失字段")
        for r in completeness_reports:
            if not r['is_complete']:
                print(f"    PMID:{r['pmid']} 缺失: {', '.join(r['missing_fields'])}")
    else:
        print(f"  ✅ 所有NBIB记录字段完整（作者、题目、杂志名、刊期、页码、DOI）")
    print(f"  ✅ NBIB文件: {os.path.basename(nbib_path)}")

    # 生成NBIB完整性报告
    nbib_report_path = os.path.join(output_dir, "nbib_completeness_report.md")
    with open(nbib_report_path, 'w', encoding='utf-8') as f:
        f.write("## NBIB完整性检查报告\n\n")
        f.write(f"- 总文献数: {len(cited_lits)}\n")
        f.write(f"- 完整记录数: {sum(1 for r in completeness_reports if r['is_complete'])}\n")
        f.write(f"- 不完整记录数: {incomplete_count}\n\n")
        if completeness_reports:
            f.write("### 各文献完整性详情\n\n")
            for r in completeness_reports:
                status = "✅" if r['is_complete'] else "⚠️"
                f.write(f"{status} **PMID:{r['pmid']}** - {r['title']}\n")
                if not r['is_complete']:
                    f.write(f"   缺失字段: {', '.join(r['missing_fields'])}\n")
                f.write("\n")

    # 保存处理后的内容（PMID已验证）
    content_txt_path = os.path.join(output_dir, "filled_content.txt")
    with open(content_txt_path, 'w', encoding='utf-8') as f:
        f.write(filled_content)

    # ---- 打包输出 ----
    zip_path = os.path.join(output_dir, f"自定义模板_参考文献.zip")
    files_to_zip = [
        (refs_txt_path, "参考文献_含PMID.txt"),
        (nbib_path, "参考文献.nbib"),
        (nbib_report_path, "NBIB完整性报告.md"),
        (content_txt_path, "填写内容（PMID已验证）.txt"),
    ]

    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for src_path, arc_name in files_to_zip:
            if os.path.exists(src_path):
                zf.write(src_path, arc_name)

    print(f"\n✅ Step 3（自定义模板）完成!")
    print(f"   输出文件: {zip_path}")
    print(f"   包含文件:")
    for _, arc_name in files_to_zip:
        print(f"     - {arc_name}")

    return zip_path


# ============================================================================
# Step 2: 生成整合审核提示词（可选）
# ============================================================================

def step2_get_integration_prompt(
    research_content_text: str,
    research_scheme_text: str,
    innovation_text: str,
    annual_plan_text: str,
    project_type: str = "地区",
    output_dir: str = "./output"
) -> str:
    """
    Step 2（可选）: 生成研究内容整合审核提示词
    """
    prompt = get_research_content_integration_prompt(
        research_content_text=research_content_text,
        research_scheme=research_scheme_text,
        innovation=innovation_text,
        annual_plan=annual_plan_text,
        project_type=project_type
    )

    os.makedirs(output_dir, exist_ok=True)
    prompt_file = os.path.join(output_dir, "step2_integration_prompt.txt")
    with open(prompt_file, 'w', encoding='utf-8') as f:
        f.write(prompt)

    print(f"整合审核提示词已保存到: {prompt_file}")
    return prompt


# ============================================================================
# Step 3: 生成最终文档
# ============================================================================

def step3_generate_final_doc(
    hypothesis: str,
    preliminary_work: Union[Dict[str, str], List[str]],
    research_content_text: str,
    rationale_text: str,
    research_scheme_text: str,
    innovation_text: str,
    annual_plan_text: str,
    project_type: str = "地区",
    output_dir: str = "./output",
    prep_info: Optional[Dict] = None,
    research_prep_info: Optional[Dict] = None,
    # v9新增：地区项目专用参数
    research_objectives_text: Optional[str] = None,
    key_questions_text: Optional[str] = None,
    technical_roadmap_text: Optional[str] = None,
    key_technologies_text: Optional[str] = None,
    feasibility_text: Optional[str] = None,
    expected_outcomes_text: Optional[str] = None,
) -> str:
    """
    Step 3: 生成最终完整申请书文档（v9：立项依据+研究内容合并为单一docx）

    参数：
        hypothesis: 研究假说
        preliminary_work: 前期研究基础
        research_content_text: 2.1研究内容原文
        rationale_text: Biomni撰写的立项依据正文（含[PMID:xxx]引用）
        research_scheme_text: Biomni撰写的研究方案（面上/青年：2.2；地区：3.1）
        innovation_text: Biomni撰写的特色与创新点（面上/青年：2.3；地区：4.）
        annual_plan_text: Biomni撰写的年度研究计划（面上/青年：2.4；地区：5.1）
        project_type: 项目类型
        output_dir: 输出目录
        prep_info: Step 1返回的立项依据准备信息（传入可避免重复检索）
        research_prep_info: Step 1返回的研究内容准备信息
        research_objectives_text: v9地区项目：2.2研究目标（Biomni撰写）
        key_questions_text: v9地区项目：2.3关键科学问题（Biomni撰写）
        technical_roadmap_text: v9地区项目：3.2技术路线（Biomni撰写）
        key_technologies_text: v9地区项目：3.3关键技术说明（Biomni撰写）
        feasibility_text: v9地区项目：3.4可行性分析（Biomni撰写）
        expected_outcomes_text: v9地区项目：5.2预期研究成果（Biomni撰写）

    返回：
        输出zip文件路径（申请书_XX项目.zip，含单一完整申请书docx）
    """
    os.makedirs(output_dir, exist_ok=True)

    print(f"\n{'='*60}")
    print(f"Step 3: 生成最终申请书文档 (v9)")
    print(f"项目类型: {project_type}")
    print(f"{'='*60}")

    template_path = get_template_path_v9(project_type)

    # ---- 如果没有prep_info，重新检索文献 ----
    if prep_info is None:
        print("\n重新检索立项依据文献...")
        prep_info = generate_proposal(
            hypothesis=hypothesis,
            preliminary_work=preliminary_work,
            output_dir=output_dir,
            project_type=project_type,
            rationale_text=None
        )

    if research_prep_info is None:
        print("\n重新检索研究内容文献...")
        research_prep_info = generate_research_content_prompts(
            hypothesis=hypothesis,
            research_content_text=research_content_text,
            project_type=project_type,
            search_literature=True
        )

    # ---- 生成立项依据文档 ----
    print("\n[1/2] 生成立项依据文档...")
    rationale_zip = generate_proposal(
        hypothesis=hypothesis,
        preliminary_work=preliminary_work,
        output_dir=os.path.join(output_dir, "rationale_tmp"),
        project_type=project_type,
        rationale_text=rationale_text
    )

    rationale_docx = os.path.join(output_dir, "rationale_tmp", f"立项依据_{project_type}项目.docx")

    # ---- v9：将研究内容写入立项依据docx（同一文件，输出单一完整申请书） ----
    print("\n[2/2] 将研究内容写入立项依据文档（v9：合并为单一申请书）...")
    research_docx_fallback = os.path.join(output_dir, f"研究内容_{project_type}项目.docx")

    research_full_text, _ = process_and_write_research_content(
        template_path=template_path,
        project_type=project_type,
        research_content_text=research_content_text,
        research_scheme_text=research_scheme_text,
        innovation_text=innovation_text,
        annual_plan_text=annual_plan_text,
        pmid_to_lit=research_prep_info.get("pmid_to_lit", {}),
        output_path=research_docx_fallback,
        rationale_docx_path=rationale_docx,
        # v9新增：地区项目专用参数
        research_objectives_text=research_objectives_text,
        key_questions_text=key_questions_text,
        technical_roadmap_text=technical_roadmap_text,
        key_technologies_text=key_technologies_text,
        feasibility_text=feasibility_text,
        expected_outcomes_text=expected_outcomes_text,
    )

    # ---- 保存研究内容文本 ----
    research_txt = os.path.join(output_dir, "研究内容.txt")
    with open(research_txt, 'w', encoding='utf-8') as f:
        f.write(research_full_text)

    print("  v9模式：研究内容PMID已转为纯文本格式，不生成独立NBIB文件")

    # ---- 打包输出 ----
    print("\n打包输出文件...")
    zip_path = os.path.join(output_dir, f"申请书_{project_type}项目.zip")

    files_to_zip = []

    if os.path.exists(rationale_docx):
        files_to_zip.append((rationale_docx, f"申请书_{project_type}项目.docx"))

    rationale_txt = os.path.join(output_dir, "rationale_tmp", "立项依据.txt")
    if os.path.exists(rationale_txt):
        files_to_zip.append((rationale_txt, "立项依据.txt"))

    rationale_nbib = os.path.join(output_dir, "rationale_tmp", "references.nbib")
    if os.path.exists(rationale_nbib):
        files_to_zip.append((rationale_nbib, "立项依据_references.nbib"))

    # v13新增：包含PMID的TXT参考文献列表
    rationale_refs_txt = os.path.join(output_dir, "rationale_tmp", "references_with_pmid.txt")
    if os.path.exists(rationale_refs_txt):
        files_to_zip.append((rationale_refs_txt, "立项依据_参考文献含PMID.txt"))

    if os.path.exists(research_txt):
        files_to_zip.append((research_txt, "研究内容.txt"))

    for report_name in ["preliminary_citation_report.md", "nbib_word_correspondence.md"]:
        report_path = os.path.join(output_dir, "rationale_tmp", report_name)
        if os.path.exists(report_path):
            files_to_zip.append((report_path, report_name))

    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for src_path, arc_name in files_to_zip:
            zf.write(src_path, arc_name)

    print(f"\n✅ Step 3 完成!")
    print(f"   输出文件: {zip_path}")
    print(f"   包含文件:")
    for _, arc_name in files_to_zip:
        print(f"     - {arc_name}")

    return zip_path


# ============================================================================
# 完整流程（一键运行）
# ============================================================================

def run_full_pipeline(
    hypothesis: str,
    preliminary_work: Union[Dict[str, str], List[str]],
    research_content_text: str,
    rationale_text: str,
    research_scheme_text: str,
    innovation_text: str,
    annual_plan_text: str,
    project_type: str = "地区",
    output_dir: str = "./output",
    # v9新增：地区项目专用参数
    research_objectives_text: Optional[str] = None,
    key_questions_text: Optional[str] = None,
    technical_roadmap_text: Optional[str] = None,
    key_technologies_text: Optional[str] = None,
    feasibility_text: Optional[str] = None,
    expected_outcomes_text: Optional[str] = None,
) -> str:
    """
    完整流程：一键生成申请书

    适用于已经准备好所有AI生成内容的情况。
    """
    return step3_generate_final_doc(
        hypothesis=hypothesis,
        preliminary_work=preliminary_work,
        research_content_text=research_content_text,
        rationale_text=rationale_text,
        research_scheme_text=research_scheme_text,
        innovation_text=innovation_text,
        annual_plan_text=annual_plan_text,
        project_type=project_type,
        output_dir=output_dir,
        prep_info=None,
        research_prep_info=None,
        research_objectives_text=research_objectives_text,
        key_questions_text=key_questions_text,
        technical_roadmap_text=technical_roadmap_text,
        key_technologies_text=key_technologies_text,
        feasibility_text=feasibility_text,
        expected_outcomes_text=expected_outcomes_text,
    )


# ============================================================================
# 仅生成提示词（不生成文档）
# ============================================================================

def get_all_prompts_only(
    hypothesis: str,
    preliminary_work: Union[Dict[str, str], List[str]],
    research_content_text: str,
    project_type: str = "地区",
    output_dir: str = "./output"
) -> Dict:
    """
    仅生成所有提示词，不生成文档

    适用于第一次使用，需要先获取提示词发给AI的情况。
    """
    return step1_search_and_get_prompts(
        hypothesis=hypothesis,
        preliminary_work=preliminary_work,
        research_content_text=research_content_text,
        project_type=project_type,
        output_dir=output_dir
    )


# ============================================================================
# 测试函数
# ============================================================================

def test_main():
    """测试主流程 v9（仅测试Step 1）"""
    print("=" * 60)
    print("Main 模块测试 v9 - Step 1")
    print("=" * 60)

    hypothesis = """胰腺癌中，HERC1作为去泛素化酶直接与SOX9结合并去除其泛素化修饰，
从而阻止SOX9经蛋白酶体途径降解、维持其蛋白稳定性；稳定的SOX9随后转录激活CD47基因，
导致肿瘤细胞表面CD47高表达；高表达的CD47通过与CD8⁺T细胞表面抑制性受体结合，
抑制CD8⁺T细胞的杀伤活性，从而使胰腺癌细胞逃逸免疫监视。"""

    preliminary_work = {
        "1.2.1": "HERC1在胰腺癌中低表达且与SOX9、CD8 T细胞相关（TCGA数据库分析）",
        "1.2.2": "HERC1在胰腺癌组织中低表达且与CD8⁺T细胞浸润呈正相关（IHC，n=74）",
        "1.2.3": "HERC1沉默促进BxPC-3胰腺癌细胞增殖并抑制CD8+ T细胞分化比例",
        "1.2.4": "HERC1沉默减少BxPC-3胰腺癌细胞SOX9泛素化降解并稳定SOX9蛋白",
        "1.2.5": "HERC1沉默促进BxPC-3胰腺癌细胞SOX9对PD-L1启动子促进作用",
    }

    research_content = """2.1.1 HERC1与SOX9直接结合及肿瘤特异性验证
(1) 采用Co-IP和GST-pull down技术验证HERC1与SOX9在胰腺癌细胞中的直接结合，设置HERC1敲除组、野生型组及C138A催化位点突变体组。
(2) 通过Ub-IP结合蛋白酶体抑制剂MG132处理，检测HERC1对SOX9泛素化水平的调控作用。

2.1.2 SOX9蛋白稳定性维持及CD47转录调控机制
(1) 实施Cycloheximide chase实验测定SOX9蛋白半衰期。
(2) 利用ChIP-seq和CD47启动子报告基因分析SOX9对CD47启动子的转录结合。"""

    output_dir = "/workspace/grant_skill_v9/output/test_v9"

    result = step1_search_and_get_prompts(
        hypothesis=hypothesis,
        preliminary_work=preliminary_work,
        research_content_text=research_content,
        project_type="地区",
        output_dir=output_dir
    )

    print(f"\n生成的提示词文件: {result['prompts_txt']}")
    print(f"\nv9新增提示词验证:")
    print(f"  - 研究目标提示词: {'✅' if result.get('research_objectives_prompt') else '❌'}")
    print(f"  - 关键科学问题提示词: {'✅' if result.get('key_questions_prompt') else '❌'}")
    print(f"  - 技术路线提示词: {'✅' if result.get('technical_roadmap_prompt') else '❌'}")
    print(f"  - 关键技术说明提示词: {'✅' if result.get('key_technologies_prompt') else '❌'}")
    print(f"  - 可行性分析提示词: {'✅' if result.get('feasibility_prompt') else '❌'}")
    print(f"  - 预期研究成果提示词: {'✅' if result.get('expected_outcomes_prompt') else '❌'}")
    print("\n测试完成!")


if __name__ == "__main__":
    def _read_text_arg(inline_value: Optional[str], file_path: Optional[str], field_name: str) -> str:
        """Read text from inline value or UTF-8 file path."""
        if inline_value and file_path:
            raise ValueError(f"Use only one of --{field_name} or --{field_name}-file.")
        if file_path:
            with open(file_path, "r", encoding="utf-8") as f:
                return f.read().lstrip("\ufeff")
        if inline_value:
            return inline_value.lstrip("\ufeff")
        raise ValueError(f"Missing required argument: --{field_name} or --{field_name}-file.")


    def _read_json_arg(inline_json: Optional[str], file_path: Optional[str], field_name: str):
        """Read JSON object/list from inline text or UTF-8 file path."""
        if inline_json and file_path:
            raise ValueError(f"Use only one of --{field_name}-json or --{field_name}-file.")
        raw = None
        if file_path:
            with open(file_path, "r", encoding="utf-8") as f:
                raw = f.read().lstrip("\ufeff")
        elif inline_json:
            raw = inline_json.lstrip("\ufeff")
        else:
            raise ValueError(
                f"Missing required argument: --{field_name}-json or --{field_name}-file."
            )

        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON for {field_name}: {exc}") from exc


def _normalize_project_type(project_type: str) -> str:
    aliases = {
        "general": "面上",
        "youth": "青年",
        "regional": "地区",
        "region": "地区",
        "provincial": "省课题",
        "province": "省课题",
        "hainan": "省课题",
        "省面上": "省课题",
        "省基金": "省课题",
        "海南省自然": "省课题",
    }
    candidate = aliases.get(project_type.lower(), project_type)
    if candidate not in PROJECT_TYPES:
        valid = ", ".join(PROJECT_TYPES.keys())
        raise ValueError(f"Unsupported project type: {project_type}. Valid values: {valid}")
    return candidate


def _build_cli_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "NSFC grant writer v14 CLI. "
            "Use prompts mode for step1 and final/full mode for document generation."
        )
    )
    parser.add_argument(
        "--mode",
        choices=["prompts", "final", "full", "custom-prompts", "custom-final", "test"],
        default="prompts",
        help="Execution mode.",
    )
    parser.add_argument("--run-test", action="store_true", help="Run built-in test_main().")
    parser.add_argument("--project-type", default="地区", help="Project type: 地区/面上/青年/省课题.")
    parser.add_argument("--output-dir", default="./output", help="Output directory.")
    parser.add_argument("--print-json", action="store_true", help="Print full JSON result.")

    # Shared inputs
    parser.add_argument("--project-title", help="Project title text.")
    parser.add_argument("--project-title-file", help="Path to project title text file.")
    parser.add_argument("--hypothesis", help="Research hypothesis text.")
    parser.add_argument("--hypothesis-file", help="Path to hypothesis text file.")
    parser.add_argument(
        "--preliminary-work-json",
        help="Inline JSON string for preliminary work (dict or list).",
    )
    parser.add_argument(
        "--preliminary-work-file",
        help="Path to preliminary work JSON file (dict or list).",
    )
    parser.add_argument("--research-content", help="Research content text.")
    parser.add_argument("--research-content-file", help="Path to research content text file.")
    parser.add_argument("--province-profile-json", help="Inline JSON string for province profile metadata.")
    parser.add_argument("--province-profile-file", help="Path to province profile JSON file.")

    # Final/full mode text inputs
    parser.add_argument("--rationale-text", help="Rationale text.")
    parser.add_argument("--rationale-file", help="Path to rationale text file.")
    parser.add_argument("--research-scheme-text", help="Research scheme text.")
    parser.add_argument("--research-scheme-file", help="Path to research scheme text file.")
    parser.add_argument("--innovation-text", help="Innovation text.")
    parser.add_argument("--innovation-file", help="Path to innovation text file.")
    parser.add_argument("--annual-plan-text", help="Annual plan text.")
    parser.add_argument("--annual-plan-file", help="Path to annual plan text file.")

    # Region-specific optional sections
    parser.add_argument("--research-objectives-text", help="Region section 2.2 text.")
    parser.add_argument("--research-objectives-file", help="Path to region section 2.2 text.")
    parser.add_argument("--key-questions-text", help="Region section 2.3 text.")
    parser.add_argument("--key-questions-file", help="Path to region section 2.3 text.")
    parser.add_argument("--technical-roadmap-text", help="Region section 3.2 text.")
    parser.add_argument("--technical-roadmap-file", help="Path to region section 3.2 text.")
    parser.add_argument("--key-technologies-text", help="Region section 3.3 text.")
    parser.add_argument("--key-technologies-file", help="Path to region section 3.3 text.")
    parser.add_argument("--feasibility-text", help="Region section 3.4 text.")
    parser.add_argument("--feasibility-file", help="Path to region section 3.4 text.")
    parser.add_argument("--expected-outcomes-text", help="Region section 5.2 text.")
    parser.add_argument("--expected-outcomes-file", help="Path to region section 5.2 text.")

    # Custom template mode (v14)
    parser.add_argument("--template-path", help="Path to custom template (.doc/.docx).")
    parser.add_argument(
        "--filled-content",
        help="Filled custom-template text including [PMID:xxxx] markers.",
    )
    parser.add_argument("--filled-content-file", help="Path to filled custom-template text.")
    return parser


def main_cli(argv: Optional[List[str]] = None) -> int:
    parser = _build_cli_parser()
    args = parser.parse_args(argv)

    if args.run_test or args.mode == "test":
        test_main()
        return 0

    try:
        if args.mode in {"prompts", "final", "full", "custom-prompts", "custom-final"}:
            project_title = _read_text_arg(
                args.project_title,
                args.project_title_file,
                "project-title",
            ) if (args.project_title or args.project_title_file) else ""
            hypothesis = _read_text_arg(args.hypothesis, args.hypothesis_file, "hypothesis")
            preliminary_work = _read_json_arg(
                args.preliminary_work_json,
                args.preliminary_work_file,
                "preliminary-work",
            )
            province_profile = _read_json_arg(
                args.province_profile_json,
                args.province_profile_file,
                "province-profile",
            ) if (args.province_profile_json or args.province_profile_file) else None
        else:
            project_title = ""
            hypothesis = ""
            preliminary_work = {}
            province_profile = None

        project_type = _normalize_project_type(args.project_type)

        if args.mode == "prompts":
            research_content_text = _read_text_arg(
                args.research_content,
                args.research_content_file,
                "research-content",
            )
            if project_type == "省课题":
                if not project_title:
                    raise ValueError("provincial prompts mode requires --project-title or --project-title-file.")
                result = generate_provincial_prompts(
                    project_title=project_title,
                    hypothesis=hypothesis,
                    preliminary_work=preliminary_work,
                    research_content_text=research_content_text,
                    output_dir=args.output_dir,
                )
            else:
                result = step1_search_and_get_prompts(
                    hypothesis=hypothesis,
                    preliminary_work=preliminary_work,
                    research_content_text=research_content_text,
                    project_type=project_type,
                    output_dir=args.output_dir,
                )
            if args.print_json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                print(result.get("prompts_txt", "step1 completed"))
            return 0

        if args.mode in {"final", "full"}:
            research_content_text = _read_text_arg(
                args.research_content,
                args.research_content_file,
                "research-content",
            )
            rationale_text = _read_text_arg(
                args.rationale_text,
                args.rationale_file,
                "rationale-text",
            )
            research_scheme_text = _read_text_arg(
                args.research_scheme_text,
                args.research_scheme_file,
                "research-scheme-text",
            )
            innovation_text = _read_text_arg(
                args.innovation_text,
                args.innovation_file,
                "innovation-text",
            )
            annual_plan_text = _read_text_arg(
                args.annual_plan_text,
                args.annual_plan_file,
                "annual-plan-text",
            )

            region_kwargs = {
                "research_objectives_text": _read_text_arg(
                    args.research_objectives_text,
                    args.research_objectives_file,
                    "research-objectives-text",
                ) if (args.research_objectives_text or args.research_objectives_file) else None,
                "key_questions_text": _read_text_arg(
                    args.key_questions_text,
                    args.key_questions_file,
                    "key-questions-text",
                ) if (args.key_questions_text or args.key_questions_file) else None,
                "technical_roadmap_text": _read_text_arg(
                    args.technical_roadmap_text,
                    args.technical_roadmap_file,
                    "technical-roadmap-text",
                ) if (args.technical_roadmap_text or args.technical_roadmap_file) else None,
                "key_technologies_text": _read_text_arg(
                    args.key_technologies_text,
                    args.key_technologies_file,
                    "key-technologies-text",
                ) if (args.key_technologies_text or args.key_technologies_file) else None,
                "feasibility_text": _read_text_arg(
                    args.feasibility_text,
                    args.feasibility_file,
                    "feasibility-text",
                ) if (args.feasibility_text or args.feasibility_file) else None,
                "expected_outcomes_text": _read_text_arg(
                    args.expected_outcomes_text,
                    args.expected_outcomes_file,
                    "expected-outcomes-text",
                ) if (args.expected_outcomes_text or args.expected_outcomes_file) else None,
            }

            call_kwargs = dict(
                project_title=project_title,
                hypothesis=hypothesis,
                preliminary_work=preliminary_work,
                research_content_text=research_content_text,
                rationale_text=rationale_text,
                research_scheme_text=research_scheme_text,
                innovation_text=innovation_text,
                annual_plan_text=annual_plan_text,
                output_dir=args.output_dir,
            )

            if project_type == "省课题":
                if not project_title:
                    raise ValueError("provincial final mode requires --project-title or --project-title-file.")
                province_kwargs = dict(call_kwargs)
                province_kwargs.update(region_kwargs)
                province_kwargs["province_profile"] = province_profile
                output_path = generate_provincial_final_doc(**province_kwargs)
            else:
                call_kwargs["project_type"] = project_type
                call_kwargs.update(region_kwargs)
                call_kwargs.pop("project_title", None)
                if args.mode == "full":
                    output_path = run_full_pipeline(**call_kwargs)
                else:
                    output_path = step3_generate_final_doc(**call_kwargs)
            print(output_path)
            return 0

        if args.mode == "custom-prompts":
            if not args.template_path:
                raise ValueError("custom-prompts mode requires --template-path.")
            result = step1_custom_template(
                template_path=args.template_path,
                hypothesis=hypothesis,
                preliminary_work=preliminary_work,
                output_dir=args.output_dir,
            )
            if args.print_json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                print(result.get("prompts_txt", "custom step1 completed"))
            return 0

        if args.mode == "custom-final":
            if not args.template_path:
                raise ValueError("custom-final mode requires --template-path.")
            filled_content = _read_text_arg(
                args.filled_content,
                args.filled_content_file,
                "filled-content",
            )
            output_path = step3_custom_template(
                template_path=args.template_path,
                hypothesis=hypothesis,
                preliminary_work=preliminary_work,
                filled_content=filled_content,
                output_dir=args.output_dir,
                prep_info=None,
            )
            print(output_path)
            return 0

        raise ValueError(f"Unsupported mode: {args.mode}")
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


raise SystemExit(main_cli())
