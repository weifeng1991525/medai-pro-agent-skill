#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unified literature retrieval and export tool.

Primary source: PubMed (NCBI E-utilities). Default and recommended.
Optional source: Europe PMC REST API (--provider europepmc), used as a supplementary
Chinese/European biomedical literature channel (key-free, no browser). See SKILL.md
for coverage caveats (MEDLINE-indexed Chinese journals only; titles may be English-translated)."""

from __future__ import annotations

import argparse
import json
import os
import re
import time
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import requests

try:
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill

    HAS_OPENPYXL = True
except ImportError:
    HAS_OPENPYXL = False

try:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.shared import Pt

    HAS_DOCX = True
except ImportError:
    HAS_DOCX = False

PUBMED_BASE_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
EUROPEPMC_BASE_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
DEFAULT_USER_AGENT = "biomn-literature-skill/3.0"
DEFAULT_MAX_RESULTS = 50
LATEST_NOISE_QUERY = "comment[pt] OR editorial[pt] OR letter[pt] OR news[pt] OR retraction notice[pt] OR retracted publication[pt]"
CELL_DEATH_LATEST_QUERY = (
    '((ferroptosis[Title] OR pyroptosis[Title] OR necroptosis[Title] OR apoptosis[Title] '
    'OR PANoptosis[Title] OR NETosis[Title] OR "cell death"[Title] '
    'OR "programmed cell death"[Title] OR "regulated cell death"[Title] '
    'OR "cell death modalities"[Title]) NOT '
    '("programmed cell death protein 1"[Title] OR PD-1[Title] OR PD-L1[Title]))'
)
STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "into", "is",
    "it", "its", "of", "on", "or", "that", "the", "their", "these", "those", "to", "was",
    "were", "with", "this", "we", "our", "you", "your", "they", "them", "which", "than",
    "using", "use", "used", "via", "between", "after", "before", "over", "under", "within",
    "without", "not", "can", "could", "should", "may", "might", "also", "such", "have", "has",
    "had", "however", "there", "here", "been", "more", "most", "other", "new", "study", "studies",
}

SPECULATIVE_MARKERS = (
    "in conclusion",
    "overall",
    "suggest",
    "suggests",
    "may",
    "might",
    "could",
    "possibly",
    "hypothesis",
    "we hypothesize",
    "综上",
    "总之",
    "可能",
    "提示",
    "推测",
)


@dataclass
class Article:
    provider: str
    record_id: str
    title: str
    authors_full: List[str] = field(default_factory=list)
    journal: str = ""
    journal_abbrev: str = ""
    year: str = ""
    month: str = ""
    day: str = ""
    article_date: str = ""
    volume: str = ""
    issue: str = ""
    pages: str = ""
    doi: str = ""
    language: str = ""
    pub_types: List[str] = field(default_factory=list)
    keywords: List[str] = field(default_factory=list)
    mesh_terms: List[str] = field(default_factory=list)
    abstract: str = ""
    detail_url: str = ""
    source_database: str = ""
    reference_gbt: str = ""
    pmid: str = ""
    platform_id: str = ""
    export_id: str = ""
    citation_count: str = ""
    download_count: str = ""
    affiliations: List[str] = field(default_factory=list)
    fund: str = ""
    classification: str = ""


class NCBIClient:
    def __init__(
        self,
        api_key: str = "",
        email: str = "",
        tool: str = "biomn_pubmed_skill",
        timeout: int = 30,
        sleep_seconds: float = 0.34,
    ) -> None:
        self.api_key = api_key.strip()
        self.email = email.strip()
        self.tool = tool.strip() or "biomn_pubmed_skill"
        self.timeout = timeout
        self.sleep_seconds = max(0.0, sleep_seconds)
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": DEFAULT_USER_AGENT})

    def _request(self, endpoint: str, params: Dict[str, str]) -> str:
        url = f"{PUBMED_BASE_URL}/{endpoint}"
        base_params = {"db": "pubmed", "tool": self.tool}
        if self.email:
            base_params["email"] = self.email
        if self.api_key:
            base_params["api_key"] = self.api_key
        merged = {**base_params, **params}

        last_error: Optional[Exception] = None
        for attempt in range(1, 4):
            try:
                resp = self.session.get(url, params=merged, timeout=self.timeout)
                if resp.status_code in (429, 500, 502, 503, 504):
                    raise requests.HTTPError(f"HTTP {resp.status_code}")
                resp.raise_for_status()
                if self.sleep_seconds:
                    time.sleep(self.sleep_seconds)
                return resp.text
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                if attempt < 3:
                    time.sleep(1.2 * attempt)
        raise RuntimeError(f"NCBI 请求失败: endpoint={endpoint}, error={last_error}")

    def esearch(self, query: str, max_results: int = 50, sort: str = "relevance") -> List[str]:
        payload = {
            "term": query,
            "retmode": "json",
            "retmax": str(max_results),
            "sort": sort,
        }
        text = self._request("esearch.fcgi", payload)
        data = json.loads(text)
        return data.get("esearchresult", {}).get("idlist", [])

    def efetch_xml(self, pmids: Sequence[str]) -> List[Article]:
        if not pmids:
            return []
        text = self._request("efetch.fcgi", {"id": ",".join(pmids), "retmode": "xml"})
        return parse_pubmed_xml(text)

    def efetch_nbib(self, pmids: Sequence[str], chunk_size: int = 200) -> str:
        if not pmids:
            return ""
        chunks: List[str] = []
        for chunk in chunked(pmids, chunk_size):
            text = self._request(
                "efetch.fcgi",
                {"id": ",".join(chunk), "retmode": "text", "rettype": "medline"},
            )
            chunks.append(text.strip())
        return "\n\n".join([x for x in chunks if x]) + "\n"


def chunked(items: Sequence[str], size: int) -> Iterable[List[str]]:
    for i in range(0, len(items), size):
        yield list(items[i : i + size])


def clean_text(text: str) -> str:
    cleaned = (text or "").lstrip("\ufeff")
    return re.sub(r"\s+", " ", cleaned).strip()


def split_sentences(text: str) -> List[str]:
    raw = re.split(r"(?<=[.!?。！？])\s+", clean_text(text))
    return [clean_text(x) for x in raw if clean_text(x)]


def safe_filename(text: str, max_len: int = 40) -> str:
    temp = re.sub(r"[^\w\-\u4e00-\u9fff]+", "_", text.strip(), flags=re.UNICODE)
    temp = temp.strip("_") or "query"
    if len(temp) <= max_len:
        return temp
    return temp[:max_len].rstrip("_")


def contains_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text or ""))


def extract_year(text: str) -> str:
    m = re.search(r"(19|20)\d{2}", text or "")
    return m.group(0) if m else ""


def year_in_range(year_text: str, start_year: Optional[int], end_year: Optional[int]) -> bool:
    if not year_text:
        return True
    year = extract_year(year_text)
    if not year:
        return True
    year_num = int(year)
    if start_year and year_num < start_year:
        return False
    if end_year and year_num > end_year:
        return False
    return True


def build_pubmed_query(raw_query: str, start_year: Optional[int], end_year: Optional[int]) -> str:
    query = clean_text(raw_query)
    if not query:
        return query
    if start_year and end_year:
        return f"({query}) AND (\"{start_year}/01/01\"[Date - Publication] : \"{end_year}/12/31\"[Date - Publication])"
    if start_year:
        return f"({query}) AND (\"{start_year}/01/01\"[Date - Publication] : \"3000\"[Date - Publication])"
    if end_year:
        return f"({query}) AND (\"1800\"[Date - Publication] : \"{end_year}/12/31\"[Date - Publication])"
    return query


def add_pubmed_noise_filter(query: str) -> str:
    query = clean_text(query)
    if not query:
        return query
    return f"({query}) NOT ({LATEST_NOISE_QUERY})"


def parse_pubmed_xml(xml_text: str) -> List[Article]:
    root = ET.fromstring(xml_text)
    articles: List[Article] = []
    for pubmed_article in root.findall(".//PubmedArticle"):
        article = parse_single_pubmed_article(pubmed_article)
        if article and article.record_id:
            articles.append(article)
    return articles


def parse_single_pubmed_article(pubmed_article: ET.Element) -> Optional[Article]:
    medline = pubmed_article.find("./MedlineCitation")
    if medline is None:
        return None

    pmid = clean_text(medline.findtext("./PMID", default=""))
    article_node = medline.find("./Article")
    if article_node is None:
        return None

    title_node = article_node.find("./ArticleTitle")
    title = clean_text("".join(title_node.itertext()) if title_node is not None else "")

    abstract_parts: List[str] = []
    for abs_node in article_node.findall("./Abstract/AbstractText"):
        label = clean_text(abs_node.attrib.get("Label", ""))
        content = clean_text("".join(abs_node.itertext()))
        if not content:
            continue
        abstract_parts.append(f"{label}: {content}" if label else content)
    abstract = "\n".join(abstract_parts)

    authors_full: List[str] = []
    for author_node in article_node.findall("./AuthorList/Author"):
        collective = clean_text(author_node.findtext("./CollectiveName", default=""))
        if collective:
            authors_full.append(collective)
            continue
        lastname = clean_text(author_node.findtext("./LastName", default=""))
        forename = clean_text(author_node.findtext("./ForeName", default=""))
        initials = clean_text(author_node.findtext("./Initials", default=""))
        if lastname and forename:
            authors_full.append(f"{forename} {lastname}")
        elif lastname and initials:
            authors_full.append(f"{lastname} {initials}")
        elif lastname:
            authors_full.append(lastname)

    journal = clean_text(article_node.findtext("./Journal/Title", default=""))
    journal_abbrev = clean_text(article_node.findtext("./Journal/ISOAbbreviation", default=""))
    volume = clean_text(article_node.findtext("./Journal/JournalIssue/Volume", default=""))
    issue = clean_text(article_node.findtext("./Journal/JournalIssue/Issue", default=""))
    pages = clean_text(article_node.findtext("./Pagination/MedlinePgn", default=""))
    language = clean_text(article_node.findtext("./Language", default=""))
    year, month, day = extract_pub_date(article_node)
    article_date = extract_article_date(article_node)

    doi = ""
    for elocation in article_node.findall("./ELocationID"):
        if elocation.attrib.get("EIdType", "").lower() == "doi":
            doi = clean_text(elocation.text or "")
            if doi:
                break
    if not doi:
        for aid in pubmed_article.findall("./PubmedData/ArticleIdList/ArticleId"):
            if aid.attrib.get("IdType", "").lower() == "doi":
                doi = clean_text(aid.text or "")
                if doi:
                    break

    pub_types = [
        clean_text(x.text or "")
        for x in article_node.findall("./PublicationTypeList/PublicationType")
        if clean_text(x.text or "")
    ]
    keywords = [clean_text(x.text or "") for x in medline.findall("./KeywordList/Keyword") if clean_text(x.text or "")]

    mesh_terms: List[str] = []
    for mesh in medline.findall("./MeshHeadingList/MeshHeading"):
        descriptor = clean_text(mesh.findtext("./DescriptorName", default=""))
        qualifiers = [clean_text(q.text or "") for q in mesh.findall("./QualifierName") if clean_text(q.text or "")]
        if descriptor and qualifiers:
            mesh_terms.append(f"{descriptor}/{'/'.join(qualifiers)}")
        elif descriptor:
            mesh_terms.append(descriptor)

    return Article(
        provider="pubmed",
        record_id=pmid,
        pmid=pmid,
        title=title,
        authors_full=authors_full,
        journal=journal,
        journal_abbrev=journal_abbrev,
        year=year,
        month=month,
        day=day,
        article_date=article_date,
        volume=volume,
        issue=issue,
        pages=pages,
        doi=doi,
        language=language,
        pub_types=pub_types,
        keywords=keywords,
        mesh_terms=mesh_terms,
        abstract=abstract,
        detail_url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else "",
    )


def extract_pub_date(article_node: ET.Element) -> Tuple[str, str, str]:
    pub_date = article_node.find("./Journal/JournalIssue/PubDate")
    if pub_date is None:
        return "", "", ""
    year = clean_text(pub_date.findtext("./Year", default=""))
    month = clean_text(pub_date.findtext("./Month", default=""))
    day = clean_text(pub_date.findtext("./Day", default=""))
    if not year:
        medline_date = clean_text(pub_date.findtext("./MedlineDate", default=""))
        year = extract_year(medline_date)
    month_map = {
        "Jan": "01", "Feb": "02", "Mar": "03", "Apr": "04", "May": "05", "Jun": "06",
        "Jul": "07", "Aug": "08", "Sep": "09", "Oct": "10", "Nov": "11", "Dec": "12",
    }
    if month in month_map:
        month = month_map[month]
    return year, month, day


def extract_article_date(article_node: ET.Element) -> str:
    for date_node in article_node.findall("./ArticleDate"):
        year = clean_text(date_node.findtext("./Year", default=""))
        month = clean_text(date_node.findtext("./Month", default=""))
        day = clean_text(date_node.findtext("./Day", default=""))
        if year:
            return "-".join([x for x in (year, month, day) if x])
    return ""


def normalize_author_for_gbt(name: str) -> str:
    raw = clean_text(name)
    if not raw:
        return ""
    if re.search(r"[\u4e00-\u9fff]", raw):
        return raw
    if "," in raw:
        parts = [x.strip() for x in raw.split(",") if x.strip()]
        if len(parts) >= 2:
            family = parts[0]
            given = parts[1].split()
            initials = "".join([g[0].upper() for g in given if g])
            return f"{family} {initials}".strip()
    tokens = raw.split()
    if len(tokens) == 1:
        return tokens[0]
    family = tokens[-1]
    given_tokens = tokens[:-1]
    initials = "".join([t[0].upper() for t in given_tokens if t])
    return f"{family} {initials}".strip()


def format_authors_gbt(authors: Sequence[str]) -> str:
    normalized = [normalize_author_for_gbt(a) for a in authors if clean_text(a)]
    if not normalized:
        return "[作者不详]"
    if len(normalized) <= 3:
        return ", ".join(normalized)
    return ", ".join(normalized[:3]) + ", et al"


def format_reference_gbt(article: Article) -> str:
    if article.reference_gbt:
        text = clean_text(article.reference_gbt)
        text = re.sub(r"^\[\d+\]\s*", "", text)
        return text
    authors_part = format_authors_gbt(article.authors_full)
    title = article.title.rstrip(".")
    journal = article.journal or article.journal_abbrev or "[期刊未知]"
    year = article.year or "n.d."
    vi = ""
    if article.volume and article.issue:
        vi = f"{article.volume}({article.issue})"
    elif article.volume:
        vi = article.volume
    elif article.issue:
        vi = f"({article.issue})"
    ref = f"{authors_part}. {title}[J]. {journal}, {year}"
    if vi:
        ref += f", {vi}"
    if article.pages:
        ref += f": {article.pages}"
    ref += "."
    if article.doi:
        ref += f" DOI:{article.doi}."
    return clean_text(ref)


def extract_insight(article: Article, max_sentences: int = 2) -> str:
    abs_text = clean_text(article.abstract)
    if not abs_text:
        return "该文献未提供摘要，建议阅读全文获取研究设计与结论细节。"
    sentences = split_sentences(abs_text)
    picked = [s for s in sentences if clean_text(s)][:max_sentences]
    if not picked:
        return "摘要结构较短，建议结合全文评估其研究价值。"
    return " ".join(picked)


def extract_supported_claim(article: Article) -> str:
    sentences = split_sentences(article.abstract)
    if not sentences:
        return ""
    filtered = []
    for sent in sentences:
        low = sent.lower()
        if any(marker in low for marker in SPECULATIVE_MARKERS):
            continue
        filtered.append(sent)
    pool = filtered or sentences
    for sent in pool:
        if len(sent) >= 20:
            return sent
    return pool[0]


def extract_analysis_terms(article: Article) -> List[str]:
    terms: List[str] = []
    for keyword in article.keywords:
        text = clean_text(keyword)
        if text:
            terms.append(text.lower())
    english_blob = f"{article.title} {article.abstract}".lower()
    for token in re.findall(r"[a-z][a-z0-9\-]{2,}", english_blob):
        if token in STOPWORDS:
            continue
        terms.append(token)
    return terms


def analyze_articles(articles: Sequence[Article], keyword_top_n: int = 15) -> Dict[str, object]:
    year_counter: Counter[str] = Counter()
    type_counter: Counter[str] = Counter()
    keyword_counter: Counter[str] = Counter()
    provider_counter: Counter[str] = Counter()

    for art in articles:
        if art.year:
            year_counter[art.year] += 1
        if art.provider:
            provider_counter[art.provider] += 1
        for ptype in art.pub_types:
            type_counter[ptype] += 1
        for token in extract_analysis_terms(art):
            keyword_counter[token] += 1

    top_keywords = [{"keyword": k, "count": v} for k, v in keyword_counter.most_common(keyword_top_n)]
    briefs = []
    evidence_claims = []
    for art in list(articles)[:20]:
        claim = extract_supported_claim(art)
        briefs.append(
            {
                "provider": art.provider,
                "record_id": art.record_id,
                "title": art.title,
                "journal": art.journal,
                "year": art.year,
                "insight": extract_insight(art),
                "supported_claim": claim,
            }
        )
        if claim:
            evidence_claims.append(
                {
                    "provider": art.provider,
                    "record_id": art.record_id,
                    "title": art.title,
                    "journal": art.journal,
                    "year": art.year,
                    "claim": claim,
                    "reference_gbt": format_reference_gbt(art),
                }
            )

    return {
        "article_count": len(articles),
        "provider_distribution": dict(provider_counter.most_common()),
        "year_distribution": dict(sorted(year_counter.items(), key=lambda kv: kv[0])),
        "publication_type_distribution": dict(type_counter.most_common()),
        "top_keywords": top_keywords,
        "briefs": briefs,
        "evidence_claims": evidence_claims,
    }


def wrap_nbib_value(prefix: str, value: str) -> List[str]:
    clean = clean_text(value)
    if not clean:
        return []
    return [f"{prefix}- {clean}"]


def synthesize_nbib(articles: Sequence[Article]) -> str:
    blocks: List[str] = []
    for idx, art in enumerate(articles, start=1):
        lines: List[str] = []
        synthetic_id = art.record_id or f"{art.provider}_{idx}"
        lines.append(f"PMID- {synthetic_id}")
        lines.extend(wrap_nbib_value("DP  ", art.year))
        lines.extend(wrap_nbib_value("TI  ", art.title))
        for author in art.authors_full:
            lines.extend(wrap_nbib_value("AU  ", author))
        for aff in art.affiliations:
            lines.extend(wrap_nbib_value("AD  ", aff))
        lines.extend(wrap_nbib_value("JT  ", art.journal or art.journal_abbrev))
        lines.extend(wrap_nbib_value("VI  ", art.volume))
        lines.extend(wrap_nbib_value("IP  ", art.issue))
        lines.extend(wrap_nbib_value("PG  ", art.pages))
        lines.extend(wrap_nbib_value("AB  ", art.abstract))
        for keyword in art.keywords:
            lines.extend(wrap_nbib_value("OT  ", keyword))
        lines.extend(wrap_nbib_value("LA  ", art.language or ("eng" if art.provider == "pubmed" else "chi")))
        for ptype in art.pub_types:
            lines.extend(wrap_nbib_value("PT  ", ptype))
        if art.doi:
            lines.extend(wrap_nbib_value("AID ", f"{art.doi} [doi]"))
        if art.detail_url:
            lines.extend(wrap_nbib_value("AID ", f"{art.detail_url} [URL]"))
        lines.extend(wrap_nbib_value("SO  ", format_reference_gbt(art)))
        lines.append("ER  -")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def write_json(data: Dict[str, object], path: Path) -> None:
    ensure_parent(path)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def write_nbib(nbib_text: str, path: Path) -> None:
    ensure_parent(path)
    path.write_text(nbib_text, encoding="utf-8")

REQUIRED_NBIB_FIELDS = {
    "authors (AU 作者)": lambda a: bool(a.authors_full),
    "title (TI 标题)": lambda a: bool(clean_text(a.title)),
    "volume (VI 卷)": lambda a: bool(clean_text(a.volume)),
    "issue (IP 期)": lambda a: bool(clean_text(a.issue)),
    "pages (PG 页码)": lambda a: bool(clean_text(a.pages)),
}


def validate_articles_for_nbib(
    articles: Sequence[Article],
    label: str = "",
) -> List[str]:
    """Check each article for NBIB-required fields.

    Returns a list of warning messages for records missing critical fields.
    """
    warnings: List[str] = []
    for art in articles:
        record_label = art.pmid or art.record_id or "(unknown)"
        missing = [name for name, check in REQUIRED_NBIB_FIELDS.items() if not check(art)]
        if missing:
            title_snippet = (
                (clean_text(art.title)[:60] + "...")
                if clean_text(art.title)
                else "(无标题)"
            )
            warnings.append(
                f"[NBIB-{label}] 记录 {record_label} 缺失字段: "
                f"{', '.join(missing)} | {title_snippet}"
            )
    if warnings:
        print(f"[WARN] NBIB 导出前发现 {len(warnings)} 条不完整记录:")
        for w in warnings:
            print(f"  {w}")
    return warnings


def serialize_articles(articles: Sequence[Article]) -> List[Dict[str, object]]:
    serialized: List[Dict[str, object]] = []
    for article in articles:
        serialized.append(
            {
                "provider": article.provider,
                "record_id": article.record_id,
                "pmid": article.pmid,
                "platform_id": article.platform_id,
                "source_database": article.source_database,
                "title": article.title,
                "journal": article.journal,
                "year": article.year,
                "month": article.month,
                "day": article.day,
                "article_date": article.article_date,
                "doi": article.doi,
                "language": article.language,
                "publication_types": article.pub_types,
                "detail_url": article.detail_url,
            }
        )
    return serialized


def write_xlsx(articles: Sequence[Article], path: Path) -> None:
    if not HAS_OPENPYXL:
        raise RuntimeError("缺少依赖 openpyxl，请先执行: pip install openpyxl")

    ensure_parent(path)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "references"

    headers = [
        "序号",
        "文献库",
        "记录ID",
        "PubMed ID",
        "平台ID",
        "导出ID",
        "作者",
        "机构",
        "论文题目",
        "杂志名",
        "发表年份",
        "ArticleDate",
        "卷",
        "期",
        "页码",
        "DOI",
        "语言",
        "发表类型",
        "关键词",
        "MeSH词",
        "基金",
        "分类号",
        "来源数据库",
        "被引次数",
        "下载次数",
        "GB/T 7714-2015参考文献",
        "详情链接",
        "摘要",
    ]
    ws.append(headers)

    header_font = Font(bold=True, color="FFFFFF", name="Calibri")
    header_fill = PatternFill("solid", fgColor="1F4E78")
    wrap_align = Alignment(vertical="top", horizontal="left", wrap_text=True)
    for cell in ws[1]:
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = wrap_align

    for idx, art in enumerate(articles, start=1):
        ws.append(
            [
                idx,
                art.provider,
                art.record_id,
                art.pmid,
                art.platform_id,
                art.export_id,
                "; ".join(art.authors_full),
                "; ".join(art.affiliations),
                art.title,
                art.journal or art.journal_abbrev,
                art.year,
                art.article_date,
                art.volume,
                art.issue,
                art.pages,
                art.doi,
                art.language,
                "; ".join(art.pub_types),
                "; ".join(art.keywords),
                "; ".join(art.mesh_terms),
                art.fund,
                art.classification,
                art.source_database,
                art.citation_count,
                art.download_count,
                format_reference_gbt(art),
                art.detail_url,
                art.abstract,
            ]
        )

    for row in ws.iter_rows(min_row=2, max_row=ws.max_row, min_col=1, max_col=len(headers)):
        for cell in row:
            cell.alignment = wrap_align

    widths = {
        1: 6, 2: 10, 3: 18, 4: 14, 5: 18, 6: 18, 7: 26, 8: 24, 9: 40, 10: 28,
        11: 10, 12: 8, 13: 8, 14: 12, 15: 25, 16: 10, 17: 18, 18: 20, 19: 24,
        20: 18, 21: 14, 22: 16, 23: 10, 24: 10, 25: 54, 26: 36, 27: 70,
    }
    for col_idx, width in widths.items():
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_idx)].width = width

    ws.freeze_panes = "A2"
    wb.save(path)


def set_run_font(run) -> None:  # type: ignore[no-untyped-def]
    run.font.name = "Times New Roman"
    run.font.size = Pt(12)
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")


def format_paragraph(paragraph, first_line_indent: bool = True, bold_first_run: bool = False) -> None:  # type: ignore[no-untyped-def]
    pf = paragraph.paragraph_format
    pf.line_spacing = 1.5
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.first_line_indent = Pt(24) if first_line_indent else Pt(0)
    if not paragraph.runs:
        paragraph.add_run("")
    for i, run in enumerate(paragraph.runs):
        set_run_font(run)
        if bold_first_run and i == 0:
            run.bold = True


def add_superscript_citation(paragraph, citation_text: str) -> None:  # type: ignore[no-untyped-def]
    run = paragraph.add_run(citation_text)
    set_run_font(run)
    run.font.superscript = True


def add_plain_citation(paragraph, citation_text: str) -> None:  # type: ignore[no-untyped-def]
    run = paragraph.add_run(citation_text)
    set_run_font(run)


def build_docx_report(
    provider: str,
    query: str,
    built_query: str,
    articles: Sequence[Article],
    analysis: Dict[str, object],
    path: Path,
) -> None:
    if not HAS_DOCX:
        raise RuntimeError("缺少依赖 python-docx，请先执行: pip install python-docx")

    ensure_parent(path)
    doc = Document()
    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Times New Roman"
    normal_style.font.size = Pt(12)
    normal_style._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

    title = doc.add_paragraph("文献检索结果说明")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.runs[0].bold = True
    format_paragraph(title, first_line_indent=False)

    for text in (
        f"文献库：{provider}",
        f"检索主题：{query}",
        f"执行检索式：{built_query}",
        f"纳入文献数：{analysis.get('article_count', 0)}",
    ):
        p = doc.add_paragraph(text)
        format_paragraph(p)

    year_distribution = analysis.get("year_distribution", {})
    if year_distribution:
        p = doc.add_paragraph("年度分布：" + "；".join([f"{k}年 {v}篇" for k, v in year_distribution.items()]))
        format_paragraph(p)

    top_keywords = analysis.get("top_keywords", [])
    if top_keywords:
        p = doc.add_paragraph("高频主题词：" + "；".join([f"{x['keyword']}({x['count']})" for x in top_keywords]))
        format_paragraph(p)

    h = doc.add_paragraph("文献支持论点（仅基于摘要直接信息，不标注推测/总结句）：")
    format_paragraph(h, first_line_indent=False, bold_first_run=True)
    evidence_claims = analysis.get("evidence_claims", [])
    for idx, item in enumerate(evidence_claims, start=1):
        p = doc.add_paragraph(f"{idx}. {item['claim']}")
        add_superscript_citation(p, f"[{idx}]")
        format_paragraph(p)

    h = doc.add_paragraph("参考文献（按正文出现顺序）：")
    format_paragraph(h, first_line_indent=False, bold_first_run=True)
    for idx, item in enumerate(evidence_claims, start=1):
        p = doc.add_paragraph()
        add_plain_citation(p, f"[{idx}]")
        body = p.add_run(f" {item['reference_gbt']}")
        set_run_font(body)
        format_paragraph(p)

    doc.save(path)


def parse_queries(query_args: Optional[List[str]], query_file: Optional[str]) -> List[str]:
    queries: List[str] = []
    if query_args:
        queries.extend([clean_text(x) for x in query_args if clean_text(x)])
    if query_file:
        path = Path(query_file)
        if not path.exists():
            raise FileNotFoundError(f"query 文件不存在: {query_file}")
        lines = path.read_text(encoding="utf-8-sig").splitlines()
        for line in lines:
            text = clean_text(line)
            if not text or text.startswith("#"):
                continue
            queries.append(text)
    seen = set()
    deduped: List[str] = []
    for q in queries:
        if q not in seen:
            deduped.append(q)
            seen.add(q)
    return deduped


def determine_provider(query: str, requested_provider: str) -> str:
    # 默认仅检索 PubMed；Europe PMC 为可选中文/欧洲文献补充源，需显式 --provider europepmc。
    # 百度学术链路已彻底移除（无开放 API、需浏览器，沙箱不可用）。
    if requested_provider == "baidu":
        raise SystemExit("百度学术链路已移除；请使用 --provider pubmed 或 --provider europepmc")
    if requested_provider == "europepmc":
        return "europepmc"
    # "auto" 与 "pubmed" 均走 PubMed —— 默认行为保持纯 PubMed，不引入 Europe PMC
    return "pubmed"


def run_pubmed_query(
    client: NCBIClient,
    query: str,
    max_results: int,
    sort: str,
    start_year: Optional[int],
    end_year: Optional[int],
    exclude_noise: bool = False,
    include_nbib: bool = True,
) -> Tuple[str, List[Article], str]:
    built_query = build_pubmed_query(query, start_year, end_year)
    if exclude_noise:
        built_query = add_pubmed_noise_filter(built_query)
    pmids = client.esearch(built_query, max_results=max_results, sort=sort)
    articles = client.efetch_xml(pmids)
    article_map = {a.pmid: a for a in articles if a.pmid}
    ordered_articles = [article_map[x] for x in pmids if x in article_map]
    nbib_text = client.efetch_nbib(pmids) if include_nbib else ""
    return built_query, ordered_articles, nbib_text


def build_europepmc_query(query: str, start_year: Optional[int], end_year: Optional[int], lang_chi: bool) -> str:
    """Compose a Europe PMC query string with optional year range and Chinese-language filter."""
    parts = [f"({query.strip()})"]
    if lang_chi:
        parts.append('(LANG:"chi")')
    if start_year and end_year:
        parts.append(f"(PUB_YEAR:[{start_year} TO {end_year}])")
    elif start_year:
        parts.append(f"(PUB_YEAR:[{start_year} TO 3000])")
    elif end_year:
        parts.append(f"(PUB_YEAR:[1800 TO {end_year}])")
    return " AND ".join(parts)


def _epmc_get(params: Dict[str, str], timeout: int, retries: int = 3) -> Dict[str, object]:
    """GET Europe PMC search endpoint with retries; returns parsed JSON dict."""
    last_error: Optional[Exception] = None
    headers = {"User-Agent": DEFAULT_USER_AGENT}
    for attempt in range(1, retries + 1):
        try:
            resp = requests.get(EUROPEPMC_BASE_URL, params=params, timeout=timeout, headers=headers)
            if resp.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(f"HTTP {resp.status_code}")
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            if attempt < retries:
                time.sleep(1.5 * attempt)
    raise RuntimeError(f"Europe PMC 请求失败: error={last_error}")


def _epmc_to_article(rec: Dict[str, object]) -> Article:
    """Map one Europe PMC 'core' result record to the shared Article dataclass.

    Titles/abstracts are kept verbatim (MEDLINE-sourced Chinese records may carry
    English-translated titles in brackets); no machine translation is applied.
    """
    source = str(rec.get("source") or "").strip()          # MED / PMC / PPR / AGR ...
    inner_id = str(rec.get("id") or "").strip()
    pmid = str(rec.get("pmid") or "").strip()
    pmcid = str(rec.get("pmcid") or "").strip()
    doi = str(rec.get("doi") or "").strip()
    record_id = f"{source}:{inner_id}" if source and inner_id else (pmid or inner_id or doi)

    journal_info = rec.get("journalInfo") or {}
    journal_obj = journal_info.get("journal") if isinstance(journal_info, dict) else {}
    journal_obj = journal_obj if isinstance(journal_obj, dict) else {}
    journal_title = str(journal_obj.get("title") or "").strip()
    journal_abbrev = str(journal_obj.get("medlineAbbreviation") or journal_obj.get("isoabbreviation") or "").strip()
    volume = str(journal_info.get("volume") or "").strip() if isinstance(journal_info, dict) else ""
    issue = str(journal_info.get("issue") or "").strip() if isinstance(journal_info, dict) else ""

    # Authors: prefer structured authorList, fall back to authorString
    authors_full: List[str] = []
    author_list = rec.get("authorList") or {}
    if isinstance(author_list, dict):
        for a in author_list.get("author", []) or []:
            if isinstance(a, dict):
                full = clean_text(a.get("fullName") or a.get("collectiveName") or "")
                if full:
                    authors_full.append(full)
    if not authors_full and rec.get("authorString"):
        authors_full = [x.strip() for x in str(rec.get("authorString")).rstrip(".").split(",") if x.strip()]

    # Publication types
    pub_types: List[str] = []
    pt_list = rec.get("pubTypeList") or {}
    if isinstance(pt_list, dict):
        pub_types = [clean_text(x) for x in (pt_list.get("pubType") or []) if clean_text(x)]

    # Keywords / MeSH
    keywords: List[str] = []
    kw_list = rec.get("keywordList") or {}
    if isinstance(kw_list, dict):
        keywords = [clean_text(x) for x in (kw_list.get("keyword") or []) if clean_text(x)]
    mesh_terms: List[str] = []
    mesh_list = rec.get("meshHeadingList") or {}
    if isinstance(mesh_list, dict):
        for m in mesh_list.get("meshHeading", []) or []:
            if isinstance(m, dict):
                desc = clean_text(m.get("descriptorName") or "")
                if desc:
                    mesh_terms.append(desc)

    # Detail URL
    if pmid:
        detail_url = f"https://europepmc.org/article/MED/{pmid}"
    elif pmcid:
        detail_url = f"https://europepmc.org/article/PMC/{pmcid}"
    elif source and inner_id:
        detail_url = f"https://europepmc.org/article/{source}/{inner_id}"
    else:
        detail_url = ""

    return Article(
        provider="europepmc",
        record_id=record_id,
        pmid=pmid,
        title=clean_text(rec.get("title") or ""),
        authors_full=authors_full,
        journal=journal_title,
        journal_abbrev=journal_abbrev,
        year=str(rec.get("pubYear") or "").strip(),
        volume=volume,
        issue=issue,
        pages=str(rec.get("pageInfo") or "").strip(),
        doi=doi,
        language=str(rec.get("language") or "").strip(),
        pub_types=pub_types,
        keywords=keywords,
        mesh_terms=mesh_terms,
        abstract=clean_text(rec.get("abstractText") or ""),
        detail_url=detail_url,
        source_database=f"Europe PMC ({source})" if source else "Europe PMC",
    )


def run_europepmc_query(
    query: str,
    max_results: int,
    start_year: Optional[int],
    end_year: Optional[int],
    lang_chi: bool,
    timeout: int = 45,
    include_nbib: bool = True,
) -> Tuple[str, List[Article], str]:
    """Search Europe PMC and return (built_query, ordered_articles, nbib_text).

    Mirrors run_pubmed_query's return contract so the rest of the pipeline
    (analysis, xlsx/nbib/docx export, dedup, combined report) is provider-agnostic.
    """
    built_query = build_europepmc_query(query, start_year, end_year, lang_chi)
    articles: List[Article] = []
    cursor_mark = "*"
    page_size = min(max(1, max_results), 1000)
    seen_records: set = set()

    while len(articles) < max_results:
        params = {
            "query": built_query,
            "format": "json",
            "resultType": "core",
            "pageSize": str(min(page_size, max_results - len(articles))),
            "cursorMark": cursor_mark,
        }
        data = _epmc_get(params, timeout=timeout)
        result_list = data.get("resultList") or {}
        results = result_list.get("result", []) if isinstance(result_list, dict) else []
        if not results:
            break
        for rec in results:
            if not isinstance(rec, dict):
                continue
            art = _epmc_to_article(rec)
            key = f"{art.provider}:{art.record_id}"
            if key in seen_records:
                continue
            seen_records.add(key)
            articles.append(art)
            if len(articles) >= max_results:
                break
        next_cursor = data.get("nextCursorMark")
        if not next_cursor or next_cursor == cursor_mark:
            break
        cursor_mark = next_cursor

    nbib_text = synthesize_nbib(articles) if include_nbib else ""
    return built_query, articles, nbib_text


def build_report(
    provider: str,
    query: str,
    built_query: str,
    articles: Sequence[Article],
    output_files: Dict[str, str],
    analysis: Dict[str, object],
) -> Dict[str, object]:
    return {
        "provider": provider,
        "query": query,
        "built_query": built_query,
        "article_count": len(articles),
        "record_ids": [a.record_id for a in articles],
        "pmids": [a.pmid for a in articles if a.pmid],
        "articles": serialize_articles(articles),
        "output_files": output_files,
        "analysis": analysis,
    }


def build_console_summary(
    reports: Sequence[Dict[str, object]],
    combined_report: Optional[Dict[str, object]] = None,
    top_n: int = 10,
) -> Dict[str, object]:
    summary_reports: List[Dict[str, object]] = []
    for report in reports:
        analysis = report.get("analysis", {}) or {}
        articles = report.get("articles", []) or []
        summary_reports.append(
            {
                "provider": report.get("provider", ""),
                "query": report.get("query", ""),
                "built_query": report.get("built_query", ""),
                "article_count": report.get("article_count", 0),
                "top_keywords": list(analysis.get("top_keywords", []) or [])[:8],
                "briefs": list(analysis.get("briefs", []) or [])[:5],
                "evidence_claims": list(analysis.get("evidence_claims", []) or [])[:5],
                "top_articles": list(articles)[:top_n],
            }
        )

    combined_summary: Dict[str, object] = {}
    if combined_report:
        analysis = combined_report.get("analysis", {}) or {}
        articles = combined_report.get("articles", []) or []
        combined_summary = {
            "provider": combined_report.get("provider", ""),
            "query": combined_report.get("query", ""),
            "article_count": combined_report.get("article_count", 0),
            "top_keywords": list(analysis.get("top_keywords", []) or [])[:8],
            "briefs": list(analysis.get("briefs", []) or [])[:5],
            "top_articles": list(articles)[:top_n],
        }

    return {
        "mode": "summary_only",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "query_count": len(reports),
        "reports": summary_reports,
        "combined_report": combined_summary,
    }


def build_ncbi_client(args: argparse.Namespace) -> NCBIClient:
    return NCBIClient(
        api_key=args.api_key,
        email=args.email,
        tool=args.tool,
        timeout=args.timeout,
        sleep_seconds=args.sleep,
    )


def should_parallelize_pubmed(args: argparse.Namespace, queries: Sequence[str], summary_only: bool, json_only: bool) -> bool:
    if len(queries) <= 1:
        return False
    if any(determine_provider(q, args.provider) != "pubmed" for q in queries):
        return False
    return bool(args.parallel_pubmed or summary_only or json_only)


def resolve_pubmed_workers(args: argparse.Namespace, query_count: int) -> int:
    if args.max_workers and args.max_workers > 0:
        return max(1, min(args.max_workers, query_count))
    default_workers = 4 if args.api_key else 2
    return max(1, min(default_workers, query_count))


def run_single_query(
    args: argparse.Namespace,
    client: NCBIClient,
    query: str,
    outdir: Optional[Path],
    tag: str,
    export_docx: bool,
    json_only: bool,
    summary_only: bool,
) -> Tuple[Dict[str, object], List[Article], str]:
    provider = determine_provider(query, args.provider)
    include_nbib = not (json_only or summary_only)
    if provider == "europepmc":
        built_query, ordered_articles, nbib_text = run_europepmc_query(
            query=query,
            max_results=args.max_results,
            start_year=args.start_year,
            end_year=args.end_year,
            lang_chi=bool(getattr(args, "epmc_lang_chi", False)),
            timeout=int(getattr(args, "epmc_timeout", 45)),
            include_nbib=include_nbib,
        )
    else:
        built_query, ordered_articles, nbib_text = run_pubmed_query(
            client=client,
            query=query,
            max_results=args.max_results,
            sort=args.sort,
            start_year=args.start_year,
            end_year=args.end_year,
            exclude_noise=bool(getattr(args, "exclude_noise", False)),
            include_nbib=include_nbib,
        )

    xlsx_path = outdir / f"{tag}.xlsx" if outdir is not None else None
    nbib_path = outdir / f"{tag}.nbib" if outdir is not None else None
    json_path = outdir / f"{tag}.json" if outdir is not None else None
    docx_path = outdir / f"{tag}.docx" if outdir is not None else None

    if not json_only and not summary_only and xlsx_path is not None and nbib_path is not None:
        # NBIB 完整性校验：确认作者、标题、卷期号、页码齐全后再导出
        nbib_warnings = validate_articles_for_nbib(ordered_articles, label=tag)
        if nbib_warnings:
            incomplete_count = len(nbib_warnings)
            print(f"[WARN] {nbib_path.name} 存在 {incomplete_count} 条不完整记录，将继续导出但请核实")
        write_xlsx(ordered_articles, xlsx_path)
        write_nbib(nbib_text, nbib_path)

    analysis = analyze_articles(ordered_articles)
    if export_docx and not json_only and not summary_only and docx_path is not None:
        build_docx_report(provider, query, built_query, ordered_articles, analysis, docx_path)

    report = build_report(
        provider=provider,
        query=query,
        built_query=built_query,
        articles=ordered_articles,
        output_files={
            "xlsx": str(xlsx_path.resolve()) if xlsx_path is not None and not json_only and not summary_only else "",
            "nbib": str(nbib_path.resolve()) if nbib_path is not None and not json_only and not summary_only else "",
            "json": str(json_path.resolve()) if json_path is not None and not summary_only else "",
            "docx": str(docx_path.resolve()) if docx_path is not None and export_docx and not json_only and not summary_only else "",
        },
        analysis=analysis,
    )
    if not summary_only and json_path is not None:
        write_json(report, json_path)
    return report, ordered_articles, nbib_text


def build_combined_report(
    client: NCBIClient,
    reports: Sequence[Dict[str, object]],
    all_articles: Dict[str, Article],
    outdir: Optional[Path],
    prefix: str,
    timestamp: str,
    export_docx: bool,
    json_only: bool,
    summary_only: bool,
) -> Dict[str, object]:
    combined_articles = list(all_articles.values())
    combined_nbib = ""
    all_pubmed = combined_articles and all(a.provider == "pubmed" for a in combined_articles)
    if not json_only and not summary_only:
        if all_pubmed:
            combined_nbib = client.efetch_nbib([a.pmid for a in combined_articles if a.pmid])
        else:
            combined_nbib = synthesize_nbib(combined_articles)

    tag = f"{prefix}_combined_{timestamp}"
    xlsx_path = outdir / f"{tag}.xlsx" if outdir is not None else None
    nbib_path = outdir / f"{tag}.nbib" if outdir is not None else None
    json_path = outdir / f"{tag}.json" if outdir is not None else None
    docx_path = outdir / f"{tag}.docx" if outdir is not None else None

    if not json_only and not summary_only and xlsx_path is not None and nbib_path is not None:
        # NBIB 完整性校验：确认作者、标题、卷期号、页码齐全后再导出
        nbib_warnings = validate_articles_for_nbib(combined_articles, label=tag)
        if nbib_warnings:
            incomplete_count = len(nbib_warnings)
            print(f"[WARN] {nbib_path.name} 存在 {incomplete_count} 条不完整记录，将继续导出但请核实")
        write_xlsx(combined_articles, xlsx_path)
        write_nbib(combined_nbib, nbib_path)

    merged_query = " OR ".join([str(r.get("query", "")) for r in reports])
    analysis = analyze_articles(combined_articles)
    combined_provider = "mixed" if len({a.provider for a in combined_articles}) > 1 else (combined_articles[0].provider if combined_articles else "")
    if export_docx and not json_only and not summary_only and docx_path is not None:
        build_docx_report(combined_provider, merged_query, merged_query, combined_articles, analysis, docx_path)

    report = build_report(
        provider=combined_provider,
        query=merged_query,
        built_query=merged_query,
        articles=combined_articles,
        output_files={
            "xlsx": str(xlsx_path.resolve()) if xlsx_path is not None and not json_only and not summary_only else "",
            "nbib": str(nbib_path.resolve()) if nbib_path is not None and not json_only and not summary_only else "",
            "json": str(json_path.resolve()) if json_path is not None and not summary_only else "",
            "docx": str(docx_path.resolve()) if docx_path is not None and export_docx and not json_only and not summary_only else "",
        },
        analysis=analysis,
    )
    report["source_query_count"] = len(reports)
    if not summary_only and json_path is not None:
        write_json(report, json_path)
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="检索 PubMed 文献并导出 json/xlsx/nbib/docx")
    parser.add_argument("--query", action="append", help="检索词，可重复传入多次")
    parser.add_argument("--query-file", help="批量检索词文件（UTF-8，每行一个）")
    parser.add_argument("--max-results", type=int, default=DEFAULT_MAX_RESULTS, help="每个检索词最大返回数")
    parser.add_argument("--sort", choices=["relevance", "pub+date"], default="relevance", help="排序方式")
    parser.add_argument("--start-year", type=int, help="起始年份（含）")
    parser.add_argument("--end-year", type=int, help="结束年份（含）")
    parser.add_argument(
        "--latest",
        action="store_true",
        help="最新文献快捷模式：PubMed 按发布日期排序，默认排除评论/社论/撤稿等噪音",
    )
    parser.add_argument(
        "--cell-death-latest",
        action="store_true",
        help="细胞死亡方式最新三篇快捷检索：标题限定 ferroptosis/pyroptosis/necroptosis/apoptosis/PANoptosis/NETosis/cell death，并过滤 PD-1 噪音",
    )
    parser.add_argument(
        "--no-latest-noise-filter",
        action="store_true",
        help="与 --latest 配合使用：保留 comment/editorial/letter/news/retraction 等记录",
    )
    parser.add_argument(
        "--provider",
        choices=["auto", "pubmed", "europepmc"],
        default="auto",
        help="文献库选择：auto/pubmed=PubMed（默认）；europepmc=Europe PMC（可选中文/欧洲文献补充源）",
    )
    parser.add_argument(
        "--epmc-lang-chi",
        action="store_true",
        help="仅 Europe PMC：追加 LANG:\"chi\" 过滤，只返回中文期刊文献（默认返回全部相关文献）",
    )
    parser.add_argument(
        "--epmc-timeout",
        type=int,
        default=45,
        help="Europe PMC 请求超时秒数（默认 45，该 API 偶发较慢）",
    )

    parser.add_argument("--outdir", default="pubmed_output", help="输出目录")
    parser.add_argument("--prefix", default="pubmed", help="输出文件前缀")
    parser.add_argument("--docx", action="store_true", help="输出 DOCX 摘要分析")
    parser.add_argument("--summary-only", action="store_true", help="仅在终端输出摘要，不生成文件")
    parser.add_argument("--json-only", action="store_true", help="仅输出 json/manifest")
    parser.add_argument("--fast", action="store_true", help="快速模式：等同于 --json-only，并跳过 combined 导出")
    parser.add_argument("--parallel-pubmed", action="store_true", help="对多条 PubMed 检索词启用并行检索")
    parser.add_argument("--max-workers", type=int, default=0, help="PubMed 并行最大线程数，0 表示自动")
    parser.add_argument("--no-combined", action="store_true", help="多检索词时不额外生成 combined 汇总文件")

    parser.add_argument("--api-key", default=os.getenv("NCBI_API_KEY", ""), help="NCBI API Key")
    parser.add_argument("--email", default=os.getenv("NCBI_EMAIL", "biomn@example.com"), help="NCBI Email")
    parser.add_argument("--tool", default="biomn_pubmed_skill", help="NCBI tool 参数")
    parser.add_argument("--timeout", type=int, default=30, help="PubMed 请求超时秒数")
    parser.add_argument("--sleep", type=float, default=0.34, help="PubMed 请求间隔秒数")

    return parser.parse_args()


def apply_latest_shortcuts(args: argparse.Namespace) -> None:
    if args.cell_death_latest:
        args.provider = "pubmed"
        args.latest = True
        if not args.query and not args.query_file:
            args.query = [CELL_DEATH_LATEST_QUERY]
        if args.max_results == DEFAULT_MAX_RESULTS:
            args.max_results = 3
        if not (args.json_only or args.fast or args.docx):
            args.summary_only = True
        args.no_combined = True

    if args.latest:
        args.sort = "pub+date"
        args.exclude_noise = not args.no_latest_noise_filter
        if args.max_results == DEFAULT_MAX_RESULTS:
            args.max_results = 3
    else:
        args.exclude_noise = False


def main() -> int:
    started_at = time.perf_counter()
    args = parse_args()
    apply_latest_shortcuts(args)
    queries = parse_queries(args.query, args.query_file)
    if not queries:
        raise SystemExit("未提供检索词，请使用 --query 或 --query-file")
    if args.max_results <= 0:
        raise SystemExit("--max-results 必须大于 0")

    summary_only = bool(args.summary_only)
    json_only = bool(args.json_only or args.fast)
    export_docx = bool(args.docx and not json_only and not summary_only)
    no_combined = bool(args.no_combined or args.fast or summary_only)

    if not json_only and not summary_only and not HAS_OPENPYXL:
        raise SystemExit("缺少 openpyxl，请先安装: pip install openpyxl")
    if export_docx and not HAS_DOCX:
        raise SystemExit("缺少 python-docx，请先安装: pip install python-docx")

    outdir = None if summary_only else Path(args.outdir)
    if outdir is not None:
        outdir.mkdir(parents=True, exist_ok=True)

    client = build_ncbi_client(args)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    reports: List[Dict[str, object]] = []
    all_articles: Dict[str, Article] = {}
    use_parallel_pubmed = should_parallelize_pubmed(args, queries, summary_only, json_only)

    if use_parallel_pubmed:
        max_workers = resolve_pubmed_workers(args, len(queries))
        print(f"[INFO] 启用 PubMed 并行检索: queries={len(queries)} | workers={max_workers}")

        def _worker(index_and_query: Tuple[int, str]) -> Tuple[int, Dict[str, object], List[Article]]:
            index, query = index_and_query
            local_client = build_ncbi_client(args)
            tag = f"{args.prefix}_{index:02d}_{safe_filename(query)}_{timestamp}"
            report, ordered_articles, _ = run_single_query(
                args=args,
                client=local_client,
                query=query,
                outdir=outdir,
                tag=tag,
                export_docx=export_docx,
                json_only=json_only,
                summary_only=summary_only,
            )
            return index, report, ordered_articles

        ordered_results: Dict[int, Tuple[Dict[str, object], List[Article]]] = {}
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_map = {executor.submit(_worker, (i, query)): (i, query) for i, query in enumerate(queries, start=1)}
            for future in as_completed(future_map):
                idx, query = future_map[future]
                print(f"[INFO] 并行检索完成 {idx}/{len(queries)}: query={query}")
                index, report, ordered_articles = future.result()
                ordered_results[index] = (report, ordered_articles)

        for index in range(1, len(queries) + 1):
            report, ordered_articles = ordered_results[index]
            reports.append(report)
            for art in ordered_articles:
                dedupe_key = f"{art.provider}:{art.record_id}"
                if dedupe_key not in all_articles:
                    all_articles[dedupe_key] = art
    else:
        for i, query in enumerate(queries, start=1):
            provider = determine_provider(query, args.provider)
            tag = f"{args.prefix}_{i:02d}_{safe_filename(query)}_{timestamp}"
            print(f"[INFO] 开始检索 {i}/{len(queries)}: provider={provider} | query={query}")
            report, ordered_articles, _ = run_single_query(
                args=args,
                client=client,
                query=query,
                outdir=outdir,
                tag=tag,
                export_docx=export_docx,
                json_only=json_only,
                summary_only=summary_only,
            )
            reports.append(report)
            for art in ordered_articles:
                dedupe_key = f"{art.provider}:{art.record_id}"
                if dedupe_key not in all_articles:
                    all_articles[dedupe_key] = art

    combined_report: Dict[str, object] = {}
    if len(reports) > 1 and not no_combined:
        combined_report = build_combined_report(
            client=client,
            reports=reports,
            all_articles=all_articles,
            outdir=outdir,
            prefix=args.prefix,
            timestamp=timestamp,
            export_docx=export_docx,
            json_only=json_only,
            summary_only=summary_only,
        )

    if summary_only:
        summary = build_console_summary(reports, combined_report if combined_report else None)
        summary["elapsed_seconds"] = round(time.perf_counter() - started_at, 2)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        print(f"[INFO] 任务完成，共处理 {len(queries)} 个检索词（summary-only，无文件输出）")
        return 0

    manifest = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "config": {
            "provider": args.provider,
            "epmc_lang_chi": bool(getattr(args, "epmc_lang_chi", False)),
            "epmc_timeout": int(getattr(args, "epmc_timeout", 45)),
            "max_results": args.max_results,
            "sort": args.sort,
            "latest": bool(args.latest),
            "cell_death_latest": bool(args.cell_death_latest),
            "exclude_noise": bool(getattr(args, "exclude_noise", False)),
            "start_year": args.start_year,
            "end_year": args.end_year,
            "outdir": str(outdir.resolve()) if outdir is not None else "",
            "prefix": args.prefix,
            "docx": export_docx,
            "summary_only": summary_only,
            "json_only": json_only,
            "fast": bool(args.fast),
            "parallel_pubmed": use_parallel_pubmed,
            "max_workers": resolve_pubmed_workers(args, len(queries)) if use_parallel_pubmed else 1,
            "no_combined": no_combined,
        },
        "queries": queries,
        "reports": reports,
        "combined_report": combined_report,
    }

    manifest_path = outdir / f"{args.prefix}_manifest_{timestamp}.json"
    write_json(manifest, manifest_path)

    elapsed_seconds = round(time.perf_counter() - started_at, 2)
    print(f"[INFO] 任务完成，共处理 {len(queries)} 个检索词")
    print(f"[INFO] elapsed_seconds: {elapsed_seconds}")
    print(f"[INFO] manifest: {manifest_path.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
