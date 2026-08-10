# 国家自然科学基金申请书全文生成 v5

3 分钟上手 · 支持面上/青年/地区项目 · 纯 Python

---

## 安装

```bash
pip install requests python-docx
```

## 使用（3步）

**Step 1：获取写作提示词**

```python
import sys, json
sys.path.insert(0, 'code')
from main import step1_search_and_get_prompts

with open('examples/test_input_herc1.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

result = step1_search_and_get_prompts(
    hypothesis=data['hypothesis'],
    preliminary_work=data['preliminary_work'],
    research_content_text=data['research_content'],
    project_type='地区',          # 面上 / 青年 / 地区
    output_dir='./output/my_project'
)
# → 提示词保存在 output/my_project/step1_prompts.txt
```

**Step 2：将提示词发给 AI**

打开 `step1_prompts.txt`，将 4 个提示词分别发给 Claude/GPT，获取：
- 立项依据正文（含 `[PMID:xxx]` 引用）
- 研究方案
- 特色与创新点
- 年度研究计划

**Step 3：生成最终文档**

```python
from main import step3_generate_final_doc

zip_path = step3_generate_final_doc(
    hypothesis=data['hypothesis'],
    preliminary_work=data['preliminary_work'],
    research_content_text=data['research_content'],
    rationale_text="【AI生成的立项依据】",
    research_scheme_text="【AI生成的研究方案】",
    innovation_text="【AI生成的特色与创新点】",
    annual_plan_text="【AI生成的年度研究计划】",
    project_type='地区',
    output_dir='./output/my_project',
    prep_info=result['prep_info'],
    research_prep_info=result['research_prep_info'],
)
# → 输出 output/my_project/申请书_地区项目.zip
```

## 输出内容

```
申请书_地区项目.zip
├── 立项依据_地区项目.docx    ← 直接填入申请书
├── 研究内容_地区项目.docx    ← 直接填入申请书
├── 立项依据_references.nbib  ← 导入 EndNote/Zotero
├── 研究内容_references.nbib
└── 验证报告（.md）
```

## 省课题模式

已内置海南省自然科学基金面上项目模板：

- 模板路径：`templates/海南省自然科学基金面上项目模板.docx`
- CLI 项目类型：`省课题`
- 新增输入：`--project-title`、`--province-profile-file`

最小流程：

```bash
python code/main.py --mode prompts --project-type 省课题 --project-title "项目题目" --hypothesis-file hypothesis.txt --preliminary-work-file preliminary_work.json --research-content-file research_content.txt --output-dir ./output/province_case
```

生成最终申请书：

```bash
python code/main.py --mode final --project-type 省课题 --project-title "项目题目" --hypothesis-file hypothesis.txt --preliminary-work-file preliminary_work.json --research-content-file research_content.txt --rationale-file rationale.txt --research-scheme-file scheme.txt --innovation-file innovation.txt --annual-plan-file annual_plan.txt --research-objectives-file objectives.txt --key-questions-file key_questions.txt --technical-roadmap-file roadmap.txt --key-technologies-file technologies.txt --feasibility-file feasibility.txt --expected-outcomes-file outcomes.txt --province-profile-file province_profile.json --output-dir ./output/province_case
```

说明：

- 不提供 `province_profile.json` 时，技能会自动生成摘要、关键词、项目简介、研究基础等内容，并对申请人/单位/预算等行政字段保留空白或兜底文本。
- 提供完整 `province_profile.json` 时，更接近直接提交版。
- 省课题默认写作约束已增强：`3.1 实验方法` 按 SCI 风格细化；`3.2 技术路线` 默认留空供手绘；`3.3 关键技术说明` 按编号精炼生成；`4` 自动要求拆分“特色之处/创新之处”；研究基础区优先保留用户原始前期信息。

## 详细文档

见 `skill.md`

