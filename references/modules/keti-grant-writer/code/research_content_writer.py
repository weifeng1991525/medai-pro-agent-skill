#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
研究内容写作模块 v11

功能：
1. 生成研究方案（按研究内容每个点分别生成，含PubMed文献引用）
2. 生成特色与创新点
3. 生成年度研究计划
4. 将三部分整合写入Word模板的"研究内容"部分

v9新增（地区项目专用）：
- 2.2 研究目标（4个具体目标）
- 2.3 拟解决的关键科学问题（3个关键问题）
- 3.1 详细研究方案（实验步骤，含PMID引用）
- 3.2 技术路线（文字描述技术路线图）
- 3.3 关键技术说明（3个关键技术）
- 3.4 可行性分析（设备/团队/理论技术三方面）
- 5.2 预期研究成果（3条预期成果）

关键特性：
- 纯Python实现，不调用LLM API
- 提供完整提示词，供用户复制给AI生成内容后再写入文档
- 支持面上/青年/地区三种项目类型
- 研究方案中的参考文献通过PubMed真实查询
- 输出格式与立项依据保持一致（宋体小四，1.5倍行距）
"""

import os
import re
import sys
from typing import Dict, List, Optional, Tuple, Union

from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_LINE_SPACING
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

# 导入pubmed模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pubmed_api import (
    search_pubmed,
    fetch_details,
    Literature,
    format_literature_for_prompt_with_pmid,
)
from config import PROJECT_TYPES, DOC_FORMAT
from template_filler import fill_template_inplace  # v14: 原位填写引擎


# ============================================================================
# 研究内容解析
# ============================================================================

def parse_research_content(research_content_text: str) -> Dict[str, str]:
    """
    解析研究内容文本，提取各研究点

    参数：
        research_content_text: 研究内容原文（含2.1.1, 2.1.2等编号）

    返回：
        {编号: 内容文本} 字典，如 {"2.1.1": "...", "2.1.2": "..."}
    """
    sections = {}

    # 匹配 2.1.1, 2.1.2 等格式的标题行
    pattern = r'(2\.1\.\d+[^\n]*)\n(.*?)(?=2\.1\.\d+|$)'
    matches = re.findall(pattern, research_content_text, re.DOTALL)

    if matches:
        for title_line, content in matches:
            num_match = re.match(r'(2\.1\.\d+)', title_line)
            if num_match:
                num = num_match.group(1)
                sections[num] = title_line.strip() + "\n" + content.strip()
    else:
        sections["2.1.1"] = research_content_text.strip()

    return sections


def extract_keywords_from_research(research_content_text: str) -> List[str]:
    """
    从研究内容中提取关键词用于PubMed检索
    """
    from config import TARGET_KEYWORDS, MECHANISM_KEYWORDS, DISEASE_KEYWORDS

    keywords = []

    # 优先从关键词库匹配（最可靠）
    for target_cn, target_en_list in TARGET_KEYWORDS.items():
        if target_cn in research_content_text:
            keywords.append(target_en_list[0])
        else:
            for en in target_en_list:
                if en.lower() in research_content_text.lower():
                    keywords.append(en)
                    break

    for mech_cn, mech_en_list in MECHANISM_KEYWORDS.items():
        if mech_cn in research_content_text:
            keywords.append(mech_en_list[0])

    # 提取括号内的英文缩写（纯字母数字，无连字符，2-8字符）
    abbrev_pattern = r'\b([A-Z][A-Z0-9]{1,7})\b'
    abbrevs = re.findall(abbrev_pattern, research_content_text)

    noise_words = {'LSL', 'PDX', 'GST', 'MUT', 'WB', 'IHC', 'IF', 'IP',
                   'NC', 'KO', 'OE', 'WT', 'PBS', 'DMSO', 'PCR', 'SDS',
                   'PAGE', 'FACS', 'DAPI', 'GFP', 'FLAG', 'HA', 'MYC',
                   'TCGA', 'GEO', 'JASPAR', 'STRING', 'EMSA', 'SPR',
                   'ELISA', 'CCK', 'HE', 'IHC', 'RNA', 'DNA', 'mRNA',
                   'siRNA', 'shRNA', 'sgRNA', 'cDNA', 'ChIP', 'CHIP'}
    for abbrev in abbrevs:
        if abbrev not in noise_words and len(abbrev) >= 3:
            keywords.append(abbrev)

    bio_methods = ["ubiquitination", "deubiquitinase", "immune checkpoint",
                   "tumor microenvironment", "T cell exhaustion"]
    for method in bio_methods:
        if method.lower() in research_content_text.lower():
            keywords.append(method)

    # 去重，保持顺序
    seen = set()
    unique_keywords = []
    for kw in keywords:
        kw_clean = kw.strip()
        if kw_clean not in seen and len(kw_clean) >= 3:
            seen.add(kw_clean)
            unique_keywords.append(kw_clean)

    return unique_keywords[:12]


# ============================================================================
# PubMed文献检索（研究方案专用）
# ============================================================================

def search_literature_for_research_content(
    hypothesis: str,
    research_content_text: str,
    max_results: int = 40
) -> Tuple[str, Dict[str, "Literature"]]:
    """
    为研究方案检索相关文献（默认检索2倍数量用于备选）
    """
    import time

    all_pmids = set()
    all_lits = []
    pmid_to_lit = {}

    keywords = extract_keywords_from_research(research_content_text)

    queries = []

    if keywords:
        top_kws = keywords[:3]
        queries.append(" ".join(top_kws[:2]))
        if len(top_kws) >= 3:
            queries.append(" ".join([top_kws[0], top_kws[2]]))

    disease_en = _extract_disease_en(hypothesis)
    if disease_en:
        queries.append(f"{disease_en} mouse model")
        queries.append(f"{disease_en} treatment mechanism")
        if keywords:
            queries.append(f"{disease_en} {keywords[0]}")

    if "小鼠" in research_content_text or "大鼠" in research_content_text or "mouse" in research_content_text.lower():
        if disease_en:
            queries.append(f"{disease_en} animal model protocol")

    if "临床" in research_content_text or "患者" in research_content_text:
        if disease_en:
            queries.append(f"{disease_en} clinical diagnosis criteria")

    print(f"  研究方案文献检索查询: {queries[:5]}")

    for query in queries[:6]:
        try:
            pmids = search_pubmed(query, max_results=10, years=5)
            new_pmids = [p for p in pmids if p not in all_pmids]
            all_pmids.update(new_pmids)

            if new_pmids:
                lits = fetch_details(new_pmids)
                for lit in lits:
                    all_lits.append(lit)
                    pmid_to_lit[lit.pmid] = lit

            time.sleep(0.35)
        except Exception as e:
            print(f"  查询失败: {query} - {e}")
            continue

        if len(all_lits) >= max_results:
            break

    lit_lines = []
    for lit in all_lits[:max_results]:
        first_author = lit.authors.split(';')[0].strip() if lit.authors else 'Unknown'
        lit_lines.append(
            f"PMID:{lit.pmid} | {first_author} et al., {lit.year}. "
            f"{lit.title} {lit.journal_abbrev or lit.journal}."
        )

    lit_text = "\n".join(lit_lines)
    print(f"  研究方案文献检索完成: {len(all_lits)} 篇")

    return lit_text, pmid_to_lit


def _extract_disease_en(hypothesis: str) -> str:
    """从假说中提取疾病英文名"""
    from config import DISEASE_KEYWORDS
    for disease_cn, keywords in DISEASE_KEYWORDS.items():
        if disease_cn in hypothesis:
            return keywords[0] if keywords else ""
    return ""


# ============================================================================
# 提示词生成函数（面上/青年/地区通用）
# ============================================================================

def _human_style_requirements() -> str:
    return """【人工写作风格要求】
