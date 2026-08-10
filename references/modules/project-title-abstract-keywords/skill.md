# Skill: 课题题目摘要关键词自动生成

> **版本**: 2.0  
> **适用场景**: 国家自然科学基金、省级基金等科研课题申请书  
> **运行方式**: 纯 Python，无需调用任何 LLM API，开箱即跑  
> **依赖**: `python-docx`（`pip install python-docx`）

---

## 一、Skill 概述

输入一份**课题说明.docx**（包含假说、研究内容、前期研究），自动生成：

| 输出项 | 规格 |
|--------|------|
| 中文题目 | 2 个备选，含分子+调控关系+疾病，国自然样式 |
| 中文摘要 | 1 段连续文字，< 400 字符，中英文间无空格 |
| 中文关键词 | 5 个，分号分隔 |
| 英文题目 | 2 个备选，与中文题目对应，无中文字符 |
| 英文摘要 | 符合医学科研习惯，缩写首次出现给全称，无中文字符，与中文摘要结构严格对应 |
| 英文关键词 | 5 个，分号分隔 |

输出为 **docx 文件**，格式：
- 中文段落：**宋体（中文）+ Times New Roman（英文）**，小四（12pt），加粗
- 英文段落：**Times New Roman**，小四（12pt），加粗
- 行间距：**1.5 倍行距**
- 段前段后：**0pt**

---

## 二、快速使用

```bash
# 安装依赖（仅首次）
pip install python-docx

# 运行（最简）
python generate_abstract.py 课题说明.docx

# 运行（指定输出路径）
python generate_abstract.py 课题说明.docx 我的题目摘要.docx
```

---

## 三、输入文件格式要求

`课题说明.docx` 需包含以下段落（顺序不限，关键词识别）：

```
题目：<原始题目>（可选）

假说：<假说全文，用分号分隔多个层次>

2.1 研究内容
2.1.1 <子模块名>
(1) <具体实验内容>
...

前期基础：
1.2.1 <前期研究子节标题>
...
本团队的前期研究已建立...（综合总结段落）
```

> **兼容性**：提取器使用关键词匹配，不依赖固定段落编号。
> 只要文档中有"假说："、"研究内容"、"前期基础"等标志词即可正确提取。

---

## 四、核心逻辑与步骤

### Step 1 — 提取（`extract_sections`）

| 提取目标 | 识别规则 |
|----------|----------|
| 原始题目 | 段落以 `题目：` 开头 |
| 假说 | 段落以 `假说：` 开头，取全文 |
| 研究内容 | `2.1 研究内容` 之后、`前期基础` 之前的所有段落 |
| 前期研究子节 | 匹配 `1.2.\d+` 的段落标题 |
| 前期研究总结 | 以 `本团队` 或 `综上` 开头且长度 > 80 字的段落 |

### Step 2 — 生成（`compose_*` 函数）

#### 2.1 中文摘要结构模板

```
[临床难点] + [前期研究] + [假说] + [研究内容+特殊方法] + [研究意义]
```

各段生成逻辑：

| 段落 | 生成来源 | 控制变量 |
|------|----------|----------|
| 临床难点 | 从假说推断疾病名，填入固定模板 | `clinical_challenge` |
| 前期研究 | 从假说提取核心分子，填入前期研究模板 | `prelim_condensed` |
| 假说 | 从假说文本提取核心分子，填入调控关系模板 | `hypothesis_condensed` |
| 研究内容 | 提取特殊方法（Co-IP/SPR/ChIP-seq等），填入方法模板 | `research_condensed` |
| 研究意义 | 固定模板，填入分子名和疾病名 | `significance` |

**长度控制**：若组装后 > 395 字符，自动缩短方法列表（取前3个）重新组装。

#### 2.2 关键词提取逻辑

优先级：`疾病` > `核心分子1` > `核心分子2` > `核心分子3` > `核心机制`

分子名从假说文本用正则提取：`[A-Z][A-Z0-9]{1,6}` 模式。

#### 2.3 题目生成模板

**中文题目模板**：
```
{mol1}介导{mol2}去泛素化稳定化激活{mol3}转录抑制CD8⁺T细胞功能促进{disease}免疫逃逸的机制研究
去泛素化酶{mol1}通过稳定{mol2}上调{mol3}驱动{disease}CD8⁺T细胞免疫逃逸的机制研究
```

**英文题目模板**：
```
{mol1}-Mediated Deubiquitination and Stabilization of {mol2} Transcriptionally Activates {mol3} to Suppress CD8+ T Cell Function and Promote Immune Evasion in {disease_en}
Deubiquitinase {mol1} Stabilizes {mol2} to Upregulate {mol3} and Drive CD8+ T Cell Immune Evasion in {disease_en}
```

> **修改题目**：直接编辑 `generate_abstract.py` 中 `compose_titles()` 函数的 `cn_title_1/2` 和 `en_title_1/2` 变量。

#### 2.4 英文摘要生成规则

英文摘要严格对应中文摘要五段结构：

