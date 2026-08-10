---
name: medical-pathology-analysis
version: 2.0.0
description: "医学病理图像分析专家系统。支持透射电镜(TEM)及18种常见病理染色（HE、Masson、SiriusRed、Verhoeff、Weigert、PAS、AB-PAS、OilRedO、Perls、ToluidineBlue、IHC、IF、TUNEL、TTC、vonKossa、AlizarinRed、Giemsa、Wright-Giemsa）的超微结构与组织学分析。当用户上传病理图像（ZIP/TIF/JPG/PNG）、要求分组比较、生成专业DOCX/EXCEL报告时使用。自动识别分组、TIF转JPEG、加载对应染色类型的独立分析维度与评分标准。"
metadata:
  requires:
    bins: ["python3", "convert", "unzip", "node"]
    python_packages: ["openpyxl"]
---

# 医学病理图像分析专家系统 (Medical Pathology Analysis Expert System)

## 一、触发场景
- 用户上传病理图像（ZIP压缩包或文件夹），要求分析细胞/组织结构
- 需要比较两组或多组（WT vs KO、Control vs Treatment、Sham vs Model、Normal vs Disease等）
- 需要专业术语描述超微结构（TEM）或组织学染色特征
- 需要生成DOCX和/或EXCEL格式的专业分析报告
- 用户未明确染色类型时，需要先判断染色方法

## 二、支持的染色类型（19种）

| 代码 | 中文名称 | 英文名称 | 类别 |
|------|---------|---------|------|
| TEM | 透射电镜 | Transmission Electron Microscopy | 超微结构 |
| HE | HE染色 | Hematoxylin-Eosin Staining | 常规组织学 |
| Masson | Masson三色染色 | Masson's Trichrome Staining | 结缔组织 |
| SiriusRed | 天狼猩红染色 | Sirius Red Staining | 结缔组织 |
| Verhoeff | Verhoeff弹性纤维染色 | Verhoeff's Elastic Fiber Staining | 结缔组织 |
| Weigert | Weigert弹性纤维染色 | Weigert's Elastic Fiber Staining | 结缔组织 |
| PAS | PAS染色 | Periodic Acid-Schiff Staining | 糖蛋白/糖原 |
| ABPAS | AB-PAS染色 | Alcian Blue-PAS Staining | 黏多糖 |
| OilRedO | 油红O染色 | Oil Red O Staining | 脂肪 |
| Perls | 普鲁士蓝染色 | Perls' Prussian Blue Staining | 金属离子 |
| ToluidineBlue | 甲苯胺蓝染色 | Toluidine Blue Staining | 特殊细胞/组织 |
| IHC | 免疫组织化学 | Immunohistochemistry | 蛋白定位 |
| IF | 免疫荧光 | Immunofluorescence | 蛋白定位 |
| TUNEL | TUNEL染色 | TUNEL Staining | 凋亡检测 |
| TTC | TTC染色 | Triphenyltetrazolium Chloride Staining | 组织活力 |
| vonKossa | von Kossa染色 | von Kossa Staining | 钙盐 |
| AlizarinRed | 茜素红染色 | Alizarin Red S Staining | 钙盐/成骨 |
| Giemsa | 吉姆萨染色 | Giemsa Staining | 血液/细胞学 |
| WrightGiemsa | 瑞氏-吉姆萨染色 | Wright-Giemsa Staining | 血液/细胞学 |

## 三、执行流程

### Step 0: 确定染色类型
- **用户已告知**：直接使用对应的 `--stain <代码>`
- **用户未告知**：先读取1-2张代表性图片，根据颜色特征判断染色类型，再选择对应的 `--stain`

染色类型识别特征速查：
- 黑白灰度 + 细胞器细节 → TEM
- 核蓝紫 + 质粉红 → HE
- 胶原蓝/绿 + 肌红 + 核黑 → Masson
- 弹性纤维蓝黑 + 胶原红 → Verhoeff/Weigert
- 糖原/黏蛋白紫红 + 核蓝 → PAS
- 酸性黏液蓝 + 中性黏液红 → AB-PAS
- 脂滴橘红 → OilRedO
- 铁沉积蓝 → Perls
- 肥大细胞颗粒紫红（异染性） → ToluidineBlue
- 棕色/红色沉淀定位蛋白 → IHC
- 荧光信号（绿/红/蓝） → IF
- 凋亡核棕/荧光 → TUNEL
- 活组织红 + 坏死苍白 → TTC
- 钙盐黑 → vonKossa
- 钙结节橙红 → AlizarinRed
- 血细胞紫红/蓝 → Giemsa / WrightGiemsa

### Step 1: 运行预处理脚本
```bash
python3 /workspace/skills/medical-pathology-analysis/pathology_analysis.py \
  --input <上传文件路径> \
  --stain <染色类型代码> \
  --output <输出目录>
```
脚本自动完成：
- 解压ZIP文件
- TIF转JPEG（>10MB时自动转换）
- 按文件名前缀自动分组（如WT-xxx、ko-xxx）
- 生成分组清单 `groups.json`
- 生成对应染色类型的分析模板 `<stain>_analysis_template.json`

### Step 2: AI视觉分析
使用 `Read` 工具逐张读取转换后的图片（-0.jpg为主图像），target参数必须使用脚本生成的专用prompt：
```bash
# 查看当前染色类型的AI分析Prompt
cat <输出目录>/<stain>_analysis_template.json | grep ai_prompt
```

