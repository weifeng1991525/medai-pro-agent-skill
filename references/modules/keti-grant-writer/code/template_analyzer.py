#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
自定义模板分析模块 v1.0

功能：
1. 自动分析用户提供的Word/doc模板，识别需要填写的字段
2. 根据模板结构生成对应的写作提示词
3. 支持可复用的模板解析（模板经常变化时自动适应）

关键特性：
- 纯Python实现，不依赖外部LLM API
- 支持.docx格式（直接解析）
- 支持.doc格式（通过catdoc转换）
- 自动识别填写区域（空白行、括号说明、字数限制等）
- 生成结构化的字段列表和对应提示词

使用场景：
- 梧州市课题可行性报告
- 其他地方科研项目申报书
- 任何有固定模板的申请书

关键逻辑：
1. 解析模板文档，提取所有段落文本
2. 识别"字段标题"（通常是加粗文字或有括号说明的行）
3. 识别"填写区域"（空白行、字数限制说明等）
4. 生成字段列表：{字段名: {说明, 字数限制, 示例}}
5. 根据字段列表和研究假说生成写作提示词
"""

import os
import re
import subprocess
from typing import Dict, List, Optional, Tuple


# ============================================================================
# 模板解析函数
# ============================================================================

def read_doc_file(file_path: str) -> str:
    """
    读取.doc或.docx文件内容

    参数：
        file_path: 文件路径

    返回：
        文件文本内容

    关键逻辑：
        - .docx文件：使用python-docx直接解析
        - .doc文件：使用catdoc命令行工具转换
    """
    ext = os.path.splitext(file_path)[1].lower()

    if ext == '.docx':
        try:
            from docx import Document
            doc = Document(file_path)
            lines = []
            for para in doc.paragraphs:
                text = para.text.strip()
                if text:
                    lines.append(text)
            # 也读取表格内容
            for table in doc.tables:
                for row in table.rows:
                    for cell in row.cells:
                        text = cell.text.strip()
                        if text:
                            lines.append(text)
            return "\n".join(lines)
        except Exception as e:
            print(f"  ⚠️ python-docx读取失败: {e}")
            return ""

    elif ext == '.doc':
        try:
            result = subprocess.run(
                ['catdoc', file_path],
                capture_output=True,
                text=True,
                timeout=30
            )
            if result.returncode == 0:
                return result.stdout
            else:
                print(f"  ⚠️ catdoc读取失败: {result.stderr}")
                return ""
        except FileNotFoundError:
            print("  ⚠️ catdoc未安装，尝试使用python-docx...")
            try:
                from docx import Document
                doc = Document(file_path)
                lines = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
                return "\n".join(lines)
            except Exception as e2:
                print(f"  ⚠️ 读取失败: {e2}")
                return ""
        except Exception as e:
            print(f"  ⚠️ 读取.doc文件失败: {e}")
            return ""
    else:
        print(f"  ⚠️ 不支持的文件格式: {ext}")
        return ""


def analyze_template_fields(template_text: str) -> List[Dict]:
    """
    分析模板文本，识别需要填写的字段

    参数：
        template_text: 模板文本内容

    返回：
        字段列表，每个字段包含：
        {
            "name": 字段名称,
            "description": 字段说明（括号内的提示文字）,
            "word_limit": 字数限制（如有）,
            "section": 所属章节,
            "is_fillable": 是否需要填写,
            "content_hint": 内容提示
        }

    关键逻辑：
        1. 按行扫描模板文本
        2. 识别章节标题（数字编号开头）
        3. 识别字段标题（有括号说明或字数限制）
        4. 识别填写区域（空白行或明确标注"请填写"等）
    """
    fields = []
    lines = template_text.split('\n')
    current_section = ""
    current_field = None

    # 字数限制模式
    word_limit_pattern = re.compile(r'限(\d+)字以内|不超过(\d+)字|(\d+)字以内|(\d+)字左右')
    # 章节标题模式（一、二、三 或 1. 2. 3.）
    section_pattern = re.compile(r'^[一二三四五六七八九十]+[、．.]\s*|^[0-9]+[\.、]\s*')
    # 括号说明模式
    hint_pattern = re.compile(r'[（(]([^）)]{5,100})[）)]')
    # 填写区域标识
    fillable_keywords = ['请填写', '请说明', '请描述', '请列明', '请注明', '填写内容',
                         '（项目的意义', '（研究意义', '（研究内容', '（研究方案',
                         '（可行性', '（创新', '（预期']

    for i, line in enumerate(lines):
        line = line.strip()
        if not line:
            continue

        # 识别章节标题
        if section_pattern.match(line) and len(line) < 100:
            current_section = line
            continue

        # 识别字数限制
        word_limit = None
        wl_match = word_limit_pattern.search(line)
        if wl_match:
            for g in wl_match.groups():
                if g:
                    word_limit = int(g)
                    break

        # 识别括号说明
        hint = ""
        hint_match = hint_pattern.search(line)
        if hint_match:
            hint = hint_match.group(1)

        # 判断是否是需要填写的字段
        is_fillable = False
        field_name = line

        # 有字数限制的行通常是需要填写的字段
        if word_limit:
            is_fillable = True

        # 包含填写关键词的行
        for kw in fillable_keywords:
            if kw in line:
                is_fillable = True
                break

        # 以数字+点开头的子标题（如"1.1 xxx"）
        if re.match(r'^\d+\.\d+\s+[\u4e00-\u9fff]', line) and len(line) < 80:
            is_fillable = True

        # 项目名称、项目总体目标等关键字段
        key_fields = ['项目名称', '项目总体目标', '项目主要内容', '项目考核指标',
                      '研究假说', '立项依据', '研究内容', '研究方案', '可行性分析',
                      '创新之处', '年度计划', '预期成果', '研究基础', '工作条件']
        for kf in key_fields:
            if kf in line and len(line) < 100:
                is_fillable = True
                field_name = kf
                break

        if is_fillable:
            field = {
                "name": field_name[:80],  # 截断过长的字段名
                "description": hint,
                "word_limit": word_limit,
                "section": current_section,
                "is_fillable": True,
                "content_hint": line[:200] if len(line) > 80 else ""
            }
            fields.append(field)

    # 去重：按字段名去重，保留第一次出现（保持顺序）
    seen_names = set()
    unique_fields = []
    for f in fields:
        if f["name"] not in seen_names:
            seen_names.add(f["name"])
            unique_fields.append(f)

    return unique_fields


def generate_template_writing_prompt(
    template_text: str,
    fields: List[Dict],
    hypothesis: str,
    preliminary_work: Dict,
    lit_text: str = ""
) -> str:
    """
    根据模板字段和研究信息生成写作提示词

    参数：
        template_text: 模板原文（用于上下文）
        fields: 分析出的字段列表
        hypothesis: 研究假说
        preliminary_work: 前期研究基础
        lit_text: 可用文献列表

    返回：
        完整的写作提示词

    关键逻辑：
        1. 提取模板的核心结构（章节和字段）
        2. 为每个需要填写的字段生成具体写作指导
        3. 结合研究假说和前期基础提供个性化内容
        4. 明确字数要求和格式要求
    """
    # 格式化前期基础
    prelim_lines = []
    if isinstance(preliminary_work, dict):
        for k, v in preliminary_work.items():
            prelim_lines.append(f"  {k}. {v}")
    elif isinstance(preliminary_work, list):
        for i, v in enumerate(preliminary_work, 1):
            prelim_lines.append(f"  {i}. {v}")
    prelim_text = "\n".join(prelim_lines)

    # 构建字段说明
    fields_desc = []
    for i, field in enumerate(fields, 1):
        desc = f"**字段{i}：{field['name']}**"
        if field['word_limit']:
            desc += f"（限{field['word_limit']}字以内）"
        if field['description']:
            desc += f"\n  说明：{field['description']}"
        if field['section']:
            desc += f"\n  所属章节：{field['section']}"
        if field['content_hint']:
            desc += f"\n  模板提示：{field['content_hint'][:100]}"
        fields_desc.append(desc)

    fields_text = "\n\n".join(fields_desc)

    # 提取模板的关键结构（前500字）
    template_summary = template_text[:800].replace('\n\n\n', '\n\n')

    prompt = f"""你是一位资深的科研项目申报专家。请根据以下信息，为用户提供的申报书模板填写所有需要填写的内容。

