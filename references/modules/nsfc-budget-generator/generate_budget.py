#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
generate_budget.py  (v4.0 — 无需 API，纯 Python 实现)
=====================================================
国家自然科学基金预算说明书自动生成工具

改动说明（v4.0 vs v3.0）：
  1. 新增 Excel 核算表导出（--excel 参数）：
     - 每个子项一个 Sheet，含单价/数量/小计/合计列及 Excel 公式
     - 汇总 Sheet 含各子项合计及总费用，方便人工核对
  2. 新增双重验证机制（dual_verify()）：
     - 方法A：正向求和——从 data 字典直接累加各明细行金额，与子项标题金额比对
     - 方法B：逆向解析——从生成的 DOCX 段落文本提取计算式，逐行核对
     - 两种方法均通过才输出 ✓ 全部通过
  3. 修复劳务费正则解析器 bug：
     - 旧版正则将 "750元/月×10月×4年×1人" 误解析为 750×1，导致误报错误
     - 新版正则精确匹配 "X元/月×Y月×Z年×N人=W万元" 四元乘积格式
  4. 内容模板更新为 POI/芍药苷/铁死亡/m7G 修饰研究专用（延续 v3.0 方向）
  5. 版本号升至 v4.0

改动说明（v3.0 vs v2.3）：
  1. 内容模板全面更新为 POI/芍药苷/铁死亡/m7G 修饰研究专用内容：
     - 实验动物：CTX 诱导 POI 小鼠、METTL1fl/fl 条件敲除小鼠、GDF9+/- 杂合子小鼠
     - 试剂：siRNA 转染、慢病毒、polysome profiling、ERK 抑制剂 U0126、重组 GDF9 蛋白
     - 抗体：GPX4/GDF9/METTL1/4-HNE/p-ERK1/2/p-eIF4G1/ACSL4/SLC7A11
     - 测试化验：scRNA-seq、m7G-MeRIP-seq、LC-MS/MS 脂质组学、HPLC-MS 含药血清
     - 差旅：生殖医学/卵巢功能/中药药理学/铁死亡/m7G 修饰相关会议
  2. 劳务费任务描述更新为 POI/芍药苷研究相关内容
  3. 面上项目测试化验比例从 16.4% 提升至 28%，以容纳 scRNA-seq 等高价检测

改动说明（v2.3 vs v2.2）：
  1. 修正段落首行缩进为2字符（对齐官方示例）：
       firstLineChars=200（2字符）
       firstLine=360（twips，仿宋_GB2312小五9pt，1字符=180twips）

改动说明（v2.1 vs v2）：
  1. 修复字体：所有新增段落均使用仿宋_GB2312（小五，9pt）
  2. 修复 bold 属性：严格对齐官方示例
  3. 删除专家咨询费；劳务费规则简化

用法:
    python generate_budget.py \\
        --research "研究内容文本" \\
        --type 地区基金 \\
        --amount 350000 \\
        --output 输出文件.docx \\
        --excel  输出文件.xlsx   # 可选：同时导出 Excel 核算表

    或交互模式:
        python generate_budget.py