1. 每一部分都要写得像有经验的研究者或基金申请人逐句推敲后的定稿，而不是自动拼接的模板化文本。
2. 句子长短适当变化，前后句之间要有自然衔接，避免连续使用同一类句式。
3. 解释要专业但易于理解，优先把复杂机制讲清楚，再追求术语密度，避免堆砌名词。
4. 避免空泛、套话和机械重复，尤其避免“值得注意的是”“不难发现”“综上所述”“提示了”“具有重要意义”等明显AI腔表达反复出现。
5. 各段都应体现明确主旨，首句点明本段核心，后续围绕该核心展开，不写无信息量过渡句。
6. 如同一术语反复出现，需在不影响准确性的前提下优化句式，避免整段显得僵硬重复。
7. 输出时默认已经过人工精修，请直接给出成熟、通顺、专业且可提交的版本。"""

def get_research_scheme_prompt(
    research_content_text: str,
    lit_text: str,
    project_type: str = "地区"
) -> str:
    """
    生成研究方案提示词（面上/青年：2.2；地区：3.1）
    """
    if project_type == "省课题":
        prompt = f"""请根据以下研究内容，先按原有总标题列总标题（加粗），然后请忽略研究内容的编号与分类，按里面所涉及的实验方法拆分，常见实验合并一起说明，不常见的实验稍微说明下，采用类似（1）方式对每个拆分的方法进行编号，请按SCI科研论文中实验方法部分描述每个实验步骤，需要更多试剂、数值与步骤等细节的说明（不需要包含来源公司与货号），不要用双引号的概念，每个方法说明200字-300字左右，要求一段话说明不要分点。每一段方法需要一个方法的标题（加粗），像PCR和Western blot等常规方法则采用简化的描述。请直接从实验操作步骤开始不要做额外的解释与说明，所有上标与下标均突出显示。时间用h/min/s。涉及临床样本的需要有明确且详细的纳入标准和排除标准并说明参考的最新诊断依据。涉及到细胞特殊造模的，需要有造模方法，涉及到动物的需要有饲养与造模方法，涉及到分组处理的，需要说明不同组分别如何处理（用①②进行分组编号，需要说明怎么干预、干预的剂量与时间、模型造模与干预需要提供近参考文献pubmed ID，参考文献尽量近五年的）。

【可用文献（用于诊断标准、造模方法、剂量和关键干预的PMID引用）】
{lit_text if lit_text else "（如需引用，请使用经PubMed可检索的真实PMID，并优先选近5年的文献）"}

{_human_style_requirements()}

【研究内容如下】
{research_content_text}

请直接输出实验方法正文。"""
        return prompt

    prompt = f"""请根据以下研究内容，生成研究方案。

【写作要求】
1. 先按原有总标题列总标题（加粗），然后忽略研究内容的编号与分类，按里面所涉及的实验方法拆分
2. 常见实验合并一起说明，不常见的稍微说明下
3. 采用（1）（2）（3）方式对每个拆分的方法进行编号
4. 按SCI科研论文中实验方法部分描述每个实验步骤，需要更多试剂、数值与步骤等细节（不需要包含来源公司与货号）
5. 不使用双引号引入概念，每个方法说明200字-300字左右，要求一段话说明不要分点
6. 每一段方法需要一个方法的标题（加粗），像PCR和Western blot等常规方法简化描述
7. 请直接从实验操作步骤开始不要做额外的解释与说明
8. 所有上标与下标均突出显示，时间用h/min/s
9. 涉及临床样本的需要有明确且详细的纳入标准和排除标准并说明参考的最新诊断依据
10. 涉及到动物的需要有饲养与造模方法
11. 涉及到分组处理的，需要说明不同组分别如何处理（用①②进行分组编号）
12. 临床标准、干预的剂量、模型造模提供近参考文献，使用[PMID:xxxxxxxx]格式引用（系统会自动转为PMID: xxxxxxxx格式），尽量近五年的一篇经典文献
13. 参考文献只在造模方法、干预剂量、临床诊断标准处引用，不要在常规实验步骤上引用
14. 不要输出参考文献列表（PMID标记会保留在引用位置，不生成参考文献列表）
15. 禁止使用箭头符号（如"→""←""↑""↓"等），改用文字表述（如"进而""从而""导致""促进"等）
16. 语言简洁专业，符合中文学术表述习惯，避免"值得注意的是""不难发现"等套话

【可用文献（用于造模/剂量/临床标准引用，使用[PMID:xxx]格式）】
{lit_text if lit_text else "（文献检索中，请使用已知的经典文献PMID）"}

{_human_style_requirements()}

【研究内容如下】
{research_content_text}

请直接输出研究方案正文，不要输出参考文献列表（参考文献会根据PMID自动生成）。"""

    return prompt


def get_innovation_prompt(research_content_text: str, project_type: str = "地区") -> str:
    """
    生成特色与创新点提示词（面上/青年：2.3；地区：4.特色与创新）
    """
    if project_type == "省课题":
        prompt = f"""请根据以下研究内容，为省课题申请书撰写“4. 本项目的特色与创新之处”部分。

【写作要求】
1. 必须分成“4.1 特色之处”和“4.2 创新之处”两个小部分，分别成段说明，不能混写。
2. “4.1 特色之处”重点说明本项目的研究对象选择、研究路径、技术组合、临床问题导向和前期基础承接性，突出项目为什么适合由当前团队完成。
3. “4.2 创新之处”重点说明尚未被充分报道的新机制、新模型、新评价体系或新干预策略，可列2-4条，每条先有简短小标题，再用2-3句话说明创新内涵与科学价值。
4. 不使用双引号引入概念，不使用箭头符号，不写空泛套话，语言保持学术、凝练、可评审。
5. 只输出正文，不要解释说明。

{_human_style_requirements()}

【研究内容如下】
{research_content_text}

请直接输出“4.1 特色之处”和“4.2 创新之处”正文。"""
        return prompt

    prompt = f"""请根据以下研究内容，按国家自然科学基金申请书的标准，说明该研究特色与创新之处。

【写作要求】
1. 特色之处：用一段话指出本课题是之前研究的延续（第一句话阐明什么是核心特色），结合了哪些前沿热点，应用了哪些关键技术，有什么研究意义
2. 创新之处：先罗列小标题（明确什么是本项目创新之处）再进行简短解释说明
3. 主要指出研究中哪些关键尚没有相关报道
4. 创新点的描述需要让人觉得有足够多的创新且可信
5. 不使用双引号引入概念，语言简洁有力
6. 创新点一般3-4条，每条有小标题（加粗）和2-3句解释
7. 禁止使用箭头符号（如"→""←""↑""↓"等），改用文字表述
8. 语言简洁，符合中文学术表述习惯，避免"值得注意的是""不难发现"等套话

{_human_style_requirements()}

【研究内容如下】
{research_content_text}

