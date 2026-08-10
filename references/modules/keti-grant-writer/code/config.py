from datetime import datetime

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
配置文件 v12
v12变更（在v11基础上）：
  - 新增 MAX_REFERENCES = 37，参考文献数量改为30-37篇范围检查（不再严格写死30篇）
  - extract_elements()改进：优先精确中文关键词匹配，避免部分匹配导致疾病/机制识别错误
  - 立项依据字数要求从6000-8000字调整为4000-6000字（目标约5000字）
  - 参考文献超过37篇时自动截取，不足30篇时自动补充

v10变更（在v9基础上）：
  - 修复copy_paragraph/copy_paragraph_to_doc：深度复制rPr XML，完整保留模板颜色（蓝色/红色等）
  - 所有提示词增加禁止箭头符号、禁止双引号概念、减少AI腔调的语言规范要求
  - 立项依据提示词末尾增加立项依据完成后自检步骤
  - step1_prompts.txt末尾增加全文完成后检查提示词模板
  - 面上/青年/地区项目均适用上述改进

v9变更（在v8基础上）：
  - 地区项目新增7个部分的提示词生成：
      2.2 研究目标、2.3 关键科学问题、3.1 研究方案（原2.2）、
      3.2 技术路线、3.3 关键技术说明、3.4 可行性分析、5.2 预期研究成果
  - 面上/青年项目保持v7完全兼容
  - 地区项目输出文档结构与地区基金完成模板完全对应

v7变更：
  - 删除Claude/OpenAI API调用相关代码（Biomni直接撰写）
  - 立项依据+研究内容合并为单一Word文档
  - 研究内容PMID标记格式改为 PMID: XXX（不替换为编号，不列参考文献）
  - 修复format_preliminary_work排序崩溃（非纯数字key）
  - 修复search_and_prepare_literature类型安全
  - MIN_REFERENCES统一从config导入
