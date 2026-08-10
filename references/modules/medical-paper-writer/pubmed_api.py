#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PubMed API 文献检索模块 v3

功能：
1. 通过PubMed API搜索和获取文献
2. 生成完整的NBIB格式文件（包含所有必要字段）
3. 确保所有文献都是真实存在于PubMed数据库中的

v3更新：
- 新增format_literature_for_prompt_with_pmid()函数，要求AI使用PMID引用
- 确保引用与参考文献严格对应

关键逻辑：
- 使用NCBI E-utilities API (esearch + efetch)
- 只返回真实存在的PubMed文献
- NBIB格式完整，可直接导入EndNote/Zotero
"""

import os
import time
import requests
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple
from datetime import datetime

# ============================================================================
# 配置参数（支持环境变量覆盖）
# ============================================================================
# NCBI_API_KEY  : NCBI E-utilities API key（可选，无 key 时自动降级为限速模式）
# NCBI_EMAIL    : 联系邮箱（NCBI 要求提供，建议设置为真实邮箱）
# NCBI_TOOL     : 工具标识名

PUBMED_API_KEY = os.environ.get(
    "NCBI_API_KEY", "ce2e0cc4a353daa59786b693e75bf6e39408"
)
PUBMED_BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
PUBMED_TOOL = os.environ.get("NCBI_TOOL", "medical_paper_writer")
PUBMED_EMAIL = os.environ.get("NCBI_EMAIL", "research@example.com")

# 无 API key 时 NCBI 限制 3 req/s，有 key 时 10 req/s
_NO_KEY_DELAY = 0.4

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
        """生成行内引用格式：(Author et al., Year)"""
        return f"({self.first_author} et al., {self.year})"

    def to_vancouver(self) -> str:
        """
        生成Vancouver格式参考文献

        格式：作者. 标题. 期刊, 年份; 卷(期): 页码. doi: xxx. PMID: xxx.
        """
        # 处理作者（超过3个显示et al）
        authors_list = self.authors.split(";")
        if len(authors_list) > 3:
            authors_fmt = ", ".join([a.strip() for a in authors_list[:3]]) + ", et al"
        else:
            authors_fmt = ", ".join([a.strip() for a in authors_list])

        # 构建引用
        result = f"{authors_fmt}. {self.title}"
        if not result.endswith("."):
            result += "."

        # 期刊信息
        journal_name = self.journal_abbrev or self.journal
        result += f" {journal_name}"

        if self.year:
            result += f", {self.year}"
        if self.volume:
            result += f"; {self.volume}"
            if self.issue:
                result += f"({self.issue})"
        if self.pages:
            result += f": {self.pages}"
        result += "."

        # DOI和PMID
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
    # 空查询防御：NCBI 对空 term 会返回随机最新文献，污染文献池
    if not query or not query.strip():
        return []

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
    }
    if PUBMED_API_KEY:
        params["api_key"] = PUBMED_API_KEY

    for attempt in range(MAX_RETRIES):
        try:
            resp = requests.get(
                f"{PUBMED_BASE_URL}/esearch.fcgi",
                params=params,
                timeout=30
            )
            # API key 无效（400）时降级为无 key 模式重试一次
            if resp.status_code == 400 and params.get("api_key"):
                print("  ⚠️ NCBI API key 无效（400），降级为无 key 模式重试")
                params.pop("api_key", None)
                time.sleep(_NO_KEY_DELAY)
                continue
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
    }
    if PUBMED_API_KEY:
        params["api_key"] = PUBMED_API_KEY

    for attempt in range(MAX_RETRIES):
        try:
            resp = requests.get(
                f"{PUBMED_BASE_URL}/efetch.fcgi",
                params=params,
                timeout=60
            )
            if resp.status_code == 400 and params.get("api_key"):
                print("  ⚠️ NCBI API key 无效（400），降级为无 key 模式重试")
                params.pop("api_key", None)
                time.sleep(_NO_KEY_DELAY)
                continue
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
    max_per_query: int = 10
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