请直接输出特色与创新点正文。"""

    return prompt


def get_annual_plan_prompt(
    research_content_text: str,
    project_type: str = "地区"
) -> str:
    """
    生成年度研究计划提示词（面上/青年：2.4；地区：5.1）
    """
    config = PROJECT_TYPES.get(project_type, PROJECT_TYPES["地区"])
    duration = config["duration_years"]
    start_year = config["start_year"]
    end_year = config["end_year"]

    year_ranges = []
    for i in range(duration):
        y = start_year + i
        year_ranges.append(f"{y}年1月-{y}年12月")

    year_list_str = "\n".join([f"- 第{i+1}年：{yr}" for i, yr in enumerate(year_ranges)])

    prompt = f"""请根据以下研究内容，按国家自然科学基金申请书的标准，拟出年度研究计划。

【写作要求】
1. 从{start_year}年1月开始，按{duration}年时间，以年为单位
2. 年份格式参考：{year_ranges[0]}
3. 每个年度的计划，不要分点，用一段简短的话简单概括大致要做什么
4. 不要重复研究内容，不要以"本年度"开头
5. 计划中包含2篇SCI论文发表（分布在不同年份，不是每年都有）
6. 语言简洁，每个年度100-150字左右
7. 禁止使用箭头符号（如"→""←""↑""↓"等），改用文字表述
8. 语言符合中文学术表述习惯，避免"值得注意的是""不难发现"等套话

【年份安排】
{year_list_str}

{_human_style_requirements()}

【研究内容如下】
{research_content_text}

请直接输出年度研究计划正文，格式如下：
{year_ranges[0]}
（该年度计划内容...）

{year_ranges[1]}
（该年度计划内容...）
..."""

    return prompt


# ============================================================================
# v9新增：地区项目专用提示词生成函数
# ============================================================================

def get_research_objectives_prompt(
    hypothesis: str,
    research_content_text: str,
) -> str:
    """
    v9改进：生成研究目标提示词（地区项目 2.2）
    - 4个目标覆盖：临床验证→体外机制→信号通路→体内/转化
    - 每个目标：加粗标题（一句话）+ 2-3句说明（50-80字）
    - 末尾总结段（3-4句，100字左右）
    - 总字数约500-600字
    """
    prompt = f"""请根据以下研究假说和研究内容，为国家自然科学基金地区项目申请书撰写"研究目标"部分（2.2）。

【写作要求】
1. 列出4个具体研究目标（2.2.1、2.2.2、2.2.3、2.2.4），按以下逻辑递进：
   - 2.2.1：临床/表型验证目标——在患者样本或临床数据中验证核心分子的表达变化及其与预后的关系
   - 2.2.2：体外分子机制目标——在细胞模型中阐明核心分子调控疾病表型的直接机制
   - 2.2.3：信号通路/上下游目标——揭示核心分子发挥作用的具体信号通路及关键节点
   - 2.2.4：体内功能验证/转化目标——在动物模型中验证干预效果，评估转化潜力
2. 每个目标格式（简短为原则）：
   2.2.X 目标标题（一句话，15-25字，以"阐明/揭示/验证/评估"等动词开头）
   说明文字（1-2句，30-50字）：简要说明该目标的核心内容，不展开实验细节
3. 末尾加总结段（2-3句，约60-80字）：简要概括4个目标的整体逻辑和科学价值
4. 总字数控制在250-350字，语言简洁有力，避免重复研究内容的具体实验步骤细节
5. 目标描述要与研究内容高度对应，不要出现研究内容中没有的实验
6. 禁止使用箭头符号（如"→""←""↑""↓"等），改用文字表述（如"进而""从而""导致""促进"等）
7. 不使用双引号引入概念，语言符合中文学术表述习惯

【研究假说】
{hypothesis}

{_human_style_requirements()}

【研究内容】
{research_content_text}

请直接输出研究目标正文（2.2.1至2.2.4及总结段落），不要输出任何解释或说明。"""

    return prompt


def get_key_questions_prompt(
    hypothesis: str,
    research_content_text: str,
) -> str:
    """
    v9改进：生成拟解决的关键科学问题提示词（地区项目 2.3）
    - 3个问题层层递进：分子机制→信号通路→功能/转化
    - 每个问题：疑问句标题（加粗）+ 3-4句说明（100-150字）
    - 总字数约400-500字
    """
    prompt = f"""请根据以下研究假说和研究内容，为国家自然科学基金地区项目申请书撰写"拟解决的关键科学问题"部分（2.3）。

【写作要求】
1. 列出3个关键科学问题（2.3.1、2.3.2、2.3.3），按以下逻辑递进：
   - 2.3.1：核心分子的直接作用机制问题——"XXX如何直接调控YYY？"（分子层面）
   - 2.3.2：信号通路与上下游调控问题——"XXX通过何种信号通路发挥作用？"（通路层面）
   - 2.3.3：体内功能与转化价值问题——"靶向XXX能否在体内改善YYY？"（功能/转化层面）
2. 每个问题格式：
   2.3.X 问题标题（疑问句，20-30字，直接点明核心科学问题）
   说明文字（3-4句，100-150字）：
   ① 该问题的科学背景（目前已知什么）
   ② 现有研究的空白或争议（还不知道什么）
   ③ 本研究拟如何解决该问题（用什么方法/策略）
   ④ 解决该问题的科学意义
3. 三个问题之间要有明确的逻辑递进关系，后一个问题建立在前一个问题的基础上
4. 总字数约400-500字，语言精炼，突出科学性和创新性
5. 问题要真正关键，是本研究的核心难点，而非常规实验问题
6. 禁止使用箭头符号（如"→""←""↑""↓"等），改用文字表述
7. 不使用双引号引入概念，语言符合中文学术表述习惯

【研究假说】
{hypothesis}

{_human_style_requirements()}

【研究内容】
{research_content_text}

请直接输出关键科学问题正文（2.3.1至2.3.3），不要输出任何解释或说明。"""

    return prompt


def get_technical_roadmap_prompt(
    research_content_text: str,
    project_type: str = "地区",
) -> str:
    """
    v9改进：生成技术路线提示词（地区项目 3.2）
    - 分阶段描述（临床→体外→体内→转化），每阶段有明确技术手段
    - 强调阶段间逻辑衔接
    - 总字数300-400字，流畅段落
    """
    if project_type == "省课题":
        prompt = """省课题模式下，3.2“技术路线”部分默认留空，由申请人自行绘制技术路线图。

【写作要求】
1. 本部分不要生成任何正文描述。
2. 不要输出段落、标题、图注或说明。
3. 交付时将该位置保留为空白。

请保持留空。"""
        return prompt

    prompt = f"""请根据以下研究内容，为国家自然科学基金地区项目申请书撰写"技术路线"部分（3.2）。

【写作要求】
1. 用流畅的段落（不分点）描述技术路线，总字数300-400字
2. 按以下四个阶段依次描述，每个阶段1-2句话，说明核心技术手段和预期结果：
   - 第一阶段（临床验证）：利用患者样本/临床数据，通过何种检测手段，验证何种表达变化
   - 第二阶段（体外机制）：在何种细胞模型中，通过过表达/敲低/敲除等手段，验证何种功能表型
   - 第三阶段（信号通路）：通过免疫共沉淀/ChIP/质谱等手段，揭示何种上下游调控关系
   - 第四阶段（体内验证）：在何种动物模型中，通过何种干预手段，验证何种体内效果