"""

# ============================================================================
# 质量控制常量
# ============================================================================
MIN_REFERENCES = 30  # 立项依据参考文献最低要求篇数（不足则自动补充）
MAX_REFERENCES = 37  # 立项依据参考文献最高要求篇数（30-37篇均可接受）

# PubMed API配置
PUBMED_API_KEY = "ce2e0cc4a353daa59786b693e75bf6e39408"
PUBMED_BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
PUBMED_TOOL = "grant_proposal_writer"
PUBMED_EMAIL = "research@example.com"

# ============================================================================
# 项目类型配置
# ============================================================================
PROJECT_TYPES = {
    "面上": {
        "template": "面上项目.docx",
        "duration_years": 4,
        "start_year": 2027,   # v6: 年度计划从2027年1月1日开始
        "end_year": 2030,
        "plan_period": "2027年1月1日-2030年12月31日",
        "annual_period_fmt": "{start_year}年1月-{end_year}年12月",
        # 立项依据插入位置：在此标记后插入，到下一标记前结束
        "rationale_marker_start": "（为什么要开展此项研究，研究的科学技术价值如何）",
        "rationale_marker_end": "（二）研究内容：",
        # 研究内容插入位置（写入立项依据docx的"（二）研究内容："标题下）
        "research_content_marker_start": "（二）研究内容：",
        "research_content_marker_end": "（三）研究基础：",
    },
    "青年": {
        "template": "青年项目.docx",
        "duration_years": 3,
        "start_year": 2027,   # v6: 年度计划从2027年1月1日开始
        "end_year": 2029,
        "plan_period": "2027年1月1日-2029年12月31日",
        "annual_period_fmt": "{start_year}年1月-{end_year}年12月",
        "rationale_marker_start": "（为什么要开展此项研究，研究的科学技术价值如何）",
        "rationale_marker_end": "（二）研究内容：",
        "research_content_marker_start": "（二）研究内容：",
        "research_content_marker_end": "（三）研究基础：",
    },
    "地区": {
        "template": "地区项目.docx",
        "duration_years": 4,
        "start_year": 2027,   # v6: 年度计划从2027年1月1日开始
        "end_year": 2030,
        "plan_period": "2027年1月1日-2030年12月31日",
        "annual_period_fmt": "{start_year}年1月-{end_year}年12月",
        # 地区项目标记（精确匹配模板中的文字）
        # 立项依据：插入在"1. 项目的立项依据"之后，到"2. 项目的研究内容"之前
        "rationale_marker_start": "1. 项目的立项依据",
        "rationale_marker_end": "2. 项目的研究内容",
        # 研究内容：写入立项依据docx的"2. 项目的研究内容"标题下
        # 覆盖模板中的3/4/5条（研究方案/特色创新/年度计划），因为这些内容已整合进2.2/2.3/2.4
        "research_content_marker_start": "2. 项目的研究内容",
        "research_content_marker_end": "（二）研究基础与工作条件",
    },
    "省课题": {
        "template": "海南省自然科学基金面上项目模板.docx",
        "duration_years": 3,
        "start_year": datetime.now().year + 1,
        "end_year": datetime.now().year + 3,
        "plan_period": f"{datetime.now().year + 1}年1月-{datetime.now().year + 3}年12月",
        "annual_period_fmt": "{start_year}年1月-{end_year}年12月",
        "rationale_marker_start": "1.项目的立项依据",
        "rationale_marker_end": "2.项目的研究内容、研究目标,以及拟解决的关键科学问题。",
        "research_content_marker_start": "2.1 研究内容",
        "research_content_marker_end": "2.2 研究目标",
    },
}

# ============================================================================
# 疾病关键词（中文 -> 英文检索词列表）
# ============================================================================
DISEASE_KEYWORDS = {
    # 肿瘤
    "胰腺癌": ["pancreatic cancer", "pancreatic ductal adenocarcinoma", "PDAC"],
    "肝细胞癌": ["hepatocellular carcinoma", "HCC", "liver cancer"],
    "肺癌": ["lung cancer", "non-small cell lung cancer", "NSCLC"],
    "乳腺癌": ["breast cancer", "breast tumor"],
    "结直肠癌": ["colorectal cancer", "colon cancer", "CRC"],
    "胃癌": ["gastric cancer", "stomach cancer"],
    "食管癌": ["esophageal cancer"],
    "宫颈癌": ["cervical cancer"],
    "卵巢癌": ["ovarian cancer"],
    "前列腺癌": ["prostate cancer"],
    "膀胱癌": ["bladder cancer"],
    "肾癌": ["renal cell carcinoma", "kidney cancer"],
    "甲状腺癌": ["thyroid cancer"],
    "淋巴瘤": ["lymphoma"],
    "白血病": ["leukemia"],
    "黑色素瘤": ["melanoma"],
    "胶质瘤": ["glioma", "glioblastoma"],
    "子宫内膜癌": ["endometrial cancer", "endometrial carcinoma", "uterine corpus cancer"],
    # 心血管
    "心肌梗死": ["myocardial infarction", "MI", "heart attack"],
    "心力衰竭": ["heart failure", "HF", "cardiac failure"],
    "糖尿病心肌病": ["diabetic cardiomyopathy", "DCM"],
    "动脉粥样硬化": ["atherosclerosis"],
    "高血压": ["hypertension", "high blood pressure"],
    # 神经系统
    "脊髓损伤": ["spinal cord injury", "SCI"],
    "阿尔茨海默病": ["Alzheimer's disease", "AD", "dementia"],
    "帕金森病": ["Parkinson's disease", "PD"],
    "脑卒中": ["stroke", "cerebral infarction", "ischemic stroke"],
    "脑出血": ["intracerebral hemorrhage", "ICH"],
    # 代谢
    "糖尿病": ["diabetes mellitus", "type 2 diabetes", "T2DM"],
    "非酒精性脂肪肝": ["non-alcoholic fatty liver disease", "NAFLD", "NASH"],
    "肥胖": ["obesity"],
    # 炎症/免疫
    "类风湿关节炎": ["rheumatoid arthritis", "RA"],
    "系统性红斑狼疮": ["systemic lupus erythematosus", "SLE"],
    "炎症性肠病": ["inflammatory bowel disease", "IBD", "Crohn's disease"],
    # 肝脏
    "肝纤维化": ["liver fibrosis", "hepatic fibrosis"],
    "肝硬化": ["liver cirrhosis", "hepatic cirrhosis"],
}

# ============================================================================
# 机制关键词
# ============================================================================
MECHANISM_KEYWORDS = {
    # 细胞死亡
    "铁死亡": ["ferroptosis", "iron-dependent cell death"],
    "PANoptosis": ["PANoptosis", "programmed cell death"],
    "泛凋亡": ["PANoptosis"],
    "凋亡": ["apoptosis", "programmed cell death"],
    "坏死性凋亡": ["necroptosis", "RIPK3", "MLKL"],
    "焦亡": ["pyroptosis", "GSDMD", "inflammasome"],
    "自噬": ["autophagy", "autophagic cell death"],
    "铜死亡": ["cuproptosis", "copper-induced cell death"],
    "双硫死亡": ["disulfidptosis"],
    # 代谢
    "线粒体功能障碍": ["mitochondrial dysfunction", "mitochondrial damage"],
    "线粒体能量稳态": ["mitochondrial energy homeostasis", "ATP synthesis"],
    "线粒体动力学": ["mitochondrial dynamics", "mitochondrial fission fusion"],
    "糖代谢": ["glucose metabolism", "glycolysis", "Warburg effect"],
    "脂质代谢": ["lipid metabolism", "lipid peroxidation"],
    "氧化应激": ["oxidative stress", "ROS", "reactive oxygen species"],
    # 免疫
    "免疫逃逸": ["immune evasion", "immune escape", "immunosuppression"],
    "肿瘤免疫微环境": ["tumor immune microenvironment", "TIME", "tumor immunity"],
    "免疫检查点": ["immune checkpoint", "PD-1", "PD-L1", "CTLA-4"],
    "CD8+T细胞": ["CD8+ T cell", "cytotoxic T lymphocyte", "CTL"],
    "MDSC": ["myeloid-derived suppressor cells", "MDSC", "immunosuppression"],
    # 信号通路
    "Wnt信号通路": ["Wnt signaling", "beta-catenin"],
    "NF-κB信号通路": ["NF-κB signaling", "nuclear factor kappa B"],
    "PI3K/AKT信号通路": ["PI3K/AKT signaling", "mTOR pathway"],
    "MAPK信号通路": ["MAPK signaling", "ERK pathway"],
    "TGF-β信号通路": ["TGF-beta signaling", "Smad pathway"],
    # 表观遗传
    "泛素化": ["ubiquitination", "ubiquitin proteasome"],
    "去泛素化": ["deubiquitination", "deubiquitinase", "DUB"],
    "甲基化": ["methylation", "DNA methylation", "histone methylation"],
    "乙酰化": ["acetylation", "histone acetylation"],
    "m6A修饰": ["m6A modification", "RNA methylation", "METTL3"],
    # 其他
    "上皮间质转化": ["epithelial-mesenchymal transition", "EMT"],
    "血管生成": ["angiogenesis", "VEGF"],
    "淋巴管生成": ["lymphangiogenesis", "lymphatic vessel formation", "VEGFR-3"],
    "肿瘤转移": ["tumor metastasis", "cancer invasion"],
    "DNA损伤修复": ["DNA damage repair", "DDR"],
}

# ============================================================================
# 靶点关键词
# ============================================================================
TARGET_KEYWORDS = {
    # 泛素化相关
    "HERC1": ["HERC1", "HECT domain E3 ubiquitin ligase"],
    "HERC2": ["HERC2", "HECT E3 ubiquitin ligase"],
    "MDM2": ["MDM2", "E3 ubiquitin ligase MDM2"],
    "TRIM": ["TRIM protein", "tripartite motif"],
    # 转录因子
    "SOX9": ["SOX9", "SRY-box transcription factor 9"],
    "SOX2": ["SOX2", "SRY-box transcription factor 2"],
    "ZIC5": ["ZIC5", "zinc finger protein ZIC5"],
    "Six2": ["Six2", "sine oculis homeobox 2"],
    "EP300": ["EP300", "p300", "E1A binding protein p300"],
    "Nrf2": ["Nrf2", "NFE2L2", "nuclear factor erythroid 2"],
    "HIF-1α": ["HIF-1alpha", "HIF1A", "hypoxia inducible factor"],
    "NF-κB": ["NF-κB", "NFKB", "nuclear factor kappa B"],
    "p53": ["TP53", "tumor protein p53"],
    "MYC": ["MYC", "c-Myc", "proto-oncogene"],
    # 免疫检查点
    "PD-L1": ["PD-L1", "CD274", "programmed death ligand 1"],
    "PD-1": ["PD-1", "PDCD1", "programmed cell death protein 1"],
    "CD47": ["CD47", "integrin associated protein", "don't eat me signal"],
    "CTLA-4": ["CTLA-4", "cytotoxic T-lymphocyte antigen 4"],
    # 代谢靶点
    "GPX4": ["GPX4", "glutathione peroxidase 4"],
    "SLC7A11": ["SLC7A11", "xCT", "cystine glutamate transporter"],
    "ATP5IF1": ["ATP5IF1", "ATPIF1", "ATP synthase inhibitory factor"],
    "NCOA4": ["NCOA4", "nuclear receptor coactivator 4", "ferritinophagy"],
    "DRP1": ["DRP1", "dynamin-related protein 1", "mitochondrial fission"],
    # 激酶
    "AMPK": ["AMPK", "AMP-activated protein kinase"],
    "mTOR": ["mTOR", "mechanistic target of rapamycin"],
    "SIRT1": ["SIRT1", "sirtuin 1", "NAD-dependent deacetylase"],
    "RIPK3": ["RIPK3", "receptor-interacting protein kinase 3"],
    "ZBP1": ["ZBP1", "Z-DNA binding protein 1", "DAI"],
    # 其他
    "GSDMD": ["GSDMD", "gasdermin D", "pyroptosis"],
    "MLKL": ["MLKL", "mixed lineage kinase domain-like"],
    "Caspase-1": ["Caspase-1", "CASP1", "inflammasome"],
    "Caspase-3": ["Caspase-3", "CASP3", "apoptosis"],
    "ADAM17": ["ADAM17", "TACE", "a disintegrin and metalloproteinase 17"],
    "VEGFR-3": ["VEGFR-3", "VEGFC receptor", "FLT4", "vascular endothelial growth factor receptor 3"],
    "CA72-4": ["CA72-4", "TAG-72", "gastric cancer antigen 72-4"],
}

# ============================================================================
# 中医药关键词
# ============================================================================
TCM_KEYWORDS = {
    "栝楼桂枝颗粒": ["Gualou Guizhi Granule", "GLGZ"],
    "归龙汤": ["Guilong decoction", "Guilong Tang"],
    "黄芪甲苷": ["Astragaloside IV", "AS-IV"],
    "黄芪": ["Astragalus", "Huangqi", "Astragalus membranaceus"],
    "人参皂苷": ["Ginsenoside", "Panax ginseng"],
    "丹参酮": ["Tanshinone", "Salvia miltiorrhiza"],
    "丹参": ["Salvia miltiorrhiza", "Danshen"],
    "黄连素": ["Berberine", "BBR"],
    "补阳还五汤": ["Buyang Huanwu Decoction"],
    "六味地黄丸": ["Liuwei Dihuang pill", "Rehmannia"],
    "当归": ["Angelica sinensis", "Danggui"],
    "川芎": ["Ligusticum chuanxiong", "Chuanxiong"],
    "白术": ["Atractylodes macrocephala", "Baizhu"],
    "茯苓": ["Poria cocos", "Fuling"],
    "甘草": ["Glycyrrhiza", "licorice", "Gancao"],
}

# ============================================================================
# 文档格式配置
# ============================================================================
from docx.shared import Pt, Cm

DOC_FORMAT = {
    "chinese_font": "宋体",
    "english_font": "Times New Roman",
    "font_size": Pt(12),       # 小四 = 12pt
    "line_spacing": 1.5,       # 1.5倍行距
    "first_line_indent": Cm(0.74),  # 2字符 ≈ 0.74cm
    "space_before": Pt(0),
    "space_after": Pt(0),
}