| 中文段 | 英文段关键词 |
|--------|-------------|
| 临床难点 | malignancy, immunotherapy, immune evasion, poorly understood |
| 前期研究 | preliminary, downregulated, silencing, stabilized |
| 假说 | hypothesize, deubiquitinase, ubiquitin, transcriptionally activates |
| 研究内容 | this study, employ, validate, signaling axis |
| 研究意义 | aims to, novel mechanism, targets, immunotherapy |

**中文字符防漏规则**（v2 新增）：
- 方法列表中的中文标签（流式细胞术、免疫组化、TCGA队列分析）在英文摘要中自动跳过
- 小鼠模型名称提取后自动去除尾部中文字符
- 最终安全检查：所有方法标签若含中文则跳过

#### 2.5 英文摘要缩写展开规则

首次出现时自动展开（维护在 `ABBREV_MAP` 字典中）：

| 缩写 | 全称 |
|------|------|
| Co-IP | co-immunoprecipitation (Co-IP) |
| SPR | surface plasmon resonance (SPR) |
| ChIP-seq | chromatin immunoprecipitation sequencing (ChIP-seq) |
| EMSA | electrophoretic mobility shift assay (EMSA) |
| TCGA | The Cancer Genome Atlas (TCGA) |
| IHC | immunohistochemistry (IHC) |
| qPCR | quantitative PCR (qPCR) |

> **新增缩写**：在 `compose_english_abstract()` 函数的 `ABBREV_MAP` 字典中添加即可。

### Step 3 — 质量检查（`check_quality`）

共 **16 项检查**，全部通过才输出：

| # | 检查项 | 标准 |
|---|--------|------|
| 1 | 中文摘要长度 | < 400 字符 |
| 2 | 中英文间无空格 | 正则检测边界空格 |
| 3 | 中文关键词数量 | 恰好 5 个 |
| 4 | 英文关键词数量 | 恰好 5 个 |
| 5 | 中文摘要五段完整 | 含临床难点/前期/假说/研究/意义 |
| 6 | 中文题目质量 | 含分子+机制+疾病 |
| 7 | 英文题目质量 | 含分子+机制+疾病 |
| 8-12 | 英文缩写展开 | Co-IP/ChIP-seq/TCGA/SPR/EMSA |
| 13 | 无分点符号 | 一段连续文字 |
| 14 | **英文题目/摘要无中文字符** | 正则检测 Unicode CJK 范围 ← NEW |
| 15 | **英文摘要无中文字符** | 正则检测 Unicode CJK 范围 ← NEW |
| 16 | **英中摘要结构对应** | 五段关键词均在英文摘要中匹配 ← NEW |

### Step 4 — 输出 docx（`write_output_docx`）

输出格式（严格对齐完成例子.docx）：

```
[Bold, 宋体/TNR, 12pt, 1.5x] 题目：<中文题目>
<空行>
<空行>
[Bold, 宋体/TNR, 12pt, 1.5x] 摘要：<中文摘要>
[Bold, 宋体/TNR, 12pt, 1.5x] 关键词：<kw1>；<kw2>；<kw3>；<kw4>；<kw5>
<空行>
[Bold, TNR, 12pt, 1.5x]      Title: <英文题目>
<空行>
[Bold, TNR, 12pt, 1.5x]      Abstract: <英文摘要>
[Bold, TNR, 12pt, 1.5x]      Keywords: <kw1>; <kw2>; <kw3>; <kw4>; <kw5>
```

**字体实现方式**：通过 `w:rFonts` XML 节点直接设置：
- 中文段落：`w:ascii="Times New Roman"`, `w:eastAsia="宋体"`
- 英文段落：`w:ascii="Times New Roman"`, `w:eastAsia="Times New Roman"`

**行距实现方式**：通过 `w:spacing` XML 节点：
- `w:line="360"`, `w:lineRule="auto"` → 1.5 倍行距（240 × 1.5 = 360）
- `w:before="0"`, `w:after="0"` → 段前段后 0

---

## 五、提示词（供 Biomni 执行时参考）

以下是各生成步骤对应的原始提示词逻辑，已内化到代码模板中：

### 提示词 1：生成中文摘要

```
请根据以下前期研究、假说、研究内容，生成研究摘要。
摘要包含：
  ① 存在的临床难点（具体，与课题相关）
  ② 我们前期研究
  ③ 提出的假说
  ④ 拟进行的研究内容（稍多，列举特殊实验方法）
  ⑤ 研究意义
要求：用一段连续的话描述，不要分点。
摘要需少于400字符，英文与中文间不能有空格，简洁清晰。
```

### 提示词 2：生成关键词与英文摘要

```
请根据以下中文摘要：
  1. 拟出5个中文关键词与对应5个英文关键词
  2. 中英文关键词分别罗列，用；号分开
  3. 将中文摘要翻译为英文摘要，符合医学科研习惯
  4. 首次出现缩写要给英文全称
  5. 英文摘要中不得含有任何中文字符
  6. 英文摘要需与中文摘要五段结构严格对应
```