3. 阶段之间要有明确的逻辑衔接语（"在此基础上"、"进一步"、"最终"等）
4. 说明各阶段结果如何相互印证，形成完整的证据链
5. 末尾一句话说明整体技术路线的科学严谨性
6. 注意：不要分点列举，要用连贯的叙述性段落；不要出现"图X"等图片引用
7. 禁止使用箭头符号（如"→""←""↑""↓"等），改用文字表述（如"在此基础上""进一步""最终"等）
8. 不使用双引号引入概念，语言符合中文学术表述习惯

{_human_style_requirements()}

【研究内容如下】
{research_content_text}

请直接输出技术路线正文（连贯段落，300-400字），不要输出任何解释或说明。"""

    return prompt


def get_key_technologies_prompt(
    research_content_text: str,
    lit_text: str = "",
    project_type: str = "地区",
) -> str:
    """
    v9改进：生成关键技术说明提示词（地区项目 3.3）
    - 3个技术：原理+应用+难点+解决方案，每个150-200字
    - 选择真正有技术难度的核心技术，非常规实验
    - 总字数约500-600字
    """
    if project_type == "省课题":
        prompt = f"""请根据以下实验说明，为省课题申请书撰写“3.3 关键技术说明”。

【写作要求】
1. 按（1）（2）（3）...编号依次撰写关键技术，每个技术单独一段，保持简洁、专业，不分点。
2. 每段先写技术名称，再用一段话概括其关键技术细节、应用场景、难点控制和质量判定。临床样本技术必须写明纳入标准、排除标准、参考的最新诊断依据；细胞特殊造模必须写清造模方法；动物实验必须写清饲养、造模和分组处理方法。
3. 若研究内容或参考资料中已经包含剂量、模型、诊断标准或文献线索，请查询并转换为[PMID:xxxx]格式写入；优先使用近5年的真实PubMed文献。
4. 常规方法不作为关键技术重点展开，优先选择真正决定研究成败的关键节点技术、模型或评价体系。
5. 不使用双引号引入概念，不使用箭头符号，不输出参考文献列表。

【可用文献（用于模型、剂量、诊断标准和关键干预的PMID引用）】
{lit_text if lit_text else "（如需引用，请使用PubMed可检索的真实PMID，并优先选近5年的文献）"}

{_human_style_requirements()}

【实验说明如下】
{research_content_text}

请直接输出“3.3 关键技术说明”正文。"""
        return prompt

    prompt = f"""请根据以下研究内容，为国家自然科学基金地区项目申请书撰写"关键技术说明"部分（3.3）。

【写作要求】
1. 从研究内容中识别3个最关键、最有技术难度的实验技术（3.3.1、3.3.2、3.3.3）
   - 优先选择：基因编辑技术（CRISPR/Cas9）、单细胞测序、蛋白质互作鉴定（Co-IP/质谱）、
     动物模型构建、类器官技术、高通量筛选等有技术含量的方法
   - 避免选择：Western blot、RT-PCR、细胞增殖实验等常规实验
2. 每个技术格式：
   3.3.X 技术名称（10-15字，准确描述技术）
   说明文字（150-200字），必须包含以下四个要素：
   ① 技术原理（1-2句）：简述该技术的核心原理
   ② 本研究中的具体应用（2-3句）：说明在本研究的哪个实验中如何具体使用该技术，
      包括实验对象、操作要点、预期获得的数据类型
   ③ 技术难点（1-2句）：指出该技术在本研究中面临的具体技术挑战
   ④ 解决方案（1-2句）：说明已有的技术储备或拟采用的解决策略
3. 三个技术之间不要重复，应覆盖不同的研究阶段（如：临床样本处理技术、体外机制研究技术、体内验证技术）
4. 总字数约500-600字，语言专业，体现技术深度和可行性
5. 禁止使用箭头符号（如"→""←""↑""↓"等），改用文字表述
6. 不使用双引号引入概念，语言符合中文学术表述习惯

【研究内容如下】
{research_content_text}

请直接输出关键技术说明正文（3.3.1至3.3.3），不要输出任何解释或说明。"""

    return prompt


def get_feasibility_prompt(
    hypothesis: str,
    research_content_text: str,
) -> str:
    """
    v9改进：生成可行性分析提示词（地区项目 3.4）
    - 三方面：设备/样本条件 + 团队结构 + 理论/技术基础
    - 每方面120-180字，有具体论据
    - 总字数约400-500字
    """
    prompt = f"""请根据以下研究假说和研究内容，为国家自然科学基金地区项目申请书撰写"可行性分析"部分（3.4）。

【写作要求】
1. 从三个方面分析可行性，用(1)(2)(3)编号，每方面120-180字：

   (1) 科研基础条件具备——设备先进、样本充足
   必须包含：
   - 实验室已具备的关键仪器设备（结合研究内容中涉及的技术，列举2-3种核心设备）
   - 临床样本来源（说明样本类型、数量规模、伦理保障）
   - 数据库/生物信息学资源（如有）

   (2) 团队结构合理、人力资源有保障
   必须包含：
   - 申请人的专业背景和核心技术能力（结合研究内容中的关键技术）
   - 合作者/团队成员的互补性专业背景（临床+基础，或不同技术方向）
   - 研究生/技术人员配置

   (3) 理论依据充分、技术路线可行
   必须包含：
   - 前期研究基础（结合研究假说，说明已有的预实验数据或发表成果支持）
   - 关键技术的已有储备（说明团队已掌握研究内容中的核心技术）
   - 理论依据（说明研究假说有充分的文献支持）

2. 语言简洁有力，每个论点要有具体支撑，避免空泛表述
3. 机构名称用"申请人所在单位"代替，保持通用性
4. 总字数约400-500字
5. 禁止使用箭头符号（如"→""←""↑""↓"等），改用文字表述
6. 不使用双引号引入概念，语言符合中文学术表述习惯

【研究假说】
{hypothesis}

{_human_style_requirements()}

【研究内容】
{research_content_text}

请直接输出可行性分析正文（三个方面），不要输出任何解释或说明。"""

    return prompt


def get_expected_outcomes_prompt(
    research_content_text: str,
    project_type: str = "地区",
) -> str:
    """
    v9改进：生成预期研究成果提示词（地区项目 5.2）
    - 三类成果：科学发现 + SCI论文（量化）+ 人才培养
    - 每条80-120字，有具体量化指标
    - 总字数约300-400字
    """
    if project_type == "省课题":
        prompt = f"""请根据以下研究内容，为海南省自然科学基金面上项目申请书撰写"预期研究结果"部分。

【写作要求】
1. 列出3条预期研究成果，用(1)(2)(3)编号，每条80-120字，内容与标题之间不留空行，连续书写：

   (1) 科学研究成果
   必须包含：本研究将阐明的核心分子机制（结合研究假说），主要科学发现的具体内容（2-3个关键发现点），研究成果的科学价值。

   (2) 学术论文
   必须包含：项目执行期内发表SCI收录论文1篇。说明拟投稿的期刊方向和研究内容方向（与研究内容对应）。注意：SCI论文数量统一为1篇。

   (3) 人才培养与成果转化
   必须包含：培养硕士研究生或科研骨干的具体计划，掌握的核心技术能力，研究成果的临床转化前景。