## 模板结构概览
{template_summary}
...（模板后续内容）

## 需要填写的字段（共{len(fields)}个）
{fields_text}

---

## 研究假说
{hypothesis}

## 前期研究基础
{prelim_text}

## 可用参考文献（使用[PMID:xxx]格式引用）
{lit_text if lit_text else "（请使用已知的经典文献PMID）"}

---

## 写作要求

### 一、通用要求
1. **严格按照模板字段顺序**逐一填写，每个字段用"【字段名】"标注开头
2. **严格遵守字数限制**（如有），不超过规定字数
3. 语言简洁专业，符合中文学术表述习惯
4. **禁止使用箭头符号**（→←↑↓），改用文字表述（进而、从而、导致、促进等）
5. **禁止使用双引号引入概念**，直接使用术语本身
6. 避免"值得注意的是""不难发现""综上所述"等AI腔调套话
7. 每个字段都要写得像熟悉项目内容的研究者亲自起草并反复修改后的版本，避免模板腔、列表腔和机械重复句式
8. 优先保证表达通顺、专业且易于理解，不为追求术语密度而牺牲可读性
9. 段落首句应明确主旨，后续句子围绕同一主题自然展开，不写空泛过渡句

### 二、各类字段写作指导

#### 项目总体目标类字段
- 简明扼要，列出2-4个具体目标
- 每个目标一句话，动词开头（阐明/揭示/验证/评估）
- 结合研究假说的核心科学问题