每种染色有独立的分析维度和评分标准，**严禁混用**。例如：
- TEM使用超微结构五维法（核膜、染色质、核仁、线粒体、细胞形态）
- HE使用组织学八维法（结构完整性、排列极性、核形态、胞质、炎症、坏死、纤维化、血管）
- IHC使用蛋白定位六维法（定位、强度、比例、异质性、背景、对照）
- Masson使用纤维化六维法（胶原密度、排列、比例、分期、炎症、破坏）

### Step 3: 填写分析结果并生成报告
将AI视觉分析结果填入 `<stain>_analysis_template.json`，然后运行：
```bash
python3 /workspace/skills/medical-pathology-analysis/pathology_analysis.py \
  --report \
  --stain <染色类型代码> \
  --data <填好的json路径> \
  --output <输出目录>
```
自动生成：
- **DOCX专业分析报告**：含实验概述、逐维度分析、差异汇总表、专业结论
- **EXCEL逐图详细报告**：每张图按该染色类型的独立维度逐条分析 + 对比汇总

## 四、各染色类型的独立分析维度

### TEM（透射电镜）
1. 细胞大小与形态
2. 核膜完整性及凹陷状态
3. 染色质分布情况
4. 核仁变化
5. 线粒体形态变化
6. 其他细胞器

### HE染色
1. 组织结构完整性
2. 细胞排列与极性
3. 细胞核形态
4. 细胞质特征
5. 炎症浸润程度
6. 坏死与凋亡
7. 纤维化与基质改变
8. 血管改变

### Masson三色染色
1. 胶原纤维分布与密度
2. 胶原纤维排列
3. 胶原/肌纤维比例
4. 纤维化分期
5. 炎症浸润
6. 组织破坏程度

### Sirius Red染色
1. 胶原总量
2. 胶原分型（I/III型）
3. 胶原排列与成熟度
4. 纤维化分期
5. 非胶原组织

### IHC（免疫组织化学）
1. 阳性表达定位（胞膜/胞质/胞核）
2. 阳性强度（IRS 0-12分或H-score 0-300）
3. 阳性面积/细胞比例
4. 表达异质性
5. 背景与非特异性
6. 对照验证

### IF（免疫荧光）
1. 荧光信号定位
2. 荧光强度
3. 共定位分析（Manders' M1/M2、Pearson系数）
4. 阳性细胞/区域计数
5. 背景与伪影
6. 细胞形态与密度

### TUNEL染色
1. 凋亡细胞计数
2. 凋亡指数（AI）
3. 凋亡分布模式
4. 凋亡信号强度
5. 伴随形态学
6. 背景与假阳性

### 其他染色
详见 `stain_knowledge.py` 中各染色类型的 `dimensions` 字段。

## 五、专业术语规范

### 通用术语
- **细胞凋亡（apoptosis）**：程序性死亡，特征为细胞缩小、染色质固缩边集、核膜出芽、凋亡小体
- **细胞坏死（necrosis）**：意外死亡，特征为膜破裂、内容物外泄、炎症反应
- **继发性坏死（secondary necrosis）**：晚期凋亡继发膜破裂
- **自噬（autophagy）**：自噬体形成、线粒体自噬（mitophagy）

### 各染色专用术语
详见 `stain_knowledge.py` 中各染色类型的 `pathology_keywords` 字段。

## 六、输出规范
- **DOCX**：使用docx-js生成，CJK字体配置 `eastAsia: "Microsoft YaHei"`，含标题、概述、逐维度分析、差异汇总表、结论
- **EXCEL**：使用openpyxl生成，含斑马纹（#FFFFFF/#F7F9FC）、表头填充、自动列宽、合并单元格
- **报告必须包含**：实验概览、逐维度对比分析、差异汇总表、专业结论与机制推断、后续实验建议

## 七、文件结构
```
/workspace/skills/medical-pathology-analysis/
├── SKILL.md                      # 本说明文档
├── stain_knowledge.py            # 18+1种染色知识库（维度、术语、prompt）
└── pathology_analysis.py         # 核心自动化脚本（预处理、分组、报告生成）
```

## 八、使用示例

### 示例1：TEM电镜分析（WT vs KO）
```bash
python3 pathology_analysis.py --input uploaded.zip --stain TEM --output ./output
# AI视觉分析后填写 TEM_analysis_template.json
python3 pathology_analysis.py --report --stain TEM --data ./output/TEM_analysis_template.json --output ./output
```

### 示例2：HE染色分析（Control vs Model）
```bash
python3 pathology_analysis.py --input he_images.zip --stain HE --output ./he_output
# AI视觉分析后填写 HE_analysis_template.json
python3 pathology_analysis.py --report --stain HE --data ./he_output/HE_analysis_template.json --output ./he_output
```

### 示例3：Masson染色分析（Sham vs Model）
```bash
python3 pathology_analysis.py --input masson.zip --stain Masson --output ./masson_output
python3 pathology_analysis.py --report --stain Masson --data ./masson_output/Masson_analysis_template.json --output ./masson_output
```

### 示例4：仅生成某染色的分析模板
```bash
python3 pathology_analysis.py --stain IHC --template --output ./templates
```

### 示例5：列出所有支持的染色类型
```bash
python3 pathology_analysis.py --list-stains --output .
```