2. 语言简洁，数字具体，避免空泛表述
3. 成果描述要与研究内容高度对应
4. 总字数约300字
5. 禁止使用箭头符号，不使用双引号引入概念
6. 每条成果标题与内容之间不留空行，连续书写

{_human_style_requirements()}

【研究内容如下】
{research_content_text}

请直接输出预期研究结果正文（三条成果），不要输出任何解释或说明。"""
        return prompt

    config = PROJECT_TYPES.get(project_type, PROJECT_TYPES["地区"])
    duration = config["duration_years"]

    prompt = f"""请根据以下研究内容，为国家自然科学基金地区项目申请书撰写"预期研究成果"部分（5.2）。

【写作要求】
1. 列出3条预期研究成果，用(1)(2)(3)编号，每条80-120字：

   (1) 科学研究成果（核心科学发现）
   必须包含：
   - 本研究将系统阐明的核心科学问题（结合研究假说，说明将揭示的分子机制）
   - 主要科学发现的具体内容（2-3个关键发现点，与研究内容对应）
   - 研究成果的科学价值（对领域认知的推进）

   (2) 学术论文（量化指标明确）
   必须包含：
   - 发表SCI论文数量：{duration}年内发表2-3篇SCI论文
   - 质量要求：至少1篇发表于影响因子≥5分的期刊，说明拟投稿的期刊方向（如肿瘤学、分子生物学等）
   - 论文内容方向：简述每篇论文的主要研究内容（与研究内容的各部分对应）

   (3) 人才培养（具体可量化）
   必须包含：
   - 培养研究生数量：培养硕士/博士研究生2名
   - 培养目标：掌握的核心技术能力（结合研究内容中的关键技术，列举2-3种）
   - 培养意义：为相关领域输送专业人才

2. 语言简洁，数字具体，避免空泛表述
3. 成果描述要与研究内容高度对应，体现研究的科学价值和社会意义
4. 总字数约300-400字
5. 禁止使用箭头符号（如"→""←""↑""↓"等），改用文字表述
6. 不使用双引号引入概念，语言符合中文学术表述习惯

{_human_style_requirements()}

【研究内容如下】
{research_content_text}

请直接输出预期研究成果正文（三条成果），不要输出任何解释或说明。"""

    return prompt


def get_research_content_integration_prompt(
    research_content_text: str,
    research_scheme: str,
    innovation: str,
    annual_plan: str,
    project_type: str = "地区"
) -> str:
    """
    生成研究内容整合审核提示词
    """
    prompt = f"""请审核并优化以下国家自然科学基金申请书的研究内容部分，直接给出修改后的完整内容。

【审核要点】
1. 2.1研究内容：直接整理研究内容放入，保持原有内容
2. 2.2研究方案：检查实验方法描述是否规范，分组是否清晰，引用格式是否正确（[PMID:xxx]）
3. 2.3特色与创新点：检查特色描述是否有故事感，创新点是否有小标题且可信
4. 2.4年度研究计划：检查年份是否正确（{PROJECT_TYPES[project_type]['plan_period']}），是否包含SCI论文发表
5. 整体语言：通顺流畅，无AI味，符合中文学术表述

【2.1 研究内容（原文）】
{research_content_text}

【2.2 研究方案（待审核）】
{research_scheme}

【2.3 特色与创新点（待审核）】
{innovation}

【2.4 年度研究计划（待审核）】
{annual_plan}