#### 项目主要内容类字段
- 按研究内容的逻辑顺序描述
- 包含具体实验方法和预期结果
- 说明各部分之间的逻辑关系

#### 项目考核指标类字段
- 量化指标：SCI论文数量（≥1篇）、影响因子要求
- 人才培养：研究生数量
- 其他成果：研究报告、专利等

#### 立项依据/项目意义类字段
- 疾病危害→现有治疗局限→核心机制重要性→本研究切入点
- 引用参考文献（使用[PMID:xxx]格式）
- 结合前期基础说明可行性

#### 研究方案/技术路线类字段
- 按实验步骤描述，包含分组信息
- 涉及动物实验需说明造模方法
- 涉及临床样本需说明纳入/排除标准

#### 可行性分析类字段
- 设备条件、样本来源、团队能力、前期基础

### 三、参考文献引用规范
- 在立项依据/研究意义部分使用[PMID:xxx]格式引用
- 每个重要论点至少引用1篇文献
- 只使用上方"可用参考文献"列表中的PMID

---

请按照模板字段顺序，逐一输出每个字段的填写内容。格式如下：

【字段名】
（填写内容）

---

请直接开始输出各字段内容。"""

    return prompt


def analyze_and_generate_prompt(
    template_path: str,
    hypothesis: str,
    preliminary_work: Dict,
    lit_text: str = "",
    output_dir: str = "./output"
) -> Dict:
    """
    主函数：分析模板并生成写作提示词

    参数：
        template_path: 模板文件路径（.doc或.docx）
        hypothesis: 研究假说
        preliminary_work: 前期研究基础
        lit_text: 可用文献列表
        output_dir: 输出目录

    返回：
        {
            "template_text": 模板原文,
            "fields": 字段列表,
            "writing_prompt": 写作提示词,
            "field_count": 字段数量,
            "template_summary": 模板摘要
        }
    """
    print(f"\n{'='*50}")
    print(f"分析自定义模板: {os.path.basename(template_path)}")
    print(f"{'='*50}")

    # 读取模板
    print("  读取模板文件...")
    template_text = read_doc_file(template_path)

    if not template_text:
        print("  ⚠️ 模板读取失败，使用通用提示词")
        template_text = "（模板读取失败，请手动描述模板结构）"

    print(f"  模板文本长度: {len(template_text)} 字符")

    # 分析字段
    print("  分析模板字段...")
    fields = analyze_template_fields(template_text)
    print(f"  识别到 {len(fields)} 个需要填写的字段（去重后）")
    if len(fields) < 5:
        print("  ℹ️  提示：字段识别数量较少。")
        print("       若您提供的是已填写的示例文档，建议改用空白模板以获得更完整的字段识别。")
        print("       即使字段识别不完整，写作提示词仍会包含模板全文供AI参考。")

    # 生成写作提示词
    print("  生成写作提示词...")
    writing_prompt = generate_template_writing_prompt(
        template_text=template_text,
        fields=fields,
        hypothesis=hypothesis,
        preliminary_work=preliminary_work,
        lit_text=lit_text
    )

    # 保存分析结果
    os.makedirs(output_dir, exist_ok=True)

    # 保存字段分析报告
    fields_report_path = os.path.join(output_dir, "template_fields_analysis.txt")
    with open(fields_report_path, 'w', encoding='utf-8') as f:
        f.write(f"模板字段分析报告\n{'='*60}\n\n")
        f.write(f"模板文件: {os.path.basename(template_path)}\n")
        f.write(f"识别字段数: {len(fields)}\n\n")
        f.write("字段列表:\n")
        for i, field in enumerate(fields, 1):
            f.write(f"\n{i}. {field['name']}\n")
            if field['word_limit']:
                f.write(f"   字数限制: {field['word_limit']}字\n")
            if field['description']:
                f.write(f"   说明: {field['description']}\n")
            if field['section']:
                f.write(f"   章节: {field['section']}\n")

    # 保存写作提示词
    prompt_path = os.path.join(output_dir, "custom_template_prompt.txt")
    with open(prompt_path, 'w', encoding='utf-8') as f:
        f.write(writing_prompt)

    print(f"  ✅ 模板分析完成")
    print(f"  字段分析报告: {fields_report_path}")
    print(f"  写作提示词: {prompt_path}")

    # 生成模板摘要（前300字）
    template_summary = template_text[:300].replace('\n\n\n', '\n\n')

    return {
        "template_text": template_text,
        "fields": fields,
        "writing_prompt": writing_prompt,
        "field_count": len(fields),
        "template_summary": template_summary,
        "fields_report_path": fields_report_path,
        "prompt_path": prompt_path
    }


# ============================================================================
# 测试函数
# ============================================================================

def test_template_analyzer():
    """测试模板分析功能"""
    print("=" * 60)
    print("Template Analyzer 模块测试")
    print("=" * 60)

    # 模拟模板文本
    test_template = """梧州市科学研究与技术开发计划项目申报书

