#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
text_utils.py — 论文文本处理与文献检索工具模块（Agent 驱动架构）

职责：
  提供文献检索、PMID 引用处理、关键词提取、研究类型判别、
  提示词加载、章节存取等机械工具函数，供 Agent 在完成
  AI 写作任务时调用。

与原 section_writer.py 的区别：
  - 移除了 call_claude() 和所有 generate_*() 函数（LLM 调用）
  - 分节写作由 Agent 自身能力完成，本模块仅提供工具支持
  - 保留文献检索、PMID 处理、关键词提取、提示词加载等机械功能
  - 新增 save_section() / load_section() 供 Agent 存取章节

关键功能：
  - search_literature_for_intro(): 引言文献检索（PubMed 真实 API）
  - search_literature_for_discussion(): 讨论文献检索（与引言独立）
  - detect_research_type(): 自动判别临床/分子实验
  - load_prompts(): 加载提示词模板
  - save_section() / load_section(): 章节存取工具
"""

import os
import json
import re
from typing import List, Dict, Optional, Tuple

from pubmed_api import Literature, search_literature_by_topics

# PMID 引用标记的统一识别（容错：大小写、空格、全角冒号）
PMID_PATTERN = re.compile(r'\[\s*PMID\s*[:：]\s*(\d+)\s*\]', re.IGNORECASE)


def normalize_pmid_citations(text: str) -> str:
    """将 [pmid:123] / [PMID: 123] / [PMID：123] 等变体统一为 [PMID:123]"""
    return PMID_PATTERN.sub(lambda m: f"[PMID:{m.group(1)}]", text)


# ============================================================================
# 提示词加载
# ============================================================================

def load_prompts(resources_dir: str) -> Dict[str, str]:
    """从 resources/prompts.txt 加载所有提示词模板"""
    prompts_path = os.path.join(resources_dir, "prompts.txt")
    if not os.path.exists(prompts_path):
        return {}
    with open(prompts_path, 'r', encoding='utf-8') as f:
        content = f.read()

    prompts = {}
    sections = re.split(r'===([A-Z_]+)===', content)
    for i in range(1, len(sections), 2):
        key = sections[i].strip()
        value = sections[i+1].strip() if i+1 < len(sections) else ""
        prompts[key] = value
    return prompts


# ============================================================================
# 章节存取工具（供 Agent 调用）
# ============================================================================

def save_section(sections_dir: str, filename: str, content: str) -> str:
    """保存章节内容到文件。

    供 Agent 在完成各节写作后调用。

    参数：
      sections_dir: sections 目录路径
      filename: 文件名（如 "introduction_cn.txt"）
      content: 章节文本内容

    返回：
      保存的文件路径
    """
    os.makedirs(sections_dir, exist_ok=True)
    path = os.path.join(sections_dir, filename)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)
    print(f"  ✅ 已保存: {filename}")
    return path


def load_section(sections_dir: str, filename: str) -> str:
    """加载章节内容。

    供 Agent 在需要读取已保存的章节时调用。

    参数：
      sections_dir: sections 目录路径
      filename: 文件名

    返回：
      章节文本内容（文件不存在时返回空字符串）
    """
    path = os.path.join(sections_dir, filename)
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8') as f:
            return f.read()
    return ""


def load_or_generate(
    cache_path: str,
    generate_fn,
    force_regen: bool = False
) -> str:
    """加载缓存或生成新内容；生成内容为空时不写缓存。

    供 Agent 在需要缓存机制的场景下使用。
    """
    if not force_regen and os.path.exists(cache_path):
        with open(cache_path, 'r', encoding='utf-8') as f:
            content = f.read()
        if content.strip():
            print(f"  ✅ 加载缓存: {os.path.basename(cache_path)}")
            return content
        print(f"  ⚠️ 缓存为空，重新生成: {os.path.basename(cache_path)}")
    content = generate_fn()
    if not content or not content.strip():
        print(f"  ⚠️ 生成内容为空，不写入缓存: {os.path.basename(cache_path)}")
        return content or ""
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    with open(cache_path, 'w', encoding='utf-8') as f:
        f.write(content)
    return content


# ============================================================================
# 研究类型判别
# ============================================================================

def detect_research_type(results_summary: str) -> str:
    """从结果摘要自动判别研究类型：'clinical' 或 'molecular'。

    判别依据：临床场景关键词与分子实验关键词出现频次比较。
    """
    clinical_signals = [
        r'患者', r'队列', r'cohort', r'生存', r'survival', r'预后', r'prognos',
        r'倾向评分', r'propensity', r'加权', r'weight', r'死亡率', r'mortality',
        r'治疗', r'therap', r'treatment', r'临床', r'clinical', r'随访',
        r'follow-up', r'风险比', r'hazard', r'Kaplan', r'回顾性', r'retrospective',
        r'纳入', r'分组', r'基线', r'baseline',
    ]
    molecular_signals = [
        r'基因', r'gene', r'敲低', r'knockdown', r'过表达', r'overexpress',
        r'细胞系', r'cell line', r'通路', r'pathway', r'蛋白表达', r'western',
        r'qPCR', r'RT-PCR', r'转染', r'transfect', r'克隆形成', r'迁移',
        r'侵袭', r'invasion', r'凋亡', r'apoptosis', r'小鼠', r'mouse', r'mice',
        r'异种移植', r'xenograft',
    ]
    c_score = sum(len(re.findall(p, results_summary, re.IGNORECASE))
                  for p in clinical_signals)
    m_score = sum(len(re.findall(p, results_summary, re.IGNORECASE))
                  for p in molecular_signals)
    rtype = 'clinical' if c_score >= m_score else 'molecular'
    print(f"  研究类型判别: {rtype} (临床信号={c_score}, 分子信号={m_score})")
    return rtype


def _extract_keywords_from_results(results_summary: str) -> Dict[str, str]:
    """从结果摘要中提取关键词（适配分子实验与临床研究两类场景）"""
    keywords = {}
    research_type = detect_research_type(results_summary)
    keywords['research_type'] = research_type

    # 提取基因名
    gene_pattern = r'(?<![A-Za-z0-9])([A-Z][A-Z0-9]{1,6}(?:-\d+)?)(?![A-Za-z0-9])'
    genes = re.findall(gene_pattern, results_summary)
    exclude = {'NC', 'RT', 'PCR', 'WB', 'ELISA', 'DAPI', 'TUNEL', 'SDS', 'PAGE',
               'PBS', 'DMEM', 'RPMI', 'GAPDH', 'RIPA', 'PMSF', 'SCI', 'HCC',
               'TNF', 'IL', 'IFN', 'TGF', 'VEGF', 'MMP', 'BCL', 'BAX', 'CDK',
               'DNA', 'RNA', 'BSA', 'EDTA', 'HEPES', 'TRIS',
               'CI', 'HR', 'OR', 'RR', 'RD', 'SMD', 'ESS', 'TRM', 'RMST', 'SE',
               'SD', 'IQR', 'AUC', 'OS', 'PFS', 'DFS', 'CR', 'PR', 'CRF',
               'AML', 'ALL', 'CML', 'CLL', 'MDS', 'MPN', 'NHL', 'DLBCL',
               'NSCLC', 'SCLC', 'COPD', 'CKD', 'CHD', 'MI', 'HF', 'AF', 'DVT',
               'ARDS', 'SIRS', 'MODS', 'DIC', 'GVHD', 'HSCT', 'SEER', 'WHO',
               'FAB', 'ECOG', 'ELN', 'NCCN', 'ICU', 'ED', 'AD', 'PD', 'MS'}
    genes = [g for g in genes if g not in exclude and len(g) >= 3]
    if genes:
        from collections import Counter
        gene_counts = Counter(genes)
        keywords['gene'] = gene_counts.most_common(1)[0][0]

    # 提取疾病关键词
    disease_patterns = [
        (r'急性髓系白血病|acute myeloid|(?<![A-Za-z])AML(?![A-Za-z])', 'acute myeloid leukemia'),
        (r'白血病|leukemia', 'leukemia'),
        (r'淋巴瘤|lymphoma', 'lymphoma'),
        (r'骨髓瘤|myeloma', 'multiple myeloma'),
        (r'骨髓增生异常|myelodysplastic|(?<![A-Za-z])MDS(?![A-Za-z])', 'myelodysplastic syndrome'),
        (r'hepatocellular|liver cancer|HCC', 'hepatocellular carcinoma'),
        (r'lung cancer|NSCLC', 'lung cancer'),
        (r'breast cancer', 'breast cancer'),
        (r'colorectal|colon cancer', 'colorectal cancer'),
        (r'gastric|stomach cancer', 'gastric cancer'),
        (r'cancer|tumor|carcinoma|adenocarcinoma|肿瘤|癌', 'cancer'),
        (r'inflammation|inflammatory|炎症', 'inflammation'),
        (r'apoptosis|cell death|凋亡', 'apoptosis'),
        (r'autophagy|自噬', 'autophagy'),
        (r'pyroptosis|NLRP3|焦亡', 'pyroptosis'),
        (r'ferroptosis|铁死亡', 'ferroptosis'),
        (r'diabetes|糖尿病', 'diabetes'),
        (r'hypertension|高血压', 'hypertension'),
        (r'stroke|卒中|脑卒中', 'stroke'),
        (r'cardiovascular|心血管', 'cardiovascular disease'),
    ]
    for pattern, disease in disease_patterns:
        if re.search(pattern, results_summary, re.IGNORECASE):
            keywords['disease'] = disease
            break

    if 'disease' not in keywords:
        keywords['disease'] = 'cancer' if research_type == 'molecular' else 'disease'

    # 提取机制/主题关键词
    mechanism_patterns = [
        (r'apoptosis|TUNEL|caspase|凋亡', 'apoptosis'),
        (r'NLRP3|pyroptosis|inflammasome|焦亡', 'NLRP3 inflammasome pyroptosis'),
        (r'autophagy|LC3|beclin|自噬', 'autophagy'),
        (r'ferroptosis|GPX4|SLC7A11|铁死亡', 'ferroptosis'),
        (r'inflammation|IL-|TNF|cytokine|炎症', 'inflammation cytokine'),
        (r'proliferation|migration|invasion|增殖|迁移|侵袭', 'proliferation migration invasion'),
        (r'倾向评分|propensity score|重叠加权|overlap weight', 'propensity score overlap weighting'),
        (r'生存|survival|死亡率|mortality|预后|prognos', 'survival mortality prognosis'),
        (r'治疗强度|treatment intensity|强化|intensive', 'treatment intensity'),
        (r'化疗|chemotherapy', 'chemotherapy'),
        (r'去甲基化|hypomethylating|地西他滨|阿扎胞苷', 'hypomethylating agents'),
        (r'危险分层|risk stratification|风险评分|risk score', 'risk stratification'),
        (r'多重插补|multiple imputation|缺失数据|missing data', 'multiple imputation missing data'),
    ]
    for pattern, mechanism in mechanism_patterns:
        if re.search(pattern, results_summary, re.IGNORECASE):
            keywords['mechanism'] = mechanism
            break

    if 'mechanism' not in keywords:
        keywords['mechanism'] = ('inflammation' if research_type == 'molecular'
                                 else 'treatment outcome')

    return keywords


# ============================================================================
# 文献检索 — 引言专用池 vs 讨论专用池
# ============================================================================

def search_literature_for_intro(
    results_summary: str,
    max_per_query: int = 15
) -> Tuple[str, List[Literature], Dict[str, Literature]]:
    """为引言部分检索文献。

    引言文献池策略：
      - 疾病背景、流行病学、发病机制综述
      - 研究领域现状与不足
      - 目标基因/蛋白的已知功能
      - 治疗指南、预后评分、老年患者特异性（临床研究补充）
      - 偏向综述类、流行病学类文献

    目标：引言引用 ≥10 篇，全文 ≥25 篇。
    """
    keywords = _extract_keywords_from_results(results_summary)
    gene = keywords.get('gene', '')
    disease = keywords.get('disease', 'cancer')
    mechanism = keywords.get('mechanism', 'inflammation')
    research_type = keywords.get('research_type', 'molecular')

    print(f"  [引言] 检索关键词: type={research_type}, gene={gene}, disease={disease}, mechanism={mechanism}")

    queries = {}
    q_idx = 1

    if research_type == 'clinical':
        # 临床研究：6 组查询（从 4 组增至 6 组，支持 ≥25 篇引用）
        queries[q_idx] = [f"{disease} epidemiology incidence older patients",
                          f"{disease} prognosis survival outcomes"]
        q_idx += 1
        queries[q_idx] = [f"{disease} treatment intensity chemotherapy elderly",
                          f"{disease} supportive care lower-intensity therapy"]
        q_idx += 1
        queries[q_idx] = [f"{mechanism} cohort study",
                          f"{disease} real-world evidence propensity score"]
        q_idx += 1
        queries[q_idx] = [f"{disease} SEER population-based survival",
                          f"{disease} risk factors mortality"]
        q_idx += 1
        # 新增：治疗指南与预后评分
        queries[q_idx] = [f"{disease} treatment guidelines elderly patients",
                          f"{disease} comorbidity index prognosis score"]
        q_idx += 1
        # 新增：老年患者特异性研究
        queries[q_idx] = [f"older {disease} patients individualized treatment",
                          f"geriatric {disease} assessment treatment decision"]
        q_idx += 1
    else:
        # 分子实验：5 组查询（从 3 组增至 5 组）
        if gene:
            queries[q_idx] = [f"{gene} expression cancer prognosis", f"{gene} function role"]
            q_idx += 1
        queries[q_idx] = [f"{disease} epidemiology incidence", f"{disease} pathogenesis mechanism review"]
        q_idx += 1
        queries[q_idx] = [f"{mechanism} cancer tumor", f"{mechanism} molecular mechanism"]
        q_idx += 1
        if gene:
            queries[q_idx] = [f"{gene} regulation signaling pathway", f"{gene} knockdown overexpression"]
            q_idx += 1
        # 新增：治疗靶点与临床转化
        queries[q_idx] = [f"{disease} targeted therapy molecular marker",
                          f"{disease} drug resistance mechanism"]
        q_idx += 1

    # 过滤空查询
    queries = {k: [q for q in v if q.strip()] for k, v in queries.items()}
    queries = {k: v for k, v in queries.items() if v}

    literature = search_literature_by_topics(queries, max_per_query=max_per_query)

    all_lits: List[Literature] = []
    pmid_to_lit: Dict[str, Literature] = {}
    for topic_idx in sorted(literature.keys()):
        for lit in literature[topic_idx]:
            if lit.pmid not in pmid_to_lit:
                pmid_to_lit[lit.pmid] = lit
                all_lits.append(lit)

    lit_lines = []
    for lit in all_lits:
        first_author = lit.authors.split(';')[0].strip() if lit.authors else 'Unknown'
        abstract_snippet = lit.abstract[:200].replace('\n', ' ') if lit.abstract else "No abstract"
        lit_lines.append(
            f"PMID:{lit.pmid} | {first_author} et al., {lit.year}. "
            f"{lit.title} {lit.journal_abbrev or lit.journal}.\n"
            f"  摘要摘录: {abstract_snippet}..."
        )
    lit_text = "\n".join(lit_lines)

    print(f"  [引言] 共检索到 {len(all_lits)} 篇文献")
    return lit_text, all_lits, pmid_to_lit


def search_literature_for_discussion(
    results_summary: str,
    intro_pmids: set,
    max_per_query: int = 15
) -> Tuple[str, List[Literature], Dict[str, Literature]]:
    """为讨论部分检索文献（与引言文献池独立）。

    讨论文献池策略：
      - 机制研究、通路验证
      - 与本研究结果相关的比较研究
      - 功能验证实验
      - 方法学文献
      - 外部基准与真实世界证据（临床研究）
      - 偏向原创研究类文献

    目标：讨论引用 ≥15 篇，与引言不重叠，全文 ≥25 篇。
    """
    keywords = _extract_keywords_from_results(results_summary)
    gene = keywords.get('gene', '')
    disease = keywords.get('disease', 'cancer')
    mechanism = keywords.get('mechanism', 'inflammation')
    research_type = keywords.get('research_type', 'molecular')

    print(f"  [讨论] 检索关键词: type={research_type}, gene={gene}, disease={disease}, mechanism={mechanism}")

    queries = {}
    q_idx = 1

    if research_type == 'clinical':
        # 临床研究：8 组查询（从 6 组增至 8 组）
        queries[q_idx] = [f"{disease} intensive chemotherapy survival benefit elderly",
                          f"{disease} hypomethylating agents versus supportive care"]
        q_idx += 1
        queries[q_idx] = [f"{disease} treatment outcome comparison cohort",
                          f"{disease} all-cause mortality risk factors"]
        q_idx += 1
        queries[q_idx] = [f"propensity score overlap weighting observational study",
                          f"multiple imputation missing data survival analysis"]
        q_idx += 1
        queries[q_idx] = [f"{disease} SEER database survival trends",
                          f"{disease} population-based outcomes benchmark"]
        q_idx += 1
        queries[q_idx] = [f"{disease} comorbidity performance status treatment decision",
                          f"older {disease} patients individualized treatment"]
        q_idx += 1
        queries[q_idx] = [f"{mechanism} clinical outcome",
                          f"{disease} real-world treatment patterns"]
        q_idx += 1
        # 新增：治疗相关不良反应与生活质量
        queries[q_idx] = [f"{disease} treatment toxicity adverse events elderly",
                          f"{disease} quality of life supportive care outcomes"]
        q_idx += 1
        # 新增：新型治疗策略与临床试验
        queries[q_idx] = [f"{disease} novel therapy clinical trial elderly",
                          f"{disease} venetoclax combination treatment older"]
        q_idx += 1
    else:
        # 分子实验：8 组查询（从 6 组增至 8 组）
        if gene:
            queries[q_idx] = [f"{gene} {mechanism} mechanism", f"{gene} protein regulation post-transcriptional"]
            q_idx += 1
        queries[q_idx] = [f"{mechanism} NLRP3 inflammasome activation", f"NLRP3 protein stability regulation"]
        q_idx += 1
        queries[q_idx] = [f"IL-6 TNF-alpha cancer inflammation", f"inflammatory cytokine tumor microenvironment"]
        q_idx += 1
        queries[q_idx] = [f"apoptosis {disease} caspase pathway", f"TUNEL apoptosis cancer cell death"]
        q_idx += 1
        if gene:
            queries[q_idx] = [f"{gene} siRNA knockdown apoptosis", f"{gene} fucosylation inflammation"]
            q_idx += 1
        queries[q_idx] = [f"post-transcriptional regulation protein stability mRNA", f"ubiquitin proteasome protein degradation"]
        q_idx += 1
        # 新增：肿瘤微环境与免疫
        queries[q_idx] = [f"tumor microenvironment {mechanism} cancer",
                          f"immune cell infiltration {disease} prognosis"]
        q_idx += 1
        # 新增：临床转化与靶向治疗
        queries[q_idx] = [f"{disease} targeted therapy biomarker",
                          f"{disease} drug resistance mechanism pathway"]
        q_idx += 1

    # 过滤空查询
    queries = {k: [q for q in v if q.strip()] for k, v in queries.items()}
    queries = {k: v for k, v in queries.items() if v}

    literature = search_literature_by_topics(queries, max_per_query=max_per_query)

    # 合并所有文献，去重，优先保留非引言文献
    all_lits_raw = []
    seen_pmids = set()
    for lits in literature.values():
        for lit in lits:
            if lit.pmid not in seen_pmids:
                seen_pmids.add(lit.pmid)
                all_lits_raw.append(lit)

    # 分离：非引言文献优先，引言文献补充
    non_intro = [l for l in all_lits_raw if l.pmid not in intro_pmids]
    intro_overlap = [l for l in all_lits_raw if l.pmid in intro_pmids]

    # 目标：至少 15 篇讨论文献，优先用非引言文献
    final_lits = non_intro[:25]  # 最多 25 篇非引言文献
    if len(final_lits) < 15:
        needed = 15 - len(final_lits)
        final_lits.extend(intro_overlap[:needed])

    pmid_to_lit = {lit.pmid: lit for lit in final_lits}
    lit_lines = []
    for lit in final_lits:
        first_author = lit.authors.split(';')[0].strip() if lit.authors else 'Unknown'
        abstract_snippet = lit.abstract[:200].replace('\n', ' ') if lit.abstract else "No abstract"
        lit_lines.append(
            f"PMID:{lit.pmid} | {first_author} et al., {lit.year}. "
            f"{lit.title} {lit.journal_abbrev or lit.journal}.\n"
            f"  摘要摘录: {abstract_snippet}..."
        )
    lit_text = "\n".join(lit_lines)

    print(f"  [讨论] 共检索到 {len(final_lits)} 篇文献（其中 {len(non_intro[:25])} 篇为讨论专用）")
    return lit_text, final_lits, pmid_to_lit


# ============================================================================
# 文献缓存序列化
# ============================================================================

def serialize_literature_cache(
    lit_text: str,
    pmid_to_lit: Dict[str, Literature]
) -> dict:
    """将文献检索结果序列化为可 JSON 缓存的字典。"""
    from dataclasses import asdict
    return {
        'lit_text': lit_text,
        'pmid_to_lit': {pmid: asdict(lit) for pmid, lit in pmid_to_lit.items()}
    }


def deserialize_literature_cache(
    cache_data: dict
) -> Tuple[str, List[Literature], Dict[str, Literature]]:
    """从 JSON 缓存数据反序列化文献检索结果。"""
    lit_text = cache_data['lit_text']
    pmid_to_lit_raw = cache_data['pmid_to_lit']
    pmid_to_lit = {
        pmid: Literature(**data)
        for pmid, data in pmid_to_lit_raw.items()
    }
    all_lits = list(pmid_to_lit.values())
    return lit_text, all_lits, pmid_to_lit


# ============================================================================
# 辅助函数
# ============================================================================

def _extract_between(text: str, start_marker: str, end_marker: str) -> str:
    """提取两个标记之间的内容"""
    if start_marker not in text:
        return ""
    start = text.find(start_marker) + len(start_marker)
    end = text.find(end_marker, start)
    if end == -1:
        return text[start:].strip()
    return text[start:end].strip()


def _extract_after(text: str, marker: str) -> str:
    """提取标记之后的所有内容"""
    if marker not in text:
        return ""
    start = text.find(marker) + len(marker)
    return text[start:].strip()


def parse_abstract_and_keywords(raw: str) -> Tuple[str, str, str]:
    """从英文摘要生成结果中解析英文摘要、中文关键词、英文关键词。

    返回：(abstract_en, keywords_cn, keywords_en)
    """
    abstract_en = _extract_between(raw, "【英文摘要】", "【中文关键词】") or raw
    keywords_cn = _extract_between(raw, "【中文关键词】", "【英文关键词】") or ""
    keywords_en = _extract_after(raw, "【英文关键词】") or ""
    return abstract_en.strip(), keywords_cn.strip(), keywords_en.strip()


def parse_title(raw: str) -> Tuple[str, str]:
    """从题目生成结果中解析中文题目和英文题目。

    返回：(title_cn, title_en)
    """
    title_cn = _extract_between(raw, "【中文题目】", "【英文题目】") or raw.split('\n')[0]
    title_en = _extract_after(raw, "【英文题目】") or (raw.split('\n')[1] if '\n' in raw else "")
    return title_cn.strip(), title_en.strip()