请直接输出审核优化后的完整研究内容（包含2.1、2.2、2.3、2.4四个部分）。"""

    return prompt


# ============================================================================
# PMID引用处理（研究方案专用）
# ============================================================================

def process_research_citations(
    text: str,
    pmid_to_lit: Dict[str, "Literature"]
) -> Tuple[str, List["Literature"]]:
    """
    处理研究方案中的PMID引用
    """
    citation_positions = []
    for match in re.finditer(r'\[PMID:(\d+)\]', text):
        pmid = match.group(1)
        if pmid in pmid_to_lit:
            citation_positions.append((match.start(), pmid, match.group(0)))
        else:
            print(f"  PMID {pmid} 不在预检索文献中，尝试直接获取...")
            try:
                lits = fetch_details([pmid])
                if lits:
                    pmid_to_lit[pmid] = lits[0]
                    citation_positions.append((match.start(), pmid, match.group(0)))
                    print(f"  成功获取 PMID {pmid}: {lits[0].title[:50]}...")
            except Exception as e:
                print(f"  获取 PMID {pmid} 失败: {e}")

    if not citation_positions:
        return text, []

    seen = set()
    ordered_pmids = []
    for pos, pmid, _ in sorted(citation_positions, key=lambda x: x[0]):
        if pmid not in seen and pmid in pmid_to_lit:
            seen.add(pmid)
            ordered_pmids.append(pmid)

    pmid_to_new_idx = {pmid: idx for idx, pmid in enumerate(ordered_pmids, 1)}
    cited_lits = [pmid_to_lit[pmid] for pmid in ordered_pmids]

    for pmid in ordered_pmids:
        new_idx = pmid_to_new_idx[pmid]
        text = text.replace(f"[PMID:{pmid}]", f"[TEMPREF{new_idx}]")

    text = re.sub(r'\[TEMPREF(\d+)\]', r'[\1]', text)

    print(f"  研究方案引用处理完成: {len(cited_lits)} 篇参考文献")
    return text, cited_lits


# ============================================================================
# Word文档写入函数
# ============================================================================

def is_section_title(text: str) -> bool:
    """判断是否是研究内容的章节标题"""
    text = text.strip()
    # 2.1, 2.2, 2.3, 2.4, 3.1, 3.2, 3.3, 3.4, 4., 5.1, 5.2 格式
    if re.match(r'^[2-5]\.[0-9]', text):
        return True
    # 参考文献
    if text.startswith('参考文献'):
        return True
    return False


def is_secondary_title_line(text: str) -> bool:
    """
    判断是否是二级标题行（x.x 格式，如 1.1, 2.2, 3.1 等）
    v11新增：二级标题统一加粗

    规则：
    - 匹配 x.x 格式（如 1.1, 2.2, 3.1）后跟空格和中文
    - 不匹配 x.x.x 格式（三级标题不加粗）
    """
    text = text.strip()
    if re.match(r'^[1-9]\.\d+\s+[\u4e00-\u9fff]', text):
        if not re.match(r'^[1-9]\.\d+\.\d+', text):
            return True
    return False


def is_reference_line(text: str) -> bool:
    """判断是否是参考文献行"""
    return bool(re.match(r'^\[\d+\]', text.strip()))


def apply_paragraph_format(paragraph, is_title: bool = False, is_reference: bool = False):
    """应用段落格式（与grant_writer.py保持一致）"""
    from docx.enum.text import WD_LINE_SPACING
    pf = paragraph.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
    pf.line_spacing = DOC_FORMAT["line_spacing"]
    pf.space_before = DOC_FORMAT["space_before"]
    pf.space_after = DOC_FORMAT["space_after"]
    if is_title or is_reference:
        pf.first_line_indent = Cm(0)
    else:
        pf.first_line_indent = DOC_FORMAT["first_line_indent"]


def apply_run_format(run, superscript: bool = False):
    """应用字符格式（与grant_writer.py保持一致）"""
    run.font.size = DOC_FORMAT["font_size"]
    run.font.name = DOC_FORMAT["chinese_font"]

    if run._element.rPr is None:
        run._element.get_or_add_rPr()

    rFonts = run._element.rPr.rFonts
    if rFonts is None:
        rFonts = OxmlElement('w:rFonts')
        run._element.rPr.append(rFonts)

    rFonts.set(qn('w:eastAsia'), DOC_FORMAT["chinese_font"])
    rFonts.set(qn('w:ascii'), DOC_FORMAT["english_font"])
    rFonts.set(qn('w:hAnsi'), DOC_FORMAT["english_font"])

    if superscript:
        run.font.superscript = True


def add_formatted_paragraph(doc, text: str, is_title: bool = False,
                            is_reference: bool = False, force_bold: bool = False):
    """
    添加格式化段落，支持加粗和上标引用
    v11新增：force_bold 参数，用于二级标题（x.x格式）整行加粗
    """
    para = doc.add_paragraph()
    apply_paragraph_format(para, is_title=is_title, is_reference=is_reference)

    pattern = r'(\*\*[^*]+\*\*|\[\d+(?:[-,]\d+)*\])'
    parts = re.split(pattern, text)

    for part in parts:
        if not part:
            continue

        if part.startswith('**') and part.endswith('**'):
            run = para.add_run(part[2:-2])
            run.bold = True
            apply_run_format(run)
        elif re.match(r'^\[\d+(?:[-,]\d+)*\]$', part):
            if not is_reference:
                run = para.add_run(part)
                apply_run_format(run, superscript=True)
            else:
                run = para.add_run(part)
                apply_run_format(run)
        else:
            run = para.add_run(part)
            # v11：force_bold 用于二级标题整行加粗
            run.bold = force_bold
            apply_run_format(run)

    return para


def copy_paragraph_to_doc(source_para, target_doc):
    """
    复制段落到目标文档（v10修复：完整保留模板颜色）

    关键逻辑：
        深度复制整个 pPr 和每个 run 的 rPr XML 元素，
        确保 w:color（蓝色/红色等）、w:rFonts、w:sz 等所有格式完整保留。
    """
    from copy import deepcopy

    new_para = target_doc.add_paragraph()

    if source_para.style:
        try:
            new_para.style = source_para.style
        except:
            pass

    # 深度复制段落级别XML（pPr），保留所有段落格式
    source_pPr = source_para._element.pPr
    if source_pPr is not None:
        new_pPr = deepcopy(source_pPr)
        existing_pPr = new_para._element.pPr
        if existing_pPr is not None:
            new_para._element.remove(existing_pPr)
        new_para._element.insert(0, new_pPr)

    # 深度复制每个run（完整保留所有格式包括颜色）
    for source_run in source_para.runs:
        new_run = new_para.add_run(source_run.text)
        source_rPr = source_run._element.rPr
        if source_rPr is not None:
            new_rPr = deepcopy(source_rPr)
            existing_rPr = new_run._element.rPr
            if existing_rPr is not None:
                new_run._element.remove(existing_rPr)
            new_run._element.insert(0, new_rPr)

    return new_para


def insert_research_content_to_template(
    template_path: str,
    project_type: str,
    content_text: str,
    output_path: str
) -> None:
    """
    将研究内容插入到文档的"研究内容"部分（v14：原位填写，不创建新文档）

    参数：
        template_path: 模板文件路径（可以是原始模板，也可以是已填写立项依据的文档）
        project_type: 项目类型（面上/青年/地区）
        content_text: 研究内容文本（含研究方案、特色创新、年度计划等）
        output_path: 输出文件路径

    关键逻辑（v14 原位填写）：
        1. 将 template_path 复制到 output_path（保护原始文件）
        2. 打开副本，找到研究内容填写区域
        3. 删除区域内的空白占位段落
        4. 在区域开始标记之后原位插入新段落
        5. 保存输出文件
        6. 模板原有文字、格式、颜色 100% 保留

    地区项目说明：
        地区项目的研究内容分为多个子区域（研究内容、研究方案、特色创新、年度计划），
        content_text 会被整体写入 research_content 区域。
        如需分区域填写，请直接调用 fill_template_inplace() 并传入完整 sections 字典。
    """
    # 对于面上/青年项目，研究内容写入 research_content 区域
    # 对于地区项目，研究内容写入 research_content 区域（其余子区域由 main.py 单独处理）
    fill_template_inplace(
        template_path=template_path,
        sections={"research_content": content_text},
        output_path=output_path,
        project_type=project_type,
    )
    print(f"  研究内容已写入: {output_path}")


# ============================================================================
# 参考文献生成
# ============================================================================

def generate_reference_list(cited_lits: List["Literature"]) -> str:
    """生成参考文献列表文本"""
    if not cited_lits:
        return ""
    lines = ["参考文献"]
    for i, lit in enumerate(cited_lits, 1):
        lines.append(f"[{i}] {lit.to_vancouver()}")
    return "\n".join(lines)


# ============================================================================
# 主要生成函数
# ============================================================================

def generate_research_content_prompts(
    hypothesis: str,
    research_content_text: str,
    project_type: str = "地区",
    search_literature: bool = True
) -> Dict:
    """
    生成研究内容各部分的提示词

    v9变更：
        - 地区项目：生成11个提示词（含7个新增部分）
        - 面上/青年项目：生成4个提示词（与v7相同）

    参数：
        hypothesis: 研究假说
        research_content_text: 研究内容原文（2.1部分）
        project_type: 项目类型
        search_literature: 是否检索PubMed文献

    返回（地区项目）：
        {
            "scheme_prompt": 研究方案提示词（3.1）,
            "innovation_prompt": 特色与创新点提示词（4.）,
            "annual_plan_prompt": 年度研究计划提示词（5.1）,
            "research_objectives_prompt": 研究目标提示词（2.2）,
            "key_questions_prompt": 关键科学问题提示词（2.3）,
            "technical_roadmap_prompt": 技术路线提示词（3.2）,
            "key_technologies_prompt": 关键技术说明提示词（3.3）,
            "feasibility_prompt": 可行性分析提示词（3.4）,
            "expected_outcomes_prompt": 预期研究成果提示词（5.2）,
            "lit_text": 文献文本,
            "pmid_to_lit": PMID映射,
        }

    返回（面上/青年项目）：
        {
            "scheme_prompt": 研究方案提示词（2.2）,
            "innovation_prompt": 特色与创新点提示词（2.3）,
            "annual_plan_prompt": 年度研究计划提示词（2.4）,
            "lit_text": 文献文本,
            "pmid_to_lit": PMID映射,
        }
    """
    print(f"\n{'='*50}")
    print(f"生成研究内容提示词 ({project_type}项目) v9")
    print(f"{'='*50}")

    lit_text = ""
    pmid_to_lit = {}

    if search_literature:
        print("\n检索研究方案相关文献...")
        try:
            lit_text, pmid_to_lit = search_literature_for_research_content(
                hypothesis, research_content_text
            )
        except Exception as e:
            print(f"文献检索失败: {e}，将使用空文献列表")

    # 通用提示词（面上/青年/地区都需要）
    scheme_prompt = get_research_scheme_prompt(research_content_text, lit_text, project_type)
    innovation_prompt = get_innovation_prompt(research_content_text, project_type)
    annual_plan_prompt = get_annual_plan_prompt(research_content_text, project_type)

    result = {
        "scheme_prompt": scheme_prompt,
        "innovation_prompt": innovation_prompt,
        "annual_plan_prompt": annual_plan_prompt,
        "lit_text": lit_text,
        "pmid_to_lit": pmid_to_lit,
    }

    # v9新增：地区项目专用提示词
    if project_type in {"地区", "省课题"}:
        research_objectives_prompt = get_research_objectives_prompt(hypothesis, research_content_text)
        key_questions_prompt = get_key_questions_prompt(hypothesis, research_content_text)
        technical_roadmap_prompt = get_technical_roadmap_prompt(research_content_text, project_type)
        key_technologies_prompt = get_key_technologies_prompt(research_content_text, lit_text, project_type)
        feasibility_prompt = get_feasibility_prompt(hypothesis, research_content_text)
        expected_outcomes_prompt = get_expected_outcomes_prompt(research_content_text, project_type)

        result.update({
            "research_objectives_prompt": research_objectives_prompt,
            "key_questions_prompt": key_questions_prompt,
            "technical_roadmap_prompt": technical_roadmap_prompt,
            "key_technologies_prompt": key_technologies_prompt,
            "feasibility_prompt": feasibility_prompt,
            "expected_outcomes_prompt": expected_outcomes_prompt,
        })

        print(f"\n提示词生成完成 ({project_type}项目 v9):")
        print(f"  - 研究方案提示词(3.1): {len(scheme_prompt)} 字符")
        print(f"  - 特色与创新点提示词(4.): {len(innovation_prompt)} 字符")
        print(f"  - 年度研究计划提示词(5.1): {len(annual_plan_prompt)} 字符")
        print(f"  - 研究目标提示词(2.2): {len(research_objectives_prompt)} 字符")
        print(f"  - 关键科学问题提示词(2.3): {len(key_questions_prompt)} 字符")
        print(f"  - 技术路线提示词(3.2): {len(technical_roadmap_prompt)} 字符")
        print(f"  - 关键技术说明提示词(3.3): {len(key_technologies_prompt)} 字符")
        print(f"  - 可行性分析提示词(3.4): {len(feasibility_prompt)} 字符")
        print(f"  - 预期研究成果提示词(5.2): {len(expected_outcomes_prompt)} 字符")
        print(f"  - 可用文献: {len(pmid_to_lit)} 篇")
    else:
        print(f"\n提示词生成完成 ({project_type}项目):")
        print(f"  - 研究方案提示词: {len(scheme_prompt)} 字符")
        print(f"  - 特色与创新点提示词: {len(innovation_prompt)} 字符")
        print(f"  - 年度研究计划提示词: {len(annual_plan_prompt)} 字符")
        print(f"  - 可用文献: {len(pmid_to_lit)} 篇")

    return result


def _convert_pmid_markers(text: str) -> str:
    """
    v7：将研究内容中的 [PMID:12345678] 转换为纯文本 PMID: 12345678
    """
    return re.sub(r'\[PMID:(\d+)\]', r'PMID: \1', text)


def process_and_write_research_content(
    template_path: str,
    project_type: str,
    research_content_text: str,
    research_scheme_text: str,
    innovation_text: str,
    annual_plan_text: str,
    pmid_to_lit: Dict,
    output_path: str,
    rationale_docx_path: Optional[str] = None,
    # v9新增：地区项目专用参数
    research_objectives_text: Optional[str] = None,
    key_questions_text: Optional[str] = None,
    technical_roadmap_text: Optional[str] = None,
    key_technologies_text: Optional[str] = None,
    feasibility_text: Optional[str] = None,
    expected_outcomes_text: Optional[str] = None,
) -> Tuple[str, List["Literature"]]:
    """
    处理研究内容并写入Word文档

    v9变更：
        - 地区项目：整合11个部分（含7个新增部分）
        - 面上/青年项目：保持v7的4个部分结构

    参数：
        template_path: 模板文件路径
        project_type: 项目类型
        research_content_text: 2.1研究内容原文
        research_scheme_text: AI生成的研究方案（面上/青年：2.2；地区：3.1）
        innovation_text: AI生成的特色与创新点（面上/青年：2.3；地区：4.）
        annual_plan_text: AI生成的年度研究计划（面上/青年：2.4；地区：5.1）
        pmid_to_lit: PMID到文献的映射
        output_path: 输出文件路径
        rationale_docx_path: 立项依据docx路径（v7/v8/v9：写入立项依据docx，合并为单一文档）
        research_objectives_text: v9地区项目：2.2研究目标
        key_questions_text: v9地区项目：2.3关键科学问题
        technical_roadmap_text: v9地区项目：3.2技术路线
        key_technologies_text: v9地区项目：3.3关键技术说明
        feasibility_text: v9地区项目：3.4可行性分析
        expected_outcomes_text: v9地区项目：5.2预期研究成果

    返回：
        (完整文本, 空列表)
    """
    print(f"\n处理研究内容并写入文档（v9模式）...")

    # v7/v8/v9：将 [PMID:xxx] 转换为纯文本 PMID: xxx
    processed_scheme = _convert_pmid_markers(research_scheme_text)
    pmid_count = len(re.findall(r'PMID: \d+', processed_scheme))
    if pmid_count > 0:
        print(f"  已将 {pmid_count} 处 [PMID:xxx] 转换为 PMID: xxx 格式")

    cited_lits: List["Literature"] = []

    proj_config = PROJECT_TYPES[project_type]
    plan_period = proj_config["plan_period"]

    # ---- 根据项目类型构建完整内容 ----
    if project_type == "地区":
        # v9：地区项目完整结构（11个部分）
        full_content = _build_diqv_content(
            research_content_text=research_content_text,
            research_objectives_text=research_objectives_text,
            key_questions_text=key_questions_text,
            processed_scheme=processed_scheme,
            technical_roadmap_text=technical_roadmap_text,
            key_technologies_text=key_technologies_text,
            feasibility_text=feasibility_text,
            innovation_text=innovation_text,
            annual_plan_text=annual_plan_text,
            expected_outcomes_text=expected_outcomes_text,
            plan_period=plan_period,
        )
    else:
        # 面上/青年项目：保持v7结构（4个部分）
        full_content = f"""2.1 研究内容
{research_content_text.strip()}