支持项目类型: 地区基金 / 面上项目 / 青年基金
支持金额: 任意正整数（元），输出总费用 ≥ 输入金额
"""

import argparse
import sys
import json
import re
import math
from pathlib import Path

# ── 依赖检查 ──────────────────────────────────────────────────────────────────
try:
    from docx import Document
    from docx.shared import Pt
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
except ImportError:
    print("[ERROR] 缺少 python-docx，请运行: pip install python-docx")
    sys.exit(1)

# ── 常量 ──────────────────────────────────────────────────────────────────────
SCRIPT_DIR = Path(__file__).parent
TEMPLATE_PATH = SCRIPT_DIR / "2026预算原模版.docx"
FONT_NAME = "仿宋_GB2312"   # 所有正文字体
FONT_SIZE_PT = 9            # 小五 = 9pt = 114300 EMU = w:sz val="18"

# 首行缩进：2字符（对齐官方示例实测值）
# 仿宋_GB2312 小五(9pt)：1字符 = 180 twips（9pt × 20 twips/pt）
# 2字符 = 360 twips；firstLineChars 单位为 1/100字符，2字符=200
INDENT_FIRST_LINE_TWIPS = 360   # w:ind w:firstLine="360"
INDENT_FIRST_LINE_CHARS = 200   # w:ind w:firstLineChars="200"


# ══════════════════════════════════════════════════════════════════════════════
# 一、预算分配规则
# ══════════════════════════════════════════════════════════════════════════════
def ceil_hundred(x: float) -> int:
    """向上取整到百元（确保总费用 ≥ 设定金额）"""
    return math.ceil(x / 100) * 100


def get_budget_allocation(project_type: str, total_yuan: int) -> dict:
    """
    根据项目类型和总金额，返回各科目的分配金额（元）。

    金额约束（v2 规则）：
      - 总费用 ≥ 输入金额（不能低于，可以高于）
      - 各子项向上取整到百元
      - 设备费 = 0（固定）
      - 无专家咨询费

    劳务费规则：
      - 地区基金/青年基金：1名研究生 × 500元/月 × 10月 × 4年 = 20,000元
      - 面上项目（≤40万）：1名研究生 × 500元/月 × 10月 × 4年 = 20,000元
      - 面上项目（40-50万）：1名研究生 × 750元/月 × 10月 × 4年 = 30,000元
      - 面上项目（>50万）：2名研究生 × 750元/月 × 10月 × 4年 = 60,000元
    """
    total_wan = total_yuan / 10000

    if project_type in ("地区基金", "青年基金"):
        labor_yuan = 500 * 10 * 4 * 1   # 20,000
    elif project_type == "面上项目":
        if total_wan <= 40:
            labor_yuan = 500 * 10 * 4 * 1   # 20,000
        elif total_wan <= 50:
            labor_yuan = 750 * 10 * 4 * 1   # 30,000
        else:
            labor_yuan = 750 * 10 * 4 * 2   # 60,000
    else:
        labor_yuan = 500 * 10 * 4 * 1

    business_yuan = total_yuan - labor_yuan  # 设备费=0，业务费=总额-劳务费

    return {
        "equipment_yuan": 0,
        "business_yuan": business_yuan,
        "labor_yuan": labor_yuan,
        "total_yuan": total_yuan,
        "project_type": project_type,
        "total_wan": total_wan,
    }


# ══════════════════════════════════════════════════════════════════════════════
# 二、业务费子项金额计算（向上取整，总费用 ≥ 设定金额）
# ══════════════════════════════════════════════════════════════════════════════
def calc_sub_items(alloc: dict) -> dict:
    """
    计算业务费各子项金额。

    v2 核心规则：
      - 各子项金额向上取整到百元（ceil_hundred）
      - 子项合计 ≥ 业务费总额（差额自动补入耗材项）
      - 最终总费用 = 设备费(0) + 业务费(子项合计) + 劳务费 ≥ 输入金额

    比例来源：最佳实践示例（地区基金35W / 面上项目48W）
    """
    b = alloc["business_yuan"]
    total_wan = alloc["total_wan"]

    if total_wan <= 35:
        # 地区基金35W示例比例
        ratios = dict(
            animal=0.0909, reagent=0.1724, antibody=0.1618,
            consumable=0.2394, test=0.2052, fuel=0.0,
            travel=0.0455, publish=0.0848
        )
    else:
        # 面上项目48W比例（测试化验提升至28%以容纳scRNA-seq/m7G-MeRIP-seq等高价检测）
        ratios = dict(
            animal=0.115, reagent=0.158, antibody=0.117,
            consumable=0.200, test=0.280, fuel=0.0,
            travel=0.060, publish=0.070
        )

    # 归一化
    s = sum(ratios.values())
    ratios = {k: v / s for k, v in ratios.items()}

    # 向上取整到百元（确保每项不低于按比例应得金额）
    items = {}
    for k, r in ratios.items():
        if k == "fuel":
            items[k] = 0
        else:
            items[k] = ceil_hundred(b * r)

    # 记录实际业务费（子项合计，可能略高于 alloc["business_yuan"]）
    sub_total = sum(items.values())
    items["_actual_business_yuan"] = sub_total

    return items


# ══════════════════════════════════════════════════════════════════════════════
# 三、内容模板生成（替代 LLM API 调用）
# ══════════════════════════════════════════════════════════════════════════════
CONTENT_TEMPLATES = {
    # ── 设备费说明 ──────────────────────────────────────────────────────────
    "equipment_section": (
        "设备费：0万元，本单位已配备本研究所需的流式细胞仪、激光共聚焦显微镜、"
        "透射电子显微镜、实时荧光定量PCR仪、高通量测序平台（10×Genomics）、"
        "液相色谱-质谱联用仪（LC-MS/MS）、高效液相色谱仪（HPLC）等全流程核心仪器，"
        "无需额外购置、租赁或升级改造设备。"
    ),

    # ── 实验动物（地区基金/青年基金，35W级别） ──────────────────────────────
    # POI/芍药苷研究：CTX诱导POI模型为主，辅以自然衰老及4-VIN化学诱导模型
    "animal_lines_regional": [
        "SPF级C57BL/6J雌性小鼠：80元/只×60只=0.48万元，用于CTX诱导POI模型及野生型对照；",
        "SPF级C57BL/6J雌性小鼠（自然衰老组）：80元/只×20只=0.16万元，用于自然衰老验证模型；",
        "METTL1fl/fl; Amhr2-Cre条件敲除小鼠：500元/只×10只=0.50万元，用于颗粒细胞特异性METTL1敲除遗传学验证；",
        "GDF9杂合子小鼠（GDF9+/-）：400元/只×10只=0.40万元，用于GDF9体内功能遗传学验证；",
        "动物饲养及管理费：1.46万元，含饲料、垫料、笼具消耗及SPF级动物房使用费。",
    ],

    # ── 实验动物（面上项目，48W级别） ──────────────────────────────────────
    # POI/芍药苷研究：CTX诱导POI模型为主，辅以自然衰老及4-VIN化学诱导模型
    # 遗传学验证：METTL1条件敲除小鼠、GDF9杂合子小鼠
    "animal_lines_general": [
        "SPF级C57BL/6J雌性小鼠：80元/只×80只=0.64万元，用于CTX诱导POI模型构建及芍药苷各剂量组体内验证；",
        "SPF级C57BL/6J雌性小鼠（4-VIN诱导组）：80元/只×30只=0.24万元，用于4-乙烯基环己烯二环氧化物化学诱导POI验证模型；",
        "SPF级C57BL/6J雌性小鼠（自然衰老组）：80元/只×20只=0.16万元，用于自然衰老验证性模型；",
        "METTL1fl/fl; Amhr2-Cre条件敲除小鼠：500元/只×16只=0.80万元，用于颗粒细胞特异性METTL1敲除遗传学验证；",
        "GDF9杂合子小鼠（GDF9+/-）：400元/只×16只=0.64万元，用于GDF9体内功能遗传学验证；",
        "动物饲养及管理费：2.84万元，含饲料、垫料、笼具消耗及SPF级动物房使用费。",
    ],

    # ── 分子生物学试剂（地区基金） ──────────────────────────────────────────
    # POI/铁死亡/m7G修饰研究专用试剂
    "reagent_lines_regional": [
        "TRIzol RNA提取试剂：300元/瓶×4瓶=0.12万元，用于卵巢组织及颗粒细胞总RNA提取；",
        "逆转录试剂盒（PrimeScript RT）：800元/套×3套=0.24万元，用于cDNA合成；",
        "SYBR Green qPCR预混液：1200元/套×4套=0.48万元，用于GDF9、METTL1、GPX4等靶基因定量检测；",
        "siRNA转染试剂盒（含METTL1/WDR4/eIF4G1 siRNA）：3000元/套×3套=0.90万元，用于基因敲低功能验证；",
        "慢病毒包装及转染试剂：4000元/套×2套=0.80万元，用于METTL1过表达载体稳转颗粒细胞；",
        "细胞转染试剂（Lipofectamine 3000）：2500元/套×2套=0.50万元，用于质粒及siRNA瞬时转染；",
        "双荧光素酶报告基因检测试剂盒：2000元/套×2套=0.40万元，用于GPX4 5'UTR野生型/突变型翻译效率检测；",
        "多聚核糖体分离试剂（蔗糖梯度离心）：3000元/套×2套=0.60万元，用于polysome profiling检测METTL1/GPX4 mRNA核糖体分布；",
        "Western Blot化学发光底物（ECL）：600元/套×3套=0.18万元，用于蛋白印迹检测；",
        "蛋白定量试剂盒（BCA法）：400元/套×3套=0.12万元，用于蛋白浓度测定；",
        "其他分子生物学试剂：0.15万元，含各类缓冲液、蛋白酶抑制剂、核酸染料等。",
    ],

    # ── 分子生物学试剂（面上项目） ──────────────────────────────────────────
    # POI/铁死亡/m7G修饰/GDF9-ERK-eIF4G1信号通路研究专用试剂
    "reagent_lines_general": [
        "TRIzol RNA提取试剂：300元/瓶×6瓶=0.18万元，用于卵巢组织及颗粒细胞总RNA提取；",
        "逆转录试剂盒（PrimeScript RT）：800元/套×5套=0.40万元，用于cDNA合成；",
        "SYBR Green qPCR预混液：1200元/套×6套=0.72万元，用于GDF9、METTL1、GPX4、ACSL4、PTGS2等靶基因定量检测；",
        "siRNA转染试剂盒（含METTL1/WDR4/eIF4G1 siRNA及S1108A点突变载体）：3000元/套×4套=1.20万元，用于基因敲低及点突变功能验证；",
        "慢病毒包装及转染试剂：4000元/套×2套=0.80万元，用于METTL1过表达载体稳转颗粒细胞；",
        "细胞转染试剂（Lipofectamine 3000）：2500元/套×3套=0.75万元，用于质粒及siRNA瞬时转染；",
        "双荧光素酶报告基因检测试剂盒：2000元/套×3套=0.60万元，用于GPX4 5'UTR野生型/突变型翻译效率检测；",
        "多聚核糖体分离试剂（蔗糖梯度离心）：3000元/套×3套=0.90万元，用于polysome profiling检测METTL1/GPX4 mRNA核糖体分布；",
        "ERK抑制剂U0126：1500元/支×3支=0.45万元，用于ERK通路阻断实验验证ERK对eIF4G1磷酸化的调控；",
        "重组GDF9蛋白（rhGDF9）：5000元/支×2支=1.00万元，用于体外刺激原代颗粒细胞激活ERK/eIF4G1信号通路；",
        "其他分子生物学试剂：0.11万元，含Western Blot化学发光底物（ECL）、蛋白定量试剂盒（BCA法）、各类缓冲液、蛋白酶抑制剂等。",
    ],

    # ── 抗体（地区基金） ────────────────────────────────────────────────────
    # POI/铁死亡/m7G修饰研究专用抗体
    "antibody_lines_regional": [
        "Anti-GPX4抗体：1800元/支×2支=0.36万元，用于颗粒细胞GPX4蛋白表达检测；",
        "Anti-GDF9抗体：1800元/支×2支=0.36万元，用于卵母细胞GDF9蛋白表达及分泌检测；",
        "Anti-METTL1抗体：2000元/支×2支=0.40万元，用于颗粒细胞METTL1蛋白表达及核仁定位检测；",
        "Anti-4-HNE抗体：1500元/支×2支=0.30万元，用于脂质过氧化产物4-羟基壬烯醛免疫荧光检测；",
        "Anti-p-ERK1/2（Thr202/Tyr204）抗体：2000元/支×2支=0.40万元，用于ERK磷酸化水平检测；",
        "Anti-p-eIF4G1（Ser1108）抗体：2000元/支×2支=0.40万元，用于eIF4G1磷酸化水平检测；",
        "Anti-ACSL4抗体：1500元/支×2支=0.30万元，用于铁死亡标志物ACSL4检测；",
        "Anti-β-actin抗体（内参）：800元/支×2支=0.16万元，用于Western Blot内参检测；",
        "HRP标记二抗（山羊抗兔/鼠）：600元/支×4支=0.24万元，用于Western Blot信号检测；",
        "荧光标记二抗（Alexa Fluor系列）：800元/支×4支=0.32万元，用于多色免疫荧光染色；",
        "其他靶点特异性抗体：2.10万元，含Anti-SLC7A11、Anti-FSP1、Anti-PTGS2、Anti-Tom20、Anti-ZP3、Anti-Ki-67、Anti-Fibrillarin等铁死亡及卵巢功能相关抗体。",
    ],

    # ── 抗体（面上项目） ────────────────────────────────────────────────────
    # POI/铁死亡/m7G修饰/GDF9-ERK-eIF4G1通路研究专用抗体（多色荧光验证）
    "antibody_lines_general": [
        "Anti-GPX4抗体：1800元/支×3支=0.54万元，用于颗粒细胞GPX4蛋白表达及多色荧光检测；",
        "Anti-GDF9抗体：1800元/支×3支=0.54万元，用于卵母细胞GDF9蛋白表达、分泌及ZP3共染定位；",
        "Anti-METTL1抗体：2000元/支×3支=0.60万元，用于颗粒细胞METTL1蛋白表达及Fibrillarin共染核仁转位验证；",
        "Anti-4-HNE抗体：1500元/支×3支=0.45万元，用于脂质过氧化产物4-HNE与Tom20三色共染验证线粒体富集；",
        "Anti-p-ERK1/2（Thr202/Tyr204）抗体：2000元/支×2支=0.40万元，用于ERK磷酸化时间依赖性变化检测；",
        "Anti-p-eIF4G1（Ser1108）抗体：2000元/支×2支=0.40万元，用于eIF4G1磷酸化水平检测；",
        "Anti-ACSL4抗体：1500元/支×2支=0.30万元，用于铁死亡标志物ACSL4检测；",
        "Anti-SLC7A11抗体：1500元/支×2支=0.30万元，用于铁死亡通路SLC7A11检测；",
        "Anti-β-actin抗体（内参）：800元/支×2支=0.16万元，用于Western Blot内参检测；",
        "HRP标记二抗（山羊抗兔/鼠）：600元/支×6支=0.36万元，用于Western Blot信号检测；",
        "荧光标记二抗（Alexa Fluor系列）：800元/支×6支=0.48万元，用于多色免疫荧光空间验证；",
        "其他靶点特异性抗体：0.74万元，含Anti-FSP1、Anti-PTGS2、Anti-Tom20、Anti-ZP3、Anti-Ki-67、Anti-Fibrillarin、Anti-WDR4、Anti-eIF4G1等抗体。",
    ],

    # ── 耗材（地区基金） ────────────────────────────────────────────────────
    "consumable_lines_regional": [
        "细胞培养耗材（培养瓶、培养板、离心管等）：1.20万元，用于原代颗粒细胞及卵母细胞培养；",
        "PCR及电泳耗材（PCR管、凝胶、电泳槽耗材等）：0.80万元，用于核酸检测；",
        "Western Blot耗材（PVDF膜、滤纸、转膜夹等）：0.60万元，用于蛋白印迹检测；",
        "组织切片及免疫荧光耗材（载玻片、盖玻片、HE染色试剂、抗原修复液等）：0.80万元，用于卵巢HE染色及多色免疫荧光；",
        "流式细胞术耗材（流式管、C11-BODIPY探针、Annexin V/PI试剂等）：0.80万元，用于脂质ROS及细胞死亡方式检测；",
        "透射电镜样品制备耗材（固定液、包埋剂、超薄切片刀等）：0.60万元，用于颗粒细胞线粒体超微结构观察；",
        "移液器吸头及一次性手套等通用耗材：0.80万元，用于日常实验操作；",
        "其他专用耗材：2.31万元，含m7G-MeRIP实验磁珠、蔗糖梯度离心管、ELISA板等专用耗材。",
    ],

    # ── 耗材（面上项目） ────────────────────────────────────────────────────
    "consumable_lines_general": [
        "细胞培养耗材（培养瓶、培养板、离心管等）：2.00万元，用于原代颗粒细胞、卵母细胞及共培养体系；",
        "PCR及电泳耗材（PCR管、凝胶、电泳槽耗材等）：1.20万元，用于核酸检测；",
        "Western Blot耗材（PVDF膜、滤纸、转膜夹等）：1.00万元，用于蛋白印迹检测；",
        "组织切片及免疫荧光耗材（载玻片、盖玻片、HE染色试剂、抗原修复液等）：1.20万元，用于卵巢HE染色及多色免疫荧光空间验证；",
        "流式细胞术耗材（流式管、C11-BODIPY探针、BODIPY 581/591探针、Annexin V/PI试剂等）：1.20万元，用于脂质ROS及细胞死亡方式检测；",
        "透射电镜样品制备耗材（固定液、包埋剂、超薄切片刀等）：0.80万元，用于颗粒细胞线粒体超微结构观察；",
        "移液器吸头及一次性手套等通用耗材：1.20万元，用于日常实验操作；",
        "其他专用耗材：6.30万元，含m7G-MeRIP实验磁珠、蔗糖梯度离心管、ELISA板、AAV9病毒载体制备耗材等专用耗材。",
    ],

    # ── 测试化验（地区基金） ────────────────────────────────────────────────
    # POI/铁死亡/m7G修饰研究专用检测
    "test_lines_regional": [
        "ELISA检测服务（E2、AMH、FSH、GDF9）：50元/次×20次=0.10万元，用于血清激素及GDF9浓度定量；",
        "生化试剂盒检测（MDA、GSH、GSSG、Fe2+）：800元/套×6套=0.48万元，用于铁死亡标志物定量；",
        "单细胞RNA测序（10×Genomics scRNA-seq）：800元/样本×3样本=0.24万元，用于卵巢单细胞转录组测序；",
        "m7G-MeRIP-qPCR检测服务：500元/次×3次=0.15万元，用于GPX4 mRNA m7G修饰丰度定量；",
        "LC-MS/MS脂质组学检测：1000元/样本×3样本=0.30万元，用于氧化磷脂种类鉴定；",
        "HPLC-MS含药血清成分分析：800元/次×2次=0.16万元，用于芍药苷及代谢产物鉴定；",
        "引物合成：20元/条×100条=0.20万元，用于qRT-PCR及基因克隆引物合成；",
        "质粒构建与测序验证：200元/个×5个=0.10万元，用于双荧光素酶报告载体及点突变载体构建；",
        "其他测试化验费：4.05万元，含透射电镜检测服务、病理切片HE染色、免疫组化等检测服务。",
    ],

    # ── 测试化验（面上项目） ────────────────────────────────────────────────
    # POI/铁死亡/m7G修饰/GDF9-ERK-eIF4G1通路研究专用检测
    "test_lines_general": [
        "单细胞RNA测序（10×Genomics scRNA-seq）：8000元/样本×9样本=7.20万元，用于野生型/模型/芍药苷高剂量组卵巢单细胞转录组测序；",
        "m7G-MeRIP-seq全转录组测序：15000元/样本×1样本=1.50万元，用于全转录组差异m7G修饰图谱鉴定；",
        "m7G-MeRIP-qPCR检测服务：5000元/次×2次=1.00万元，用于GPX4 mRNA m7G修饰丰度定量；",
        "LC-MS/MS脂质组学检测：10000元/样本×1样本=1.00万元，用于氧化磷脂种类鉴定；",
        "HPLC-MS含药血清成分分析：8000元/次×1次=0.80万元，用于芍药苷及代谢产物鉴定；",
        "生化试剂盒检测（MDA、GSH、GSSG、GSH/GSSG比值、Fe2+）：800元/套×4套=0.32万元，用于铁死亡标志物定量；",
        "ELISA检测服务（E2、AMH、FSH、GDF9）：500元/次×6次=0.30万元，用于血清激素及GDF9浓度定量；",
        "引物合成：20元/条×100条=0.20万元，用于qRT-PCR及基因克隆引物合成；",
        "质粒构建与测序验证：2000元/个×1个=0.20万元，用于双荧光素酶报告载体及点突变载体构建；",
        "其他测试化验费：0.08万元，含透射电镜检测服务、病理切片HE染色等服务。",
    ],

    # ── 燃料动力 ────────────────────────────────────────────────────────────
    "fuel_description": (
        "本项目实验研究的水电、仪器设备能耗等均纳入单位日常运营成本，无需单独计量支付。"
    ),

    # ── 差旅会议（地区基金） ────────────────────────────────────────────────
    "travel_description_regional": (
        "用于项目组成员参加生殖医学、卵巢功能与衰老、中药药理学、铁死亡与氧化应激等相关的国内学术会议，"
        "含会议注册费、往返交通费、住宿费等。"
    ),

    # ── 差旅会议（面上项目） ────────────────────────────────────────────────
    "travel_description_general": (
        "用于项目组成员参加生殖医学、卵巢功能与衰老、中药药理学、铁死亡与氧化应激、"
        "表观转录组学（m7G修饰）等相关的国内外学术会议，含会议注册费、往返交通费、住宿费等。"
    ),
}


def generate_content(research_content: str, alloc: dict, sub_items: dict) -> dict:
    """
    根据研究内容和金额分配，生成预算说明书的所有文字内容。

    v2.1 实现：使用内置模板库，无需外部 API。
    """
    project_type = alloc["project_type"]
    total_wan = alloc["total_wan"]
    actual_business = sub_items["_actual_business_yuan"]
    actual_total = actual_business + alloc["labor_yuan"]

    # 选择模板（按项目类型/金额）
    is_regional = project_type in ("地区基金", "青年基金") or total_wan <= 35

    # ── 引言句 ──
    actual_wan = actual_total / 10000
    if actual_wan == int(actual_wan):
        actual_wan_str = str(int(actual_wan))
    else:
        actual_wan_str = f"{actual_wan:.2f}".rstrip('0').rstrip('.')
    intro_sentence = f"本课题申请国家自然科学基金资助{actual_wan_str}万元，各项支出预算如下："

    # ── 设备费 ──
    equipment_section = CONTENT_TEMPLATES["equipment_section"]

    # ── 业务费各子项内容 ──
    animal_lines_raw = (
        CONTENT_TEMPLATES["animal_lines_regional"] if is_regional
        else CONTENT_TEMPLATES["animal_lines_general"]
    )
    reagent_lines_raw = (
        CONTENT_TEMPLATES["reagent_lines_regional"] if is_regional
        else CONTENT_TEMPLATES["reagent_lines_general"]
    )
    antibody_lines_raw = (
        CONTENT_TEMPLATES["antibody_lines_regional"] if is_regional
        else CONTENT_TEMPLATES["antibody_lines_general"]
    )
    consumable_lines_raw = (
        CONTENT_TEMPLATES["consumable_lines_regional"] if is_regional
        else CONTENT_TEMPLATES["consumable_lines_general"]
    )
    test_lines_raw = (
        CONTENT_TEMPLATES["test_lines_regional"] if is_regional
        else CONTENT_TEMPLATES["test_lines_general"]
    )

    def adjust_last_line(lines: list, target_yuan: int) -> list:
        """
        调整明细行列表，使行内金额之和 = target_yuan。
        策略：保持前 N-1 行不变，修改最后一行的金额。
        """
        lines = list(lines)
        if not lines:
            return lines

        prefix_total = 0
        for line in lines[:-1]:
            matches = re.findall(r'(\d+\.?\d*)\s*万元', line)
            if matches:
                prefix_total += round(float(matches[-1]) * 10000)

        last_yuan = target_yuan - prefix_total
        if last_yuan <= 0:
            last_yuan = 100

        last_wan = last_yuan / 10000
        if last_wan == int(last_wan):
            last_wan_str = str(int(last_wan))
        else:
            last_wan_str = f"{last_wan:.2f}".rstrip('0').rstrip('.')

        last_line = lines[-1]
        parts = re.split(r'(\d+\.?\d*\s*万元)', last_line)
        for i in range(len(parts) - 1, -1, -1):
            if re.match(r'\d+\.?\d*\s*万元', parts[i]):
                parts[i] = f"{last_wan_str}万元"
                break
        lines[-1] = "".join(parts)
        return lines

    animal_lines = adjust_last_line(animal_lines_raw, sub_items["animal"])
    reagent_lines = adjust_last_line(reagent_lines_raw, sub_items["reagent"])
    antibody_lines = adjust_last_line(antibody_lines_raw, sub_items["antibody"])
    consumable_lines = adjust_last_line(consumable_lines_raw, sub_items["consumable"])
    test_lines = adjust_last_line(test_lines_raw, sub_items["test"])

    # ── 差旅会议 ──
    travel_description = (
        CONTENT_TEMPLATES["travel_description_regional"] if is_regional
        else CONTENT_TEMPLATES["travel_description_general"]
    )

    # ── 出版费 ──
    publish_yuan = sub_items["publish"]
    publish_wan_str = yuan_to_wan_str(publish_yuan)
    publish_description = (
        f"SCI/中文核心论文发表费用：{publish_wan_str}万元"
        "（含文章版面费、查重费、图文处理费等）。"
    )

    # ── 劳务费 ──
    labor_yuan = alloc["labor_yuan"]
    if project_type in ("地区基金", "青年基金"):
        labor_monthly, labor_months, labor_years, labor_count = 500, 10, 4, 1
        labor_student_task = "原代颗粒细胞分离培养、卵母细胞-颗粒细胞共培养、POI动物模型构建与给药、铁死亡标志物检测、数据整理与分析"
    elif project_type == "面上项目":
        if total_wan <= 40:
            labor_monthly, labor_months, labor_years, labor_count = 500, 10, 4, 1
        else:
            labor_monthly, labor_months, labor_years, labor_count = 750, 10, 4, 1
        labor_student_task = "原代颗粒细胞分离培养、卵母细胞-颗粒细胞共培养、POI动物模型构建与芍药苷给药、铁死亡标志物检测、单细胞测序数据分析、m7G-MeRIP实验操作及论文撰写"
    else:
        labor_monthly, labor_months, labor_years, labor_count = 500, 10, 4, 1
        labor_student_task = "原代颗粒细胞分离培养、卵母细胞-颗粒细胞共培养、POI动物模型构建与给药、铁死亡标志物检测、数据整理与分析"

    # ── 组装数据字典 ──
    data = {
        "intro_sentence": intro_sentence,
        "equipment_section": equipment_section,
        "business_total_wan": actual_business / 10000,
        "business_items": {
            "animal":      {"total_yuan": sub_items["animal"],      "lines": animal_lines},
            "reagent":     {"total_yuan": sub_items["reagent"],     "lines": reagent_lines},
            "antibody":    {"total_yuan": sub_items["antibody"],    "lines": antibody_lines},
            "consumable":  {"total_yuan": sub_items["consumable"],  "lines": consumable_lines},
            "test":        {"total_yuan": sub_items["test"],        "lines": test_lines},
            "fuel":        {"total_yuan": 0, "description": CONTENT_TEMPLATES["fuel_description"]},
            "travel":      {"total_yuan": sub_items["travel"],      "description": travel_description},
            "publish":     {"total_yuan": sub_items["publish"],     "description": publish_description},
        },
        "labor_yuan": labor_yuan,
        "labor_monthly_rate": labor_monthly,
        "labor_months": labor_months,
        "labor_years": labor_years,
        "labor_count": labor_count,
        "labor_student_task": labor_student_task,
        "_alloc": alloc,
        "_actual_total_yuan": actual_total,
        "_actual_business_yuan": actual_business,
    }
    return data


# ══════════════════════════════════════════════════════════════════════════════
# 四、验证（金额核对）
# ══════════════════════════════════════════════════════════════════════════════
def validate_data(data: dict) -> dict:
    """验证预算数据的金额一致性。"""
    items = data["business_items"]
    alloc = data["_alloc"]
    sub_keys = ["animal", "reagent", "antibody", "consumable", "test",
                "fuel", "travel", "publish"]

    sub_total = sum(items[k]["total_yuan"] for k in sub_keys)
    actual_total = sub_total + alloc["labor_yuan"]

    data["_validated_business_total"] = sub_total
    data["_validated_total"] = actual_total
    return data


# ══════════════════════════════════════════════════════════════════════════════
# 五、DOCX 写入（精确复现官方示例字体与 bold 属性）
# ══════════════════════════════════════════════════════════════════════════════
def yuan_to_wan_str(yuan: int) -> str:
    """将元转换为万元字符串，去掉多余的0"""
    wan = yuan / 10000
    if wan == int(wan):
        return str(int(wan))
    else:
        return f"{wan:.2f}".rstrip('0').rstrip('.')


def _make_ppr(align=None) -> OxmlElement:
    """
    创建 <w:pPr> 元素，为段落设置首行缩进2字符（对齐官方示例）。

    首行缩进规则（v2.3，对齐官方示例实测值）：
      - firstLine=360 twips（2字符 × 180 twips/字符）
      - firstLineChars=200（单位：1/100字符，200=2字符）
      - 仿宋_GB2312 小五(9pt)：1字符 = 9pt × 20 twips/pt = 180 twips
    同时设置行距（spacing）对齐官方示例：
      - line=240, lineRule=auto（单倍行距）
    """
    ppr = OxmlElement('w:pPr')

    # 对齐方式（可选）
    if align is not None:
        jc = OxmlElement('w:jc')
        align_map = {
            WD_ALIGN_PARAGRAPH.LEFT: 'left',
            WD_ALIGN_PARAGRAPH.CENTER: 'center',
            WD_ALIGN_PARAGRAPH.RIGHT: 'right',
            WD_ALIGN_PARAGRAPH.JUSTIFY: 'both',
        }
        jc.set(qn('w:val'), align_map.get(align, 'left'))
        ppr.append(jc)

    # 行距：单倍行距（对齐官方示例）
    spacing = OxmlElement('w:spacing')
    spacing.set(qn('w:line'), '240')
    spacing.set(qn('w:lineRule'), 'auto')
    ppr.append(spacing)

    # 首行缩进：4字符
    ind = OxmlElement('w:ind')
    ind.set(qn('w:firstLine'), str(INDENT_FIRST_LINE_TWIPS))
    ind.set(qn('w:firstLineChars'), str(INDENT_FIRST_LINE_CHARS))
    ppr.append(ind)

    return ppr


def _make_rpr(bold_mode: str) -> OxmlElement:
    """
    创建 <w:rPr> 元素，精确复现官方示例的字体与 bold 属性。

    bold_mode 取值：
      "bold"       → <w:b/><w:bCs/>          （大标题：1.科学基金... / 请按照... / 2. / 3.）
      "not_bold"   → <w:b w:val="0"/><w:bCs w:val="0"/>  （所有新填写内容）
      "inherit"    → 无 <w:b> 元素            （模板固定说明括号文字、"无"）
    """
    rpr = OxmlElement('w:rPr')

    # 字体：仿宋_GB2312
    rfonts = OxmlElement('w:rFonts')
    rfonts.set(qn('w:hint'), 'eastAsia')
    rfonts.set(qn('w:ascii'), FONT_NAME)
    rfonts.set(qn('w:eastAsia'), FONT_NAME)
    rfonts.set(qn('w:cs'), FONT_NAME)
    rpr.append(rfonts)

    # bold
    if bold_mode == "bold":
        b = OxmlElement('w:b')
        rpr.append(b)
        bcs = OxmlElement('w:bCs')
        rpr.append(bcs)
    elif bold_mode == "not_bold":
        b = OxmlElement('w:b')
        b.set(qn('w:val'), '0')
        rpr.append(b)
        bcs = OxmlElement('w:bCs')
        bcs.set(qn('w:val'), '0')
        rpr.append(bcs)
    # "inherit" → 不添加 <w:b>

    # 字号：小五 = 9pt = w:sz val="18"（半点数）
    sz = OxmlElement('w:sz')
    sz.set(qn('w:val'), '18')
    rpr.append(sz)
    szcs = OxmlElement('w:szCs')
    szcs.set(qn('w:val'), '18')
    rpr.append(szcs)

    return rpr


def _add_para(cell, text: str, bold_mode: str = "not_bold",
              align=None) -> None:
    """
    向单元格追加一个段落，设置首行缩进2字符、精确字体和 bold 属性。

    bold_mode:
      "bold"     → 加粗（大标题）
      "not_bold" → 明确不加粗（所有新填写内容）
      "inherit"  → 继承（模板固定说明文字）

    首行缩进（v2.3，对齐官方示例）：
      所有段落统一设置 firstLine=360twips / firstLineChars=200（2字符）
      通过直接替换 <w:pPr> XML 元素实现，确保可靠写入
    """
    para = cell.add_paragraph()

    # ── 设置段落属性（pPr）：首行缩进4字符 + 行距 ──
    p_elem = para._p
    # 移除已有 pPr（如有）
    existing_ppr = p_elem.find(qn('w:pPr'))
    if existing_ppr is not None:
        p_elem.remove(existing_ppr)
    # 插入精确 pPr（必须在所有 <w:r> 之前）
    ppr = _make_ppr(align=align)
    p_elem.insert(0, ppr)

    run = para.add_run(text)

    # ── 设置字符属性（rPr）：字体 + bold ──
    r_elem = run._r
    existing_rpr = r_elem.find(qn('w:rPr'))
    if existing_rpr is not None:
        r_elem.remove(existing_rpr)
    rpr = _make_rpr(bold_mode)
    r_elem.insert(0, rpr)


def write_docx(data: dict, output_path: str):
    """基于模板写入预算说明书DOCX（字体与 bold 属性精确对齐官方示例）"""
    doc = Document(str(TEMPLATE_PATH))
    alloc = data["_alloc"]
    items = data["business_items"]

    table = doc.tables[0]
    cell = table.rows[1].cells[0]

    # ── 保留第一个段落（模板原有"1.科学基金资助项目直接费用"），删除其余 ──
    ref_para = cell.paragraphs[0]
    for para in cell.paragraphs[1:]:
        p = para._element
        p.getparent().remove(p)

    # 重写第一个段落（大标题，bold=True，首行缩进4字符）
    for run in ref_para.runs:
        run._r.getparent().remove(run._r)

    # 替换 pPr（首行缩进4字符 + jc=left）
    p_elem = ref_para._p
    existing_ppr = p_elem.find(qn('w:pPr'))
    if existing_ppr is not None:
        p_elem.remove(existing_ppr)
    p_elem.insert(0, _make_ppr(align=WD_ALIGN_PARAGRAPH.LEFT))

    run0 = ref_para.add_run("1.科学基金资助项目直接费用")
    r_elem = run0._r
    existing_rpr = r_elem.find(qn('w:rPr'))
    if existing_rpr is not None:
        r_elem.remove(existing_rpr)
    r_elem.insert(0, _make_rpr("bold"))

    # ── 固定说明行（bold=True） ──
    _add_para(cell,
              "请按照《国家自然科学基金项目申请书预算编制说明》等有关要求，按照政策相符性、目标相关性和经济合理性原则，"
              "实事求是编制项目预算。填报时，每个科目应结合科研任务按支出用途进行基本测算说明。",
              bold_mode="bold")

    # ── 空行 ──
    _add_para(cell, "", bold_mode="not_bold")

    # ── 引言句（bold=False，即 not_bold） ──
    _add_para(cell, data["intro_sentence"], bold_mode="not_bold")

    # ── 1.1 设备费标题（bold=None，即 inherit） ──
    _add_para(cell,
              "1.1设备费（是指在项目实施过程中购置或试制专用仪器设备，对现有仪器设备进行升级改造，以及租赁外单位仪器设备而发生的费用。"
              "计算类仪器设备和软件工具可在设备费科目列支。填报时，应按照设备购置费、试制改造费和租赁使用费的分类，提供设备支出的必要性及基本测算说明。"
              "单价大于50万元（含50万元）的设备需补充说明设备的主要性能指标、主要技术参数等内容。）",
              bold_mode="inherit")

    # ── 设备费内容（bold=False） ──
    _add_para(cell, data["equipment_section"], bold_mode="not_bold",
              align=WD_ALIGN_PARAGRAPH.LEFT)

    # ── 1.2 业务费标题（bold=None，即 inherit） ──
    _add_para(cell,
              "1.2业务费（是指项目实施过程中消耗的各种材料、辅助材料等低值易耗品的采购、运输、装卸、整理等费用，"
              "发生的测试化验加工、燃料动力、出版/文献/信息传播/知识产权事务、会议/差旅/国际合作交流等费用，以及其他相关支出。"
              "填报时，应按照支出大类进行基本测算说明。）",
              bold_mode="inherit")

    actual_business = data["_actual_business_yuan"]
    business_wan_str = yuan_to_wan_str(actual_business)
    _add_para(cell, f"业务费：{business_wan_str}万元", bold_mode="not_bold")

    # （1）实验动物
    animal_wan = yuan_to_wan_str(items["animal"]["total_yuan"])
    _add_para(cell, f"（1）实验动物及相关专用耗材：{animal_wan}万元", bold_mode="not_bold")
    for line in items["animal"]["lines"]:
        _add_para(cell, line, bold_mode="not_bold")

    # （2）分子试剂
    reagent_wan = yuan_to_wan_str(items["reagent"]["total_yuan"])
    _add_para(cell, f"（2）分子生物学与实验专用试剂：{reagent_wan}万元", bold_mode="not_bold")
    for line in items["reagent"]["lines"]:
        _add_para(cell, line, bold_mode="not_bold")

    # （3）抗体
    antibody_wan = yuan_to_wan_str(items["antibody"]["total_yuan"])
    _add_para(cell, f"（3）抗体：{antibody_wan}万元", bold_mode="not_bold")
    for line in items["antibody"]["lines"]:
        _add_para(cell, line, bold_mode="not_bold")

    # （4）耗材
    consumable_wan = yuan_to_wan_str(items["consumable"]["total_yuan"])
    _add_para(cell, f"（4）实验通用与专用耗材：{consumable_wan}万元", bold_mode="not_bold")
    for line in items["consumable"]["lines"]:
        _add_para(cell, line, bold_mode="not_bold")

    # （5）测试化验
    test_wan = yuan_to_wan_str(items["test"]["total_yuan"])
    _add_para(cell, f"（5）测试化验加工费：{test_wan}万元", bold_mode="not_bold")
    for line in items["test"]["lines"]:
        _add_para(cell, line, bold_mode="not_bold")

    # （6）燃料动力
    _add_para(cell, "（6）燃料动力费：0万元", bold_mode="not_bold")
    _add_para(cell, items["fuel"]["description"], bold_mode="not_bold")

    # （7）差旅会议
    travel_wan = yuan_to_wan_str(items["travel"]["total_yuan"])
    _add_para(cell, f"（7）差旅/会议/国际合作与交流费：{travel_wan}万元", bold_mode="not_bold")
    _add_para(cell, items["travel"]["description"], bold_mode="not_bold")

    # （8）出版费
    publish_wan = yuan_to_wan_str(items["publish"]["total_yuan"])
    _add_para(cell, f"（8）出版/文献/信息传播/知识产权事务费：{publish_wan}万元；",
              bold_mode="not_bold")
    _add_para(cell, items["publish"]["description"], bold_mode="not_bold")

    # ── 1.3 劳务费标题（bold=None，即 inherit） ──
    _add_para(cell,
              "1.3劳务费（是指在项目实施过程中支付给参与项目研究的研究生、博士后、访问学者以及项目聘用的研究人员、"
              "科研辅助人员等的劳务性费用，以及支付给临时聘请的咨询专家的费用等。填报时，应综合考量劳务费支出对象所承担研究任务的必要性、"
              "投入本项目的工作时长、费用标准的合理性等因素，按照人员类别进行基本测算说明。专家咨询费应按照国家有关规定执行。）",
              bold_mode="inherit")

    labor_wan_str = yuan_to_wan_str(data["labor_yuan"])
    _add_para(cell, f"劳务费：{labor_wan_str}万元", bold_mode="not_bold",
              align=WD_ALIGN_PARAGRAPH.LEFT)

    lr = data["labor_monthly_rate"]
    lm = data["labor_months"]
    ly = data["labor_years"]
    lc = data["labor_count"]
    lw = yuan_to_wan_str(data["labor_yuan"])
    student_task = data.get("labor_student_task", "实验操作、样本处理、数据整理与分析等核心工作")

    if alloc["project_type"] in ("地区基金", "青年基金"):
        labor_line = (
            f"支付{lc}名硕士研究生助研津贴：{lr}元/月×{lm}月×{ly}年×{lc}人={lw}万元。"
            f"该研究生全程负责{student_task}，承担实验操作、样本处理、数据整理与分析等核心工作。"
        )
    else:
        labor_line = (
            f"支付{lc}名硕士研究生助研津贴：{lr}元/月×{lm}月×{ly}年×{lc}人={lw}万元，"
            f"该研究生负责{student_task}等工作。"
        )
    _add_para(cell, labor_line, bold_mode="not_bold", align=WD_ALIGN_PARAGRAPH.LEFT)

    # ── 2. 合作研究转拨资金（bold=True） ──
    _add_para(cell, "2.直接费用中合作研究转拨资金", bold_mode="bold",
              align=WD_ALIGN_PARAGRAPH.LEFT)
    _add_para(cell,
              "需对合作研究单位承担的研究任务做必要说明。直接费用转拨资金需经项目申请人与参与者协商一致，"
              "并按设备费、业务费、劳务费三个科目做预算说明。如存在多个合作研究单位，请分单位逐一说明。",
              bold_mode="inherit")
    _add_para(cell, "无", bold_mode="inherit")

    # ── 3. 其他来源资金（bold=True） ──
    _add_para(cell, "3.其他来源资金", bold_mode="bold",
              align=WD_ALIGN_PARAGRAPH.LEFT)
    _add_para(cell, "对其他来源资金的资金来源、资金具体开支用途做简要说明。",
              bold_mode="inherit")
    _add_para(cell, "无", bold_mode="inherit")

    doc.save(output_path)
    print(f"[OK] 预算说明书已保存至: {output_path}")


# ══════════════════════════════════════════════════════════════════════════════
# 六、Excel 核算表导出
# ══════════════════════════════════════════════════════════════════════════════
def build_excel(data: dict, alloc: dict, output_path: str):
    """
    导出 Excel 核算表，供人工核对。

    结构：
      - Sheet "汇总"：各子项合计 + 劳务费 + 总费用
      - Sheet "实验动物"、"分子试剂"、"抗体"、"耗材"、"测试化验"：
        每行含 描述 / 单价(元) / 数量 / 小计(元) / 小计(万元)，
        末行为合计行（含 Excel SUM 公式）
    """
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
    except ImportError:
        import subprocess, sys
        subprocess.run([sys.executable, "-m", "pip", "install", "openpyxl", "-q"], check=True)
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter

    import re

    wb = openpyxl.Workbook()

    # ── 样式定义 ──────────────────────────────────────────────────────────────
    hdr_font   = Font(name="微软雅黑", bold=True, size=10)
    hdr_fill   = PatternFill("solid", fgColor="4472C4")
    hdr_font_w = Font(name="微软雅黑", bold=True, size=10, color="FFFFFF")
    sub_fill   = PatternFill("solid", fgColor="D9E1F2")
    sum_fill   = PatternFill("solid", fgColor="FFF2CC")
    sum_font   = Font(name="微软雅黑", bold=True, size=10)
    body_font  = Font(name="微软雅黑", size=10)
    center     = Alignment(horizontal="center", vertical="center", wrap_text=True)
    left       = Alignment(horizontal="left",   vertical="center", wrap_text=True)
    right      = Alignment(horizontal="right",  vertical="center")

    thin = Side(style="thin", color="BFBFBF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    def style_cell(cell, font=None, fill=None, align=None, num_fmt=None):
        if font:  cell.font   = font
        if fill:  cell.fill   = fill
        if align: cell.alignment = align
        cell.border = border
        if num_fmt: cell.number_format = num_fmt

    # ── 解析明细行：提取 单价/数量/小计 ──────────────────────────────────────
    # 格式1: "XXX：单价元/单位×数量单位=X.XX万元，用途"
    pat_item = re.compile(
        r'^(.+?)：(\d+(?:\.\d+)?)\s*元/\S+×(\d+(?:\.\d+)?)\S+=(\d+(?:\.\d+)?)\s*万元'
    )
    # 格式2: 劳务费 "750元/月×10月×4年×1人=3万元"
    pat_labor = re.compile(
        r'(\d+)\s*元/月×(\d+)月×(\d+)年×(\d+)人=(\d+(?:\.\d+)?)\s*万元'
    )
    # 格式3: 仅含万元金额（无计算式，如"其他XXX：X.XX万元"）
    pat_other = re.compile(r'^(.+?)：(\d+(?:\.\d+)?)\s*万元')

    def parse_line(line):
        """返回 (描述, 单价元, 数量, 小计元) 或 None"""
        m = pat_item.match(line)
        if m:
            desc  = m.group(1).strip()
            price = float(m.group(2))
            qty   = float(m.group(3))
            total = price * qty
            return desc, price, qty, total
        m2 = pat_other.match(line)
        if m2:
            desc  = m2.group(1).strip()
            total = float(m2.group(2)) * 10000
            return desc, None, None, total
        return None

    # ── 子项 Sheet ────────────────────────────────────────────────────────────
    items = data["business_items"]
    sheet_defs = [
        ("实验动物",  "animal"),
        ("分子试剂",  "reagent"),
        ("抗体",      "antibody"),
        ("耗材",      "consumable"),
        ("测试化验",  "test"),
    ]

    for sheet_name, key in sheet_defs:
        ws = wb.create_sheet(sheet_name)
        ws.column_dimensions["A"].width = 52
        ws.column_dimensions["B"].width = 12
        ws.column_dimensions["C"].width = 10
        ws.column_dimensions["D"].width = 14
        ws.column_dimensions["E"].width = 14

        # 标题行
        headers = ["项目描述", "单价（元）", "数量", "小计（元）", "小计（万元）"]
        for col, h in enumerate(headers, 1):
            c = ws.cell(row=1, column=col, value=h)
            c.font = hdr_font_w; c.fill = hdr_fill
            c.alignment = center; c.border = border

        # 数据行
        lines = items[key].get("lines", [])
        data_rows = []
        for line in lines:
            parsed = parse_line(line)
            if parsed:
                desc, price, qty, total = parsed
                data_rows.append((desc, price, qty, total))

        first_data_row = 2
        for r_idx, (desc, price, qty, total) in enumerate(data_rows, first_data_row):
            ws.cell(row=r_idx, column=1, value=desc).alignment = left
            ws.cell(row=r_idx, column=1).font = body_font
            ws.cell(row=r_idx, column=1).border = border

            if price is not None:
                pc = ws.cell(row=r_idx, column=2, value=price)
                pc.number_format = '#,##0.00'; pc.alignment = right
                pc.font = body_font; pc.border = border

                qc = ws.cell(row=r_idx, column=3, value=qty)
                qc.alignment = center; qc.font = body_font; qc.border = border

                # 小计（元）用公式 =B*C
                col_b = get_column_letter(2); col_c = get_column_letter(3)
                tc = ws.cell(row=r_idx, column=4,
                             value=f"={col_b}{r_idx}*{col_c}{r_idx}")
                tc.number_format = '#,##0.00'; tc.alignment = right
                tc.font = body_font; tc.border = border
            else:
                # 无计算式行：直接填小计
                for col in [2, 3]:
                    ec = ws.cell(row=r_idx, column=col, value="—")
                    ec.alignment = center; ec.font = body_font; ec.border = border
                tc = ws.cell(row=r_idx, column=4, value=total)
                tc.number_format = '#,##0.00'; tc.alignment = right
                tc.font = body_font; tc.border = border

            # 小计（万元）= D/10000
            col_d = get_column_letter(4)
            wc = ws.cell(row=r_idx, column=5,
                         value=f"={col_d}{r_idx}/10000")
            wc.number_format = '0.0000'; wc.alignment = right
            wc.font = body_font; wc.border = border

        # 合计行
        sum_row = first_data_row + len(data_rows)
        ws.cell(row=sum_row, column=1, value="合　计").font = sum_font
        ws.cell(row=sum_row, column=1).fill = sum_fill
        ws.cell(row=sum_row, column=1).alignment = center
        ws.cell(row=sum_row, column=1).border = border
        for col in [2, 3]:
            ec = ws.cell(row=sum_row, column=col, value="")
            ec.fill = sum_fill; ec.border = border

        col_d = get_column_letter(4)
        sum_d = ws.cell(row=sum_row, column=4,
                        value=f"=SUM({col_d}{first_data_row}:{col_d}{sum_row-1})")
        sum_d.number_format = '#,##0.00'; sum_d.alignment = right
        sum_d.font = sum_font; sum_d.fill = sum_fill; sum_d.border = border

        col_e = get_column_letter(5)
        sum_e = ws.cell(row=sum_row, column=5,
                        value=f"=SUM({col_e}{first_data_row}:{col_e}{sum_row-1})")
        sum_e.number_format = '0.0000'; sum_e.alignment = right
        sum_e.font = sum_font; sum_e.fill = sum_fill; sum_e.border = border

        # 冻结首行
        ws.freeze_panes = "A2"

    # ── 汇总 Sheet ────────────────────────────────────────────────────────────
    ws_sum = wb.create_sheet("汇总", 0)
    ws_sum.column_dimensions["A"].width = 30
    ws_sum.column_dimensions["B"].width = 16
    ws_sum.column_dimensions["C"].width = 16

    # 标题
    ws_sum.merge_cells("A1:C1")
    title_cell = ws_sum["A1"]
    title_cell.value = f"NSFC预算核算表 — {alloc['project_type']} {alloc['total_wan']:.0f}万元"
    title_cell.font = Font(name="微软雅黑", bold=True, size=12)
    title_cell.alignment = Alignment(horizontal="center", vertical="center")
    title_cell.fill = PatternFill("solid", fgColor="1F3864")
    title_cell.font = Font(name="微软雅黑", bold=True, size=12, color="FFFFFF")
    ws_sum.row_dimensions[1].height = 28

    # 列标题
    for col, h in enumerate(["科目", "金额（元）", "金额（万元）"], 1):
        c = ws_sum.cell(row=2, column=col, value=h)
        c.font = hdr_font_w; c.fill = hdr_fill
        c.alignment = center; c.border = border

    sub_labels = [
        ("设备费",          0),
        ("（1）实验动物",   items["animal"]["total_yuan"]),
        ("（2）分子试剂",   items["reagent"]["total_yuan"]),
        ("（3）抗体",       items["antibody"]["total_yuan"]),
        ("（4）耗材",       items["consumable"]["total_yuan"]),
        ("（5）测试化验",   items["test"]["total_yuan"]),
        ("（6）燃料动力",   0),
        ("（7）差旅会议",   items["travel"]["total_yuan"]),
        ("（8）出版费",     items["publish"]["total_yuan"]),
        ("业务费小计",      data["_actual_business_yuan"]),
        ("劳务费",          alloc["labor_yuan"]),
        ("总费用",          data["_validated_total"]),
    ]

    for r_idx, (label, yuan) in enumerate(sub_labels, 3):
        is_total = label in ("业务费小计", "总费用")
        is_sub   = label.startswith("（")

        c1 = ws_sum.cell(row=r_idx, column=1, value=label)
        c2 = ws_sum.cell(row=r_idx, column=2, value=yuan)
        c3 = ws_sum.cell(row=r_idx, column=3, value=yuan / 10000)

        for c in [c1, c2, c3]:
            c.border = border
            if is_total:
                c.font = sum_font; c.fill = sum_fill
            elif is_sub:
                c.font = body_font; c.fill = sub_fill
            else:
                c.font = body_font

        c1.alignment = left
        c2.alignment = right; c2.number_format = '#,##0'
        c3.alignment = right; c3.number_format = '0.00'

    # 备注行
    note_row = 3 + len(sub_labels) + 1
    ws_sum.merge_cells(f"A{note_row}:C{note_row}")
    note = ws_sum.cell(row=note_row, column=1,
                       value=f"设定金额：{alloc['total_yuan']:,}元  |  "
                             f"实际总费用：{data['_validated_total']:,}元  |  "
                             f"{'✓ 实际 ≥ 设定' if data['_validated_total'] >= alloc['total_yuan'] else '✗ 实际 < 设定'}")
    note.font = Font(name="微软雅黑", size=10,
                     color="375623" if data['_validated_total'] >= alloc['total_yuan'] else "C00000")
    note.alignment = Alignment(horizontal="left", vertical="center")

    wb.save(output_path)
    print(f"[OK] Excel 核算表已保存至: {output_path}")


# ══════════════════════════════════════════════════════════════════════════════
# 七、双重验证
# ══════════════════════════════════════════════════════════════════════════════
def dual_verify(data: dict, alloc: dict, docx_path: str) -> bool:
    """
    双重验证：
      方法A（正向求和）：从 data 字典直接累加各明细行金额，与子项标题金额比对
      方法B（逆向解析）：从生成的 DOCX 段落文本提取计算式，逐行核对

    返回 True 表示全部通过，False 表示有错误。
    """
    import re
    from docx import Document

    print("\n" + "=" * 62)
    print("双重验证报告")
    print("=" * 62)

    all_ok = True

    # ── 方法A：正向求和 ────────────────────────────────────────────────────
    print("\n[方法A] 正向求和：data 字典明细行金额 vs 子项标题金额")
    print("-" * 62)

    pat_wan = re.compile(r'(\d+(?:\.\d+)?)\s*万元')

    def sum_lines_wan(lines):
        """累加明细行中所有万元数值（取每行最后一个）"""
        total = 0.0
        for line in lines:
            matches = pat_wan.findall(line)
            if matches:
                total += float(matches[-1])
        return round(total, 4)

    items = data["business_items"]
    # 有明细行的子项：逐行累加验证
    check_keys_lines = ["animal", "reagent", "antibody", "consumable", "test"]
    key_names = {
        "animal": "实验动物", "reagent": "分子试剂",
        "antibody": "抗体", "consumable": "耗材", "test": "测试化验",
        "travel": "差旅会议", "publish": "出版费",
    }

    for key in check_keys_lines:
        lines = items[key].get("lines", [])
        target_yuan = items[key]["total_yuan"]
        target_wan  = round(target_yuan / 10000, 4)
        line_sum    = sum_lines_wan(lines)
        diff        = round(line_sum - target_wan, 4)
        ok = abs(diff) < 0.01   # 允许0.01万元（100元）误差（取整导致）
        status = "✓" if ok else f"✗ 差额={diff:.4f}万"
        print(f"  {key_names[key]:<8}: 明细求和={line_sum:.4f}万  目标={target_wan:.4f}万  {status}")
        if not ok:
            all_ok = False

    # 无明细行的子项（差旅/出版）：直接核对 total_yuan 与 calc_sub_items 分配值一致
    # 这两项只有描述文字，无"单价×数量"计算式，但仍需验证金额已正确写入 data 字典
    for key in ["travel", "publish"]:
        target_yuan = items[key]["total_yuan"]
        target_wan  = round(target_yuan / 10000, 4)
        # 从描述文字中提取万元值（description 或 lines 末尾）
        desc = items[key].get("description", "")
        wan_matches = pat_wan.findall(desc)
        if wan_matches:
            desc_wan = float(wan_matches[-1])
            ok = abs(desc_wan - target_wan) < 0.01
            status = "✓" if ok else f"✗ 描述={desc_wan:.4f}万 vs 目标={target_wan:.4f}万"
        else:
            # 描述中无万元值（如差旅只有文字说明），直接确认 total_yuan > 0
            ok = target_yuan > 0
            status = "✓ (金额>0，描述无计算式)" if ok else "✗ 金额为0"
        print(f"  {key_names[key]:<8}: 目标={target_wan:.4f}万  {status}")
        if not ok:
            all_ok = False

    # ── 方法B：逆向解析 DOCX ──────────────────────────────────────────────
    print(f"\n[方法B] 逆向解析：DOCX 段落计算式逐行核对")
    print("-" * 62)

    # 精确匹配 "单价元/单位×数量单位=X.XX万元"
    pat_simple = re.compile(
        r'(\d+(?:\.\d+)?)\s*元/\S+×(\d+(?:\.\d+)?)\S+=(\d+(?:\.\d+)?)\s*万元'
    )
    # 精确匹配劳务费 "X元/月×Y月×Z年×N人=W万元"
    pat_labor = re.compile(
        r'(\d+)\s*元/月×(\d+)月×(\d+)年×(\d+)人=(\d+(?:\.\d+)?)\s*万元'
    )

    doc = Document(docx_path)
    table = doc.tables[0]
    cell = table.rows[1].cells[0]
    paras = [p.text.strip() for p in cell.paragraphs if p.text.strip()]

    ok_count = 0
    err_count = 0

    for line in paras:
        # 优先尝试劳务费格式（四元乘积）
        m_labor = pat_labor.search(line)
        if m_labor:
            monthly = int(m_labor.group(1))
            months  = int(m_labor.group(2))
            years   = int(m_labor.group(3))
            persons = int(m_labor.group(4))
            stated  = float(m_labor.group(5))
            correct = monthly * months * years * persons / 10000
            if abs(correct - stated) < 0.001:
                ok_count += 1
            else:
                print(f"  ✗ 劳务费: {monthly}×{months}×{years}×{persons}={correct:.4f}万，"
                      f"文档写{stated}万 | {line[:50]}")
                err_count += 1
                all_ok = False
            continue

        # 普通计算式格式
        for m in pat_simple.finditer(line):
            price  = float(m.group(1))
            qty    = float(m.group(2))
            stated = float(m.group(3))
            correct = price * qty / 10000
            if abs(correct - stated) < 0.001:
                ok_count += 1
            else:
                print(f"  ✗ {price}×{qty}={price*qty}元 → 应{correct:.4f}万，"
                      f"写{stated}万 | {line[:50]}")
                err_count += 1
                all_ok = False

    print(f"  共核对 {ok_count + err_count} 处计算式：{ok_count} 正确，{err_count} 有误")

    # ── 汇总 ──────────────────────────────────────────────────────────────
    print("\n" + "=" * 62)
    if all_ok:
        print("双重验证结论: ✓ 全部通过（方法A + 方法B 均无误）")
    else:
        print("双重验证结论: ✗ 存在错误，请检查上方报告")
    print("=" * 62)

    return all_ok


# ══════════════════════════════════════════════════════════════════════════════
# 八、验证报告打印
# ══════════════════════════════════════════════════════════════════════════════
def print_validation_report(data: dict, alloc: dict):
    """打印预算验证报告（含 ≥ 设定金额 的验证）"""
    items = data["business_items"]
    sub_keys = ["animal", "reagent", "antibody", "consumable", "test",
                "fuel", "travel", "publish"]
    sub_names = ["实验动物", "分子试剂", "抗体", "耗材", "测试化验",
                 "燃料动力", "差旅会议", "出版费"]

    actual_business = data["_actual_business_yuan"]
    actual_total = data["_validated_total"]
    target_total = alloc["total_yuan"]

    print("\n" + "=" * 60)
    print("预算验证报告")
    print("=" * 60)
    print(f"项目类型:   {alloc['project_type']}")
    print(f"设定金额:   {target_total:,}元 ({target_total/10000:.1f}万元)")
    print(f"实际总费用: {actual_total:,}元 ({actual_total/10000:.2f}万元)")
    ge_check = "✓ 满足（实际 ≥ 设定）" if actual_total >= target_total else "✗ 不满足（实际 < 设定）"
    print(f"≥ 设定金额: {ge_check}")
    print(f"设备费:     0元")
    print(f"业务费:     {actual_business:,}元 ({actual_business/10000:.2f}万元)")
    print(f"劳务费:     {alloc['labor_yuan']:,}元")
    print("-" * 60)
    print("业务费子项:")
    sub_total = 0
    for k, name in zip(sub_keys, sub_names):
        yuan = items[k]["total_yuan"]
        sub_total += yuan
        print(f"  {name:12s}: {yuan:>10,}元 ({yuan/10000:.2f}万元)")
    print(f"  {'子项合计':12s}: {sub_total:>10,}元")
    match = "✓ 匹配" if sub_total == actual_business else f"✗ 差额={sub_total - actual_business}"
    print(f"  业务费总额:   {actual_business:>10,}元  {match}")
    print("-" * 60)
    total_check = actual_business + alloc["labor_yuan"]
    match2 = "✓ 匹配" if total_check == actual_total else f"✗ 差额={total_check - actual_total}"
    print(f"总计验证: {total_check:,}元  {match2}")
    print("=" * 60)


# ══════════════════════════════════════════════════════════════════════════════
# 七、主入口
# ══════════════════════════════════════════════════════════════════════════════
def main():
    parser = argparse.ArgumentParser(
        description="国家自然科学基金预算说明书自动生成工具 (v4.0 — 无需API，POI/芍药苷/铁死亡研究专用模板)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python generate_budget.py \\
    --research "研究内容..." \\
    --type 地区基金 \\
    --amount 350000 \\
    --output 预算说明书.docx \\
    --excel  预算核算表.xlsx

  python generate_budget.py  # 交互模式
        """
    )
    parser.add_argument("--research", type=str, help="研究内容文本")
    parser.add_argument("--type", type=str,
                        choices=["地区基金", "面上项目", "青年基金"],
                        help="项目类型")
    parser.add_argument("--amount", type=int, help="总金额（元），如350000")
    parser.add_argument("--output", type=str, help="输出DOCX文件路径")
    parser.add_argument("--excel", type=str, default="",
                        help="同时导出 Excel 核算表（可选），如 预算核算表.xlsx")
    # 保留以下参数但不使用（向后兼容）
    parser.add_argument("--api-key", type=str, default="", help="[已废弃，v2无需API Key]")
    parser.add_argument("--base-url", type=str, default="", help="[已废弃，v2无需Base URL]")
    parser.add_argument("--model", type=str, default="", help="[已废弃，v2无需模型名称]")
    parser.add_argument("--json-only", action="store_true",
                        help="仅输出生成的JSON数据，不写DOCX（调试用）")

    args = parser.parse_args()

    # 交互模式
    if not args.research:
        print("=== 国家自然科学基金预算说明书生成工具 (v3.0) ===\n")
        print("请输入研究内容（输入完成后按两次回车）：")
        lines = []
        while True:
            line = input()
            if line == "" and lines and lines[-1] == "":
                break
            lines.append(line)
        args.research = "\n".join(lines[:-1] if lines and lines[-1] == "" else lines)

    if not args.type:
        print("\n项目类型 [地区基金/面上项目/青年基金]：", end="")
        args.type = input().strip()

    if not args.amount:
        print("总金额（元，如350000）：", end="")
        args.amount = int(input().strip())

    if not args.output:
        safe_type = args.type.replace("/", "_")
        args.output = f"预算说明书_{safe_type}_{args.amount // 10000}W.docx"

    if not TEMPLATE_PATH.exists():
        print(f"[ERROR] 模板文件不存在: {TEMPLATE_PATH}")
        sys.exit(1)

    # Step 1: 计算分配
    alloc = get_budget_allocation(args.type, args.amount)

    print(f"\n[INFO] 项目类型: {args.type}")
    print(f"[INFO] 设定金额: {args.amount:,}元 ({args.amount / 10000:.1f}万元)")
    print(f"[INFO] 劳务费:   {alloc['labor_yuan']:,}元")

    # Step 2: 计算子项金额（向上取整，确保总费用 ≥ 设定金额）
    sub_items = calc_sub_items(alloc)
    actual_business = sub_items["_actual_business_yuan"]
    actual_total = actual_business + alloc["labor_yuan"]
    print(f"[INFO] 实际业务费: {actual_business:,}元（向上取整后）")
    print(f"[INFO] 实际总费用: {actual_total:,}元 ≥ 设定金额 {args.amount:,}元 ✓")

    # Step 3: 生成内容（内置模板，无需API）
    print(f"[INFO] 正在生成预算内容（内置模板引擎，无需API）...")
    data = generate_content(args.research, alloc, sub_items)

    # Step 4: 验证
    data = validate_data(data)

    if args.json_only:
        debug = {k: v for k, v in data.items() if not k.startswith("_")}
        print(json.dumps(debug, ensure_ascii=False, indent=2))
        return

    # Step 5: 打印验证报告
    print_validation_report(data, alloc)

    # Step 6: 写入DOCX
    write_docx(data, args.output)

    # Step 7: 导出 Excel 核算表（可选）
    if args.excel:
        excel_path = args.excel
    else:
        # 自动生成同名 xlsx（方便双重验证时使用）
        excel_path = args.output.replace(".docx", "_核算表.xlsx")
        if not excel_path.endswith(".xlsx"):
            excel_path += "_核算表.xlsx"
    build_excel(data, alloc, excel_path)

    # Step 8: 双重验证（方法A + 方法B）
    dual_verify(data, alloc, args.output)


if __name__ == "__main__":
    main()