一、项目基本信息

项目名称

项目总体目标（限200字以内）

项目主要内容（限500字以内）

项目考核指标（限500字以内）

二、申报单位信息

三、成果及经济效益

四、经费预算

五、知识产权现状

梧州市科学研究与技术开发计划项目可行性报告提纲

一、项目申请理由
（项目的意义和必要性、紧迫性及市场需求）

1.1 疾病背景与临床困境

1.2 靶点研究现状

1.3 研究假说

二、研究内容与方案

三、可行性分析

四、预期成果与考核指标"""

    hypothesis = "测试假说：HERC1通过调控SOX9泛素化影响胰腺癌免疫逃逸"
    preliminary_work = {"1": "HERC1在胰腺癌中低表达", "2": "HERC1沉默促进SOX9稳定"}

    print("\n1. 测试字段识别...")
    fields = analyze_template_fields(test_template)
    print(f"   识别到 {len(fields)} 个字段")
    for f in fields[:5]:
        print(f"   - {f['name'][:50]}")

    print("\n2. 测试提示词生成...")
    prompt = generate_template_writing_prompt(
        template_text=test_template,
        fields=fields,
        hypothesis=hypothesis,
        preliminary_work=preliminary_work
    )
    print(f"   提示词长度: {len(prompt)} 字符")
    print(f"   提示词前200字: {prompt[:200]}")

    print("\n测试完成!")


if __name__ == "__main__":
    test_template_analyzer()