2.2 研究方案
{processed_scheme.strip()}

2.3 特色与创新点
{innovation_text.strip()}

2.4 年度研究计划（{plan_period}）
{_strip_section_header(annual_plan_text, ["2.4", "年度研究计划"]).strip()}"""

    # ---- 写入文档 ----
    # v14：地区项目分区域填写（5个区域），面上/青年项目整体写入 research_content 区域
    target_path = rationale_docx_path if (rationale_docx_path and os.path.exists(rationale_docx_path)) else None
    src_path = target_path if target_path else template_path
    dst_path = target_path if target_path else output_path

    if target_path:
        print(f"  v9模式：将研究内容写入立项依据docx: {os.path.basename(target_path)}")
    else:
        print(f"  兼容模式：将研究内容写入独立docx: {os.path.basename(output_path)}")

    if project_type == "地区":
        # v14：地区项目分5个区域原位填写
        # research_content 区域：2.1研究内容 + 2.2研究目标 + 2.3关键科学问题
        rc_parts = [research_content_text.strip()]
        if research_objectives_text:
            rc_parts.append(research_objectives_text.strip())
        if key_questions_text:
            rc_parts.append(key_questions_text.strip())
        rc_content = "\n\n".join(rc_parts)
        rc_content = re.sub(r'\n{3,}', '\n\n', rc_content)

        # research_scheme 区域：3.1研究方案 + 3.2技术路线 + 3.3关键技术 + 3.4可行性
        rs_parts = [processed_scheme.strip()]
        if technical_roadmap_text:
            rs_parts.append(technical_roadmap_text.strip())
        if key_technologies_text:
            rs_parts.append(key_technologies_text.strip())
        if feasibility_text:
            rs_parts.append(feasibility_text.strip())
        rs_content = "\n\n".join(rs_parts)
        rs_content = re.sub(r'\n{3,}', '\n\n', rs_content)

        # innovation 区域：4. 特色与创新之处
        inn_content = innovation_text.strip()

        # annual_plan 区域：5.1年度研究计划 + 5.2预期研究成果
        ap_parts = [_strip_section_header(annual_plan_text, ['5.1', '年度研究计划']).strip()]
        if expected_outcomes_text:
            ap_parts.append(expected_outcomes_text.strip())
        ap_content = "\n\n".join(ap_parts)
        ap_content = re.sub(r'\n{3,}', '\n\n', ap_content)

        fill_template_inplace(
            template_path=src_path,
            sections={
                "research_content": rc_content,
                "research_scheme": rs_content,
                "innovation": inn_content,
                "annual_plan": ap_content,
            },
            output_path=dst_path,
            project_type="地区",
        )
        print(f"  地区项目研究内容已分4区域写入: {dst_path}")
    else:
        # 面上/青年：整体写入 research_content 区域
        insert_research_content_to_template(
            template_path=src_path,
            project_type=project_type,
            content_text=full_content,
            output_path=dst_path,
        )

    return full_content, cited_lits


def _strip_section_header(text: str, keywords: list) -> str:
    """
    去除文本开头可能存在的章节标题行，避免写入时重复。
    例如 annual_plan_text 如果以 "5.1 年度研究计划" 开头，
    而外层已经写了 "5.1 年度研究计划（period）"，则去掉内部的重复行。
    """
    lines = text.strip().splitlines()
    if not lines:
        return text
    first = lines[0].strip()
    # 如果第一行包含所有关键词，认为是重复标题，去掉
    if all(kw in first for kw in keywords):
        return "\n".join(lines[1:]).strip()
    return text


def _build_diqv_content(
    research_content_text: str,
    research_objectives_text: Optional[str],
    key_questions_text: Optional[str],
    processed_scheme: str,
    technical_roadmap_text: Optional[str],
    key_technologies_text: Optional[str],
    feasibility_text: Optional[str],
    innovation_text: str,
    annual_plan_text: str,
    expected_outcomes_text: Optional[str],
    plan_period: str,
) -> str:
    """
    v9：构建地区项目完整研究内容文本（11个部分）

    地区项目结构：
    2. 项目的研究内容、研究目标，以及拟解决的关键科学问题
      2.1 研究内容
      2.2 研究目标（v9新增）
      2.3 拟解决的关键科学问题（v9新增）
    3. 拟采取的研究方案及可行性分析
      3.1 研究方案（v9新增，原v7的"研究方案"）
      3.2 技术路线（v9新增）
      3.3 关键技术说明（v9新增）
      3.4 可行性分析（v9新增）
    4. 本项目的特色与创新之处
    5. 年度研究计划及预期研究结果
      5.1 年度研究计划
      5.2 预期研究成果（v9新增）
    """
    parts = []

    # 2.1 研究内容
    parts.append(research_content_text.strip())

    # 2.2 研究目标（v9新增）
    if research_objectives_text:
        parts.append(research_objectives_text.strip())

    # 2.3 拟解决的关键科学问题（v9新增）
    if key_questions_text:
        parts.append(key_questions_text.strip())

    # 3.1 研究方案
    parts.append(processed_scheme.strip())

    # 3.2 技术路线（v9新增）
    if technical_roadmap_text:
        parts.append(technical_roadmap_text.strip())

    # 3.3 关键技术说明（v9新增）
    if key_technologies_text:
        parts.append(key_technologies_text.strip())

    # 3.4 可行性分析（v9新增）
    if feasibility_text:
        parts.append(feasibility_text.strip())

    # 4. 特色与创新之处
    parts.append(innovation_text.strip())

    # 5.1 年度研究计划（去除 annual_plan_text 中可能的重复标题行）
    _annual_body = _strip_section_header(annual_plan_text, ["5.1", "年度研究计划"])
    parts.append(_annual_body.strip())

    # 5.2 预期研究成果（v9新增）
    if expected_outcomes_text:
        parts.append(expected_outcomes_text.strip())

    result = "\n\n".join(parts)
    # 消除多余空行
    result = re.sub(r'\n{3,}', '\n\n', result)
    return result.strip()


# ============================================================================
# 测试函数
# ============================================================================

def test_research_content_writer():
    """测试研究内容写作模块 v9"""
    print("=" * 60)
    print("Research Content Writer 模块测试 v9")
    print("=" * 60)

    hypothesis = "胰腺癌中，HERC1作为去泛素化酶直接与SOX9结合并去除其泛素化修饰，从而阻止SOX9经蛋白酶体途径降解、维持其蛋白稳定性；稳定的SOX9随后转录激活CD47基因，导致肿瘤细胞表面CD47高表达；高表达的CD47通过与CD8⁺T细胞表面抑制性受体结合，抑制CD8⁺T细胞的杀伤活性，从而使胰腺癌细胞逃逸免疫监视。"

    research_content = """2.1.1 HERC1与SOX9直接结合及肿瘤特异性验证
