#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
mock_llm.py — 确定性 Mock LLM 客户端（测试用）

用途：
  在无 ANTHROPIC_API_KEY 的环境下，对论文写作机械管线做确定性测试。
  设置环境变量 ANTHROPIC_MOCK=1 后，run_paper.py 的 _run_mock_pipeline()
  将使用本模块的 MockAnthropic 实例（与 anthropic.Anthropic 同接口）
  生成占位文本，然后调用 pipeline.run_mechanical_pipeline() 验证机械管线。

设计原则：
  - 确定性：同一提示词永远返回同一响应，保证测试可复现。
  - 结构化：按提示词类型返回带【标记】的结构化中文文本，
    与真实 Agent 输出格式一致，可被下游解析函数正常处理。
  - 引用真实：引言/讨论响应中的 [PMID:xxx] 引用从提示词中
    提供的文献列表提取（取前若干条），保证引用映射、
    参考文献列表生成等下游逻辑可被完整验证。

注意：
  Mock 仅验证流程编排与产物结构正确性，不验证 AI 写作质量。
  v3 更新：引用格式从 [编号] 改为 [PMID:xxx]，下游转换为 author-year。
"""

import re
from dataclasses import dataclass
from typing import List


@dataclass
class _MockContent:
    text: str


@dataclass
class _MockResponse:
    content: List[_MockContent]
    stop_reason: str = "end_turn"


class _MockMessages:
    """模拟 anthropic.Anthropic().messages 接口"""

    def create(self, model=None, max_tokens=1000, messages=None, **kwargs):
        prompt = self._extract_prompt(messages or [])
        has_image = self._has_image(messages or [])
        text = _build_response(prompt, has_image)
        return _MockResponse(content=[_MockContent(text=text)])

    @staticmethod
    def _extract_prompt(messages) -> str:
        parts = []
        for msg in messages:
            content = msg.get("content")
            if isinstance(content, str):
                parts.append(content)
            elif isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "text":
                        parts.append(block.get("text", ""))
        return "\n".join(parts)

    @staticmethod
    def _has_image(messages) -> bool:
        for msg in messages:
            content = msg.get("content")
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "image":
                        return True
        return False


class MockAnthropic:
    """与 anthropic.Anthropic 同接口的 Mock 客户端"""

    def __init__(self, *args, **kwargs):
        self.messages = _MockMessages()


# ============================================================================
# 响应构造
# ============================================================================

def _extract_pmids(prompt: str, limit: int = 6) -> List[str]:
    """从提示词的文献列表中提取前 limit 个 PMID（去重、保序）"""
    seen = []
    for pmid in re.findall(r'PMID:(\d+)', prompt):
        if pmid not in seen:
            seen.append(pmid)
        if len(seen) >= limit:
            break
    return seen


def _cite(pmids: List[str], idx: int) -> str:
    """生成 [PMID:xxx] 引用标记；无可用 PMID 时返回空串"""
    if not pmids:
        return ""
    return f"[PMID:{pmids[idx % len(pmids)]}]"


def _build_response(prompt: str, has_image: bool) -> str:
    """按提示词类型返回确定性结构化响应"""

    # ---- 图分析 Step 1：图题 + 图例说明（带图片）----
    if has_image and "【图题】" in prompt and "【图例说明】" in prompt:
        fig_num = _extract_fig_num(prompt)
        return (
            f"【图题】不同治疗强度对老年急性髓系白血病患者预后的影响（图{fig_num}）\n"
            f"【图例说明】A：研究队列筛选与分组流程，B：各治疗组基线特征比较，"
            f"C：主要结局指标比较。AML：急性髓系白血病；PS：倾向评分；"
            f"***代表P<0.001，**代表P<0.01，*代表P<0.05，ns代表无统计学差异。\n"
            f"【小图标签】A,B,C\n"
            f"【实验方法】队列研究,倾向评分重叠加权,生存分析"
        )

    # ---- 图分析 Step 2：结果描述（带图片）----
    if has_image and "【结果主题】" in prompt and "【结果描述】" in prompt:
        fig_num = _extract_fig_num(prompt)
        return (
            f"【结果主题】图{fig_num}展示了老年AML患者不同治疗强度组的临床特征与结局差异\n"
            f"【结果描述】本研究共纳入357例≥60岁急性髓系白血病患者，其中支持治疗组116例、"
            f"低强度治疗组175例、强化治疗组66例，三组基线特征经倾向评分重叠加权后达到良好平衡"
            f"（图{fig_num}A）。加权后各组标准化均数差均小于0.1，提示组间可比性良好"
            f"（图{fig_num}B）。主要结局分析显示，强化治疗组1年全因死亡标准化风险低于支持治疗组，"
            f"低强度治疗组居中（图{fig_num}C）。"
        )

    # ---- 图分析 Step 3：英文图题翻译 ----
    if "【英文图题】" in prompt and "【英文图例说明】" in prompt:
        fig_num = _extract_fig_num(prompt)
        return (
            f"【英文图题】Impact of treatment intensity on prognosis in older patients with acute myeloid leukemia\n"
            f"【英文图例说明】Figure {fig_num}. Impact of treatment intensity on prognosis in older "
            f"patients with acute myeloid leukemia. A: Cohort selection and group allocation flowchart. "
            f"B: Comparison of baseline characteristics across treatment groups after propensity score overlap weighting. "
            f"C: Comparison of primary outcome measures. AML: acute myeloid leukemia; "
            f"PS: propensity score. ***P<0.001, **P<0.01, *P<0.05, ns: not significant."
        )

    # ---- 方法部分 ----
    if "请按SCI论文方法部分格式" in prompt or "实验方法" in prompt and "统计分析方法" in prompt:
        return (
            "1. 研究设计与研究对象\n\n"
            "本研究为单中心回顾性队列研究，连续纳入2015年1月至2023年12月海南省人民医院收治的"
            "≥60岁急性髓系白血病(AML)患者357例。纳入标准：经骨髓细胞形态学、免疫分型及细胞遗传学"
            "检查确诊的初治AML患者；排除急性早幼粒细胞白血病及临床资料不完整者。按治疗强度分为"
            "支持治疗组(116例)、低强度治疗组(175例)和强化治疗组(66例)。本研究经海南省人民医院"
            "伦理委员会批准，所有患者或其法定代理人签署知情同意书。\n\n"
            "2. 治疗分组定义\n\n"
            "支持治疗定义为仅接受输血、抗感染等对症支持治疗；低强度治疗定义为接受去甲基化药物"
            "或小剂量化疗；强化治疗定义为接受标准剂量化疗方案。\n\n"
            "3. 倾向评分重叠加权\n\n"
            "采用广义倾向评分模型估计患者接受不同治疗强度的概率，以重叠加权(overlap weighting)"
            "平衡三组间基线协变量，加权后标准化均数差(SMD)<0.1认为组间平衡良好。\n\n"
            "4. 外部基准队列\n\n"
            "从美国SEER 17数据库提取同期≥60岁AML患者33,519例作为外部基准队列，用于比较"
            "本中心队列的生存率水平。\n\n"
            "5. 统计学分析\n\n"
            "主要结局为1年全因死亡。采用加权Kaplan-Meier法估计标准化生存曲线，计算标准化风险差(RD)"
            "与风险比(HR)及其95%置信区间(CI)。缺失数据采用多重插补(m=20)。双侧P<0.05为差异有统计学意义。"
            "所有分析使用R 4.3.2软件完成。"
        )

    # ---- 引言部分 ----
    if "【重要引用规则】" in prompt and "引言" in _which_section(prompt, "intro"):
        pmids = _extract_pmids(prompt, limit=6)
        return (
            "急性髓系白血病(AML)是成人最常见的急性白血病类型，其发病率随年龄增长显著升高，"
            f"老年患者占比超过一半{_cite(pmids, 0)}。与年轻患者相比，老年AML患者常合并多种基础疾病、"
            f"不良细胞遗传学异常比例更高，对强化化疗的耐受性差，整体预后不良{_cite(pmids, 1)}。\n\n"
            "目前老年AML患者的治疗策略包括支持治疗、低强度治疗（如去甲基化药物）和强化化疗，"
            f"但最佳治疗强度的选择仍存在争议{_cite(pmids, 2)}。既往回顾性研究受选择偏倚影响，"
            f"不同治疗强度组间的可比性有限，倾向评分加权方法为此类观察性研究提供了更稳健的因果推断框架"
            f"{_cite(pmids, 3)}。此外，真实世界队列与人群登记数据库（如SEER）的生存率比较"
            f"有助于评估单中心诊疗水平{_cite(pmids, 4)}。\n\n"
            "本研究基于单中心357例≥60岁AML患者队列，采用倾向评分重叠加权方法比较支持治疗、"
            f"低强度治疗与强化治疗三种治疗强度对全因死亡的影响，并以SEER 17队列作为外部基准"
            f"{_cite(pmids, 5)}，旨在为老年AML患者治疗决策提供真实世界证据。"
        )

    # ---- 讨论部分（主体 + 结尾分两次调用）----
    if "【重要引用规则】" in prompt and "目标引用约15篇文献" in prompt:
        pmids = _extract_pmids(prompt, limit=10)
        return (
            "本研究基于倾向评分重叠加权的真实世界队列分析显示，强化治疗组老年AML患者的1年全因死亡"
            f"标准化风险显著低于支持治疗组，低强度治疗组居中{_cite(pmids, 0)}。这一结果与既往多项"
            f"回顾性研究一致，提示在经选择的老年患者中，积极治疗可带来生存获益{_cite(pmids, 1)}。\n\n"
            "低强度治疗（以去甲基化药物为代表）近年来在老年AML治疗中地位不断提升"
            f"{_cite(pmids, 2)}。本研究中低强度治疗组预后优于支持治疗组但劣于强化治疗组，"
            f"与III期临床试验中去甲基化药物对比支持治疗的结果方向一致{_cite(pmids, 3)}。"
            f"值得注意的是，重叠加权方法使三组基线特征达到良好平衡，降低了适应证混杂的影响"
            f"{_cite(pmids, 4)}。\n\n"
            "与SEER 17外部基准队列的比较显示，本中心队列的标准化生存率与人群水平相当"
            f"{_cite(pmids, 5)}，提示本研究结果具有一定的外推性。老年AML的不良预后与高龄相关的"
            f"生物学特征（如不良核型、继发AML比例高）密切相关{_cite(pmids, 6)}，"
            f"治疗决策需综合评估患者体能状态与合并症负担{_cite(pmids, 7)}。\n\n"
            f"本研究结果支持对体能状态良好的老年AML患者考虑更积极的治疗策略{_cite(pmids, 8)}，"
            f"同时为真实世界中治疗强度与预后关系的研究提供了方法学参考{_cite(pmids, 9)}。"
        )

    # ---- 讨论结尾（局限性 + 总结）：需含"研究结果如下"且非引用规则提示词 ----
    if ("局限性" in prompt or ("讨论" in prompt and "总结" in prompt)) \
            and "【重要引用规则】" not in prompt and "研究结果如下" in prompt:
        return (
            "本研究存在以下局限性：第一，作为单中心回顾性研究，尽管采用倾向评分重叠加权平衡了"
            "已测量的混杂因素，仍无法排除未测量混杂（如患者偏好、社会经济因素）的影响；第二，"
            "样本量有限，特别是强化治疗组仅66例，亚组分析的统计效能不足；第三，缺乏分子生物学"
            "分型数据，无法评估基因突变对治疗反应的修饰作用。\n\n"
            "综上，本研究基于倾向评分重叠加权的真实世界证据表明，在≥60岁AML患者中，"
            "强化治疗与较低的1年全因死亡风险相关，低强度治疗居中，支持治疗预后最差。"
            "治疗决策应个体化，综合评估患者体能状态、合并症及治疗意愿。"
        )

    # ---- 英文摘要 + 关键词（优先于中文摘要判断，提示词含"中文摘要如下"）----
    if "【英文摘要】" in prompt and "【中文关键词】" in prompt:
        return (
            "【英文摘要】Objective: To compare the impact of treatment intensity on all-cause "
            "mortality in older patients with acute myeloid leukemia (AML). Methods: A total of "
            "357 patients aged 60 years or older with AML were retrospectively enrolled and "
            "classified into supportive care (n=116), lower-intensity therapy (n=175), and "
            "intensive chemotherapy (n=66) groups. Propensity score overlap weighting was applied "
            "to balance baseline characteristics, with the SEER 17 cohort as an external benchmark. "
            "Results: After weighting, baseline characteristics were well balanced (SMD<0.1). The "
            "standardized 1-year all-cause mortality risks were 69.9%, 54.0%, and 48.9% in the "
            "supportive care, lower-intensity, and intensive groups, respectively. Conclusions: "
            "Intensive chemotherapy was associated with lower 1-year all-cause mortality in older "
            "AML patients; treatment decisions should be individualized.\n"
            "【中文关键词】急性髓系白血病；老年患者；治疗强度；倾向评分；全因死亡\n"
            "【英文关键词】acute myeloid leukemia; older patients; treatment intensity; "
            "propensity score; all-cause mortality"
        )

    # ---- 中文摘要（提示词含"方法：\n结果：\n讨论："三段结构）----
    if re.search(r'方法[:：]\s*\n', prompt) and re.search(r'结果[:：]\s*\n', prompt) \
            and re.search(r'讨论[:：]\s*\n', prompt) and "【英文摘要】" not in prompt:
        return (
            "目的：比较不同治疗强度对老年急性髓系白血病(AML)患者全因死亡的影响。"
            "方法：回顾性纳入357例≥60岁AML患者，按治疗强度分为支持治疗组(116例)、"
            "低强度治疗组(175例)和强化治疗组(66例)，采用倾向评分重叠加权平衡组间基线差异，"
            "以SEER 17队列为外部基准，比较1年全因死亡标准化风险。结果：加权后三组基线特征平衡良好"
            "(SMD<0.1)；支持治疗组、低强度治疗组和强化治疗组1年全因死亡标准化风险分别为69.9%、"
            "54.0%和48.9%，强化治疗组显著低于支持治疗组。结论：在老年AML患者中，"
            "强化治疗与较低的1年全因死亡风险相关，治疗决策应个体化综合评估。"
        )

    # ---- 题目 ----
    if "【中文题目】" in prompt and "【英文题目】" in prompt:
        return (
            "【中文题目】不同治疗强度对老年急性髓系白血病患者全因死亡的影响：基于倾向评分重叠加权的真实世界研究\n"
            "【英文题目】Impact of Treatment Intensity on All-Cause Mortality in Older Patients "
            "with Acute Myeloid Leukemia: A Real-World Study Using Propensity Score Overlap Weighting"
        )

    # ---- 翻译（中→英）：TRANSLATE 模板含"中文稿件如下：" ----
    if "中文稿件如下：" in prompt or "翻译" in prompt or "translate" in prompt.lower():
        return _mock_translate(prompt)

    # ---- QC 润色 ----
    if "润色" in prompt and "【原文】" in prompt:
        original = prompt.split("【原文】", 1)[1].strip()
        return original if original else "润色结果不可用。"

    # ---- 兜底 ----
    return "【结果】Mock 响应：未识别的提示词类型。"


def _extract_fig_num(prompt: str) -> int:
    m = re.search(r'图\s*(\d+)', prompt)
    return int(m.group(1)) if m else 1


def _which_section(prompt: str, kind: str) -> str:
    """粗略判断引言/讨论提示词"""
    if kind == "intro":
        # 引言提示词含"引言"模板特征或不含"目标引用约15篇"
        if "目标引用约15篇文献" in prompt:
            return "discussion"
        return "引言"
    return ""


def _mock_translate(prompt: str) -> str:
    """
    Mock 翻译：提取提示词中的中文稿件，返回确定性的英文占位翻译。
    保留 (Author, Year) 等 author-year 格式引用标记，保证下游引用校验通过。
    """
    body = prompt.split("中文稿件如下：", 1)
    cn_text = body[1].strip() if len(body) > 1 else prompt
    # 提取 author-year 引用 (Author, Year) / (Author, Author, et al., Year)
    citations = re.findall(r'\([A-Z][a-z]+(?:-[A-Z][a-z]+)?(?:,\s*[A-Z][a-z]+(?:-[A-Z][a-z]+)?)?(?:,\s*et al\.)?,\s*[12]\d{3}[a-z]?\)', cn_text)
    cite_str = " ".join(citations)

    # 按章节类型返回结构化英文占位文本（保留引用标记）
    if "3.1" in cn_text or "结果" in cn_text[:50]:
        return (
            "3. Results\n\n"
            "3.1. Clinical characteristics and outcomes of older AML patients by treatment intensity\n\n"
            f"A total of 357 patients aged 60 years or older with acute myeloid leukemia were "
            f"included, comprising 116 receiving supportive care, 175 receiving lower-intensity "
            f"therapy, and 66 receiving intensive chemotherapy. After propensity score overlap "
            f"weighting, baseline characteristics were well balanced across groups (SMD<0.1). "
            f"The standardized 1-year all-cause mortality risk was lowest in the intensive "
            f"chemotherapy group {cite_str}".strip()
        )
    if "研究设计" in cn_text or "方法" in cn_text[:30]:
        return (
            "2. Methods\n\n"
            "2.1. Study design and population\n\n"
            "This single-center retrospective cohort study consecutively enrolled 357 patients "
            "aged 60 years or older with newly diagnosed acute myeloid leukemia (AML). Patients "
            "were classified into supportive care (n=116), lower-intensity therapy (n=175), and "
            "intensive chemotherapy (n=66) groups according to treatment intensity. The study was "
            "approved by the Ethics Committee of Hainan General Hospital, and informed consent was "
            "obtained from all patients or their legal representatives.\n\n"
            "2.2. Propensity score overlap weighting\n\n"
            "Generalized propensity scores were estimated, and overlap weighting was applied to "
            "balance baseline covariates across the three groups. A standardized mean difference "
            "(SMD) <0.1 after weighting indicated adequate balance.\n\n"
            "2.3. Statistical analysis\n\n"
            "The primary outcome was 1-year all-cause mortality. Weighted Kaplan-Meier methods were "
            "used to estimate standardized survival curves, risk differences (RD), and hazard "
            "ratios (HR) with 95% confidence intervals (CI). Missing data were handled by multiple "
            "imputation (m=20). All analyses were performed using R version 4.3.2."
        )
    if "急性髓系白血病" in cn_text[:200] and "本研究" in cn_text:
        return (
            "1. Introduction\n\n"
            f"Acute myeloid leukemia (AML) is the most common acute leukemia in adults, with "
            f"incidence rising markedly with age {cite_str}. Older patients with AML frequently "
            f"present with comorbidities and adverse cytogenetics, tolerate intensive chemotherapy "
            f"poorly, and have dismal outcomes. The optimal treatment intensity for older AML "
            f"patients remains debated. Using propensity score overlap weighting, this study "
            f"compared supportive care, lower-intensity therapy, and intensive chemotherapy in 357 "
            f"patients aged 60 years or older, with the SEER 17 cohort as an external benchmark."
        )
    # 讨论或其他
    return (
        "4. Discussion\n\n"
        f"In this real-world cohort study using propensity score overlap weighting, intensive "
        f"chemotherapy was associated with a lower standardized 1-year all-cause mortality risk "
        f"than supportive care in older patients with AML, with lower-intensity therapy showing "
        f"intermediate outcomes {cite_str}. These findings are consistent with prior retrospective "
        f"studies and support individualized treatment decisions based on performance status and "
        f"comorbidity burden. Limitations include the single-center retrospective design, possible "
        f"unmeasured confounding, limited sample size in the intensive group, and lack of molecular "
        f"data. In conclusion, intensive treatment was associated with lower 1-year all-cause "
        f"mortality in older AML patients."
    )
