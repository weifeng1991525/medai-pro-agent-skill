#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
paper_checker.py — 论文自动质量检查模块（v3 更新）

职责：
  对生成的论文进行自动化质量检查，发现常见问题

v3 更新：
  - 引用一致性检查适配 author-year 格式 (Author, Year)
  - 参考文献完整性检查适配无编号字母序格式
  - 新增引用数量检查（≥25 篇）
  - 正则 QC 与八维度 AI 审查并存（正则 QC 先跑，AI 审查后跑）

检查维度（基于 resources/knowledge.txt 的规则）：
  1. 摘要字数检查（不超过250字）
  2. 缩写全称检查（首次出现需有全称）
  3. 图序连续性检查（图1A, 图1B... 是否在文中均有引用）
  4. 单位符号格式检查（h/min/s, ℃, xg等）
  5. 参考文献完整性检查（是否有页码等）
  6. 统计符号检查（P值格式）
  7. 引用一致性检查（author-year 格式，同一文献引用格式一致）
  8. 引用数量检查（≥25 篇）
  9. 方法与结果对应检查

输出：
  output/qc_report.md  — 质量检查报告（Markdown格式）
"""

import os
import re
from typing import List, Dict, Tuple
from dataclasses import dataclass, field


# ============================================================================
# 数据类
# ============================================================================

@dataclass
class QCIssue:
    """质量问题"""
    severity: str       # 🔴严重 / 🟡中等 / 🟢轻微
    issue_type: str     # 问题类型
    location: str       # 位置描述
    description: str    # 问题描述
    suggestion: str     # 修改建议


# ============================================================================
# 检查函数
# ============================================================================

def check_abstract_length(abstract: str) -> List[QCIssue]:
    """检查摘要字数
    
    中文医学期刊标准：摘要字数以中文字符计，不含英文字母和标点。
    英文缩写（如 NLRP3、FUT2）不计入字数。
    """
    issues = []
    # 中文字数（仅计中文字符，不含英文字母/数字/标点）
    cn_chars = len(re.findall(r'[\u4e00-\u9fff]', abstract))

    if cn_chars > 250:
        issues.append(QCIssue(
            severity="🟡中等",
            issue_type="摘要字数",
            location="摘要",
            description=f"摘要约{cn_chars}中文字，超过250字限制",
            suggestion="压缩摘要，重点保留目的、关键方法、主要结果和结论"
        ))
    return issues


def check_abbreviations(text: str, section_name: str) -> List[QCIssue]:
    """
    检查缩写全称
    规则：首次出现的缩写需要有全称说明（中文全称（英文缩写）或 英文全称 (缩写)）
    """
    issues = []

    # 常见需要全称的缩写模式（含数字，如 FUT2/NLRP3/IL6）
    # 使用环视断言替代 \b，避免中文边界失效（"如图1所示"中 \b 不匹配）
    # 排除：纯数字后缀的货号（如 CCL-247、10099141）、小写开头的词
    abbrev_pattern = r'(?<![A-Za-z0-9])([A-Z][A-Z0-9]{1,7}(?:-[A-Z0-9]+)?)(?![A-Za-z0-9])'
    abbrevs_found = re.findall(abbrev_pattern, text)

    # 排除常见不需要全称的词
    exclude = {
        # 通用分子生物学
        'DNA', 'RNA', 'PCR', 'WB', 'ELISA', 'PBS', 'DMEM', 'RPMI',
        'SDS', 'PAGE', 'GAPDH', 'DAPI', 'TUNEL', 'TEM', 'SEM',
        'NC', 'KD', 'OE', 'WT', 'MUT', 'KO', 'OV',
        # 统计/地理
        'USA', 'UK', 'CA', 'NY', 'SD', 'SE', 'SEM',
        'ANOVA', 'LSD', 'HSD', 'CI', 'HR', 'OR', 'RR',
        # RNA类型
        'mRNA', 'siRNA', 'shRNA', 'miRNA', 'lncRNA',
        # 生化
        'ATP', 'ADP', 'NAD', 'NADH', 'FADH',
        'CO2', 'H2O', 'NaCl', 'KCl',
        # 文献/格式
        'Fig', 'FIG', 'TABLE', 'TAB',
        'SCI', 'IF', 'DOI', 'PMID',
        # 细胞培养试剂（行业通用名，无需全称）
        'FBS', 'BSA', 'DMSO', 'EDTA', 'PMSF', 'RIPA',
        'PVDF', 'TBST', 'PBST', 'ECL', 'DAB',
        # 品牌名/商标（非缩写）
        'SYBR', 'DAPI', 'FITC', 'TRITC', 'APC', 'PE',
        # 细胞系来源机构（专有名词）
        'ATCC', 'DSMZ', 'JCRB', 'ECACC',
        # 罗马数字（产品型号中常见）
        'III', 'IV', 'VI', 'VII', 'VIII', 'IX', 'XI', 'XII',
        # 其他常见无需全称
        'RT', 'qPCR', 'IHC', 'IF', 'IP', 'ChIP',
        'FACS', 'FISH', 'ICC', 'ISH',
        'MTT', 'CCK', 'BCA', 'DAPI',
        'HRP', 'AP', 'IgG', 'IgM',
        'GAPDH', 'ACTB', 'TUBB',
    }

    seen_abbrevs = set()
    for abbrev in abbrevs_found:
        if abbrev in exclude or abbrev in seen_abbrevs:
            continue
        seen_abbrevs.add(abbrev)

        # 跳过仅作为货号前缀出现的缩写（如 CCL-247、HTB-38 等）
        # 若该缩写在文中只以 "XXX-数字" 形式出现，则视为货号，不需要全称
        catalog_pattern = rf'(?<![A-Za-z0-9]){re.escape(abbrev)}-\d+'
        non_catalog_pattern = rf'(?<![A-Za-z0-9]){re.escape(abbrev)}(?![A-Za-z0-9])(?!-\d)'
        if re.search(catalog_pattern, text) and not re.search(non_catalog_pattern, text):
            continue

        # 检查是否有全称（在首次出现前后有括号说明）
        # 模式1：中文全称（缩写）或 中文全称(缩写) —— 全角/半角括号均支持
        pattern1 = rf'[\u4e00-\u9fff\w\s]+[（(]{re.escape(abbrev)}[^）)]*[）)]'
        # 模式2：英文全称 (ABBREV) —— 如 colorectal cancer (CRC)
        pattern2 = rf'[A-Z][a-z]+(?:[\s\-][A-Za-z]+){{1,6}}\s*[（(]{re.escape(abbrev)}[）)]'
        # 模式3：缩写（全称）—— 如 NLRP3（NOD-like...）
        pattern3 = rf'{re.escape(abbrev)}\s*[（(][^）)]+[）)]'
        # 模式4：中文全称中含连字符缩写 —— 如 肿瘤坏死因子-α（TNF-α）匹配 TNF
        pattern4 = rf'[\u4e00-\u9fff\w\s]+[（(]{re.escape(abbrev)}'
        # 模式5：系列缩写（如 IL-2、IL-6、IL-10 中 IL-6 跟随已定义的 IL-2）
        # 若同族缩写（相同前缀）已有定义，视为已定义
        abbrev_prefix = re.match(r'^([A-Z]+)', abbrev)
        prefix = abbrev_prefix.group(1) if abbrev_prefix else abbrev
        pattern5 = rf'[\u4e00-\u9fff\w\s]+[（(]{re.escape(prefix)}' if len(prefix) >= 2 else None
        # 模式6：括号内含中文逗号分隔的英文全称，缩写在后
        # 如 （colorectal cancer，CRC）或（epithelial-mesenchymal transition，EMT）
        pattern6 = rf'[（(][^）)]*[，,]\s*{re.escape(abbrev)}\s*[）)]'
        # 模式7：括号内英文全称在前，缩写在后（含连字符全称）
        # 如 （NOD-like receptor thermal protein domain associated protein 3，NLRP3）
        pattern7 = rf'[（(][A-Za-z]{{3,}}[^）)]*[，,]\s*{re.escape(abbrev)}[^A-Za-z]'

        has_definition = (
            re.search(pattern1, text) or
            re.search(pattern2, text) or
            re.search(pattern3, text) or
            re.search(pattern4, text) or
            (pattern5 and re.search(pattern5, text)) or
            re.search(pattern6, text) or
            re.search(pattern7, text)
        )

        if not has_definition and len(abbrev) >= 3:
            issues.append(QCIssue(
                severity="🟡中等",
                issue_type="缩写全称",
                location=f"{section_name}",
                description=f"缩写 '{abbrev}' 可能缺少首次出现的全称说明",
                suggestion=f"在首次使用 '{abbrev}' 时添加全称，格式：全称（{abbrev}）"
            ))

    return issues[:5]  # 最多报告5个，避免过多


def check_figure_citations(text: str, num_figures: int) -> List[QCIssue]:
    """检查图序引用连续性"""
    issues = []

    for fig_num in range(1, num_figures + 1):
        # 检查图X是否在文中被引用
        # 图N(?![0-9])：避免"图1"误匹配"图10"；\b 在中文边界失效，改用负向先行断言
        patterns = [
            rf'图{fig_num}[A-Z]',
            rf'图{fig_num}(?![0-9A-Za-z])',
            rf'Figure\s*{fig_num}[A-Z]',
            rf'Figure\s*{fig_num}(?![0-9])',
            rf'Fig\.\s*{fig_num}(?![0-9])',
        ]
        found = any(re.search(p, text) for p in patterns)
        if not found:
            issues.append(QCIssue(
                severity="🔴严重",
                issue_type="图序引用",
                location="结果部分",
                description=f"图{fig_num}在正文中未被引用",
                suggestion=f"在结果部分添加对图{fig_num}的引用，如（图{fig_num}A）"
            ))

    return issues


def check_unit_format(text: str) -> List[QCIssue]:
    """检查单位符号格式"""
    issues = []

    checks = [
        # 时间单位
        (r'\b\d+\s*hours?\b', "时间单位", "hours/hour 应写为 h"),
        (r'\b\d+\s*minutes?\b', "时间单位", "minutes/minute 应写为 min"),
        (r'\b\d+\s*seconds?\b', "时间单位", "seconds/second 应写为 s"),
        # 温度（英文稿中37 °C 应为 37°C）
        (r'\d+\s°C', "温度格式", "°C 前不应有空格，应为 37°C"),
        # rpm（应用 xg）
        (r'\b\d+\s*rpm\b', "离心单位", "rpm 应改为 ×g，并注明温度"),
        # 百分号前空格（仅检查英文语境中的百分号，中文语境中无需空格）
        # 支持小数百分比（如 48.9%）；排除细胞培养常用浓度（10% FBS, 5% CO2 等）
        (r'(?<![A-Za-z\u4e00-\u9fff（(,，、.])(?!(?:10|5|1|2|0\.1|0\.5)\s*%\s*(?:FBS|CO|胎牛|青霉|链霉|血清|培养))(?:[3-9][0-9]|[1-9][0-9])(?:\.\d+)?%(?!\s*(?:FBS|CO|胎牛|青霉|链霉|血清|培养))', "百分号格式", "百分号前应有空格，如 20 %"),
    ]

    for pattern, issue_type, suggestion in checks:
        matches = re.findall(pattern, text, re.IGNORECASE)
        if matches:
            issues.append(QCIssue(
                severity="🟢轻微",
                issue_type=issue_type,
                location="方法部分",
                description=f"发现格式问题: {matches[0]}",
                suggestion=suggestion
            ))

    return issues


def check_citation_continuity(text: str) -> List[QCIssue]:
    """检查引用一致性（v3：author-year 格式）

    检查：
      1) 正文中是否存在 (Author, Year) 格式的引用
      2) 是否有残留的 [PMID:xxx] 或 [数字] 格式引用（格式未转换）
    """
    issues = []

    # 检查残留的 [PMID:xxx] 引用（应已转换为 author-year）
    pmid_residuals = re.findall(r'\[\s*PMID\s*[:：]\s*\d+\s*\]', text, re.IGNORECASE)
    if pmid_residuals:
        issues.append(QCIssue(
            severity="🔴严重",
            issue_type="引用格式",
            location="全文",
            description=f"发现 {len(pmid_residuals)} 处残留的 [PMID:xxx] 引用（应已转换为 author-year 格式）",
            suggestion="检查引用处理步骤，确保所有 [PMID:xxx] 已转换为 (Author, Year) 格式"
        ))

    # 检查残留的 [数字] 编号引用（旧格式）
    numbered_residuals = re.findall(r'\[\d+(?:[,\-]\d+)*\]', text)
    if numbered_residuals:
        issues.append(QCIssue(
            severity="🟡中等",
            issue_type="引用格式",
            location="全文",
            description=f"发现 {len(numbered_residuals)} 处残留的 [数字] 编号引用（应已转换为 author-year 格式）",
            suggestion="检查引用处理步骤，确保所有编号引用已转换为 (Author, Year) 格式"
        ))

    # 检查是否存在 author-year 格式引用
    author_year_pattern = r'\([A-Z][a-z]+(?:-[A-Z][a-z]+)?(?:,\s*[A-Z][a-z]+(?:-[A-Z][a-z]+)?)?(?:,\s*et al\.)?,\s*[12]\d{3}[a-z]?\)'
    author_year_citations = re.findall(author_year_pattern, text)
    if not author_year_citations and len(text) > 500:
        issues.append(QCIssue(
            severity="🟡中等",
            issue_type="引用格式",
            location="全文",
            description="未找到 (Author, Year) 格式的行内引用",
            suggestion="确保正文中使用了 (Author, Year) 格式引用文献"
        ))

    return issues


def check_citation_count(text: str, references_text: str) -> List[QCIssue]:
    """检查引用数量是否达到 25 篇（v3 新增）"""
    issues = []

    # 统计参考文献列表中的文献数（按行数估算，排除标题行）
    ref_lines = [l.strip() for l in references_text.split('\n') if l.strip()]
    # 排除标题行（"参考文献" / "References"）
    ref_lines = [l for l in ref_lines if not re.match(r'^(参考文献|References)$', l)]
    ref_count = len(ref_lines)

    if ref_count < 25:
        issues.append(QCIssue(
            severity="🟡中等",
            issue_type="引用数量",
            location="参考文献",
            description=f"参考文献数量为 {ref_count} 篇，低于建议的 25 篇",
            suggestion="增加文献检索的查询组数或 --max-lit 参数，确保引言≥10篇、讨论≥15篇"
        ))

    return issues


def check_reference_completeness(references_text: str) -> List[QCIssue]:
    """检查参考文献完整性（v3：适配无编号字母序格式）"""
    issues = []

    lines = [l.strip() for l in references_text.split('\n') if l.strip()]
    # 排除标题行（v3：无编号格式，参考文献行不以 [数字] 开头）
    ref_lines = [l for l in lines if not re.match(r'^(参考文献|References)$', l)]

    for ref in ref_lines:
        # 检查是否有页码（含电子页码如 :103607，无连字符）
        has_pages = bool(re.search(r':\s*\d+[-–]\d+', ref) or
                        re.search(r';\s*\d+\s*\(\d+\)\s*:\s*\d+', ref) or
                        re.search(r':\s*\d{5,}\b', ref) or
                        re.search(r'PMID:', ref))
        if not has_pages:
            ref_id = ref[:50]
            issues.append(QCIssue(
                severity="🟡中等",
                issue_type="参考文献完整性",
                location=f"参考文献: {ref_id}...",
                description="参考文献可能缺少页码信息",
                suggestion="补充页码信息，格式：卷(期):起始页-终止页"
            ))

    return issues[:3]  # 最多报告3个


def check_statistical_notation(text: str) -> List[QCIssue]:
    """检查统计符号格式"""
    issues = []

    # P值格式检查
    p_issues = re.findall(r'\bp\s*[<>=]\s*0\.\d+\b', text)
    if p_issues:
        issues.append(QCIssue(
            severity="🟢轻微",
            issue_type="统计符号",
            location="结果/方法部分",
            description=f"P值中的 'p' 应为斜体大写 'P'",
            suggestion="将 p<0.05 改为斜体 P<0.05"
        ))

    # 均值±标准差格式
    mean_sd = re.findall(r'mean\s*±\s*SD|mean\s*±\s*SEM|\d+\.\d+\s*±\s*\d+', text, re.IGNORECASE)
    if not mean_sd and len(text) > 500:
        issues.append(QCIssue(
            severity="🟢轻微",
            issue_type="数据表示",
            location="结果部分",
            description="未找到均值±标准差的表示方式",
            suggestion="在图例或方法中说明数据表示方式，如 mean ± SD"
        ))

    return issues


def check_methods_reagents(methods_text: str, research_type: str = "molecular") -> List[QCIssue]:
    """检查方法部分试剂信息（按研究类型适配）

    molecular（分子实验）：检查试剂货号 + 统计软件
    clinical（临床研究）：跳过货号检查，改为检查数据来源/伦理/统计软件/插补方法
    """
    issues = []

    if research_type == "clinical":
        # 临床研究：数据来源说明
        has_data_source = bool(re.search(
            r'回顾性|前瞻性|队列|数据库|登记|SEER|电子病历|retrospective|prospective|cohort|registry|database',
            methods_text, re.IGNORECASE))
        if not has_data_source and len(methods_text) > 200:
            issues.append(QCIssue(
                severity="🟡中等",
                issue_type="数据来源",
                location="方法部分",
                description="临床研究方法部分可能缺少数据来源/研究设计说明",
                suggestion="说明研究设计（回顾性/前瞻性）、数据来源（病历/数据库/登记系统）与纳入排除标准"
            ))

        # 缺失数据处理
        has_missing = bool(re.search(
            r'多重插补|multiple imputation|缺失|missing|插补|imputation|完整病例|complete.case',
            methods_text, re.IGNORECASE))
        if not has_missing and len(methods_text) > 200:
            issues.append(QCIssue(
                severity="🟢轻微",
                issue_type="缺失数据",
                location="方法-统计分析",
                description="未找到缺失数据处理方法说明",
                suggestion="说明缺失数据处理方法，如多重插补（m=20）或完整病例分析"
            ))
    else:
        # 分子实验：检查是否有货号
        has_catalog = bool(re.search(r'[A-Z]\d{4,}|Cat\.\s*No\.|货号|catalog', methods_text, re.IGNORECASE))
        if not has_catalog and len(methods_text) > 200:
            issues.append(QCIssue(
                severity="🟡中等",
                issue_type="试剂信息",
                location="方法部分",
                description="方法部分可能缺少试剂货号",
                suggestion="为主要试剂添加货号，格式：试剂名（公司，货号）"
            ))

    # 检查是否有统计软件说明（两类研究通用；支持 R 4.3.2软件 / R语言 / R version 等写法）
    has_stats_software = bool(re.search(
        r'GraphPad|SPSS|SAS|Stata|MATLAB|R\s+software|R\s*[\d\.]*\s*软件|R语言|R\s+version|R版本|Python\s*[\d\.]*',
        methods_text, re.IGNORECASE))
    if not has_stats_software and len(methods_text) > 200:
        issues.append(QCIssue(
            severity="🟡中等",
            issue_type="统计软件",
            location="方法-统计分析",
            description="未找到统计软件说明",
            suggestion="添加统计软件说明，如：GraphPad Prism 9.0（GraphPad Software, San Diego, CA, USA）或 R 4.3.2"
        ))

    return issues


def check_ethics_statement(full_text: str) -> List[QCIssue]:
    """检查伦理声明
    
    判断逻辑：
    - 已有伦理声明 → 无问题
    - 纯细胞系研究（无动物/人体样本）→ 🟢轻微提示（部分期刊豁免）
    - 含动物/人体研究但无伦理声明 → 🔴严重
    """
    issues = []

    has_ethics = bool(re.search(
        r'伦理|ethics|IACUC|IRB|institutional review|animal care|ARRIVE|'
        r'informed consent|知情同意|伦理委员会|批准|ethical approval|approved by',
        full_text, re.IGNORECASE
    ))
    if has_ethics:
        return issues

    # 判断是否为纯细胞系研究
    # 注意：排除讨论局限性中"缺乏动物模型"等否定性表述
    # 只有在方法/结果中出现动物实验才算真正的动物研究
    methods_results_text = full_text  # 用全文但排除否定语境

    # 否定语境模式：缺乏/未进行/没有 + 动物关键词
    def has_positive_animal(text):
        """检测文中是否真正进行了动物实验（排除否定语境）"""
        # 先找所有动物关键词位置（rats? 支持单复数）
        animal_kw = r'小鼠|大鼠|裸鼠|mouse|mice|rats?\b|nude mouse|xenograft'
        for m in re.finditer(animal_kw, text, re.IGNORECASE):
            # 检查前30字是否有否定词
            prefix = text[max(0, m.start()-30):m.start()]
            negation = r'缺乏|未进行|没有|不含|无动物|lack|without|no animal|未开展'
            if not re.search(negation, prefix, re.IGNORECASE):
                return True
        # 体内/in vivo 单独检查
        for m in re.finditer(r'体内|in vivo', text, re.IGNORECASE):
            prefix = text[max(0, m.start()-30):m.start()]
            negation = r'缺乏|未进行|没有|不含|lack|without|缺少'
            if not re.search(negation, prefix, re.IGNORECASE):
                return True
        return False

    has_animal = has_positive_animal(full_text)
    has_human_sample = bool(re.search(
        r'患者|病人|临床样本|组织标本|手术切除|知情同意|patient|clinical sample|biopsy|informed consent',
        full_text, re.IGNORECASE
    ))
    is_cell_only = bool(re.search(
        r'细胞系|cell line|HCT116|HeLa|MCF-7|A549|HEK293|Jurkat|体外|in vitro',
        full_text, re.IGNORECASE
    ))

    if has_animal or has_human_sample:
        issues.append(QCIssue(
            severity="🔴严重",
            issue_type="伦理声明",
            location="全文",
            description="含动物/人体研究但未找到伦理声明",
            suggestion="添加伦理声明：动物实验需遵循ARRIVE guidelines 2.0；人体研究需IRB批准及知情同意"
        ))
    elif is_cell_only:
        issues.append(QCIssue(
            severity="🟢轻微",
            issue_type="伦理声明",
            location="全文",
            description="纯细胞系研究，部分期刊豁免伦理声明要求",
            suggestion="建议确认目标期刊要求；若需要，可添加：'本研究使用商业细胞系，无需伦理审批'"
        ))
    else:
        issues.append(QCIssue(
            severity="🟡中等",
            issue_type="伦理声明",
            location="全文",
            description="未找到伦理声明，研究类型不明确",
            suggestion="根据研究类型添加伦理声明（动物/人体/细胞系）"
        ))

    return issues


# ============================================================================
# 综合检查函数
# ============================================================================

def run_full_qc(
    abstract_cn: str,
    introduction_cn: str,
    methods_cn: str,
    results_cn: str,
    discussion_cn: str,
    references_text: str,
    num_figures: int,
    output_dir: str,
    research_type: str = "auto"
) -> str:
    """
    运行全面质量检查

    参数：
        research_type: "auto"（自动判别）/ "clinical" / "molecular"

    返回：QC报告文本（Markdown格式）
    """
    all_issues: List[QCIssue] = []
    full_text = "\n\n".join([abstract_cn, introduction_cn, methods_cn, results_cn, discussion_cn])

    # 研究类型自动判别（用于方法部分检查的适配）
    if research_type == "auto":
        try:
            from text_utils import detect_research_type
            research_type = detect_research_type(full_text)
        except Exception:
            research_type = "molecular"

    print(f"  运行质量检查（研究类型: {research_type}）...")

    # 1. 摘要字数
    all_issues.extend(check_abstract_length(abstract_cn))

    # 2. 缩写检查（各部分独立检查）
    for section_text, section_name in [
        (abstract_cn, "摘要"),
        (introduction_cn, "引言"),
        (methods_cn, "方法"),
        (results_cn, "结果"),
        (discussion_cn, "讨论"),
    ]:
        all_issues.extend(check_abbreviations(section_text, section_name))

    # 3. 图序引用
    all_issues.extend(check_figure_citations(results_cn + discussion_cn, num_figures))

    # 4. 单位格式
    all_issues.extend(check_unit_format(methods_cn))

    # 5. 引用一致性（v3：author-year 格式）
    all_issues.extend(check_citation_continuity(full_text))

    # 5b. 引用数量（v3 新增）
    all_issues.extend(check_citation_count(full_text, references_text))

    # 6. 参考文献完整性
    all_issues.extend(check_reference_completeness(references_text))

    # 7. 统计符号
    all_issues.extend(check_statistical_notation(results_cn + methods_cn))

    # 8. 方法试剂（按研究类型适配）
    all_issues.extend(check_methods_reagents(methods_cn, research_type=research_type))

    # 9. 伦理声明
    all_issues.extend(check_ethics_statement(full_text))

    # 生成报告
    report = _generate_qc_report(all_issues)

    # 保存报告
    report_path = os.path.join(output_dir, "qc_report.md")
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(report)

    print(f"  ✅ QC报告已保存: {report_path}")
    print(f"  发现问题: {len([i for i in all_issues if '🔴' in i.severity])} 严重, "
          f"{len([i for i in all_issues if '🟡' in i.severity])} 中等, "
          f"{len([i for i in all_issues if '🟢' in i.severity])} 轻微")

    return report


def _generate_qc_report(issues: List[QCIssue]) -> str:
    """生成Markdown格式的QC报告"""
    lines = [
        "# 论文质量检查报告",
        "",
        f"## 总览",
        f"- 🔴 严重问题: {len([i for i in issues if '🔴' in i.severity])}",
        f"- 🟡 中等问题: {len([i for i in issues if '🟡' in i.severity])}",
        f"- 🟢 轻微问题: {len([i for i in issues if '🟢' in i.severity])}",
        "",
        "---",
        "",
        "## 详细问题列表",
        "",
    ]

    if not issues:
        lines.append("✅ 未发现明显问题，请人工复核后定稿。")
    else:
        for i, issue in enumerate(issues, 1):
            lines.extend([
                f"### 问题 {i}",
                f"**【定位】** {issue.location}",
                f"**【严重程度】** {issue.severity}",
                f"**【问题类型】** {issue.issue_type}",
                f"**【具体问题】** {issue.description}",
                f"**【建议修改】** {issue.suggestion}",
                "",
            ])

    lines.extend([
        "---",
        "",
        "## 人工复核清单",
        "",
        "请在定稿前逐项核对：",
        "- [ ] 摘要不超过250字",
        "- [ ] 所有缩写首次出现有全称（摘要、正文、图例分别独立）",
        "- [ ] 所有图序（图1A, 图1B...）在正文中均有引用",
        "- [ ] 时间单位：h/min/s",
        "- [ ] 温度：37°C（无空格）",
        "- [ ] 离心：×g（非rpm），注明温度",
        "- [ ] 引用格式为 (Author, Year) 行内引用，同一文献格式一致",
        "- [ ] 参考文献按第一作者字母序排列",
        "- [ ] 参考文献数量 ≥25 篇",
        "- [ ] 参考文献有完整页码",
        "- [ ] 统计软件说明（含公司、城市、国家）",
        "- [ ] 伦理声明（动物/人体研究）",
        "- [ ] 基因名斜体（FUT2, NLRP3等）",
        "- [ ] 统计符号斜体（P, n, r等）",
        "- [ ] 图例包含n=？、放大倍数、均值±标准差说明",
        "- [ ] 作者贡献声明（docx 中为占位文本，需补全实际贡献）",
        "- [ ] 利益冲突声明（docx 中为占位文本，需确认）",
        "- [ ] 数据可用性声明（docx 中为占位文本，需补全获取方式）",
    ])

    return "\n".join(lines)
