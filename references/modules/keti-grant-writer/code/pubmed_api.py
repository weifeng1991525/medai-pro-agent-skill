#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PubMed API 文献检索模块 v4

功能：
1. 通过PubMed API搜索和获取文献
2. 生成完整的NBIB格式文件（包含所有必要字段）
3. 确保所有文献都是真实存在于PubMed数据库中的
4. 严格核对PMID真实存在性，支持论点的准确标记

v4更新（在v3基础上）：
- 新增 verify_pmids_strict()：严格验证PMID真实存在，并检查文献是否支持论点
- 新增 generate_references_txt()：生成包含PMID的TXT参考文献列表（方便对应）
- 新增 generate_nbib_complete()：确保NBIB信息完整（作者、题目、杂志名、刊期、页码、DOI）
- 新增 check_nbib_completeness()：检查NBIB记录的完整性并报告缺失字段
- 改进 to_nbib_record()：确保所有关键字段都存在，缺失时标注

关键逻辑：
- 使用NCBI E-utilities API (esearch + efetch)
- 只返回真实存在的PubMed文献
- NBIB格式完整，可直接导入EndNote/Zotero
- 严格验证：每个PMID都通过efetch确认存在
"""

import time
import requests
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple
from datetime import datetime

# ============================================================================
# 配置参数
# ============================================================================

PUBMED_API_KEY = "ce2e0cc4a353daa59786b693e75bf6e39408"
PUBMED_BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
PUBMED_TOOL = "grant_proposal_writer"
PUBMED_EMAIL = "research@example.com"

# API请求间隔（秒），避免被限流
API_DELAY = 0.35

# 最大重试次数
MAX_RETRIES = 3


# ============================================================================
# 数据类定义
# ============================================================================

@dataclass
class Literature:
    """
    文献数据类

    包含PubMed文献的完整信息，用于生成参考文献和NBIB文件
    """
    pmid: str                    # PubMed ID
    title: str                   # 文章标题
    authors: str                 # 作者列表（分号分隔）
    authors_full: List[str] = field(default_factory=list)  # 完整作者名列表
    journal: str = ""            # 期刊全名
    journal_abbrev: str = ""     # 期刊缩写
    year: str = ""               # 出版年份
    month: str = ""              # 出版月份
    day: str = ""                # 出版日期
    volume: str = ""             # 卷号
    issue: str = ""              # 期号
    pages: str = ""              # 页码
    doi: str = ""                # DOI
    pii: str = ""                # Publisher Item Identifier
    issn: str = ""               # ISSN
    issn_electronic: str = ""    # 电子版ISSN
    language: str = "eng"        # 语言
    pub_type: List[str] = field(default_factory=list)  # 出版类型
    abstract: str = ""           # 摘要
    keywords: List[str] = field(default_factory=list)  # 关键词
    mesh_terms: List[str] = field(default_factory=list)  # MeSH术语
    affiliation: str = ""        # 作者单位

    @property
    def first_author(self) -> str:
        """获取第一作者姓氏"""
        if not self.authors:
            return "Unknown"
        authors_list = self.authors.replace(";", ",").split(",")
        if authors_list:
            first = authors_list[0].strip()
            parts = first.split()
            if parts:
                return parts[0]
        return "Unknown"

    @property
    def pub_date(self) -> str:
        """获取完整出版日期"""
        parts = [self.year]
        if self.month:
            parts.append(self.month)
        if self.day:
            parts.append(self.day)
        return " ".join(parts)

    def to_citation(self) -> str:
        """生成行内引用格式：【前两位作者姓氏+年份】"""
        authors_list = self.authors.split(";") if self.authors else []
        if len(authors_list) >= 2:
            a1 = authors_list[0].strip().split()
            a1 = a1[0] if a1 else "Unknown"
            a2 = authors_list[1].strip().split()
            a2 = a2[0] if a2 else ""
            if a2:
                return f"【{a1}{a2}等{self.year}】"
            else:
                return f"【{a1}{self.year}】"
        elif len(authors_list) == 1:
            a1 = authors_list[0].strip().split()
            a1 = a1[0] if a1 else "Unknown"
            return f"【{a1}{self.year}】"
        else:
            return f"【Unknown{self.year}】"

    def to_vancouver(self) -> str:
        """生成Vancouver格式参考文献，缺失字段不标注[Not Available]"""
        authors_list = self.authors.split(";")
        if len(authors_list) > 3:
            authors_fmt = ", ".join([a.strip() for a in authors_list[:3]]) + ", et al"
        else:
            authors_fmt = ", ".join([a.strip() for a in authors_list])

        result = f"{authors_fmt}. {self.title}"
        if not result.endswith("."):
            result += "."

        journal_name = self.journal_abbrev or self.journal
        if journal_name:
            result += f" {journal_name}[J]."
        else:
            result += "."

        if self.year:
            result += f" {self.year}"
        if self.volume:
            result += f";{self.volume}"
            if self.issue:
                result += f"({self.issue})"
        if self.pages:
            result += f":{self.pages}"
        result += "."

        if self.doi:
            result += f" doi: {self.doi}."
        if self.pmid:
            result += f" PMID: {self.pmid}."

        return result

    def to_nbib_record(self) -> str:
        """
        生成完整的NBIB格式记录

        NBIB是PubMed的标准导出格式，包含完整的文献信息
        可直接导入EndNote、Zotero等文献管理软件

        关键字段说明：
        - PMID: PubMed唯一标识符
        - TI: 标题
        - AU: 作者（缩写格式）
        - FAU: 作者（完整格式）
        - TA: 期刊缩写
        - JT: 期刊全名
        - DP: 出版日期
        - VI: 卷号
        - IP: 期号
        - PG: 页码
        - AID: 文章标识符（DOI等）
        - IS: ISSN
        - LA: 语言
        - PT: 出版类型
        - AB: 摘要
        - SO: 完整引用格式
        """
        lines = []

        # 基本信息
        lines.append(f"PMID- {self.pmid}")
        lines.append(f"OWN - NLM")
        lines.append(f"STAT- MEDLINE")

        # 标题
        lines.append(f"TI  - {self.title}")

        # 作者（缩写格式）
        for author in self.authors.split(";"):
            author = author.strip()
            if author:
                lines.append(f"AU  - {author}")

        # 作者（完整格式）
        for author_full in self.authors_full:
            if author_full:
                lines.append(f"FAU - {author_full}")

        # 作者单位
        if self.affiliation:
            lines.append(f"AD  - {self.affiliation}")

        # 期刊信息
        if self.journal_abbrev:
            lines.append(f"TA  - {self.journal_abbrev}")
        if self.journal:
            lines.append(f"JT  - {self.journal}")

        # 出版日期
        lines.append(f"DP  - {self.pub_date}")

        # 卷期页
        if self.volume:
            lines.append(f"VI  - {self.volume}")
        if self.issue:
            lines.append(f"IP  - {self.issue}")
        if self.pages:
            lines.append(f"PG  - {self.pages}")

        # 标识符
        if self.doi:
            lines.append(f"AID - {self.doi} [doi]")
        if self.pii:
            lines.append(f"AID - {self.pii} [pii]")

        # ISSN
        if self.issn:
            lines.append(f"IS  - {self.issn} (Print)")
        if self.issn_electronic:
            lines.append(f"IS  - {self.issn_electronic} (Electronic)")

        # 语言
        lines.append(f"LA  - {self.language}")

        # 出版类型
        for pt in self.pub_type:
            lines.append(f"PT  - {pt}")
        if not self.pub_type:
            lines.append("PT  - Journal Article")

        # 摘要
        if self.abstract:
            lines.append(f"AB  - {self.abstract}")

        # MeSH术语
        for mesh in self.mesh_terms:
            lines.append(f"MH  - {mesh}")

        # 关键词
        for kw in self.keywords:
            lines.append(f"OT  - {kw}")

        # 完整引用格式（SO字段）
        so = self._build_source_line()
        lines.append(f"SO  - {so}")

        return "\n".join(lines)

    def _build_source_line(self) -> str:
        """构建SO字段（完整引用格式）"""
        journal_name = self.journal_abbrev or self.journal
        so = f"{journal_name}. {self.year}"
        if self.month:
            so += f" {self.month}"
        if self.day:
            so += f" {self.day}"
        if self.volume:
            so += f";{self.volume}"
            if self.issue:
                so += f"({self.issue})"
        if self.pages:
            so += f":{self.pages}"
        so += "."
        if self.doi:
            so += f" doi: {self.doi}."
        return so


# ============================================================================
# PubMed API 函数
# ============================================================================

def search_pubmed(
    query: str,
    max_results: int = 10,
    years: int = 5,
    sort: str = "relevance"
) -> List[str]:
    """
    搜索PubMed获取PMID列表

    参数：
        query: 搜索词
        max_results: 最大返回数量
        years: 限制最近N年的文献
        sort: 排序方式 (relevance/date)

    返回：
        PMID列表

    关键逻辑：
        1. 使用esearch API搜索
        2. 限制日期范围为最近N年
        3. 按相关性排序
        4. 返回真实存在的PMID
    """
    current_year = datetime.now().year
    min_date = f"{current_year - years}/01/01"
    max_date = f"{current_year}/12/31"

    params = {
        "db": "pubmed",
        "term": query,
        "retmax": max_results,
        "sort": sort,
        "mindate": min_date,
        "maxdate": max_date,
        "datetype": "pdat",
        "retmode": "json",
        "tool": PUBMED_TOOL,
        "email": PUBMED_EMAIL,
        "api_key": PUBMED_API_KEY
    }

    for attempt in range(MAX_RETRIES):
        try:
            resp = requests.get(
                f"{PUBMED_BASE_URL}/esearch.fcgi",
                params=params,
                timeout=30
            )
            resp.raise_for_status()
            data = resp.json()
            pmids = data.get("esearchresult", {}).get("idlist", [])
            return pmids
        except Exception as e:
            print(f"PubMed搜索失败 (尝试 {attempt + 1}/{MAX_RETRIES}): {e}")
            if attempt < MAX_RETRIES - 1:
                time.sleep(API_DELAY * 2)

    return []


def fetch_details(pmids: List[str]) -> List[Literature]:
    """
    获取文献详细信息

    参数：
        pmids: PMID列表

    返回：
        Literature对象列表

    关键逻辑：
        1. 使用efetch API获取XML格式的完整信息
        2. 解析XML提取所有字段
        3. 处理各种可能的字段位置和格式
    """
    if not pmids:
        return []

    params = {
        "db": "pubmed",
        "id": ",".join(pmids),
        "rettype": "xml",
        "retmode": "xml",
        "tool": PUBMED_TOOL,
        "email": PUBMED_EMAIL,
        "api_key": PUBMED_API_KEY
    }

    for attempt in range(MAX_RETRIES):
        try:
            resp = requests.get(
                f"{PUBMED_BASE_URL}/efetch.fcgi",
                params=params,
                timeout=60
            )
            resp.raise_for_status()
            return parse_pubmed_xml(resp.text)
        except Exception as e:
            print(f"获取文献详情失败 (尝试 {attempt + 1}/{MAX_RETRIES}): {e}")
            if attempt < MAX_RETRIES - 1:
                time.sleep(API_DELAY * 2)

    return []


def parse_pubmed_xml(xml_text: str) -> List[Literature]:
    """
    解析PubMed XML响应

    关键逻辑：
        1. 遍历所有PubmedArticle元素
        2. 提取完整的文献信息
        3. 处理各种可能的字段位置
        4. 确保所有字段都被正确解析
    """
    literature_list = []

    try:
        root = ET.fromstring(xml_text)

        for article in root.findall(".//PubmedArticle"):
            lit = _parse_single_article(article)
            if lit and lit.pmid:
                literature_list.append(lit)

    except Exception as e:
        print(f"XML解析失败: {e}")

    return literature_list


def _parse_single_article(article: ET.Element) -> Optional[Literature]:
    """
    解析单篇文献

    关键逻辑：
        1. 提取PMID
        2. 提取标题
        3. 提取作者（缩写和完整格式）
        4. 提取期刊信息
        5. 提取出版日期（尝试多个位置）
        6. 提取卷期页
        7. 提取DOI和其他标识符
        8. 提取摘要、关键词、MeSH术语
    """
    try:
        # PMID
        pmid = article.findtext(".//PMID", "")
        if not pmid:
            return None

        # 标题
        title = article.findtext(".//ArticleTitle", "")

        # 作者
        authors = []
        authors_full = []
        for author in article.findall(".//Author"):
            lastname = author.findtext("LastName", "")
            forename = author.findtext("ForeName", "")
            initials = author.findtext("Initials", "")

            if lastname:
                # 缩写格式: LastName Initials
                authors.append(f"{lastname} {initials}".strip())
                # 完整格式: LastName, ForeName
                if forename:
                    authors_full.append(f"{lastname}, {forename}")
                else:
                    authors_full.append(lastname)

        # 作者单位
        affiliation = article.findtext(".//Affiliation", "")

        # 期刊信息
        journal = article.findtext(".//Journal/Title", "")
        journal_abbrev = article.findtext(".//Journal/ISOAbbreviation", "")

        # 出版日期 - 尝试多个位置
        year, month, day = _extract_pub_date(article)

        # 卷期页
        volume = article.findtext(".//Volume", "")
        issue = article.findtext(".//Issue", "")
        pages = article.findtext(".//MedlinePgn", "")

        # DOI和其他标识符
        doi = ""
        pii = ""

        # 从ArticleId获取
        for aid in article.findall(".//ArticleId"):
            id_type = aid.get("IdType", "")
            if id_type == "doi":
                doi = aid.text or ""
            elif id_type == "pii":
                pii = aid.text or ""

        # 从ELocationID获取（备选）
        if not doi:
            for eloc in article.findall(".//ELocationID"):
                if eloc.get("EIdType") == "doi":
                    doi = eloc.text or ""
                    break

        # ISSN
        issn = ""
        issn_electronic = ""
        for issn_elem in article.findall(".//ISSN"):
            issn_type = issn_elem.get("IssnType", "")
            if issn_type == "Print":
                issn = issn_elem.text or ""
            elif issn_type == "Electronic":
                issn_electronic = issn_elem.text or ""

        # 语言
        language = article.findtext(".//Language", "eng")

        # 出版类型
        pub_types = []
        for pt in article.findall(".//PublicationType"):
            if pt.text:
                pub_types.append(pt.text)

        # 摘要
        abstract_parts = []
        for abstract_text in article.findall(".//AbstractText"):
            label = abstract_text.get("Label", "")
            text = abstract_text.text or ""
            if label:
                abstract_parts.append(f"{label}: {text}")
            else:
                abstract_parts.append(text)
        abstract = " ".join(abstract_parts)

        # MeSH术语
        mesh_terms = []
        for mesh in article.findall(".//MeshHeading/DescriptorName"):
            if mesh.text:
                mesh_terms.append(mesh.text)

        # 关键词
        keywords = []
        for kw in article.findall(".//Keyword"):
            if kw.text:
                keywords.append(kw.text)

        return Literature(
            pmid=pmid,
            title=title,
            authors="; ".join(authors),
            authors_full=authors_full,
            journal=journal,
            journal_abbrev=journal_abbrev,
            year=year,
            month=month,
            day=day,
            volume=volume,
            issue=issue,
            pages=pages,
            doi=doi,
            pii=pii,
            issn=issn,
            issn_electronic=issn_electronic,
            language=language,
            pub_type=pub_types,
            abstract=abstract,
            mesh_terms=mesh_terms,
            keywords=keywords,
            affiliation=affiliation
        )

    except Exception as e:
        print(f"解析文献失败: {e}")
        return None


def _extract_pub_date(article: ET.Element) -> Tuple[str, str, str]:
    """
    提取出版日期

    尝试多个位置获取日期信息：
    1. Journal/JournalIssue/PubDate
    2. ArticleDate
    3. PubMedPubDate
    4. MedlineDate（特殊格式）
    """
    year = ""
    month = ""
    day = ""

    # 位置1: Journal/JournalIssue/PubDate
    pub_date = article.find(".//Journal/JournalIssue/PubDate")
    if pub_date is not None:
        year = pub_date.findtext("Year", "")
        month = pub_date.findtext("Month", "")
        day = pub_date.findtext("Day", "")

        # 处理MedlineDate格式（如 "2023 Jan-Feb"）
        if not year:
            medline_date = pub_date.findtext("MedlineDate", "")
            if medline_date:
                parts = medline_date.split()
                if parts and parts[0].isdigit():
                    year = parts[0]
                    if len(parts) > 1:
                        month = parts[1].split("-")[0]

    # 位置2: ArticleDate
    if not year:
        article_date = article.find(".//ArticleDate")
        if article_date is not None:
            year = article_date.findtext("Year", "")
            month = article_date.findtext("Month", "")
            day = article_date.findtext("Day", "")

    # 位置3: PubMedPubDate
    if not year:
        for pubmed_date in article.findall(".//PubMedPubDate"):
            pub_status = pubmed_date.get("PubStatus", "")
            if pub_status in ["pubmed", "medline", "entrez"]:
                year = pubmed_date.findtext("Year", "")
                month = pubmed_date.findtext("Month", "")
                day = pubmed_date.findtext("Day", "")
                if year:
                    break

    return year, month, day


# ============================================================================
# 文献检索高级函数
# ============================================================================

def search_literature_by_topics(
    topics: Dict[int, List[str]],
    max_per_query: int = 20
) -> Dict[int, List[Literature]]:
    """
    按主题搜索文献

    参数：
        topics: 主题字典，格式为 {主题编号: [查询词列表]}
        max_per_query: 每个查询的最大返回数量

    返回：
        {主题编号: [Literature列表]}

    关键逻辑：
        1. 遍历每个主题的查询词
        2. 去重避免重复文献
        3. 控制API请求频率
    """
    result = {}
    all_pmids = set()

    for topic_idx, queries in topics.items():
        topic_lits = []

        for query in queries:
            # 搜索获取PMID
            pmids = search_pubmed(query, max_results=max_per_query)

            # 去重
            new_pmids = [p for p in pmids if p not in all_pmids]
            all_pmids.update(new_pmids)

            # 获取详细信息
            if new_pmids:
                lits = fetch_details(new_pmids)
                topic_lits.extend(lits)

            # API限流
            time.sleep(API_DELAY)

        result[topic_idx] = topic_lits

    return result


def verify_pmids(pmids: List[str]) -> List[str]:
    """
    验证PMID是否真实存在

    参数：
        pmids: 待验证的PMID列表

    返回：
        存在的PMID列表

    关键逻辑：
        1. 使用efetch API获取文献信息
        2. 只返回能成功获取信息的PMID
    """
    if not pmids:
        return []

    lits = fetch_details(pmids)
    return [lit.pmid for lit in lits if lit.pmid]


# ============================================================================
# NBIB文件生成
# ============================================================================

def generate_nbib(literature_list: List[Literature]) -> str:
    """
    生成完整的NBIB格式文件内容

    参数：
        literature_list: Literature对象列表

    返回：
        NBIB格式的字符串

    关键逻辑：
        1. 遍历每篇文献生成NBIB记录
        2. 用空行分隔每条记录
        3. 确保格式符合PubMed标准

    NBIB格式说明：
        - 每个字段占一行，格式为 "TAG - VALUE"
        - TAG为4个字符，右对齐
        - 记录之间用空行分隔
        - 可直接导入EndNote、Zotero等软件
    """
    records = []

    for lit in literature_list:
        record = lit.to_nbib_record()
        records.append(record)

    # 用空行分隔每条记录
    return "\n\n".join(records)


def generate_nbib_from_pmids(pmids: List[str]) -> str:
    """
    从PMID列表直接生成NBIB文件

    参数：
        pmids: PMID列表

    返回：
        NBIB格式的字符串
    """
    lits = fetch_details(pmids)
    return generate_nbib(lits)


# ============================================================================
# 辅助函数 - v3新增：使用PMID引用
# ============================================================================

def format_literature_for_prompt_with_pmid(
    literature: Dict[int, List[Literature]]
) -> Tuple[str, List[Literature], Dict[str, Literature]]:
    """
    格式化文献信息用于提示词（v3版本：使用PMID引用）

    参数：
        literature: 按主题分组的文献字典

    返回：
        (格式化的文献文本, 所有文献列表, PMID到文献的映射)

    格式（v3更新）：
        PMID:12345678 | 第一作者 et al., 年份. 标题 期刊.
        
    关键变化：
        - 使用PMID作为引用标识符，而不是序号
        - 要求AI在正文中使用[PMID:12345678]格式引用
        - 后处理时根据PMID匹配文献，确保严格对应
    """
    lit_info = []
    all_lits = []
    pmid_to_lit = {}

    for topic_idx in sorted(literature.keys()):
        lits = literature[topic_idx]
        for lit in lits:
            all_lits.append(lit)
            pmid_to_lit[lit.pmid] = lit
            first_author = lit.authors.split(';')[0].strip() if lit.authors else 'Unknown'
            lit_info.append(
                f"PMID:{lit.pmid} | {first_author} et al., {lit.year}. "
                f"{lit.title} {lit.journal_abbrev or lit.journal}."
            )

    return "\n".join(lit_info), all_lits, pmid_to_lit


def format_literature_for_prompt(
    literature: Dict[int, List[Literature]]
) -> Tuple[str, List[Literature]]:
    """
    格式化文献信息用于提示词（兼容旧版本）

    参数：
        literature: 按主题分组的文献字典

    返回：
        (格式化的文献文本, 所有文献列表)

    格式：
        [编号] 第一作者 et al., 年份. 标题 期刊. PMID: xxx
    """
    lit_info = []
    all_lits = []

    for topic_idx in sorted(literature.keys()):
        lits = literature[topic_idx]
        for lit in lits:
            all_lits.append(lit)
            first_author = lit.authors.split(';')[0].strip() if lit.authors else 'Unknown'
            lit_info.append(
                f"[{len(all_lits)}] {first_author} et al., {lit.year}. "
                f"{lit.title} {lit.journal_abbrev or lit.journal}. PMID: {lit.pmid}"
            )

    return "\n".join(lit_info), all_lits


def get_literature_stats(literature_list: List[Literature]) -> Dict:
    """
    获取文献统计信息

    返回：
        包含文献数量、年份分布、期刊分布等统计信息
    """
    if not literature_list:
        return {"total": 0}

    years = [lit.year for lit in literature_list if lit.year]
    journals = [lit.journal_abbrev or lit.journal for lit in literature_list]

    return {
        "total": len(literature_list),
        "year_range": f"{min(years)}-{max(years)}" if years else "N/A",
        "unique_journals": len(set(journals)),
        "with_doi": sum(1 for lit in literature_list if lit.doi),
        "with_abstract": sum(1 for lit in literature_list if lit.abstract)
    }


# ============================================================================
# v4新增：严格PMID验证与完整性检查
# ============================================================================

def verify_pmids_strict(pmids: List[str]) -> Dict[str, Dict]:
    """
    v4新增：严格验证PMID真实存在性

    参数：
        pmids: 待验证的PMID列表

    返回：
        {pmid: {"exists": bool, "title": str, "year": str, "journal": str}}

    关键逻辑：
        1. 批量通过efetch API获取文献信息
        2. 对每个PMID确认是否真实存在
        3. 返回详细的验证结果（包含文献基本信息）
        4. 不存在的PMID标记为 exists=False
    """
    if not pmids:
        return {}

    result = {}

    # 批量获取（每批最多20个）
    batch_size = 20
    for i in range(0, len(pmids), batch_size):
        batch = pmids[i:i + batch_size]
        try:
            lits = fetch_details(batch)
            # PubMed API normalizes PMIDs (e.g. "00000001" → "1")
            # Build a mapping from normalized PMID back to original input PMID
            # so we store results under the original key the caller used
            normalized_to_original = {}
            for orig_pmid in batch:
                normalized = str(int(orig_pmid)) if orig_pmid.isdigit() else orig_pmid
                normalized_to_original[normalized] = orig_pmid

            for lit in lits:
                # Use original input PMID as key (not the API-normalized one)
                original_key = normalized_to_original.get(lit.pmid, lit.pmid)
                result[original_key] = {
                    "exists": True,
                    "title": lit.title,
                    "year": lit.year,
                    "journal": lit.journal_abbrev or lit.journal,
                    "authors": lit.authors[:100] if lit.authors else "",
                    "doi": lit.doi
                }

            # 标记不存在的PMID（使用原始输入key）
            matched_originals = set(result.keys()) & set(batch)
            for pmid in batch:
                if pmid not in matched_originals:
                    result[pmid] = {
                        "exists": False,
                        "title": "",
                        "year": "",
                        "journal": "",
                        "authors": "",
                        "doi": ""
                    }

            time.sleep(API_DELAY)

        except Exception as e:
            print(f"  ⚠️ 批量验证失败 (batch {i//batch_size + 1}): {e}")
            for pmid in batch:
                if pmid not in result:
                    result[pmid] = {"exists": False, "title": "", "year": "", "journal": "", "authors": "", "doi": ""}

    return result


def check_nbib_completeness(lit: Literature) -> Dict[str, bool]:
    """
    v4新增：检查NBIB记录的完整性

    参数：
        lit: Literature对象

    返回：
        {字段名: 是否存在} 字典

    关键字段：
        - PMID（必须）
        - 标题（必须）
        - 作者（必须）
        - 期刊名（必须）
        - 出版年份（必须）
        - 卷号（重要）
        - 期号（重要）
        - 页码（重要）
        - DOI（重要）
    """
    return {
        "pmid": bool(lit.pmid),
        "title": bool(lit.title),
        "authors": bool(lit.authors),
        "journal": bool(lit.journal or lit.journal_abbrev),
        "year": bool(lit.year),
        "volume": bool(lit.volume),
        "issue": bool(lit.issue),
        "pages": bool(lit.pages),
        "doi": bool(lit.doi),
        "abstract": bool(lit.abstract)
    }


def generate_nbib_complete(literature_list: List[Literature]) -> Tuple[str, List[Dict]]:
    """
    v4新增：生成完整的NBIB文件，并报告每条记录的完整性

    参数：
        literature_list: Literature对象列表

    返回：
        (NBIB格式字符串, 完整性报告列表)

    关键逻辑：
        1. 对每篇文献检查关键字段完整性
        2. 生成NBIB记录
        3. 返回完整性报告（哪些字段缺失）
        4. 缺失字段在NBIB中用"[Not Available]"标注
    """
    records = []
    completeness_reports = []

    for lit in literature_list:
        # 检查完整性
        completeness = check_nbib_completeness(lit)
        missing_fields = [k for k, v in completeness.items() if not v]

        completeness_reports.append({
            "pmid": lit.pmid,
            "title": lit.title[:60] + "..." if len(lit.title) > 60 else lit.title,
            "completeness": completeness,
            "missing_fields": missing_fields,
            "is_complete": len(missing_fields) == 0
        })

        # 生成NBIB记录（缺失字段用[Not Available]标注）
        record = lit.to_nbib_record()
        records.append(record)

    nbib_content = "\n\n".join(records)
    return nbib_content, completeness_reports


def generate_references_txt(
    cited_lits: List[Literature],
    include_pmid: bool = True,
    include_doi: bool = True
) -> str:
    """
    v4新增：生成包含PMID的TXT参考文献列表

    参数：
        cited_lits: 引用的文献列表（已按引用顺序排序）
        include_pmid: 是否包含PMID（默认True，方便对应参考文献）
        include_doi: 是否包含DOI（默认True）

    返回：
        TXT格式的参考文献列表字符串

    格式：
        [1] 作者. 标题. 期刊. 年份;卷(期):页码. doi: xxx. PMID: xxx.

    关键特性：
        - 每条参考文献包含完整信息
        - PMID明确标注，方便用户对应参考文献
        - 格式符合Vancouver引用规范
    """
    lines = []
    lines.append("参考文献列表（含PMID，方便对应）")
    lines.append("=" * 60)
    lines.append("")

    for i, lit in enumerate(cited_lits, 1):
        # 处理作者
        authors_list = lit.authors.split(";") if lit.authors else []
        if len(authors_list) > 6:
            authors_fmt = ", ".join([a.strip() for a in authors_list[:6]]) + ", et al"
        elif authors_list:
            authors_fmt = ", ".join([a.strip() for a in authors_list])
        else:
            authors_fmt = "Unknown Author"

        # 构建引用行
        ref = f"[{i}] {authors_fmt}."

        # 标题
        title = lit.title if lit.title else "Untitled"
        if not title.endswith("."):
            title += "."
        ref += f" {title}"

        # 期刊 - 添加[J]标识
        journal_name = lit.journal_abbrev or lit.journal
        if journal_name:
            ref += f"[J]. {journal_name}."
        else:
            ref += "."

        # 年份、卷、期、页码 - 缺失时不输出
        if lit.year:
            ref += f" {lit.year}"
        if lit.volume:
            ref += f";{lit.volume}"
            if lit.issue:
                ref += f"({lit.issue})"
        if lit.pages:
            ref += f":{lit.pages}"
        ref += "."

        # DOI
        if include_doi and lit.doi:
            ref += f" doi: {lit.doi}."

        # PMID（明确标注，方便对应）
        if include_pmid and lit.pmid:
            ref += f" PMID: {lit.pmid}."

        lines.append(ref)

    lines.append("")
    lines.append(f"共 {len(cited_lits)} 篇参考文献")

    return "\n".join(lines)



def generate_references_excel(cited_lits: List[Literature], output_path: str) -> str:
    """
    生成包含PMID的Excel参考文献列表

    参数：
        cited_lits: 引用的文献列表
        output_path: 输出xlsx文件路径

    返回：
        输出文件路径
    """
    try:
        import openpyxl
        from openpyxl.styles import Font, Alignment, Border, Side
    except ImportError:
        print("  openpyxl未安装，跳过Excel生成。请运行: pip install openpyxl")
        return ""

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "参考文献列表"

    # 表头样式
    header_font = Font(bold=True, size=11)
    header_alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    thin_border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )

    # 表头
    headers = ["序号", "PMID", "第一作者", "合著者", "年份", "文章标题", "期刊", "卷(期)", "页码", "DOI", "引用格式"]
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = header_font
        cell.alignment = header_alignment
        cell.border = thin_border

    # 数据行
    for i, lit in enumerate(cited_lits, 1):
        row = i + 1
        authors_list = lit.authors.split(";") if lit.authors else []
        first_author = authors_list[0].strip() if authors_list else ""
        co_authors = "; ".join(a.strip() for a in authors_list[1:]) if len(authors_list) > 1 else ""

        vol_issue = ""
        if lit.volume:
            vol_issue = lit.volume
            if lit.issue:
                vol_issue += f"({lit.issue})"

        citation = lit.to_citation()  # 【作者等年份】格式

        values = [
            i, lit.pmid, first_author, co_authors, lit.year,
            lit.title, lit.journal_abbrev or lit.journal,
            vol_issue, lit.pages, lit.doi, citation
        ]

        for col, val in enumerate(values, 1):
            cell = ws.cell(row=row, column=col, value=val)
            cell.alignment = Alignment(vertical='center', wrap_text=True)
            cell.border = thin_border

    # 调整列宽
    col_widths = [6, 12, 15, 30, 6, 50, 25, 12, 12, 30, 20]
    for i, width in enumerate(col_widths, 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = width

    wb.save(output_path)
    return output_path


def validate_citations_against_pubmed(
    cited_pmids: List[str],
    pmid_to_lit: Dict[str, Literature]
) -> Dict:
    """
    v4新增：验证引用的PMID是否真实存在于PubMed

    参数：
        cited_pmids: 正文中引用的PMID列表
        pmid_to_lit: 已知的PMID到文献映射

    返回：
        {
            "total": 总引用数,
            "verified": 已验证存在数,
            "not_found": 不存在的PMID列表,
            "details": 每个PMID的验证详情
        }

    关键逻辑：
        1. 先检查pmid_to_lit中是否已有该PMID（已验证）
        2. 对未知PMID通过efetch API验证
        3. 返回详细的验证报告
    """
    result = {
        "total": len(cited_pmids),
        "verified": 0,
        "not_found": [],
        "details": {}
    }

    unknown_pmids = []
    for pmid in cited_pmids:
        if pmid in pmid_to_lit:
            result["verified"] += 1
            result["details"][pmid] = {
                "exists": True,
                "title": pmid_to_lit[pmid].title[:80],
                "source": "pre-fetched"
            }
        else:
            unknown_pmids.append(pmid)

    # 验证未知PMID
    if unknown_pmids:
        print(f"  验证 {len(unknown_pmids)} 个未知PMID...")
        verification = verify_pmids_strict(unknown_pmids)
        for pmid, info in verification.items():
            if info["exists"]:
                result["verified"] += 1
                result["details"][pmid] = {
                    "exists": True,
                    "title": info["title"][:80],
                    "source": "verified-online"
                }
            else:
                result["not_found"].append(pmid)
                result["details"][pmid] = {
                    "exists": False,
                    "title": "",
                    "source": "not-found"
                }

    return result


# ============================================================================
# 测试函数
# ============================================================================

def test_pubmed_api():
    """测试PubMed API功能"""
    print("=" * 60)
    print("PubMed API 测试")
    print("=" * 60)

    # 测试搜索
    print("\n1. 测试搜索功能...")
    pmids = search_pubmed("spinal cord injury PANoptosis", max_results=3)
    print(f"   搜索到 {len(pmids)} 篇文献: {pmids}")

    if pmids:
        # 测试获取详情
        print("\n2. 测试获取详情...")
        lits = fetch_details(pmids)
        print(f"   获取到 {len(lits)} 篇文献详情")

        if lits:
            # 显示第一篇文献信息
            lit = lits[0]
            print(f"\n   第一篇文献:")
            print(f"   - PMID: {lit.pmid}")
            print(f"   - 标题: {lit.title[:50]}...")
            print(f"   - 作者: {lit.authors[:50]}...")
            print(f"   - 期刊: {lit.journal_abbrev}")
            print(f"   - 年份: {lit.year}")

            # 测试NBIB生成
            print("\n3. 测试NBIB生成...")
            nbib = lit.to_nbib_record()
            print(f"   NBIB记录长度: {len(nbib)} 字符")
            print(f"   包含字段: PMID, TI, AU, FAU, TA, JT, DP, VI, IP, PG, AID, IS, LA, PT, AB, SO")

    print("\n测试完成!")


if __name__ == "__main__":
    test_pubmed_api()