(1) 采用Co-IP和GST-pull down技术验证HERC1与SOX9在胰腺癌细胞中的直接结合。
(2) 通过Ub-IP结合蛋白酶体抑制剂MG132处理，检测HERC1对SOX9泛素化水平的调控作用。

2.1.2 SOX9蛋白稳定性维持及CD47转录调控机制
(1) 实施Cycloheximide chase实验测定SOX9蛋白半衰期。
(2) 利用ChIP-seq和CD47启动子报告基因分析SOX9对CD47启动子的转录结合。"""

    print("\n1. 测试地区项目提示词生成（v9新增7个部分）...")
    result = generate_research_content_prompts(
        hypothesis=hypothesis,
        research_content_text=research_content,
        project_type="地区",
        search_literature=True
    )

    print(f"\n研究目标提示词（前300字）:")
    print(result.get("research_objectives_prompt", "未生成")[:300])

    print(f"\n关键科学问题提示词（前300字）:")
    print(result.get("key_questions_prompt", "未生成")[:300])

    print("\n2. 测试面上项目提示词生成（v7结构不变）...")
    result_ms = generate_research_content_prompts(
        hypothesis=hypothesis,
        research_content_text=research_content,
        project_type="面上",
        search_literature=False
    )

    assert "research_objectives_prompt" not in result_ms, "面上项目不应有研究目标提示词"
    print("  ✅ 面上项目不包含地区项目专用提示词（正确）")

    print("\n测试完成!")


if __name__ == "__main__":
    test_research_content_writer()
