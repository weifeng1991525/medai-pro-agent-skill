#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
config.py — 稿件完善技能全局配置
"""

# ============================================================================
# 修订模式配置
# ============================================================================
REVISION = {
    "author": "Biomni-Reviser",
    "date_fmt": "%Y-%m-%dT%H:%M:%SZ",
}

# ============================================================================
# 质量检查配置
# ============================================================================
QUALITY = {
    "ai_tone_words": [
        "值得注意的是", "不可忽视的是", "毋庸置疑", "显而易见",
        "不言而喻", "令人瞩目",
        "深入探讨", "全面分析", "系统研究", "深刻揭示",
        "充分说明", "有效证明", "大力推进", "积极探索",
        "It is worth noting that", "It should be noted that",
        "It is important to note that",
        "It is well known that", "As is well known,",
    ],
    "forbidden_symbols": ["→", "←", "↑", "↓", "↗", "↘", "↙", "↖", "⇒", "⇐", "⇑", "⇓"],
    "quoted_concept_pattern": r'["\u201c][^"\u201c\u201d]{2,20}["\u201d]',
    "min_satisfaction_score": 80,
}

# ============================================================================
# 输出文件命名配置
# ============================================================================
OUTPUT = {
    "problems_suffix": "_problems",
    "issues_suffix": "_issues",
    "revision_plan_suffix": "_revision_plan",
    "tracked_suffix": "_tracked",
    "clean_suffix": "_clean",
    "summary_suffix": "_revision_summary",
    "quality_report_suffix": "_quality_report",
}

# ============================================================================
# 文档分析配置
# ============================================================================
DOC_ANALYSIS = {
    "ref_section_keywords": [
        "参考文献", "References", "REFERENCES",
        "文献", "引用文献", "参考资料",
    ],
    "inline_ref_pattern": r'[\[\(](\d+(?:\s*[,，]\s*\d+)*(?:\s*[-–]\s*\d+)?)[\]\)]',
    "ref_entry_pattern": r'^\s*\[?(\d+)\]?[\.\s、]',
    # 上标数字引用识别（EndNote/Word 引用域常见样式，如正文上标 15 或 27,28）
    "superscript_ref_enabled": True,
}

# ============================================================================
# 文档类型识别配置（基金申请书 vs 论文稿件）
# ============================================================================
DOC_TYPE_DETECTION = {
    "grant_keywords": [
        "课题申请书", "国家自然科学基金", "NSFC", "项目申请书",
        "研究内容", "研究方案", "创新点", "可行性分析",
        "预期成果", "经费预算", "研究基础", "立项依据",
        "技术路线", "年度计划", "研究目标",
    ],
    "manuscript_keywords": [
        "Abstract", "Introduction", "Methods", "Results",
        "Discussion", "Conclusion", "Figure Legends",
        "摘要", "引言", "方法", "结果", "讨论", "结论",
        "材料与方法", "临床资料",
    ],
    # 基金申请书跳过的完整性检查项
    "grant_skip_checks": [
        "competing_interests", "data_availability", "acknowledgements",
        "author_contributions",
    ],
}

# ============================================================================
# 性能配置
# ============================================================================
PERFORMANCE = {
    "auto_fast_max_nonempty_paragraphs": 120,
    "auto_fast_max_chars": 60000,
    "llm_batch_size": 5,
    "fast_log_preview_items": 5,
}

# ============================================================================
# 八维度审稿配置
# ============================================================================
REVIEW_DIMENSIONS = {
    "1_descriptive": {
        "name_cn": "描述性规范",
        "name_en": "Descriptive Norms",
        "engine": "rule",
        "severity_default": "medium",
    },
    "2_terminology": {
        "name_cn": "术语与缩写",
        "name_en": "Terminology & Abbreviations",
        "engine": "rule",
        "severity_default": "medium",
    },
    "3_methodology": {
        "name_cn": "专业性与方法学",
        "name_en": "Professionalism & Methodology",
        "engine": "rule",
        "severity_default": "medium",
    },
    "4_statistics": {
        "name_cn": "统计学规范",
        "name_en": "Statistical Norms",
        "engine": "rule",
        "severity_default": "medium",
    },
    "5_scientific": {
        "name_cn": "科学性与逻辑",
        "name_en": "Scientific Rigor & Logic",
        "engine": "llm",
        "severity_default": "fatal",
    },
    "6_references": {
        "name_cn": "文献与引用",
        "name_en": "References & Citations",
        "engine": "rule",
        "severity_default": "medium",
    },
    "7_completeness": {
        "name_cn": "完整性与伦理",
        "name_en": "Completeness & Ethics",
        "engine": "rule",
        "severity_default": "medium",
    },
    "8_language": {
        "name_cn": "语言表达",
        "name_en": "Language Expression",
        "engine": "llm",
        "severity_default": "medium",
    },
}

# ============================================================================
# 评分权重
# ============================================================================
SCORING = {
    "innovation_weight": 0.25,
    "scientific_weight": 0.30,
    "writing_weight": 0.25,
    "logic_weight": 0.20,
}

# ============================================================================
# 语言润色配置
# ============================================================================
POLISH = {
    "en_redundant_phrases": [
        ("It is worth noting that ", ""),
        ("It should be noted that ", ""),
        ("It is important to note that ", ""),
        ("In order to ", "To "),
        ("A total of ", ""),
        ("Due to the fact that ", "Because "),
        ("At the present time ", "Currently, "),
        ("In the present study", "In this study"),
        ("has been shown to ", ""),
        ("was found to be ", "was "),
        ("were found to be ", "were "),
        ("It has been demonstrated that ", ""),
        ("On the other hand, ", "Conversely, "),
        ("In addition, ", "Additionally, "),
        ("As a matter of fact, ", ""),
        ("For the purpose of ", "To "),
        ("With regard to ", "Regarding "),
        ("In terms of ", "For "),
        ("a large number of ", "many "),
        ("a small number of ", "few "),
        ("in the case of ", "for "),
    ],
    "en_chinglish_patterns": [
        (r"play\s+a\s+(?:important|crucial|key|vital|significant)\s+role\s+in",
         "contribute to / are involved in"),
        (r"has\s+a\s+close\s+relationship\s+with",
         "is closely associated with"),
        (r"the\s+results\s+of\s+this\s+study\s+showed\s+that",
         "this study showed that"),
        (r"our\s+research\s+results\s+indicate",
         "our findings indicate"),
        (r"with\s+the\s+development\s+of",
         "as ... has developed"),
        (r"more\s+and\s+more",
         "increasingly"),
        (r"broad\s+prospects",
         "promising prospects"),
        (r"has\s+been\s+widely\s+studied",
         "has been extensively studied"),
    ],
    "en_tense_rules": {
        "methods_past": True,
        "results_past": True,
        "discussion_present": True,
    },
}

# ============================================================================
# 内容安全过滤配置
# ============================================================================
CONTENT_SAFETY = {
    # 禁止自动修改的数值数据模式（正则）
    "protected_data_patterns": [
        r'mean\s*±?\s*\d+',          # mean ± SD
        r'\d+\.\d+\s*±',            # 28.9 ±
        r'p\s*[<>]\s*0\.',           # p < 0.05
        r'[Pp]\s*=\s*0?\.\d+',      # P = 0.03
        r'\d+\s*%',                   # 50%
        r'aged\s*\d+',                # aged 23
        r'n\s*=\s*\d+',              # n = 15
        r'\d+\s*(?:mg|mL|μg|mmol|years|months|days|kg|cm)',  # 测量值+单位
        r'\d+\.\d+\s*\(\d+\.\d+\)',  # 28.9 (5.2) 格式
        # Spearman/Pearson 相关系数
        r'[Rr]\s*=\s*-?\d?\.\d+',
        r'(?:Spearman|Pearson)\s*(?:rho|r)\s*=\s*-?\d?\.\d+',
        # Ljung-Box 检验 P 值
        r'Ljung[-\s]?Box\s*(?:[Pp]\s*[=<>]|test)\s*0?\.\d+',
        # t/F/χ² 统计量
        r'[Tt]\s*=\s*-?\d+\.?\d*',
        r'[Ff]\s*=\s*\d+\.?\d*',
        r'[χΧ]\s*[²2]?\s*=\s*\d+\.?\d*',
        # 95% CI
        r'95%\s*[Cc][Ii]\s*[=:]\s*[\d.]+\s*[-–to]+\s*[\d.]+',
        # OR/HR
        r'(?:OR|HR)\s*=\s*\d+\.?\d*',
        # 参考文献标记（保留 EndNote/域链接，禁止当普通文字 del/ins）
        r'\[\d+(?:\s*[,，]\s*\d+)*(?:\s*[-–]\s*\d+)?\]',  # [14] / [1,2] / [3-5]
        # 伦理批号 / 试验登记号 / 基金号（预防性保护）
        r'IRB[\s:]*\d+',
        r'伦理[\s批号]*\d+',
        r'NCT\d{8}',
        r'ChiCTR\d+',
        r'(?:No\.?|编号)\s*\d{6,}',
    ],
    # 禁止自动修改的引用语标记
    "quote_markers": ['"', '"', '"', '"', '「', '」', '『', '』'],
    # 纯删除的最大允许长度（超过此长度的纯删除视为内容删除，需人工确认）
    "max_pure_delete_length": 10,
    # 允许自动修改的问题类型（白名单）
    "safe_issue_types": [
        "标点混用", "格式", "拼写错误", "标点-撇号不一致",
        "标点-中英文标点混用", "格式-连字符不一致",
        "格式-箭头符号", "格式-范围表述不一致", "术语不一致",
        "内容冗余-句子重复", "内容冗余-段落内重复",
    ],
    # 参考文献标记正则（供 revision_planner / word_reviser / language_polisher 共用）
    "citation_marker_pattern": r'\[\d+(?:\s*[,，]\s*\d+)*(?:\s*[-–]\s*\d+)?\]',
}

# ============================================================================
# DOCX标准格式配置
# ============================================================================
DOCX_FORMAT = {
    "font_size_pt": 12.0,           # 小四
    "font_cn": "宋体",
    "font_en": "Times New Roman",
    "line_spacing": 1.5,
    "space_before_pt": 0.0,
    "space_after_pt": 0.0,
    "first_line_indent_chars": 2.0,
}

# ============================================================================
# 格式标记 Token 系统配置
# ============================================================================
FORMAT_TOKENS = {
    "bold_open": "<<B>>",
    "bold_close": "<</B>>",
    "italic_open": "<<I>>",
    "italic_close": "<</I>>",
    "sup_open": "<<SUP>>",
    "sup_close": "<</SUP>>",
    "sub_open": "<<SUB>>",
    "sub_close": "<</SUB>>",
    "citation_pattern": r'\[\[CIT\d+:(\[\d+(?:\s*[,，]\s*\d+)*(?:\s*[-–]\s*\d+)?\])\]\]',
    "citation_id_pattern": r'CIT(\d+)',
}

# ============================================================================
# 双层质量门配置
# ============================================================================
QUALITY_GATES = {
    "blocking": {
        "endnote_cite_keyword": "ADDIN EN.CITE",
        "extra_bracket_pattern": r'\[\d+(?:[,，]\s*\d+)*(?:[-–]\s*\d+)?\]\]',
        "format_marker_residue_patterns": [r'<<[A-Z]+>>', r'<</[A-Z]+>>'],
        "citation_placeholder_residue": r'\[\[CIT',
        "max_chinese_before_refs_ratio": 0.15,
    },
    "review": {
        "gene_symbol_pattern": r'\b[A-Z][A-Z0-9]{1,10}[A-Z]\b',
        # 蛋白残基突变标记（如 R273H, A123T, G12C, L858R）— 不应斜体
        "protein_residue_pattern": r'\b[A-Z]\d+[A-Z]\b',
        # 蛋白变异命名格式（如 p.R273H, c.123A>T）— 不应斜体
        "protein_variant_pattern": r'\b[pc]\.\d+[A-Z]>[A-Z]\b',
        "stat_symbols": ["P", "t", "F", "n", "r", "Z", "Q"],
        "template_phrase_threshold": 3,
        "template_phrases": [
            "showed that", "were significantly", "it was found that",
            "it was observed that", "it was demonstrated that",
            "the results showed that", "our findings showed that",
        ],
        "anthropomorphic_patterns": [
            r'(?:the\s+)?\w+\s+group\s+(?:showed|demonstrated|exhibited|displayed|revealed)',
            r'(?:the\s+)?\w+\s+groups?\s+(?:formed|improved|produced|generated)',
            r'the\s+data\s+(?:demonstrated|proved|showed)',
        ],
        "causal_overstatement": [
            "directly determines", "completely proves", "irrefutably demonstrates",
            "definitively proves", "undeniably shows", "absolutely confirms",
        ],
        "figure_opener_pattern": r'Figure\s+\d+\s+showed\s+that',
        "figure_opener_threshold": 2,
    },
    "format_details": {
        "temperature_pattern": r'(\d+)\s*℃',
        "temperature_replacement": r'\1 °C',
        "centrifuge_pattern": r'(\d+)\s*×\s*g',
        "centrifuge_replacement": r'\1 × g',
        "range_pattern": r'(\d+)-(\d+)',
        "range_replacement": r'\1–\2',
        "unit_spacing": {
            "units": [
                "T", "G", "kg", "g", "mg", "μg", "ng", "mL", "μL", "L",
                "mM", "μM", "nM", "pM", "mol", "mmol", "μmol",
                "cm", "mm", "μm", "nm", "kPa", "MPa", "Pa",
                "V", "kV", "mV", "A", "mA", "μA", "W", "kW", "mW",
                "Hz", "kHz", "MHz", "GHz", "rpm", "min", "h", "s",
            ],
        },
    },
    "abbreviation": {
        "canonical_pattern": r'([A-Za-z][a-z]+(?:\s+[A-Za-z][a-z]+){0,5})\s*[\(（]\s*([A-Z]{2,})\s*[\)）]',
        "figure_legend_patterns": [
            r'([A-Z]{2,})\s*[:：]\s*([A-Za-z][a-z]+(?:\s+[A-Za-z][a-z]+){0,5})',
            r'([A-Z]{2,})\s*[,，]\s*([A-Za-z][a-z]+(?:\s+[A-Za-z][a-z]+){0,5})',
        ],
    },
}

# ============================================================================
# 学术英语母语审阅层配置
# ============================================================================
ACADEMIC_ENGLISH_REVIEW = {
    "enabled_for_english": True,
    "enabled_for_chinese": True,
    "checks": [
        "anti_chinglish",
        "academic_logic_sentence_structure",
        "subject_logic_anti_anthropomorphism",
        "causal_claim_strength",
        "terminology_consistency",
        "methods_description_conventions",
        "statistical_description_consistency",
        "reduce_template_sentences",
        "format_details",
        "final_readability_pass",
    ],
    "max_sentence_length_words": 30,
    "template_phrase_threshold": 3,
    "figure_opener_threshold": 2,
}


# ============================================================================
# 报告文档中文化映射表（供所有报告函数共享）
# ============================================================================

# 严重度中文映射
SEVERITY_CN = {
    "fatal": "致命",
    "medium": "中等",
    "minor": "轻微",
}

# 章节名英文→中文映射（覆盖 location 字段中所有出现的英文章节名）
SECTION_NAME_CN = {
    "Front Matter": "前言部分",
    "Abstract": "摘要",
    "Keywords": "关键词",
    "Introduction": "引言",
    "Materials and Methods": "材料与方法",
    "Results": "结果",
    "Discussion": "讨论",
    "Conclusion": "结论",
    "References": "参考文献",
    "Figure Legends": "图注",
    "Statistical Analysis": "统计分析",
    "Abstract/Introduction": "摘要/引言",
    "Unknown": "未知",
    "Figure": "图",
    "Table": "表",
}

# 维度代码→中文名映射（去掉英文部分，保留①②等编号）
DIMENSION_NAME_CN = {
    "1_descriptive": "①描述性规范",
    "2_terminology": "②术语与缩写",
    "3_methodology": "③专业性与方法学",
    "4_statistics": "④统计学规范",
    "5_scientific": "⑤科学性与逻辑",
    "6_references": "⑥文献与引用",
    "7_completeness": "⑦完整性与伦理",
    "8_language": "⑧语言表达",
}

# ============================================================================
# COMMENTS 模式配置
# ============================================================================
COMMENTS_MODE = {
    # response_status 枚举值
    "response_statuses": {
        "addressed_in_text": "已通过文字修改解决",
        "partially_addressed": "部分通过文字修改解决",
        "author_verification_needed": "需作者核对",
        "new_data_experiment_needed": "需补充实验数据",
    },
    # 意见 header 识别正则（与 revision_fastpack.detect_comment_headers 一致）
    "reviewer_patterns": [
        r"^\s*#*\s*Reviewer\s*#?\s*(\d+)",
        r"^\s*#*\s*审稿人\s*(\d+)",
    ],
    "comment_patterns": [
        r"^\s*#*\s*Comment\s*(\d+)",
        r"^\s*#*\s*Q\s*(\d+)",
    ],
    "section_pattern": r"^\s*##+\s*(.+)",
    # LLM 提示词参数
    "llm_max_manuscript_paragraphs": 80,   # 稿件摘要最大段落数
    "llm_max_comment_chars": 500,          # 每条意见最大字符数
    "llm_max_paragraph_chars": 200,        # 稿件每段摘要最大字符数
    # 输出文件名
    "response_file": "Response_to_Reviewers.docx",
    "supplementary_file": "补充实验方案.docx",
    "extra_issues_file": "额外问题清单.docx",
    "author_checklist_file": "未能解决或需要我核对.docx",
    "comment_action_map_file": "comment_action_map.json",
    # 分组预期趋势箭头符号
    "trend_arrows": {
        "up": "↑",
        "down": "↓",
        "flat": "→",
        "none": "无变化",
    },
}

# ============================================================================
# 表格格式标准配置（SCI 三线表）
# ============================================================================
TABLE_FORMAT = {
    "font_size_pt": 12.0,            # 小四
    "font_name_en": "Times New Roman",
    "font_name_cn": "宋体",
    "font_color": "000000",           # 黑色
    "line_spacing": 1.5,
    "space_before_pt": 0.0,
    "space_after_pt": 0.0,
    "three_line_table": True,         # 三线表样式
    "border_top": True,               # 顶线
    "border_header_bottom": True,     # 表头下线
    "border_bottom": True,            # 底线
    "border_inner": False,            # 无内部竖线
    # 边框粗细（单位：1/8 pt，即 4 = 0.5pt）
    "border_size": 4,
    # 表头行索引（0-based）
    "header_row_index": 0,
}

# ============================================================================
# 统计值提取正则（供 stats_validator 使用）
# ============================================================================
STATS_PATTERNS = {
    "p_value": r'[Pp]\s*[=<>]\s*0?\.\d+',
    "r_value": r'[Rr]\s*=\s*-?\d?\.\d+',
    "t_value": r'[Tt]\s*=\s*-?\d+\.?\d*',
    "f_value": r'[Ff]\s*=\s*\d+\.?\d*',
    "chi_square": r'[χΧ]\s*[²2]?\s*=\s*\d+\.?\d*',
    "ci": r'95%\s*[Cc][Ii]\s*[=:]\s*[\d.]+\s*[-–to]+\s*[\d.]+',
    "mean_sd": r'\d+\.?\d*\s*±\s*\d+\.?\d*',
    "sample_size": r'[Nn]\s*=\s*\d+',
    "or_hr": r'(?:OR|HR)\s*=\s*\d+\.?\d*',
    # Ljung-Box 检验值
    "ljung_box": r'Ljung[-\s]?Box\s*(?:[Pp]\s*[=<>]|test)\s*0?\.\d+',
}