### 提示词 3：根据假说生成题目

```
请根据以下假说拟两个中文与英文题目：
  - 有明确的调控关系
  - 有关键分子、机制与疾病
  - 顺畅且通俗易懂
  - 符合国家自然科学基金样式
  - 突出核心关键点
  - 英文题目中不得含有任何中文字符
```

### 提示词 4：检查与整理

```
检查摘要是否包含五大内容段，是否少于400字符，
中英文间是否无空格，英文题目与摘要中是否无中文字符，
英文摘要是否与中文摘要结构严格对应，
题目是否有调控关系+分子+疾病，
按中文题目、中文摘要、中文关键词、英文题目、英文摘要、英文关键词
的顺序整理成 word。
格式：中文宋体小四，英文Times New Roman小四，1.5倍行距，段前段后0。
```

---

## 六、常见修改场景

### 场景 1：修改中文摘要某一段

编辑 `generate_abstract.py` → `compose_chinese_abstract()` 函数：

```python
# 修改临床难点描述
clinical_challenge = "你的自定义临床难点描述。"

# 修改前期研究描述
prelim_condensed = "我们前期证实...（自定义）。"
```

### 场景 2：切换到第二个题目方案

编辑 `write_output_docx()` 函数：

```python
# 将 cn_title_1 改为 cn_title_2
add_para(f"题目：{titles['cn_title_2']}", is_chinese=True)
# 英文同理
add_para(f"Title: {titles['en_title_2']}", is_chinese=False)
```

### 场景 3：新增缩写展开

编辑 `compose_english_abstract()` 函数的 `ABBREV_MAP`：

```python
ABBREV_MAP = {
    ...
    "新缩写": "full name (新缩写)",
}
```

### 场景 4：适配不同疾病

代码已内置疾病映射表（`disease_map`），支持：
胰腺癌、肝癌、肺癌、结直肠癌、乳腺癌、胃癌。

新增疾病：在 `compose_titles()` 和 `compose_english_abstract()` 的 `disease_map` 中添加。

### 场景 5：修改输出字体或行距

编辑 `_set_run_font()` 和 `_set_para_spacing()` 函数：

```python
# 修改字号（小四=12pt，五号=10.5pt）
run.font.size = Pt(12)

# 修改行距（1.5倍=360，2倍=480，单倍=240）
spacing.set(qn('w:line'), '360')

# 修改中文字体（宋体→黑体）
rFonts.set(qn('w:eastAsia'), '黑体')
```

---

## 七、文件清单

| 文件 | 职责 |
|------|------|
| `generate_abstract.py` | 主程序，包含全部逻辑 |
| `skill.md` | 本文档，完整说明与提示词 |
| `file_roles.txt` | 各文件职责与输出细节控制说明（供后期修改参考） |
| `example_input/课题说明.docx` | 示例输入文件 |
| `example_output/题目摘要关键词_示例.docx` | 示例输出文件 |

---

## 八、质量标准对照（完成例子.docx）

| 指标 | 完成例子 | 本 Skill 输出 |
|------|----------|---------------|
| 中文摘要字数 | 390 字符 | 365 字符 ✓ |
| 中文关键词数 | 5 个 | 5 个 ✓ |
| 英文关键词数 | 5 个 | 5 个 ✓ |
| 段落 Bold 数 | 6 个 | 6 个 ✓ |
| 段落顺序 | CN_TITLE→CN_ABS→CN_KW→EN_TITLE→EN_ABS→EN_KW | 完全一致 ✓ |
| 中英文间空格 | 无 | 无 ✓ |
| 缩写首次展开 | 有 | 有 ✓ |
| 英文中无中文字符 | 无 | 无 ✓ (v2新增) |
| 英中摘要结构对应 | 对应 | 对应 ✓ (v2新增) |
| 中文字体 | 宋体 | 宋体 ✓ (v2新增) |
| 英文字体 | Times New Roman | Times New Roman ✓ (v2新增) |
| 字号 | 小四(12pt) | 小四(12pt) ✓ (v2新增) |
| 行间距 | 1.5倍 | 1.5倍 ✓ (v2新增) |
| 段前段后 | 0pt | 0pt ✓ (v2新增) |

---

## 九、v2 变更说明

相比 v1，v2 新增/修改：

1. **docx 格式升级**：中文宋体小四、英文 Times New Roman 小四、1.5 倍行距、段前段后 0pt
2. **新增质量检查 #14**：英文题目中无中文字符
3. **新增质量检查 #15**：英文摘要中无中文字符
4. **新增质量检查 #16**：英文摘要与中文摘要五段结构严格对应
5. **修复中文字符泄漏**：
   - 方法提取表中的中文标签（流式细胞术等）在英文摘要中自动跳过
   - 小鼠模型名称提取后自动去除尾部中文字符
   - 最终安全过滤：含中文的方法标签一律跳过
6. **质量检查总数**：11 项 → 16 项
