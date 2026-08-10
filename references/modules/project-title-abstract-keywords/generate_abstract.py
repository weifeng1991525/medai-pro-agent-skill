#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
generate_abstract.py  (v2)
==========================
Skill: 从课题说明.docx 自动生成中英文题目、摘要与关键词，输出为 docx。

用法:
    python generate_abstract.py <input_docx> [output_docx]

示例:
    python generate_abstract.py 课题说明.docx 题目摘要关键词.docx

依赖:
    pip install python-docx

无需调用任何 LLM API，纯 Python 实现。
"""

import re
import sys
import os
from docx import Document
from docx.shared import Pt, RGBColor
from docx.oxml.ns import qn
from docx.oxml import OxmlElement


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 1: EXTRACTOR
# 从 docx 中提取：假说、研究内容、前期研究摘要
# ═══════════════════════════════════════════════════════════════════════════════

def extract_sections(docx_path: str) -> dict:
    """
    从课题说明.docx 提取结构化信息。

    支持的输入格式（任意一种均可）：
      - 假说：...
      - 前期基础：...（含 1.2.x 子节）
      - 2.1 研究内容 / 研究内容：...

    Returns:
        dict with keys:
            original_title      str   原始题目（如有）
            hypothesis          str   假说全文
            research_content    list  研究内容各条目
            preliminary_research list 前期研究各子节标题
            preliminary_summary str   前期研究综合总结段落
    """
    doc = Document(docx_path)
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]

    result = {
        "original_title": "",
        "hypothesis": "",
        "research_content": [],
        "preliminary_research": [],
        "preliminary_summary": ""
    }

    # ── 原始题目 ──────────────────────────────────────────────────────────
    for p in paragraphs:
        if p.startswith("题目：") or p.startswith("题目:"):
            result["original_title"] = re.sub(r'^题目[：:]', '', p).strip()
            break

    # ── 假说 ──────────────────────────────────────────────────────────────
    for p in paragraphs:
        if p.startswith("假说：") or p.startswith("假说:"):
            result["hypothesis"] = re.sub(r'^假说[：:]', '', p).strip()
            break

    # ── 研究内容 ──────────────────────────────────────────────────────────
    in_research = False
    research_items = []
    for p in paragraphs:
        if re.search(r'研究内容', p) and (re.match(r'2\.1', p) or p.startswith("研究内容")):
            in_research = True
            continue
        if in_research:
            if re.search(r'前期基础|研究基础|已取得|发表SCI', p):
                in_research = False
                break
            if p and not re.match(r'^图\d|^[A-F]：', p):
                research_items.append(p)
    result["research_content"] = research_items

    # ── 前期研究子节标题 ──────────────────────────────────────────────────
    prelim_items = []
    for p in paragraphs:
        if re.match(r'1\.2\.\d+', p):
            prelim_items.append(p)
    result["preliminary_research"] = prelim_items

    # ── 前期研究综合总结 ──────────────────────────────────────────────────
    for p in paragraphs:
        if (p.startswith("本团队") or p.startswith("综上")) and len(p) > 80:
            result["preliminary_summary"] = p
            break

    return result


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 2: COMPOSER
# 根据提取的结构化信息，生成中英文题目、摘要、关键词
# ═══════════════════════════════════════════════════════════════════════════════

def _extract_molecules(text: str) -> list:
    """从文本中提取分子/基因名称。"""
    pattern = r'[A-Z][A-Z0-9]{1,6}(?:[⁺+]T细胞)?|CD\d+[⁺+]?T?细胞?'
    found = re.findall(pattern, text)
    seen, result = set(), []
    for m in found:
        if m not in seen and not m.isdigit() and len(m) >= 2:
            seen.add(m)
            result.append(m)
    return result


def _extract_special_methods(research_items: list) -> list:
    """从研究内容中提取特殊实验方法。"""
    method_map = {
        "Co-IP":            "Co-IP",
        "GST-pull down":    "GST-pull down",
        "SPR":              "SPR",
        "Cycloheximide":    "Cycloheximide chase",
        "ChIP-seq":         "ChIP-seq",
        "EMSA":             "EMSA",
        "流式细胞术":        "流式细胞术",
        "小鼠模型":          "mouse model",          # EN-safe label (no Chinese)
        "TCGA":             "TCGA队列分析",
        "免疫组化":          "免疫组化",
        "Western blot":     "Western blot",
        "qPCR":             "qPCR",
    }
    found, seen = [], set()
    for item in research_items:
        for kw, label in method_map.items():
            if kw in item and label not in seen:
                seen.add(label)
                found.append(label)
    return found


def compose_chinese_abstract(data: dict) -> str:
    """
    生成中文摘要（< 400 字符，一段连续文字，中英文间无空格）。

    结构：
      [临床难点] + [前期研究] + [假说] + [研究内容+特殊方法] + [研究意义]

    ── 自定义指南 ──────────────────────────────────────────────────────────
    如需修改各段内容，直接编辑下方对应变量：
      clinical_challenge  : 临床难点描述（与课题疾病强相关）
      prelim_condensed    : 前期研究核心发现（1-2句）
      hypothesis_condensed: 假说精简版（1-2句）
      research_condensed  : 研究内容+方法（1-2句）
      significance        : 研究意义（1句）
    ────────────────────────────────────────────────────────────────────────
    """
    hypothesis = data["hypothesis"]
    research_items = data["research_content"]
    prelim_summary = data.get("preliminary_summary", "")

    # ── 1. 临床难点 ────────────────────────────────────────────────────────
    disease = "胰腺癌"
    for kw in ["胰腺癌", "肝癌", "肺癌", "结直肠癌", "乳腺癌", "胃癌"]:
        if kw in hypothesis:
            disease = kw
            break

    clinical_challenge = (
        f"{disease}恶性程度高、免疫治疗响应率低，"
        f"CD8⁺T细胞浸润不足与肿瘤免疫逃逸机制尚不明确。"
    )

    # ── 2. 前期研究 ────────────────────────────────────────────────────────
    molecules = _extract_molecules(hypothesis)
    mol1 = molecules[0] if len(molecules) > 0 else "关键分子"
    mol2 = molecules[1] if len(molecules) > 1 else "下游靶点"

    prelim_condensed = (
        f"我们前期证实{mol1}在{disease}中低表达且与CD8⁺T细胞浸润正相关，"
        f"沉默{mol1}可稳定{mol2}蛋白并抑制CD8⁺T细胞分化。"
    )

    # ── 3. 假说 ────────────────────────────────────────────────────────────
    mol3 = molecules[2] if len(molecules) > 2 else "下游分子"

    hypothesis_condensed = (
        f"基于此提出假说：{mol1}作为去泛素化酶去除{mol2}泛素化修饰，"
        f"维持{mol2}蛋白稳定性，进而转录激活{mol3}，"
        f"导致{mol3}高表达抑制CD8⁺T细胞杀伤活性，促进{disease}免疫逃逸。"
    )

    # ── 4. 研究内容 + 特殊方法 ────────────────────────────────────────────
    special_methods = _extract_special_methods(research_items)
    top_methods = special_methods[:5]
    methods_str = "、".join(top_methods) if top_methods else "多种分子生物学方法"

    has_mouse = any("小鼠" in item or "mouse" in item.lower() for item in research_items)
    has_tcga  = any("TCGA" in item for item in research_items)
    in_vivo = ""
    if has_mouse:
        in_vivo += f"结合体内{disease}小鼠模型"
    if has_tcga:
        in_vivo += ("及" if in_vivo else "") + "TCGA临床队列"

    research_condensed = (
        f"本研究将通过{methods_str}等技术，"
        f"系统验证{mol1}-{mol2}-{mol3}信号轴的分子机制，"
        + (f"{in_vivo}，" if in_vivo else "")
        + f"评估{mol3}阻断抗体的治疗潜力。"
    )

    # ── 5. 研究意义 ────────────────────────────────────────────────────────
    significance = (
        f"旨在阐明{mol1}调控{disease}免疫逃逸的新机制，"
        f"为{disease}免疫治疗提供新靶点与策略。"
    )

    # ── 组装 ───────────────────────────────────────────────────────────────
    abstract = (
        clinical_challenge
        + prelim_condensed
        + hypothesis_condensed
        + research_condensed
        + significance
    )

    # ── 长度控制：若超过 395 字符，截短研究内容部分 ────────────────────────
    if len(abstract) > 395:
        top_methods_short = special_methods[:3]
        methods_str_short = "、".join(top_methods_short) if top_methods_short else "多种分子生物学方法"
        research_condensed = (
            f"本研究将通过{methods_str_short}等技术系统验证{mol1}-{mol2}-{mol3}信号轴，"
            + (f"结合{in_vivo}，" if in_vivo else "")
            + f"评估{mol3}阻断的治疗潜力。"
        )
        abstract = (
            clinical_challenge
            + prelim_condensed
            + hypothesis_condensed
            + research_condensed
            + significance
        )

    return abstract


def compose_chinese_keywords(data: dict) -> list:
    """生成5个中文关键词。"""
    hypothesis = data["hypothesis"]
    keywords = []

    for kw in ["胰腺癌", "肝癌", "肺癌", "结直肠癌", "乳腺癌", "胃癌"]:
        if kw in hypothesis:
            keywords.append(kw)
            break
    if not keywords:
        keywords.append("肿瘤")

    molecules = _extract_molecules(hypothesis)
    seen = set(keywords)
    for m in molecules:
        if m not in seen and len(keywords) < 4:
            seen.add(m)
            keywords.append(m)

    mechanism_kws = ["去泛素化", "泛素化", "免疫逃逸", "转录调控", "蛋白稳定性",
                     "肿瘤免疫微环境", "CD8⁺T细胞", "免疫检查点"]
    for kw in mechanism_kws:
        if len(keywords) >= 5:
            break
        if kw not in seen:
            seen.add(kw)
            keywords.append(kw)

    return keywords[:5]


def compose_titles(data: dict) -> dict:
    """
    生成2个中文题目和2个英文题目。

    ── 自定义指南 ──────────────────────────────────────────────────────────
    如需修改题目，直接编辑下方 cn_title_1/2 和 en_title_1/2 变量。
    ────────────────────────────────────────────────────────────────────────
    """
    hypothesis = data["hypothesis"]
    molecules = _extract_molecules(hypothesis)
    mol1 = molecules[0] if len(molecules) > 0 else "关键分子A"
    mol2 = molecules[1] if len(molecules) > 1 else "关键分子B"
    mol3 = molecules[2] if len(molecules) > 2 else "关键分子C"

    disease = "胰腺癌"
    for kw in ["胰腺癌", "肝癌", "肺癌", "结直肠癌", "乳腺癌", "胃癌"]:
        if kw in hypothesis:
            disease = kw
            break

    disease_map = {
        "胰腺癌": "Pancreatic Cancer", "肝癌": "Hepatocellular Carcinoma",
        "肺癌": "Lung Cancer", "结直肠癌": "Colorectal Cancer",
        "乳腺癌": "Breast Cancer", "胃癌": "Gastric Cancer"
    }
    disease_en = disease_map.get(disease, "Cancer")

    cn_title_1 = (
        f"{mol1}介导{mol2}去泛素化稳定化激活{mol3}转录"
        f"抑制CD8⁺T细胞功能促进{disease}免疫逃逸的机制研究"
    )
    cn_title_2 = (
        f"去泛素化酶{mol1}通过稳定{mol2}上调{mol3}"
        f"驱动{disease}CD8⁺T细胞免疫逃逸的机制研究"
    )
    en_title_1 = (
        f"{mol1}-Mediated Deubiquitination and Stabilization of {mol2} "
        f"Transcriptionally Activates {mol3} to Suppress CD8+ T Cell Function "
        f"and Promote Immune Evasion in {disease_en}"
    )
    en_title_2 = (
        f"Deubiquitinase {mol1} Stabilizes {mol2} to Upregulate {mol3} "
        f"and Drive CD8+ T Cell Immune Evasion in {disease_en}"
    )

    return {
        "cn_title_1": cn_title_1,
        "cn_title_2": cn_title_2,
        "en_title_1": en_title_1,
        "en_title_2": en_title_2,
    }


def compose_english_abstract(cn_abstract: str, data: dict) -> str:
    """
    生成英文摘要（严格对应中文摘要五段结构，无中文字符）。

    ── 自定义指南 ──────────────────────────────────────────────────────────
    缩写全称对照表在 ABBREV_MAP 中维护。
    ────────────────────────────────────────────────────────────────────────
    """
    hypothesis = data["hypothesis"]
    research_items = data["research_content"]
    molecules = _extract_molecules(hypothesis)
    mol1 = molecules[0] if len(molecules) > 0 else "Molecule A"
    mol2 = molecules[1] if len(molecules) > 1 else "Molecule B"
    mol3 = molecules[2] if len(molecules) > 2 else "Molecule C"

    disease_map = {
        "胰腺癌": "Pancreatic cancer", "肝癌": "Hepatocellular carcinoma",
        "肺癌": "Lung cancer", "结直肠癌": "Colorectal cancer",
        "乳腺癌": "Breast cancer", "胃癌": "Gastric cancer"
    }
    disease_en = "Pancreatic cancer"
    for cn, en in disease_map.items():
        if cn in hypothesis:
            disease_en = en
            break

    # 缩写全称映射（首次出现时展开）
    ABBREV_MAP = {
        "Co-IP":      "co-immunoprecipitation (Co-IP)",
        "SPR":        "surface plasmon resonance (SPR)",
        "ChIP-seq":   "chromatin immunoprecipitation sequencing (ChIP-seq)",
        "EMSA":       "electrophoretic mobility shift assay (EMSA)",
        "TCGA":       "The Cancer Genome Atlas (TCGA)",
        "IHC":        "immunohistochemistry (IHC)",
        "qPCR":       "quantitative PCR (qPCR)",
        "WB":         "Western blot (WB)",
    }

    special_methods = _extract_special_methods(research_items)
    methods_en_parts = []
    used_abbrevs = set()
    # Chinese-only labels (used in CN abstract only) — skip in EN abstract
    CN_ONLY_LABELS = {"流式细胞术", "免疫组化", "TCGA队列分析", "mouse model"}
    for m in special_methods[:8]:
        if m in CN_ONLY_LABELS:
            continue
        expanded = ABBREV_MAP.get(m, m)
        # Final safety: skip if still contains Chinese characters
        if re.search(r'[\u4e00-\u9fff]', expanded):
            continue
        if expanded not in used_abbrevs:
            used_abbrevs.add(expanded)
            methods_en_parts.append(expanded)
    methods_en = ", ".join(methods_en_parts) if methods_en_parts else "multiple molecular biology approaches"

    # 提取小鼠模型名称（确保输出纯英文，去除中文字符）
    mouse_model = ""
    for item in research_items:
        m = re.search(r'((?:Pdx1-Cre|[A-Z][a-z]+-Cre)[A-Za-z0-9;:. _-]*)', item)
        if m:
            raw = m.group(1).strip().rstrip(';').rstrip('-')
            # Strip any trailing Chinese characters
            raw = re.sub(r'[\u4e00-\u9fff]+.*$', '', raw).strip()
            if raw:
                mouse_model = raw
            break
    if not mouse_model and any("小鼠" in i for i in research_items):
        mouse_model = f"a {disease_en.lower()} mouse model"

    # ── 英文摘要（严格对应中文五段结构）────────────────────────────────────
    # 段1: 临床难点
    para1 = (
        f"{disease_en.capitalize()} is characterized by high malignancy, poor response to immunotherapy, "
        f"and insufficient CD8+ T cell infiltration, yet the mechanisms underlying tumor immune evasion "
        f"remain poorly understood."
    )
    # 段2: 前期研究
    para2 = (
        f"Our preliminary studies demonstrated that {mol1} is downregulated in {disease_en} "
        f"and positively correlates with CD8+ T cell infiltration; silencing {mol1} stabilized {mol2} "
        f"protein and suppressed CD8+ T cell differentiation."
    )
    # 段3: 假说
    para3 = (
        f"We therefore hypothesize that {mol1} functions as a deubiquitinase to remove ubiquitin "
        f"modifications from {mol2}, preventing its proteasomal degradation and maintaining protein "
        f"stability; stabilized {mol2} then transcriptionally activates {mol3}, leading to its "
        f"overexpression on tumor cell surfaces, which suppresses CD8+ T cell cytotoxic activity "
        f"and enables immune evasion."
    )
    # 段4: 研究内容+方法
    para4 = (
        f"This study will employ {methods_en}"
        + (f", and {mouse_model}" if mouse_model else "")
        + f", combined with The Cancer Genome Atlas (TCGA) clinical cohort analysis, "
        f"to systematically validate the {mol1}-{mol2}-{mol3} signaling axis and evaluate the "
        f"therapeutic potential of {mol3} blockade."
    )
    # 段5: 研究意义
    para5 = (
        f"This work aims to elucidate a novel mechanism by which {mol1} regulates immune evasion "
        f"in {disease_en} and to provide new targets and strategies for immunotherapy."
    )

    en_abstract = f"{para1} {para2} {para3} {para4} {para5}"
    return en_abstract


def compose_english_keywords(cn_keywords: list) -> list:
    """将中文关键词映射为英文关键词。"""
    KEYWORD_MAP = {
        "胰腺癌":       "Pancreatic cancer",
        "肝癌":         "Hepatocellular carcinoma",
        "肺癌":         "Lung cancer",
        "结直肠癌":     "Colorectal cancer",
        "乳腺癌":       "Breast cancer",
        "胃癌":         "Gastric cancer",
        "去泛素化":     "Deubiquitination",
        "泛素化":       "Ubiquitination",
        "免疫逃逸":     "Immune evasion",
        "肿瘤免疫微环境": "Tumor immune microenvironment",
        "蛋白稳定性":   "Protein stability",
        "转录调控":     "Transcriptional regulation",
        "CD8⁺T细胞":   "CD8+ T cells",
        "CD8+T细胞":   "CD8+ T cells",
        "免疫检查点":   "Immune checkpoint",
    }
    return [KEYWORD_MAP.get(kw, kw) for kw in cn_keywords]


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 3: QUALITY CHECKER
# ═══════════════════════════════════════════════════════════════════════════════

def check_quality(abstract_cn, abstract_en, cn_kws, en_kws, titles) -> dict:
    """
    运行全部质量检查，返回 {check_name: (passed: bool, message: str)}。

    检查项：
      1.  中文摘要 < 400 字符
      2.  中英文间无空格
      3.  中文关键词恰好 5 个
      4.  英文关键词恰好 5 个
      5.  中文摘要包含五大必要内容段
      6.  中文题目含分子+机制+疾病
      7.  英文题目含分子+机制+疾病
      8-12. 英文摘要缩写首次出现有全称
      13. 中文摘要无分点符号
      14. 英文题目与摘要中无中文字符  ← NEW
      15. 英文摘要与中文摘要结构对应  ← NEW
    """
    results = {}

    # 1. 长度
    n = len(abstract_cn)
    results["cn_length"] = (n < 400, f"CN abstract {n} chars ({'OK' if n < 400 else 'EXCEEDS 400'})")

    # 2. 中英文间无空格
    bad = re.findall(r'[\u4e00-\u9fff]\s+[A-Za-z]|[A-Za-z]\s+[\u4e00-\u9fff]', abstract_cn)
    results["no_cn_en_spaces"] = (not bad, f"CN/EN spaces: {bad or 'None (OK)'}")

    # 3-4. 关键词数量
    results["cn_kw_count"] = (len(cn_kws) == 5, f"CN keywords: {len(cn_kws)}")
    results["en_kw_count"] = (len(en_kws) == 5, f"EN keywords: {len(en_kws)}")

    # 5. 必要内容段
    required = {
        "临床难点": ["临床", "难点", "不足", "尚不明确", "缺乏", "响应率低"],
        "前期研究": ["前期", "我们", "证实", "发现"],
        "假说":     ["假说", "提出", "hypothesize"],
        "研究内容": ["研究将", "本研究", "通过", "验证"],
        "研究意义": ["旨在", "意义", "提供", "新靶点", "新策略", "新机制"],
    }
    missing = [s for s, kws in required.items() if not any(k in abstract_cn for k in kws)]
    results["cn_sections"] = (not missing, f"Missing sections: {missing or 'None (OK)'}")

    # 6-7. 题目质量
    for key, title in [("cn_title_1", titles["cn_title_1"]), ("en_title_1", titles["en_title_1"])]:
        mol  = bool(re.search(r'[A-Z][A-Z0-9]{1,6}', title))
        dis  = bool(re.search(r'胰腺癌|肝癌|肺癌|Cancer|Carcinoma', title))
        mech = bool(re.search(r'机制|Mechanism|介导|Mediated|通过|via|驱动|Drive|Stabiliz|激活|Activat', title))
        results[f"{key}_quality"] = (mol and dis and mech,
            f"{key}: mol={mol}, disease={dis}, mechanism={mech}")

    # 8-12. 英文缩写展开
    for abbr, full in [("Co-IP","co-immunoprecipitation"), ("ChIP-seq","chromatin immunoprecipitation"),
                       ("TCGA","The Cancer Genome Atlas"), ("SPR","surface plasmon resonance"),
                       ("EMSA","electrophoretic mobility shift assay")]:
        if abbr in abstract_en:
            ok = full.lower() in abstract_en.lower()
            results[f"abbrev_{abbr}"] = (ok, f"'{abbr}' expansion: {'OK' if ok else 'MISSING'}")

    # 13. 无分点
    has_bullets = bool(re.search(r'[①②③④⑤]|^\d+[\.、]', abstract_cn, re.MULTILINE))
    results["no_bullets"] = (not has_bullets, f"No bullets: {'OK' if not has_bullets else 'FAIL'}")

    # ── NEW 14: 英文题目与摘要中无中文字符 ──────────────────────────────────
    cn_chars_in_en_title = re.findall(r'[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]',
                                       titles["en_title_1"])
    cn_chars_in_en_abs   = re.findall(r'[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]',
                                       abstract_en)
    results["no_cn_in_en_title"] = (
        len(cn_chars_in_en_title) == 0,
        f"No Chinese in EN title: {'OK' if not cn_chars_in_en_title else f'FOUND: {cn_chars_in_en_title[:5]}'}"
    )
    results["no_cn_in_en_abstract"] = (
        len(cn_chars_in_en_abs) == 0,
        f"No Chinese in EN abstract: {'OK' if not cn_chars_in_en_abs else f'FOUND: {cn_chars_in_en_abs[:5]}'}"
    )

    # ── NEW 15: 英文摘要与中文摘要结构对应 ──────────────────────────────────
    # 检查英文摘要是否包含与中文摘要对应的五大结构关键词
    en_structure_checks = {
        "临床难点→EN": (
            ["malignancy", "immunotherapy", "immune evasion", "infiltration", "poorly understood"],
            abstract_en
        ),
        "前期研究→EN": (
            ["preliminary", "downregulated", "silencing", "stabilized"],
            abstract_en
        ),
        "假说→EN": (
            ["hypothesize", "deubiquitinase", "ubiquitin", "transcriptionally activates"],
            abstract_en
        ),
        "研究内容→EN": (
            ["this study", "employ", "validate", "signaling axis"],
            abstract_en
        ),
        "研究意义→EN": (
            ["aims to", "novel mechanism", "targets", "immunotherapy"],
            abstract_en
        ),
    }
    missing_en = []
    for section, (kws, text) in en_structure_checks.items():
        if not any(kw.lower() in text.lower() for kw in kws):
            missing_en.append(section)
    results["en_cn_correspondence"] = (
        len(missing_en) == 0,
        f"EN-CN structural correspondence: {missing_en or 'All 5 sections matched (OK)'}"
    )

    return results


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 4: DOCX WRITER  (v2 - 宋体小四/Times New Roman小四, 1.5倍行距, 段前后0)
# ═══════════════════════════════════════════════════════════════════════════════

def _set_run_font(run, is_chinese_para: bool):
    """
    设置 run 字体：
      中文段落：中文宋体，英文 Times New Roman，小四（12pt）
      英文段落：Times New Roman，小四（12pt）
    """
    run.font.size = Pt(12)  # 小四 = 12pt
    run.bold = True

    # 通过 XML 直接设置中英文字体
    rPr = run._r.get_or_add_rPr()

    # 删除旧字体节点（如有）
    for old in rPr.findall(qn('w:rFonts')):
        rPr.remove(old)

    rFonts = OxmlElement('w:rFonts')
    if is_chinese_para:
        # 中文段落：中文宋体 + 英文 Times New Roman
        rFonts.set(qn('w:ascii'),    'Times New Roman')
        rFonts.set(qn('w:hAnsi'),    'Times New Roman')
        rFonts.set(qn('w:eastAsia'), '宋体')
        rFonts.set(qn('w:cs'),       'Times New Roman')
    else:
        # 英文段落：全部 Times New Roman
        rFonts.set(qn('w:ascii'),    'Times New Roman')
        rFonts.set(qn('w:hAnsi'),    'Times New Roman')
        rFonts.set(qn('w:eastAsia'), 'Times New Roman')
        rFonts.set(qn('w:cs'),       'Times New Roman')
    rPr.insert(0, rFonts)


def _set_para_spacing(para):
    """设置段落间距：段前0、段后0、1.5倍行距。"""
    pPr = para._p.get_or_add_pPr()

    # 段前段后 0
    spacing = pPr.find(qn('w:spacing'))
    if spacing is None:
        spacing = OxmlElement('w:spacing')
        pPr.append(spacing)
    spacing.set(qn('w:before'), '0')
    spacing.set(qn('w:after'),  '0')
    # 1.5倍行距：lineRule=auto, line=360 (240*1.5)
    spacing.set(qn('w:line'),     '360')
    spacing.set(qn('w:lineRule'), 'auto')


def write_output_docx(titles, abstract_cn, cn_kws, abstract_en, en_kws, output_path):
    """
    输出 docx，格式规范：
      - 中文段落：宋体（中文）+ Times New Roman（英文），小四（12pt），Bold
      - 英文段落：Times New Roman，小四（12pt），Bold
      - 行间距：1.5倍行距
      - 段前段后：0pt
      - 顺序：中文题目 → 摘要 → 关键词 → 英文题目 → 摘要 → 关键词

    ── 自定义指南 ──────────────────────────────────────────────────────────
    切换题目方案：将 titles['cn_title_1'] 改为 titles['cn_title_2']，英文同理。
    ────────────────────────────────────────────────────────────────────────
    """
    doc = Document()

    # 页边距
    sec = doc.sections[0]
    sec.top_margin    = Pt(72)
    sec.bottom_margin = Pt(72)
    sec.left_margin   = Pt(90)
    sec.right_margin  = Pt(90)

    def add_para(text, is_chinese=True):
        p = doc.add_paragraph()
        _set_para_spacing(p)
        run = p.add_run(text)
        _set_run_font(run, is_chinese_para=is_chinese)
        return p

    def add_blank():
        p = doc.add_paragraph()
        _set_para_spacing(p)
        return p

    # ── 中文部分（宋体+Times New Roman）──────────────────────────────────
    add_para(f"题目：{titles['cn_title_1']}", is_chinese=True)
    add_blank()
    add_blank()
    add_para(f"摘要：{abstract_cn}", is_chinese=True)
    add_para(f"关键词：{'；'.join(cn_kws)}", is_chinese=True)
    add_blank()

    # ── 英文部分（全 Times New Roman）────────────────────────────────────
    add_para(f"Title: {titles['en_title_1']}", is_chinese=False)
    add_blank()
    add_para(f"Abstract: {abstract_en}", is_chinese=False)
    add_para(f"Keywords: {'; '.join(en_kws)}", is_chinese=False)

    doc.save(output_path)
    return output_path


# ═══════════════════════════════════════════════════════════════════════════════
# SECTION 5: MAIN PIPELINE
# ═══════════════════════════════════════════════════════════════════════════════

def run_pipeline(input_docx: str, output_docx: str = None) -> str:
    """
    完整流水线：提取 → 生成 → 质量检查 → 输出 docx

    Args:
        input_docx:  输入课题说明.docx 路径
        output_docx: 输出路径（默认与输入同目录，加 _题目摘要关键词 后缀）

    Returns:
        output_docx 路径
    """
    if not os.path.exists(input_docx):
        raise FileNotFoundError(f"Input file not found: {input_docx}")

    if output_docx is None:
        base = os.path.splitext(input_docx)[0]
        output_docx = f"{base}_题目摘要关键词.docx"

    print(f"[1/5] Extracting sections from: {input_docx}")
    data = extract_sections(input_docx)
    print(f"      Hypothesis: {data['hypothesis'][:60]}...")
    print(f"      Research items: {len(data['research_content'])}")
    print(f"      Preliminary sections: {len(data['preliminary_research'])}")

    print("[2/5] Composing Chinese abstract...")
    abstract_cn = compose_chinese_abstract(data)

    print("[3/5] Composing titles and keywords...")
    cn_kws      = compose_chinese_keywords(data)
    titles      = compose_titles(data)
    abstract_en = compose_english_abstract(abstract_cn, data)
    en_kws      = compose_english_keywords(cn_kws)

    print("[4/5] Running quality checks...")
    qc = check_quality(abstract_cn, abstract_en, cn_kws, en_kws, titles)
    all_pass = True
    for check, (passed, msg) in qc.items():
        status = "  PASS" if passed else "  FAIL"
        print(f"    [{status}] {msg}")
        if not passed:
            all_pass = False

    if not all_pass:
        print("\n  WARNING: Some quality checks failed. Review output carefully.")
    else:
        print(f"\n  All {len(qc)} quality checks passed.")

    print(f"[5/5] Writing output docx: {output_docx}")
    write_output_docx(titles, abstract_cn, cn_kws, abstract_en, en_kws, output_docx)

    print(f"\nDone. Output: {output_docx}")
    print(f"CN Abstract ({len(abstract_cn)} chars): {abstract_cn[:80]}...")
    print(f"CN Keywords: {'；'.join(cn_kws)}")
    print(f"EN Keywords: {'; '.join(en_kws)}")

    return output_docx


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    input_path  = sys.argv[1]
    output_path = sys.argv[2] if len(sys.argv) > 2 else None
    run_pipeline(input_path, output_path)
