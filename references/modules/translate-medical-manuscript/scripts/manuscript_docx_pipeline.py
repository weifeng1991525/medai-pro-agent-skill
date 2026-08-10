#!/usr/bin/env python3
"""DOCX JSON-first pipeline for Chinese-to-English medical manuscripts.

Supports preservation of bold/italic/superscript/subscript formatting via
inline markup tokens (<<B>>...<<B>>, <<I>>...<<I>>, <<SUP>>...<<SUP>>,
<<SUB>>...<<SUB>>) that survive the JSON translation round-trip and are
restored to Word run-level rPr attributes during rebuild.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import tempfile
import zipfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from docx import Document
from docx.enum.text import WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor
from lxml import etree

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "xml": "http://www.w3.org/XML/1998/namespace",
}
W = NS["w"]

REFERENCE_HEADINGS = {
    "参考文献",
    "references",
    "reference",
    "bibliography",
    "参考资料",
}

CIT_RE = re.compile(r"\[\[CIT(\d{3,}):(.*?)\]\](?!\])")
NUMERIC_CITE_RE = re.compile(r"\[(?:\d+)(?:\s*(?:,|，|-|–|—)\s*\d+)*\]")
EXTRA_CITE_BRACKET_RE = re.compile(r"\[(?:\d+)(?:\s*(?:,|，|-|–|—)\s*\d+)*\]\]")
CJK_RE = re.compile(r"[\u3400-\u9fff]")
PPAR_SUBTYPE_RE = re.compile(r"\bPPAR(?:[- ]?(?:alpha|β|gamma|delta|α|γ|δ))?\b", re.I)

# ---------------------------------------------------------------------------
# Format markup tokens for bold / italic / superscript / subscript.
# These are inline ASCII markers embedded in source_text so that formatting
# survives the JSON translation round-trip.  During rebuild they are parsed
# and converted to Word run-level rPr attributes.
# ---------------------------------------------------------------------------
FMT_BOLD_OPEN = "<<B>>"
FMT_BOLD_CLOSE = "<</B>>"
FMT_ITALIC_OPEN = "<<I>>"
FMT_ITALIC_CLOSE = "<</I>>"
FMT_SUP_OPEN = "<<SUP>>"
FMT_SUP_CLOSE = "<</SUP>>"
FMT_SUB_OPEN = "<<SUB>>"
FMT_SUB_CLOSE = "<</SUB>>"

# Regex to detect any leftover format markers in the rebuilt document body.
FMT_MARKER_RE = re.compile(r"<<(?:/?(?:B|I|SUP|SUB))>>")

# Paths that require staging via /workspace before final copy (S3-backed mounts).
S3_PREFIXES = ("/mnt/results", "/mnt/shared-workspace")


def _is_s3_path(path: Path) -> bool:
    """Return True if *path* lives on an S3-backed mount that cannot accept
    direct ZIP/random-access writes."""
    return str(path).startswith(S3_PREFIXES)


def _safe_write_docx(producer: callable, target: Path) -> None:
    """Write a DOCX via *producer(output_path)*, staging through /workspace
    when *target* is on an S3-backed mount.

    *producer* must accept a single Path argument and write the DOCX there.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    if not _is_s3_path(target):
        producer(target)
        return
    # Stage to local disk first, then copy.
    tmp_path = Path("/workspace") / f"_docx_stage_{target.name}"
    producer(tmp_path)
    shutil.copy(str(tmp_path), str(target))
    tmp_path.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Abbreviation definitions — each entry lists regex patterns that recognise a
# valid first-use definition.  Both the canonical "full term (ABBR)" form and
# the figure-legend "ABBR: full term" / "ABBR, full term" forms are accepted.
# ---------------------------------------------------------------------------
ABBREVIATION_DEFINITIONS = {
    "OC": [r"ovarian cancer \(OC\)", r"\bOC\b\s*[:：,，]\s*ovarian cancer"],
    "IHC": [r"immunohistochemistry \(IHC\)", r"\bIHC\b\s*[:：,，]\s*immunohistochemistry"],
    "CCK-8": [r"Cell Counting Kit-8 \(CCK-8\)", r"\bCCK-8\b\s*[:：,，]\s*Cell Counting Kit-?8"],
    "FAO": [r"fatty acid oxidation \(FAO\)", r"\bFAO\b\s*[:：,，]\s*fatty acid oxidation"],
    "Co-IP": [r"co-immunoprecipitation \(Co-IP\)", r"\bCo-IP\b\s*[:：,，]\s*co-immunoprecipitation"],
    "ATP": [r"adenosine triphosphate \(ATP\)", r"\bATP\b\s*[:：,，]\s*adenosine triphosphate"],
    "PPRE": [r"peroxisome proliferator response elements? \(PPREs?\)", r"\bPPREs?\b\s*[:：,，]\s*peroxisome proliferator response elements?"],
    "IC50": [r"half-maximal inhibitory concentration \(IC50\)", r"\bIC50\b\s*[:：,，]\s*half-maximal inhibitory concentration"],
    "qRT-PCR": [r"quantitative real-time PCR \(qRT-PCR\)", r"quantitative real-time polymerase chain reaction \(qRT-PCR\)", r"\bqRT-PCR\b\s*[:：,，]\s*quantitative real-time PCR"],
    "OS": [r"overall survival \(OS\)", r"\bOS\b\s*[:：,，]\s*overall survival"],
    "DFS": [r"disease-free survival \(DFS\)", r"\bDFS\b\s*[:：,，]\s*disease-free survival"],
    "PFS": [r"progression-free survival \(PFS\)", r"\bPFS\b\s*[:：,，]\s*progression-free survival"],
    "CPT1A": [r"carnitine palmitoyltransferase 1A \(CPT1A\)", r"\bCPT1A\b\s*[:：,，]\s*carnitine palmitoyltransferase 1A"],
    "FASN": [r"fatty acid synthase \(FASN\)", r"\bFASN\b\s*[:：,，]\s*fatty acid synthase"],
    "CI": [r"combination index \(CI\)", r"\bCI\b\s*[:：,，]\s*combination index"],
}


@dataclass
class Segment:
    id: str
    paragraph_index: int
    source_text: str
    translated_text: str
    translate: bool
    citation_tokens: List[str]
    numeric_citations: List[str]


def wtag(local: str) -> str:
    return f"{{{W}}}{local}"


def read_document_xml(docx_path: Path) -> etree._ElementTree:
    with zipfile.ZipFile(docx_path) as zf:
        return etree.fromstring(zf.read("word/document.xml"))


def paragraph_visible_text(p: etree._Element) -> str:
    return "".join(t.text or "" for t in p.xpath(".//w:t", namespaces=NS))


def normalized_heading(text: str) -> str:
    text = re.sub(r"\s+", " ", text.strip())
    text = re.sub(r"^[\d一二三四五六七八九十]+[.、\s]+", "", text)
    return text.strip().lower()


def is_reference_heading(text: str) -> bool:
    return normalized_heading(text) in REFERENCE_HEADINGS


def iter_paragraphs(root: etree._Element) -> List[etree._Element]:
    body = root.find(".//w:body", namespaces=NS)
    if body is None:
        return []
    return body.xpath(".//w:p", namespaces=NS)


def fld_char_type(run: etree._Element) -> Optional[str]:
    fld = run.find(".//w:fldChar", namespaces=NS)
    if fld is None:
        return None
    return fld.get(wtag("fldCharType"))


def run_text(run: etree._Element) -> str:
    return "".join(t.text or "" for t in run.xpath(".//w:t", namespaces=NS))


# ---------------------------------------------------------------------------
# Run-level formatting detection and markup
# ---------------------------------------------------------------------------

def run_is_bold(run: etree._Element) -> bool:
    """Return True if the run has a <w:b/> element that is not turned off."""
    b = run.find(".//w:b", namespaces=NS)
    if b is None:
        return False
    val = b.get(wtag("val"))
    return val is None or val.lower() not in ("0", "false")


def run_is_italic(run: etree._Element) -> bool:
    """Return True if the run has a <w:i/> element that is not turned off."""
    i_el = run.find(".//w:i", namespaces=NS)
    if i_el is None:
        return False
    val = i_el.get(wtag("val"))
    return val is None or val.lower() not in ("0", "false")


def run_vert_align(run: etree._Element) -> Optional[str]:
    """Return 'superscript' or 'subscript' if the run has vertAlign, else None."""
    va = run.find(".//w:vertAlign", namespaces=NS)
    if va is None:
        return None
    return va.get(wtag("val"))


def wrap_with_format_markup(text: str, run: etree._Element) -> str:
    """Wrap *text* with format markup tokens based on the run's rPr attributes.

    Supports bold, italic, superscript, and subscript.  Multiple attributes
    produce nested markers, e.g. <<B>><<I>>text<<I>><<B>>.
    """
    bold = run_is_bold(run)
    italic = run_is_italic(run)
    va = run_vert_align(run)

    if not bold and not italic and va is None:
        return text

    # Build opening markers (outer → inner)
    opens: List[str] = []
    if bold:
        opens.append(FMT_BOLD_OPEN)
    if italic:
        opens.append(FMT_ITALIC_OPEN)
    if va == "superscript":
        opens.append(FMT_SUP_OPEN)
    elif va == "subscript":
        opens.append(FMT_SUB_OPEN)

    # Closing markers in reverse order (inner → outer)
    closes: List[str] = []
    if va == "superscript":
        closes.append(FMT_SUP_CLOSE)
    elif va == "subscript":
        closes.append(FMT_SUB_CLOSE)
    if italic:
        closes.append(FMT_ITALIC_CLOSE)
    if bold:
        closes.append(FMT_BOLD_CLOSE)

    return "".join(opens) + text + "".join(closes)


def extract_text_with_field_tokens(
    p: etree._Element, citation_store: Dict[str, List[str]], next_cit: int
) -> Tuple[str, List[str], int]:
    """Extract paragraph text, replacing EndNote fields with CIT tokens and
    wrapping non-field runs with format markup for bold/italic/sup/sub."""
    parts: List[str] = []
    tokens: List[str] = []
    in_field = False
    after_separate = False
    field_depth = 0
    field_runs: List[etree._Element] = []
    field_visible: List[str] = []

    for child in p:
        if child.tag != wtag("r"):
            if not in_field:
                # Non-run children (e.g. hyperlinks, bookmarks) — extract visible text.
                parts.append(paragraph_visible_text(child))
            continue

        ftype = fld_char_type(child)
        if ftype == "begin" and not in_field:
            in_field = True
            after_separate = False
            field_depth = 1
            field_runs = [child]
            field_visible = []
            continue

        if in_field:
            field_runs.append(child)
            if ftype == "begin":
                field_depth += 1
            elif ftype == "separate":
                after_separate = True
            elif ftype == "end":
                field_depth -= 1
                if field_depth <= 0:
                    display = "".join(field_visible).strip() or run_text(child).strip() or "citation"
                    token = f"[[CIT{next_cit:03d}:{display}]]"
                    citation_store[f"CIT{next_cit:03d}"] = [
                        etree.tostring(r, encoding="unicode") for r in field_runs
                    ]
                    parts.append(token)
                    tokens.append(token)
                    next_cit += 1
                    in_field = False
                    after_separate = False
                    field_depth = 0
                    field_runs = []
                    field_visible = []
            elif after_separate:
                field_visible.append(run_text(child))
            continue

        # Non-field run: wrap text with format markup.
        text = run_text(child)
        if text:
            parts.append(wrap_with_format_markup(text, child))

    if in_field:
        display = "".join(field_visible).strip() or "citation"
        token = f"[[CIT{next_cit:03d}:{display}]]"
        citation_store[f"CIT{next_cit:03d}"] = [
            etree.tostring(r, encoding="unicode") for r in field_runs
        ]
        parts.append(token)
        tokens.append(token)
        next_cit += 1

    return "".join(parts), tokens, next_cit


def source_stats(docx_path: Path) -> Dict[str, int]:
    with zipfile.ZipFile(docx_path) as zf:
        raw = zf.read("word/document.xml")
    root = etree.fromstring(raw)
    xml = raw.decode("utf-8", errors="ignore")
    fldchar_total = len(root.xpath('.//*[local-name()="fldChar"]'))
    instrtext_total = len(root.xpath('.//*[local-name()="instrText"]'))
    endnote_cite = xml.count("ADDIN EN.CITE") + xml.count("EndNote")
    # Distinguish EndNote-related fldChar/instrText from image/object fields.
    # ADDIN EN.CITE fields use instrText containing "ADDIN EN.CITE".
    addin_count = xml.count("ADDIN EN.CITE")
    return {
        "fldChar": fldchar_total,
        "instrText": instrtext_total,
        "endnote_cite": endnote_cite,
        "endnote_addin_cite": addin_count,
        # fldChar not attributable to EndNote (e.g. image objects, SEQ fields).
        "non_endnote_fldchar_estimate": max(0, fldchar_total - addin_count * 2),
    }


def extract(docx_path: Path, workdir: Path) -> None:
    workdir.mkdir(parents=True, exist_ok=True)
    root = read_document_xml(docx_path)
    paragraphs = iter_paragraphs(root)
    citation_store: Dict[str, List[str]] = {}
    segments: List[Segment] = []
    next_cit = 1
    ref_start: Optional[int] = None

    for idx, p in enumerate(paragraphs):
        visible = paragraph_visible_text(p)
        if ref_start is None and is_reference_heading(visible):
            ref_start = idx
        if ref_start is not None:
            continue
        text, tokens, next_cit = extract_text_with_field_tokens(p, citation_store, next_cit)
        if not text.strip():
            continue
        seg = Segment(
            id=f"seg_{len(segments)+1:04d}",
            paragraph_index=idx,
            source_text=text,
            translated_text="",
            translate=True,
            citation_tokens=tokens,
            numeric_citations=NUMERIC_CITE_RE.findall(text),
        )
        segments.append(seg)

    manifest = {
        "source_docx": str(docx_path),
        "paragraph_count": len(paragraphs),
        "reference_start_paragraph_index": ref_start,
        "citation_store": citation_store,
        "segments": [
            {
                "id": seg.id,
                "paragraph_index": seg.paragraph_index,
                "citation_tokens": seg.citation_tokens,
                "numeric_citations": seg.numeric_citations,
            }
            for seg in segments
        ],
        "source_stats": source_stats(docx_path),
    }
    template = {
        "language": "en-US",
        "instructions": [
            "Fill translated_text for every segment.",
            "Preserve numeric citations and [[CIT...]] tokens exactly.",
            "Do not translate or edit references; they are outside this JSON.",
            "Preserve all format markup tokens: <<B>>...<</B>> (bold), <<I>>...<</I>> (italic), <<SUP>>...<</SUP>> (superscript), <<SUB>>...<</SUB>> (subscript).",
            "Translate the text inside <<B>>/<<I>> markers, then put the translated text back inside the same markers.",
            "Keep the text inside <<SUP>>/<<SUB>> markers unchanged (usually mathematical expressions like exponents or subscripts); only translate text outside these markers.",
            "Keep markers balanced: every opening <<B>> must have a matching closing <</B>>, and similarly for other markers.",
            "Italic formatting: wrap gene/protein symbols (e.g. SLC7A11, STAT3, ACTB, GLUT1, GPX4) and statistical symbols (P, t, F, n, r) with <<I>>...<</I>> markers. Also italicize Latin species names (e.g. <<I>>Homo sapiens<</I>>), Latin phrases (in vitro, in vivo, in situ), and microbial genus names.",
            "For SCI medical manuscripts, prioritize scientific accuracy, logical rigor, and native English reading fluency over sentence-by-sentence correspondence to the Chinese source. The goal is to produce text that reads as if written by a native English-speaking SCI author, not merely a correct translation.",
            # ── Section-specific writing style guide ──
            "SECTION-SPECIFIC WRITING STYLE — Apply these guidelines when translating each section:",
            "  [Title] Write a concise, informative title (usually 10-20 words). Avoid starting with 'Study on…' or 'Research on…'. Prefer declarative or descriptive titles: 'Cucurbitacin B induces disulfidptosis in colorectal cancer cells by depleting NADPH' rather than 'Study on the mechanism of cucurbitacin B in inducing disulfidptosis'.",
            "  [Abstract] Use direct, concise statements. Avoid 'This study aimed to investigate…' as an opener — instead state the finding directly. Structure: brief background (1-2 sentences) → key methods (1-2 sentences) → main results (3-4 sentences) → conclusion (1 sentence). Do NOT repeat the title verbatim. Use past tense for methods and results, present tense for conclusions.",
            "  [Introduction] Build a logical argument: known facts → knowledge gap → how this study addresses the gap. Avoid listing 'First,… Second,… Third,…' — use flowing transitions. End with a clear statement of the study's purpose and hypothesis. Avoid Chinese-style openers like 'In recent years, with the development of…' — instead start with the specific scientific context directly.",
            "  [Methods] Use passive voice for procedural descriptions but ensure the action subject is always clear. Vary sentence structure — do NOT start every sentence with '…was performed' or '…were used'. Instead: 'Cells were seeded at 5×10^4 per well and treated with CuB (0-10 µM) for 24 h.' / 'Western blotting was performed as described previously [ref].' / 'For immunofluorescence, cells were fixed, permeabilized, and incubated with primary antibodies overnight at 4 °C.' Avoid dangling modifiers: 'After treating with CuB, cells were washed' is wrong (implies cells were treating) — use 'After treatment with CuB, cells were washed'. 'Using a microplate reader, absorbance was measured' is wrong — use 'Absorbance was measured using a microplate reader'.",
            "  [Results] THIS IS THE MOST CRITICAL SECTION FOR NATURAL STYLE. Follow these rules strictly:",
            "    (a) Vary sentence structure — never use the same verb pattern in 3+ consecutive sentences. Instead of 'X showed that… / Y showed that… / Z showed that…', use: 'X reduced Y' / 'Y decreased in Z-treated cells' / 'Consistent with this, Z elevated W' / 'Notably, Z also promoted…'",
            "    (b) Place Figure references in parentheses, NOT as sentence subjects. Write 'CuB reduced HCT-116 viability in a dose-dependent manner (Figure 1A)' rather than 'Figure 1A showed that CuB reduced viability'.",
            "    (c) Merge related findings into compound sentences: 'CuB reduced viability (Figure 1A) and increased cell death (Figure 1B), effects that were reversed by the reducing agent DTT (Figure 1C).' instead of three separate 'showed that' sentences.",
            "    (d) Use specific verbs instead of generic 'showed/demonstrated': reduced, elevated, decreased, increased, diminished, suppressed, enhanced, promoted, inhibited, abolished, attenuated, potentiated, correlated with, coincided with.",
            "    (e) Avoid 'were significantly' as a crutch — instead write 'P < 0.01' or embed significance in the verb: 'CuB markedly reduced viability (P < 0.01, Figure 1A).'",
            "    (f) Do NOT use 'group' as an active subject. Write 'Tumor volume was reduced in CuB-treated mice' not 'The CuB group showed reduced tumor volume'. Use 'cells/tissues/mice/samples' as subjects.",
            "  [Discussion] Build an argument, not a results re-list. Start with the key finding, then interpret, compare with literature, discuss mechanisms, acknowledge limitations, and conclude. Avoid 'Consistently with the results…' — use 'In line with our findings,' or 'These results are consistent with…'. Do NOT repeat specific data values (P values, fold changes) that were already reported in Results — instead interpret their significance. End with the broader implication, not just a summary.",
            "  [Figure Legends] Write self-contained legends: a brief title sentence followed by experimental details and definition of symbols. Each subpanel (A, B, C) should be described. Keep statistical notation consistent with the main text.",
            # ── Anti-AI-style examples ──
            "ANTI-AI-STYLE EXAMPLES — Rewrite these AI-typical patterns into natural SCI English:",
            "  AI pattern: 'The results showed that CuB treatment significantly reduced cell viability.' → Natural: 'CuB treatment reduced HCT-116 cell viability in a dose-dependent manner.'",
            "  AI pattern: 'The CuB group showed decreased tumor volume compared to the control group.' → Natural: 'Tumor volume was reduced in CuB-treated mice compared with vehicle controls.'",
            "  AI pattern: 'Figure 2A showed that SLC7A11 was highly expressed. Figure 2B showed that CuB was more potent in HCT-116 cells. Figure 2C showed that the effect was dose-dependent.' → Natural: 'SLC7A11 was highly expressed in HCT-116 cells (Figure 2A), and CuB reduced their viability more potently than in HT-29 cells (Figure 2B) in a dose-dependent manner (Figure 2C).'",
            "  AI pattern: 'Western blot analysis showed that the protein expression of SLC7A11 was significantly decreased.' → Natural: 'SLC7A11 protein levels decreased markedly after CuB treatment.'",
            "  AI pattern: 'It was found that there was a significant difference between the two groups.' → Natural: 'The difference between the two groups was significant (P < 0.01).'",
            "  AI pattern: 'CuB directly determines disulfidptosis.' → Natural: 'CuB induces disulfidptosis through NADPH depletion.' (avoid overstated causality)",
            "  AI pattern: 'As shown in Figure 3, it can be seen that…' → Natural: 'CuB depleted NADPH (Figure 3), leading to…'",
            # ── Chinese-English expression elimination ──
            "CHINESE-ENGLISH EXPRESSION ELIMINATION — Replace these common Chinglish patterns with natural SCI English:",
            "  Chinglish: 'plays an important role in' → Natural: 'is critical for' / 'is essential in' / 'contributes significantly to'",
            "  Chinglish: 'provides new ideas for' → Natural: 'offers new insights into' / 'opens new avenues for'",
            "  Chinglish: 'is expected to become' → Natural: 'holds promise as' / 'may serve as'",
            "  Chinglish: 'more and more research shows' → Natural: 'accumulating evidence suggests' / 'increasing studies indicate'",
            "  Chinglish: 'has a certain effect on' → Natural: 'affects' / 'modulates' / 'influences'",
            "  Chinglish: 'is of great significance' → Natural: 'is significant' / 'has important implications'",
            "  Chinglish: 'in order to investigate' → Natural: 'to examine' / 'to assess' / 'to determine'",
            "  Chinglish: 'worth further study' → Natural: 'warrants further investigation' / 'merits additional research'",
            "  Chinglish: 'As shown in Figure X, it can be seen that…' → Natural: '[finding] (Figure X)' / 'Figure X shows that…' (only when the figure itself is the topic)",
            "  Chinglish: 'In recent years, with the development of…' → Natural: start directly with the scientific context",
            # ── Sentence diversity rules ──
            "SENTENCE DIVERSITY RULES — Enforce throughout, especially in Results:",
            "  - Do not repeat the same sentence-opening verb in consecutive sentences (e.g. avoid 'Western blot showed…' followed by 'RT-PCR showed…' — instead 'Western blot analysis revealed…' then 'Consistent with this, RT-PCR confirmed…').",
            "  - Do not use 'showed that' / 'demonstrated that' / 'revealed that' more than twice in any single paragraph.",
            "  - Do not use 'were significantly' / 'was significantly' more than twice in any single paragraph.",
            "  - Prefer active constructions for clarity even in Methods: 'We treated cells with…' is acceptable in some journals; otherwise use varied passive forms.",
            "  - Eliminate filler phrases: 'It is worth noting that', 'It should be mentioned that', 'As is well known', 'It is widely acknowledged that'.",
            # ── Final review checklist ──
            "After initial translation, perform a paragraph-by-paragraph academic English native review pass covering these 10 checks:",
            "  1) Avoid literal Chinese-to-English translation; convert to natural medical research English expression. Watch for Chinese-style modifiers stacked before nouns.",
            "  2) Check academic logic and sentence structure in all sections; avoid noun stacking, overly long sentences, repetitive patterns, and mechanical phrasing. Ensure sentence diversity per the rules above.",
            "  3) Check subject logic; avoid anthropomorphizing experimental groups, metrics, or results (e.g. 'groups formed anastomoses' should be 'animals/anastomoses/tissues showed...'). Use biological entities (cells, tissues, mice, samples) as subjects.",
            "  4) Check causal claim strength; avoid writing correlation as definitive causation (e.g. 'directly determines' should be 'influences/is associated with/may affect' based on experimental design).",
            "  5) Check terminology consistency: control group definitions, group naming, core terms (e.g. Collagen I vs type I collagen, TGF-β/Smad signaling) should be uniform throughout.",
            "  6) Check methods description: avoid dangling modifiers, verify passive voice usage, ensure correct action subjects (e.g. 'reagent was incubated' should be 'cells/samples were incubated').",
            "  7) Check statistical description consistency with experimental design; do not add significance claims for comparisons not performed (e.g. if only Dunnett vs control was done, do not write 'group A significantly differed from group B').",
            "  8) Reduce repetitive template sentences in figure legends and results; merge and optimize consecutive repeated patterns for Nature/Cell/medical journal style. Apply the sentence diversity rules.",
            "  9) Check formatting details: unit spacing (0.2 T, 37 °C), number formats, italic gene/statistical symbols, Figure references, reference formatting, capitalization consistency.",
            "  10) Final readability pass: after completing all edits above, read the entire manuscript from title to discussion end-to-end. Check overall flow, paragraph transitions, and whether the text reads as if written by a native English-speaking SCI author. Fix any remaining awkward phrasing, abrupt transitions, or sections that still sound translated.",
        ],
        "segments": [seg.__dict__ for seg in segments],
    }
    (workdir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (workdir / "translation_template.json").write_text(
        json.dumps(template, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (workdir / "extraction_summary.json").write_text(
        json.dumps(
            {
                "segments": len(segments),
                "citation_tokens": len(citation_store),
                "reference_start_paragraph_index": ref_start,
                "source_stats": manifest["source_stats"],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def ensure_child(parent: etree._Element, tag: str) -> etree._Element:
    child = parent.find(f"w:{tag}", namespaces=NS)
    if child is None:
        child = OxmlElement(f"w:{tag}")
        parent.insert(0, child)
    return child


def set_paragraph_format_xml(p: etree._Element, first_line: bool = True) -> None:
    ppr = p.find("w:pPr", namespaces=NS)
    if ppr is None:
        ppr = OxmlElement("w:pPr")
        p.insert(0, ppr)
    spacing = ppr.find("w:spacing", namespaces=NS)
    if spacing is None:
        spacing = OxmlElement("w:spacing")
        ppr.append(spacing)
    spacing.set(wtag("before"), "0")
    spacing.set(wtag("after"), "0")
    spacing.set(wtag("line"), "360")
    spacing.set(wtag("lineRule"), "auto")
    ind = ppr.find("w:ind", namespaces=NS)
    if ind is None:
        ind = OxmlElement("w:ind")
        ppr.append(ind)
    if first_line:
        ind.set(wtag("firstLineChars"), "200")
    else:
        ind.attrib.pop(wtag("firstLineChars"), None)
        ind.attrib.pop(wtag("firstLine"), None)


def make_text_run(
    text: str,
    bold: bool = False,
    italic: bool = False,
    vert_align: Optional[str] = None,
) -> etree._Element:
    """Create a <w:r> element with standard font/size and optional formatting.

    *vert_align* should be 'superscript' or 'subscript' when set.
    """
    r = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    rfonts = OxmlElement("w:rFonts")
    rfonts.set(wtag("ascii"), "Times New Roman")
    rfonts.set(wtag("hAnsi"), "Times New Roman")
    rfonts.set(wtag("eastAsia"), "SimSun")
    rfonts.set(wtag("cs"), "Times New Roman")
    sz = OxmlElement("w:sz")
    sz.set(wtag("val"), "24")
    szcs = OxmlElement("w:szCs")
    szcs.set(wtag("val"), "24")
    rpr.extend([rfonts, sz, szcs])

    if bold:
        b = OxmlElement("w:b")
        rpr.append(b)
    if italic:
        i_el = OxmlElement("w:i")
        rpr.append(i_el)
    if vert_align in ("superscript", "subscript"):
        va = OxmlElement("w:vertAlign")
        va.set(wtag("val"), vert_align)
        rpr.append(va)

    t = OxmlElement("w:t")
    if text.startswith(" ") or text.endswith(" "):
        t.set(f"{{{NS['xml']}}}space", "preserve")
    t.text = text
    r.append(rpr)
    r.append(t)
    return r


def clear_paragraph_content(p: etree._Element) -> None:
    for child in list(p):
        if child.tag != wtag("pPr"):
            p.remove(child)


# ---------------------------------------------------------------------------
# Format-markup parser for the rebuild phase.
# ---------------------------------------------------------------------------

# Token types produced by the markup lexer.
_TOK_TEXT = "TEXT"
_TOK_OPEN = "OPEN"
_TOK_CLOSE = "CLOSE"

# Map marker text → (token type, format kind).
_MARKER_MAP: Dict[str, Tuple[str, str]] = {
    FMT_BOLD_OPEN: (_TOK_OPEN, "bold"),
    FMT_BOLD_CLOSE: (_TOK_CLOSE, "bold"),
    FMT_ITALIC_OPEN: (_TOK_OPEN, "italic"),
    FMT_ITALIC_CLOSE: (_TOK_CLOSE, "italic"),
    FMT_SUP_OPEN: (_TOK_OPEN, "sup"),
    FMT_SUP_CLOSE: (_TOK_CLOSE, "sup"),
    FMT_SUB_OPEN: (_TOK_OPEN, "sub"),
    FMT_SUB_CLOSE: (_TOK_CLOSE, "sub"),
}

_MARKER_ALT_RE = re.compile(r"<<(?:/?(?:B|I|SUP|SUB))>>")


def _lex_format_markup(text: str) -> List[Tuple[str, str]]:
    """Split *text* into a sequence of (token_type, value) pairs.

    For TEXT tokens, value is the literal text.
    For OPEN/CLOSE tokens, value is the format kind ('bold', 'italic', 'sup', 'sub').
    """
    tokens: List[Tuple[str, str]] = []
    pos = 0
    for m in _MARKER_ALT_RE.finditer(text):
        if m.start() > pos:
            tokens.append((_TOK_TEXT, text[pos: m.start()]))
        kind = _MARKER_MAP[m.group(0)]
        tokens.append(kind)
        pos = m.end()
    if pos < len(text):
        tokens.append((_TOK_TEXT, text[pos:]))
    return tokens


def _parse_markup_to_runs(
    text: str,
) -> List[Tuple[str, bool, bool, Optional[str]]]:
    """Parse format-markup text into a list of (text, bold, italic, vert_align) tuples.

    Handles nested markers.  Unbalanced markers are treated as literal text
    (the QA checker will flag them separately).
    """
    tokens = _lex_format_markup(text)
    runs: List[Tuple[str, bool, bool, Optional[str]]] = []
    # Active formatting state stack.
    bold_stack: List[bool] = []
    italic_stack: List[bool] = []
    sup_stack: List[bool] = []
    sub_stack: List[bool] = []

    for tok_type, value in tokens:
        if tok_type == _TOK_TEXT:
            if not value:
                continue
            bold = bool(bold_stack)
            italic = bool(italic_stack)
            va: Optional[str] = None
            if sup_stack:
                va = "superscript"
            elif sub_stack:
                va = "subscript"
            runs.append((value, bold, italic, va))
        elif tok_type == _TOK_OPEN:
            if value == "bold":
                bold_stack.append(True)
            elif value == "italic":
                italic_stack.append(True)
            elif value == "sup":
                sup_stack.append(True)
            elif value == "sub":
                sub_stack.append(True)
        elif tok_type == _TOK_CLOSE:
            if value == "bold" and bold_stack:
                bold_stack.pop()
            elif value == "italic" and italic_stack:
                italic_stack.pop()
            elif value == "sup" and sup_stack:
                sup_stack.pop()
            elif value == "sub" and sub_stack:
                sub_stack.pop()

    return runs


def append_translated_content(
    p: etree._Element, text: str, citation_store: Dict[str, List[str]]
) -> None:
    """Append translated text to paragraph *p*, restoring citation fields and
    format markup (bold/italic/sup/sub)."""
    pos = 0
    for match in CIT_RE.finditer(text):
        if match.start() > pos:
            segment_text = text[pos: match.start()]
            for run_text_str, bold, italic, va in _parse_markup_to_runs(segment_text):
                if run_text_str:
                    p.append(make_text_run(run_text_str, bold=bold, italic=italic, vert_align=va))
        key = f"CIT{match.group(1)}"
        if key in citation_store:
            for xml in citation_store[key]:
                p.append(etree.fromstring(xml.encode("utf-8")))
        else:
            p.append(make_text_run(match.group(0)))
        pos = match.end()
    if pos < len(text):
        segment_text = text[pos:]
        for run_text_str, bold, italic, va in _parse_markup_to_runs(segment_text):
            if run_text_str:
                p.append(make_text_run(run_text_str, bold=bold, italic=italic, vert_align=va))


def load_translation(path: Path) -> Dict[str, Dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and "segments" in data:
        return {str(seg["id"]): seg for seg in data["segments"]}
    if isinstance(data, list):
        return {str(seg["id"]): seg for seg in data}
    raise ValueError("Translation JSON must be a list or an object with a segments array.")


def looks_like_heading(text: str) -> bool:
    stripped = re.sub(r"\[\[CIT\d{3,}:[^\]]*\]\]", "", text).strip()
    # Also strip format markers before checking.
    stripped = _MARKER_ALT_RE.sub("", stripped).strip()
    if len(stripped) > 90:
        return False
    if re.match(r"^(\d+(\.\d+)*|[A-Z][A-Za-z ]{2,30})\b", stripped):
        return True
    return stripped.lower() in {"abstract", "keywords", "introduction", "methods", "results", "discussion", "conclusion"}


def build(input_docx: Path, translation_json: Path, output_docx: Path) -> None:
    work_manifest = translation_json.parent / "manifest.json"
    if not work_manifest.exists():
        raise FileNotFoundError(f"manifest.json not found next to {translation_json}")
    manifest = json.loads(work_manifest.read_text(encoding="utf-8"))
    translations = load_translation(translation_json)
    root = read_document_xml(input_docx)
    paragraphs = iter_paragraphs(root)
    citation_store = manifest.get("citation_store", {})

    for seg_id, seg in translations.items():
        if not seg.get("translate", True):
            continue
        text = seg.get("translated_text") or ""
        idx = int(seg["paragraph_index"])
        if not text.strip():
            raise ValueError(f"{seg_id} has empty translated_text")
        p = paragraphs[idx]
        clear_paragraph_content(p)
        set_paragraph_format_xml(p, first_line=not looks_like_heading(text))
        append_translated_content(p, text, citation_store)

    # Translate the reference-section heading (e.g. "参考文献") to "References".
    # The heading paragraph was skipped during extraction, so it is not in the
    # translation segments.  We find it by matching is_reference_heading() and
    # replace its text while preserving the original bold formatting.
    for p in paragraphs:
        visible = paragraph_visible_text(p)
        if is_reference_heading(visible):
            # Detect whether the original heading run was bold.
            was_bold = False
            for r in p.xpath(".//w:r", namespaces=NS):
                if run_is_bold(r):
                    was_bold = True
                    break
            clear_paragraph_content(p)
            set_paragraph_format_xml(p, first_line=False)
            p.append(make_text_run("References", bold=was_bold))
            break  # only the first reference heading

    def _produce(out_path: Path) -> None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            with zipfile.ZipFile(input_docx) as zin:
                zin.extractall(tmp)
            document_xml = tmp / "word" / "document.xml"
            document_xml.write_bytes(
                etree.tostring(
                    root,
                    xml_declaration=True,
                    encoding="UTF-8",
                    standalone="yes",
                )
            )
            with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zout:
                for file in tmp.rglob("*"):
                    if file.is_file():
                        zout.write(file, file.relative_to(tmp).as_posix())

    _safe_write_docx(_produce, output_docx)


def reference_texts(docx_path: Path) -> List[str]:
    root = read_document_xml(docx_path)
    paragraphs = iter_paragraphs(root)
    texts = [paragraph_visible_text(p) for p in paragraphs]
    for i, text in enumerate(texts):
        if is_reference_heading(text):
            # Skip the heading itself (it is translated to "References" in
            # the output); only compare the actual reference entries.
            return texts[i + 1:]
    return []


def body_text_before_refs(docx_path: Path) -> str:
    root = read_document_xml(docx_path)
    out: List[str] = []
    for p in iter_paragraphs(root):
        text = paragraph_visible_text(p)
        if is_reference_heading(text):
            break
        out.append(text)
    return "\n".join(out)


def paragraph_texts_before_refs(docx_path: Path) -> List[str]:
    root = read_document_xml(docx_path)
    out: List[str] = []
    for p in iter_paragraphs(root):
        text = paragraph_visible_text(p)
        if is_reference_heading(text):
            break
        out.append(text)
    return out


def split_abbreviation_scopes(paragraphs: List[str]) -> Dict[str, str]:
    abstract: List[str] = []
    main: List[str] = []
    figures: Dict[str, List[str]] = {}
    current_figure: Optional[str] = None
    scope = "front"
    in_figure = False
    for text in paragraphs:
        stripped = text.strip()
        low = stripped.lower()
        if not stripped:
            continue
        if low == "abstract":
            scope = "abstract"
            in_figure = False
            continue
        if re.match(r"^\d+\s+introduction\b", stripped, re.I):
            scope = "main"
            in_figure = False
        figure_match = re.match(r"^figure\s+(\d+)\.?", stripped, re.I)
        if figure_match:
            current_figure = f"图题图注 Figure {figure_match.group(1)}"
            figures[current_figure] = [stripped]
            in_figure = True
            continue
        if re.match(r"^\d+(\.\d+)*\s+", stripped) and not low.startswith("figure"):
            in_figure = False
            current_figure = None
        if in_figure:
            if current_figure is None:
                current_figure = "图题图注"
                figures.setdefault(current_figure, [])
            figures[current_figure].append(stripped)
        elif scope == "abstract":
            abstract.append(stripped)
        elif scope == "main":
            main.append(stripped)
    scopes = {
        "摘要": "\n".join(abstract),
        "正文": "\n".join(main),
    }
    scopes.update({name: "\n".join(parts) for name, parts in figures.items()})
    return scopes


def abbreviation_issues(paragraphs: List[str]) -> List[Dict[str, str]]:
    issues: List[Dict[str, str]] = []
    scopes = split_abbreviation_scopes(paragraphs)
    for scope_name, text in scopes.items():
        if not text:
            continue
        for abbr, definition_patterns in ABBREVIATION_DEFINITIONS.items():
            if not re.search(rf"(?<![A-Za-z0-9-]){re.escape(abbr)}(?![A-Za-z0-9-])", text):
                continue
            first_abbr = re.search(rf"(?<![A-Za-z0-9-]){re.escape(abbr)}(?![A-Za-z0-9-])", text)
            first_def_positions = [
                m.start()
                for pattern in definition_patterns
                for m in re.finditer(pattern, text, flags=re.I)
            ]
            if not first_def_positions:
                issues.append({"level": "review", "issue": f"{scope_name}中缩写 {abbr} 未检测到首次英文全称定义。"})
            elif min(first_def_positions) > first_abbr.start():
                issues.append({"level": "review", "issue": f"{scope_name}中缩写 {abbr} 早于英文全称定义出现。"})
    return issues


# ---------------------------------------------------------------------------
# Italic formatting QA — detect gene names / statistical symbols that should
# be italic but are not in the rebuilt DOCX.
# ---------------------------------------------------------------------------

# Common gene / protein symbols: all-caps with optional digits, length >= 3.
# This is a heuristic; it may produce false positives for non-gene all-caps
# tokens (e.g. "PBS", "DMSO") so we maintain an exclusion set.
_GENE_NAME_RE = re.compile(r"\b([A-Z][A-Z0-9]{2,})\b")
# RNA/DNA sequences are long stretches of only ACGTU letters — not gene names.
_RNA_SEQ_RE = re.compile(r"^[ACGTU]{10,}$")
_GENE_EXCLUDE = {
    "PBS", "DMSO", "EDTA", "SDS", "TBS", "TBST", "HEPES", "TRIS", "BSA",
    "FBS", "DMEM", "RPMI", "DEPC", "DTT", "SDS", "PAGE", "PVDF", "ECL",
    "HRP", "AP", "HRP", "TMB", "BCA", "BCIP", "NBT", "DAPI", "PI",
    "FITC", "PE", "APC", "CY5", "CY7", "APC", "HE", "IHC", "IF",
    "PCR", "RT", "PCR", "RNA", "DNA", "CDNA", "CDNA", "ORF", "UTR",
    "WHO", "USA", "UK", "EU", "NIH", "NSFC", "DNA", "RNA",
    "SEM", "SD", "ANOVA", "TUNEL", "ELISA", "FACS", "GAPDH",
    "CRC", "OC", "FAO", "ATP", "ADP", "AMP", "GTP", "GDP", "GMP",
    "CCK", "MTT", "IC", "EC", "GI", "QC", "QA", "SOP",
    "NAD", "FAD", "FMN", "PLP", "CoA", "PRPP", "PEP",
    "PPP", "GSH", "GSSG", "ROS", "RNS", "NO", "CO", "CO2",
    "TGF", "EGF", "FGF", "PDGF", "VEGF", "IGF", "HGF", "NGF",
    "TNF", "IL", "IFN", "CSF", "MCSF", "GCSF",
    "MAPK", "ERK", "JNK", "PIK", "AKT", "MTOR", "AMPK",
    "NF", "AP", "STAT", "SMAD", "BCL", "BAX",
    "DTT", "FER", "ZVAD", "VAD",
    "TIGAR", "GPD", "G6PD",
    "NADP",
    "GLUT",
    "SLC",
    "GPX",
    "ACTB",
    "STAT",
    "HCT",
    "HT",
    "CU",
    # Non-gene all-caps tokens commonly found in manuscripts
    "BALB", "BIO", "DARTS", "FMK", "NADPH",
    "NC", "SD", "SEM", "CI", "IC50", "EC50",
    "NCI", "DDBJ", "EMBL", "GENBANK",
    "PVDF", "SDS", "BCA", "TBS", "TBST",
    "DMEM", "RPMI", "FBS", "PBS", "DMSO",
    "HEPES", "TRIS", "EDTA", "EGTA",
    "DTT", "PAGE", "PVDF",
    "TUNEL", "ELISA", "FACS", "IHC",
    "GAPDH", "ANOVA",
    "CRC", "OC", "FAO", "ATP",
    "CCK", "MTT",
    "ROS", "RNS",
    "NAD", "FAD", "FMN",
    "PPP", "GSH", "GSSG",
    "TGF", "EGF", "FGF", "PDGF", "VEGF", "IGF", "HGF", "NGF",
    "TNF", "IL", "IFN", "CSF",
    "MAPK", "ERK", "JNK", "AKT", "MTOR", "AMPK",
    "NF", "SMAD", "BCL", "BAX",
    "ZVAD", "VAD",
    "TIGAR", "G6PD",
    "NADP",
    "GLUT",
    "SLC",
    "GPX",
    "ACTB",
    "STAT",
    "HCT",
    "HT",
    "CU",
    "SEM",
    "SD",
    "NC",
    "CI",
    "IC50",
    "EC50",
    "BALB",
    "BIO",
    "DARTS",
    "FMK",
    "NADPH",
    # Reagent/assay names that look like gene symbols
    "NBDG", "FAD", "FMN",
    # Smoke-test artifacts (not present in real translations)
    "SMOKE", "TEST", "ONLY",
}

# Statistical symbols that should be italic: P, t, F, n, r, R, chi, Z
_STAT_SYMBOL_RE = re.compile(
    r"(?<![A-Za-z])([Pp])(?:\s*[<>=≤≥]|\s*\()"  # P value
    r"|(?<![A-Za-z])([tnrRZ])(?:\s*[=<>≤≥]|\s*\()"  # t, n, r, R, Z
    r"|(?<![A-Za-z])([Ff])(?:\s*[=<(]|\s*\()"  # F statistic
)
# Simpler approach: look for standalone P/t/F/n/r followed by < > = or (
_P_VALUE_RE = re.compile(r"(?<![A-Za-z])[Pp]\s*[<>=≤≥]\s*\d")
_T_STAT_RE = re.compile(r"(?<![A-Za-z])[tT]\s*[=<>≤≥]\s*\d")
_F_STAT_RE = re.compile(r"(?<![A-Za-z])[Ff]\s*[=<>≤≥(]\s*[\d(]")
_N_STAT_RE = re.compile(r"(?<![A-Za-z])[nN]\s*=\s*\d")
_R_STAT_RE = re.compile(r"(?<![A-Za-z])[rR]\s*[=<>≤≥]\s*\d")


def italic_issues(docx_path: Path) -> List[Dict[str, str]]:
    """Check the rebuilt DOCX for gene names and statistical symbols that
    should be italic but are not.

    Only checks body paragraphs before the reference list.
    """
    issues: List[Dict[str, str]] = []
    root = read_document_xml(docx_path)
    paragraphs = iter_paragraphs(root)

    gene_hits: Dict[str, int] = {}
    stat_hits: List[str] = []

    for p in paragraphs:
        visible = paragraph_visible_text(p)
        if is_reference_heading(visible):
            break

        for r in p.xpath(".//w:r", namespaces=NS):
            text = run_text(r)
            if not text:
                continue
            is_italic = run_is_italic(r)

            # Check gene names
            for m in _GENE_NAME_RE.finditer(text):
                token = m.group(1)
                if token in _GENE_EXCLUDE:
                    continue
                # Skip RNA/DNA sequences (long stretches of only ACGTU)
                if _RNA_SEQ_RE.match(token):
                    continue
                if not is_italic:
                    gene_hits[token] = gene_hits.get(token, 0) + 1

            # Check statistical symbols
            for pattern, label in [
                (_P_VALUE_RE, "P"),
                (_T_STAT_RE, "t"),
                (_F_STAT_RE, "F"),
                (_N_STAT_RE, "n"),
                (_R_STAT_RE, "r"),
            ]:
                if pattern.search(text) and not is_italic:
                    stat_hits.append(label)

    if gene_hits:
        examples = ", ".join(
            f"{name} (x{count})" for name, count in sorted(gene_hits.items())[:10]
        )
        issues.append({
            "level": "review",
            "issue": f"以下基因/蛋白名未设为斜体（SCI规范要求基因名斜体）：{examples}。请用 <<I>>...<</I>> 标记包裹后重新 build。",
        })

    if stat_hits:
        counter = Counter(stat_hits)
        examples = ", ".join(f"{sym} (x{count})" for sym, count in counter.most_common(5))
        issues.append({
            "level": "review",
            "issue": f"以下统计值符号未设为斜体（SCI规范要求 P/t/F/n/r 斜体）：{examples}。请用 <<I>>...<</I>> 标记包裹后重新 build。",
        })

    return issues


# ---------------------------------------------------------------------------
# Figure subfigure reference completeness check.
# ---------------------------------------------------------------------------

# Match figure title/legend paragraphs: "Figure 1", "图1", "Figure 1."
_FIGURE_TITLE_RE = re.compile(r"^(?:Figure|Fig\.?|图)\s*(\d+)", re.I)
# Match subfigure labels in legends: (A), (B), (A–D), (A-D), A：, A:, A -
_SUBLABEL_RE = re.compile(r"(?:\(([A-Z])(?:\s*[–\-]\s*([A-Z]))?\)|(?<![A-Za-z])([A-Z])(?:\s*[：:]))")
# Match body-text figure references: Figure 1A, Fig. 2B, 图3C, (Fig 1A)
_FIG_REF_RE = re.compile(
    r"(?:Figure|Fig\.?|图)\s*(\d+)([A-Za-z](?:\s*[,\-–]\s*[A-Za-z])*)?",
    re.I,
)


def _expand_sublabel_range(start: str, end: str) -> List[str]:
    """Expand (A–D) to [A, B, C, D]."""
    if not end:
        return [start]
    result = []
    for code in range(ord(start), ord(end) + 1):
        result.append(chr(code))
    return result


def _extract_sublabels(text: str) -> List[str]:
    """Extract subfigure labels from legend text.

    Supports three formats:
    - (A), (B), (A–D)  — parenthesized labels
    - A：, B：          — label followed by Chinese colon
    - A:, B:            — label followed by English colon
    """
    labels: List[str] = []
    for m in _SUBLABEL_RE.finditer(text):
        if m.group(1):  # parenthesized format: (A) or (A–D)
            labels.extend(_expand_sublabel_range(m.group(1), m.group(2)))
        elif m.group(3):  # colon format: A： or A:
            labels.append(m.group(3))
    return labels


def figure_reference_issues(docx_path: Path) -> List[Dict[str, str]]:
    """Check that every subfigure label in a figure legend has a corresponding
    body-text reference.

    Reports a review-level issue when:
    - A figure legend defines subfigures (A), (B), etc. but the body text
      only references the figure as a whole (e.g. "see Figure 5") without
      citing individual subfigures.
    - A figure legend defines subfigures that are never referenced in body text.
    """
    issues: List[Dict[str, str]] = []
    root = read_document_xml(docx_path)
    paragraphs = iter_paragraphs(root)

    # Collect figure legend sublabels and body-text references.
    figure_sublabels: Dict[str, set] = {}  # fig_num -> set of sublabels
    figure_whole_refs: Dict[str, int] = {}  # fig_num -> count of whole-fig refs
    figure_sub_refs: Dict[str, set] = {}  # fig_num -> set of referenced sublabels

    current_figure: Optional[str] = None
    in_legend = False

    for p in paragraphs:
        text = paragraph_visible_text(p)
        if is_reference_heading(text):
            break

        stripped = text.strip()
        title_match = _FIGURE_TITLE_RE.match(stripped)

        if title_match:
            current_figure = title_match.group(1)
            in_legend = True
            # The title paragraph itself may contain sublabels (rare but possible).
            for label in _extract_sublabels(stripped):
                if current_figure not in figure_sublabels:
                    figure_sublabels[current_figure] = set()
                figure_sublabels[current_figure].add(label)
            continue

        # If we're in a legend block, collect sublabels from the legend text.
        if in_legend and current_figure:
            # Check if this paragraph is still part of the legend (not a new
            # numbered section, another figure title, or a body paragraph
            # with figure references).
            is_new_section = re.match(r"^\d+(\.\d+)*\s+", stripped)
            is_new_figure = _FIGURE_TITLE_RE.match(stripped)
            has_body_fig_refs = bool(_FIG_REF_RE.search(stripped))
            # A legend paragraph is typically short and does not contain
            # body-text figure references like "Figure 1A".
            if is_new_section or is_new_figure or has_body_fig_refs:
                in_legend = False
                current_figure = None
                # Fall through to body-text reference processing below.
            else:
                for label in _extract_sublabels(stripped):
                    if current_figure not in figure_sublabels:
                        figure_sublabels[current_figure] = set()
                    figure_sublabels[current_figure].add(label)
                continue

        # Body-text figure references (outside legends).
        for m in _FIG_REF_RE.finditer(stripped):
            fig_num = m.group(1)
            sub = m.group(2)
            if sub and sub.strip():
                # Parse subfigure letters from reference like "1A" or "1A-C"
                sub_clean = sub.strip()
                # Handle ranges in references: A-C, A,B
                range_match = re.match(r"^([A-Za-z])\s*[–\-]\s*([A-Za-z])$", sub_clean)
                if range_match:
                    letters = _expand_sublabel_range(
                        range_match.group(1).upper(),
                        range_match.group(2).upper(),
                    )
                else:
                    letters = [c.upper() for c in re.findall(r"[A-Za-z]", sub_clean)]
                if fig_num not in figure_sub_refs:
                    figure_sub_refs[fig_num] = set()
                figure_sub_refs[fig_num].update(letters)
            else:
                figure_whole_refs[fig_num] = figure_whole_refs.get(fig_num, 0) + 1

    # Compare sublabels vs references.
    for fig_num, sublabels in sorted(figure_sublabels.items(), key=lambda x: int(x[0]) if x[0].isdigit() else 0):
        if not sublabels:
            continue
        referenced = figure_sub_refs.get(fig_num, set())
        missing = sublabels - referenced
        has_whole_ref = figure_whole_refs.get(fig_num, 0) > 0

        if missing:
            missing_str = ", ".join(sorted(missing))
            if has_whole_ref and not referenced:
                issues.append({
                    "level": "review",
                    "issue": f"Figure {fig_num} 图注包含子图 ({', '.join(sorted(sublabels))})，但正文仅整体引用 Figure {fig_num}，未单独引用子图 {missing_str}。建议在正文中补充各子图的具体引用。",
                })
            elif has_whole_ref:
                issues.append({
                    "level": "review",
                    "issue": f"Figure {fig_num} 图注包含子图 ({', '.join(sorted(sublabels))})，但正文未引用子图 {missing_str}（仅有整体引用）。建议补充缺失的子图引用。",
                })
            else:
                issues.append({
                    "level": "review",
                    "issue": f"Figure {fig_num} 图注包含子图 ({', '.join(sorted(sublabels))})，但正文未引用子图 {missing_str}。建议在正文中补充对应子图引用。",
                })

    return issues


# ---------------------------------------------------------------------------
# Format detail QA — temperature, ×g, number ranges, unit spacing.
# ---------------------------------------------------------------------------

# Temperature without space: 37℃, 4℃, -80℃
_TEMP_RE = re.compile(r"(-?\d+)\s*℃")
# ×g without space: 12000 ×g
_XG_RE = re.compile(r"(\d+)\s*×\s*g\b")
# Number range with hyphen (should be en-dash): 15-17, 26-28
# Exclude reference-like patterns and siRNA IDs (e.g. si-STAT3-1)
_NUM_RANGE_HYPHEN_RE = re.compile(r"(?<!\w)(\d+)\s*-\s*(\d+)(?!\w)")
# Unit without space: 0.2T, 10mg, 5mL, 100μL (digit immediately followed by unit, no space)
_UNIT_NO_SPACE_RE = re.compile(
    r"(\d(?:\.\d+)?)(T|mg|mL|μL|kg|g|mm|cm|nm|μm|kV|mA|V|W|mM|μM|nM|pM|mol|mmol|μmol|"
    r"nmol|pmol|fmol|U|kDa|Da|Hz|kHz|MHz|GHz|rpm|bp|kb|Mb|Gb|dpi|ppi|lux)\b"
)


def format_detail_issues(docx_path: Path) -> List[Dict[str, str]]:
    """Check for common SCI formatting issues: temperature spacing, ×g spacing,
    number range dashes, and unit spacing."""
    issues: List[Dict[str, str]] = []
    root = read_document_xml(docx_path)
    paragraphs = iter_paragraphs(root)

    temp_hits: List[str] = []
    xg_hits: List[str] = []
    range_hits: List[str] = []
    unit_hits: List[str] = []

    for p in paragraphs:
        text = paragraph_visible_text(p)
        if is_reference_heading(text):
            break

        for m in _TEMP_RE.finditer(text):
            temp_hits.append(m.group(0))

        for m in _XG_RE.finditer(text):
            xg_hits.append(m.group(0))

        for m in _NUM_RANGE_HYPHEN_RE.finditer(text):
            # Skip siRNA construct IDs like 3-1, 3-2 (single digit - single digit
            # in methods context) and page-like references.
            full = m.group(0)
            start, end = int(m.group(1)), int(m.group(2))
            # Only flag ranges where both numbers are >= 10 (likely real ranges)
            if start >= 10 and end >= 10 and start < end:
                range_hits.append(full)

        for m in _UNIT_NO_SPACE_RE.finditer(text):
            unit_hits.append(m.group(0))

    if temp_hits:
        examples = ", ".join(sorted(set(temp_hits))[:8])
        issues.append({
            "level": "review",
            "issue": f"温度格式不规范（数字与°C间应有空格，℃应改为°C）：{examples}。正确格式如 '37 °C'。",
        })

    if xg_hits:
        examples = ", ".join(sorted(set(xg_hits))[:5])
        issues.append({
            "level": "review",
            "issue": f"离心力格式不规范（×与g间应有空格）：{examples}。正确格式如 '12000 × g'。",
        })

    if range_hits:
        examples = ", ".join(sorted(set(range_hits))[:8])
        issues.append({
            "level": "review",
            "issue": f"数字范围使用了连字符(-)，应改为 en-dash(–)：{examples}。正确格式如 '15–17'。",
        })

    if unit_hits:
        examples = ", ".join(sorted(set(unit_hits))[:8])
        issues.append({
            "level": "review",
            "issue": f"数值与单位间缺少空格：{examples}。正确格式如 '0.2 T'、'10 mg'。",
        })

    return issues


# ---------------------------------------------------------------------------
# Language risk scan — generate a structured report from all QA issues.
# Output as an independent DOCX file, separate from the issues DOCX.
# ---------------------------------------------------------------------------

def language_risk_scan(issues: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """Generate a structured language risk scan report from QA issues.

    Returns a list of report sections, each with a category, description, and
    correction principle.  This is written to an independent DOCX file.
    """
    report_sections: List[Dict[str, str]] = []

    has_italic_gene = any("基因/蛋白名未设为斜体" in i["issue"] for i in issues)
    has_italic_stat = any("统计值符号未设为斜体" in i["issue"] for i in issues)
    has_figure_ref = any("图注包含子图" in i["issue"] for i in issues)
    has_temp = any("温度格式不规范" in i["issue"] for i in issues)
    has_xg = any("离心力格式不规范" in i["issue"] for i in issues)
    has_range = any("数字范围使用了连字符" in i["issue"] for i in issues)
    has_unit = any("数值与单位间缺少空格" in i["issue"] for i in issues)
    has_abbr = any("缩写" in i["issue"] for i in issues)
    has_cjk = any("中文字符" in i["issue"] for i in issues)
    has_template = any("模板句式" in i["issue"] or "拟人化" in i["issue"] or "因果表达过强" in i["issue"] or "Figure X showed" in i["issue"] for i in issues)
    has_chinglish = any("中式英语" in i["issue"] or "填充短语" in i["issue"] for i in issues)

    if has_italic_gene or has_italic_stat:
        report_sections.append({
            "category": "斜体格式",
            "description": "基因名、蛋白符号、统计值符号（P/t/F/n/r）应使用斜体。这是SCI期刊的基本排版要求。",
            "principle": "翻译时用 <<I>>...<</I>> 标记包裹基因名和统计值符号，build 阶段会自动恢复为Word斜体格式。",
        })

    if has_figure_ref:
        report_sections.append({
            "category": "Figure引用完整性",
            "description": "图注中定义的子图（A、B等）应在正文中被逐一引用，而非仅整体引用Figure。",
            "principle": "在Results部分引用每个子图的具体发现，如 'CuB reduced viability (Figure 1A)' 而非仅 'see Figure 1'。",
        })

    if has_temp or has_xg or has_range or has_unit:
        report_sections.append({
            "category": "格式细节",
            "description": "单位与数值间应有空格（37 °C、12000 × g、0.2 T），数字范围应使用en-dash（15–17）。",
            "principle": "翻译时注意SCI格式规范，数值与单位间加空格，温度用°C而非℃，数字范围用en-dash（–）而非hyphen（-）。",
        })

    if has_abbr:
        report_sections.append({
            "category": "术语统一性",
            "description": "缩写应在首次使用时定义全称，后续统一使用缩写。图注作为独立scope需单独定义。",
            "principle": "每个scope（摘要、正文、图注）首次使用缩写时写全称+括号缩写，如 'ovarian cancer (OC)'，后续仅用缩写。",
        })

    if has_cjk:
        report_sections.append({
            "category": "未翻译内容",
            "description": "参考文献前仍有中文字符残留，可能存在未翻译段落。",
            "principle": "检查所有正文段落是否已完成翻译，参考文献区域保持原文不变。",
        })

    if has_template:
        report_sections.append({
            "category": "AI润色痕迹",
            "description": "检测到模板化句式、拟人化主语、过强因果表达或Figure句首模板。这些是AI辅助翻译的典型痕迹，会影响论文的母语阅读流畅度。",
            "principle": "使用多样化句式替代模板句（如直接陈述结果 'X reduced Y' 而非 'X showed that Y was significantly reduced'）；以生物实体（cells/tissues/mice）为主语而非 'group'；弱化因果表达（'induces' 替代 'directly determines'）；将Figure引用放入括号而非句首。",
        })

    if has_chinglish:
        report_sections.append({
            "category": "中式英语表达",
            "description": "检测到中式英语表达模式或可删除的填充短语。这些表达虽语法正确但不符 合SCI母语作者写作习惯。",
            "principle": "将 'plays an important role in' 改为 'is critical for'；删除 'It is worth noting that' 等填充短语；将 'As shown in Figure X, it can be seen that' 改为 '[finding] (Figure X)'。",
        })

    # Always include the 10-point academic English review checklist.
    report_sections.append({
        "category": "学术英语母语化审校（10项检查清单）",
        "description": (
            "1) 避免中文科研表达直译，转换为自然医学科研英文，注意中式英语模式；"
            "2) 检查各部分学术逻辑和句式，避免名词堆叠、超长句、重复句式、机械化表达；"
            "3) 检查主语逻辑，避免拟人化（groups showed → animals/tissues showed），以生物实体为主语；"
            "4) 检查因果关系强弱，相关性不应写成确定因果（directly determines → influences/is associated with）；"
            "5) 检查术语统一性（control group命名、核心术语全文一致）；"
            "6) 检查方法学描述规范（悬垂修饰、被动语态、步骤执行主体）；"
            "7) 检查统计描述与实验设计一致性，禁止添加未进行的统计比较；"
            "8) 减少重复模板句，合并优化连续重复句式，提高Nature/Cell风格；"
            "9) 检查格式细节（单位空格、数字格式、斜体、Figure引用、参考文献格式）；"
            "10) 最终可读性通读检查，确保全文符合SCI母语作者写作风格。"
        ),
        "principle": "SCI医学论文应优先保证科学表达准确性、逻辑严谨性和英文母语阅读流畅度，而非逐句对应中文结构。翻译目标是从'翻译正确'提升到'符合SCI母语作者写作风格'。",
    })

    return report_sections


def write_risk_report_docx(
    path: Path,
    risk_report: List[Dict[str, str]],
) -> None:
    """Write the language risk scan report as an independent DOCX file."""

    def _produce(out_path: Path) -> None:
        doc = Document()
        title = doc.add_paragraph("语言风险扫描报告")
        style_docx_paragraph(title, first_line=False)

        if not risk_report:
            p = doc.add_paragraph("未检测到明显的语言风险问题。")
            style_docx_paragraph(p, first_line=False)
        else:
            for section in risk_report:
                p = doc.add_paragraph(f"【{section['category']}】")
                style_docx_paragraph(p, first_line=False)
                p = doc.add_paragraph(f"  问题描述：{section['description']}")
                style_docx_paragraph(p, first_line=False)
                p = doc.add_paragraph(f"  修改原则：{section['principle']}")
                style_docx_paragraph(p, first_line=False)
                sep = doc.add_paragraph("")
                style_docx_paragraph(sep, first_line=False)

        out_path.parent.mkdir(parents=True, exist_ok=True)
        doc.save(out_path)

    _safe_write_docx(_produce, path)


# ---------------------------------------------------------------------------
# Template-pattern detection — flag AI-style repetitive / unnatural phrasing.
# ---------------------------------------------------------------------------

# Patterns that signal AI-polish artefacts when overused within a paragraph.
_REPETITIVE_PHRASES = [
    "showed that",
    "demonstrated that",
    "revealed that",
    "were significantly",
    "was significantly",
    "it was found that",
    "it was observed that",
    "it was shown that",
    "the results showed",
    "the data demonstrated",
    "the data showed",
]

# "group" used as an active subject (anthropomorphic) — e.g. "the CuB group showed …"
_GROUP_SUBJECT_RE = re.compile(
    r"\b(?:CuB|treatment|control|experimental|model|sham|vehicle|low[- ]?dose|high[- ]?dose|normal|test|study)\s+group\s+"
    r"(?:showed|demonstrated|exhibited|displayed|formed|improved|reduced|increased|decreased|promoted|inhibited|induced|suppressed|had|presented|showed\s+a|produced|generated|displayed\s+a)",
    re.I,
)

# Overstated causal language.
_OVERSTRONG_CAUSAL_RE = re.compile(
    r"\b(?:directly\s+determines?|completely\s+proves?|irrefutably\s+demonstrates?|"
    r"definitively\s+shows?|is\s+the\s+sole\s+cause\s+of|unequivocally\s+proves?|"
    r"conclusively\s+demonstrates?|absolutely\s+establishes?)\b",
    re.I,
)

# "Figure X showed/demonstrated/revealed that …" as a sentence opener.
_FIGURE_SUBJECT_RE = re.compile(
    r"Figure\s+\d+[A-Z]?\s+(?:showed|demonstrated|revealed|illustrated|displayed)\s+that",
    re.I,
)

# Chinese-English (Chinglish) expression patterns — common in AI/literal translations.
_CHINGLISH_RE = re.compile(
    r"\b(?:plays\s+an\s+important\s+role\s+in|plays\s+a\s+key\s+role\s+in|"
    r"provides?\s+new\s+ideas\s+for|is\s+expected\s+to\s+become|"
    r"more\s+and\s+more\s+research\s+shows?|more\s+and\s+more\s+studies\s+show|"
    r"as\s+shown\s+in\s+figure\s+\d+[A-Z]?,\s+it\s+can\s+be\s+seen\s+that|"
    r"has?\s+a\s+certain\s+effect\s+on|in\s+order\s+to\s+investigate|"
    r"worth\s+further\s+study|is\s+of\s+great\s+significance)\b",
    re.I,
)

# Filler / padding phrases that add words but no information.
_FILLER_RE = re.compile(
    r"\b(?:it\s+is\s+worth\s+noting\s+that|it\s+should\s+be\s+mentioned\s+that|"
    r"it\s+should\s+be\s+noted\s+that|as\s+is\s+well\s+known|"
    r"it\s+is\s+widely\s+acknowledged\s+that|it\s+is\s+widely\s+known\s+that|"
    r"it\s+is\s+generally\s+accepted\s+that|it\s+has\s+been\s+widely\s+reported\s+that)\b",
    re.I,
)


def template_pattern_issues(output: Path) -> List[Dict[str, str]]:
    """Detect AI-style template patterns in the translated manuscript.

    Checks each Results / Methods paragraph for:
    * repetitive phrase overuse (≥3 occurrences of the same template phrase)
    * anthropomorphic "group" as an active subject
    * overstated causal language
    * "Figure X showed that …" used as a sentence opener (≥2 per paragraph)
    * Chinese-English (Chinglish) expression patterns
    * filler / padding phrases that add no information
    """
    issues: List[Dict[str, str]] = []
    paragraphs = paragraph_texts_before_refs(output)

    for idx, para in enumerate(paragraphs, 1):
        if len(para.strip()) < 40:
            continue

        # --- repetitive phrase detection ---
        para_lower = para.lower()
        for phrase in _REPETITIVE_PHRASES:
            count = para_lower.count(phrase)
            if count >= 3:
                issues.append({
                    "level": "review",
                    "issue": f"第{idx}段中模板句式 \"{phrase}\" 出现 {count} 次，建议用多样化句式替代（如直接陈述结果 'X reduced Y' 而非 'X showed that Y was significantly reduced'）。",
                })

        # --- anthropomorphic "group" subject ---
        for m in _GROUP_SUBJECT_RE.finditer(para):
            snippet = para[max(0, m.start() - 10):m.end() + 30].strip()
            issues.append({
                "level": "review",
                "issue": f"第{idx}段拟人化主语：\"{snippet}\"。建议改为以动物/细胞/组织为主语，如 'Tumor volume was reduced in CuB-treated mice' 而非 'The CuB group showed reduced tumor volume'。",
            })

        # --- overstated causal language ---
        for m in _OVERSTRONG_CAUSAL_RE.finditer(para):
            snippet = para[max(0, m.start() - 15):m.end() + 20].strip()
            issues.append({
                "level": "review",
                "issue": f"第{idx}段因果表达过强：\"{snippet}\"。建议弱化为 'induces'/'promotes'/'is associated with' 等适当表达。",
            })

        # --- "Figure X showed that …" sentence-opener overuse ---
        fig_matches = list(_FIGURE_SUBJECT_RE.finditer(para))
        if len(fig_matches) >= 2:
            issues.append({
                "level": "review",
                "issue": f"第{idx}段中 {len(fig_matches)} 次以 'Figure X showed/demonstrated that…' 开头，建议将 Figure 引用放入括号，如 'CuB reduced viability (Figure 1A)'。",
            })

        # --- Chinese-English (Chinglish) expression patterns ---
        for m in _CHINGLISH_RE.finditer(para):
            snippet = para[max(0, m.start() - 10):m.end() + 20].strip()
            issues.append({
                "level": "review",
                "issue": f"第{idx}段中式英语表达：\"{snippet}\"。建议改为自然SCI表达，如 'plays an important role in' → 'is critical for'；'provides new ideas for' → 'offers new insights into'；'As shown in Figure X, it can be seen that' → '[finding] (Figure X)'。",
            })

        # --- filler / padding phrases ---
        for m in _FILLER_RE.finditer(para):
            snippet = para[max(0, m.start() - 5):m.end() + 15].strip()
            issues.append({
                "level": "review",
                "issue": f"第{idx}段填充短语：\"{snippet}\"。建议删除或简化，如 'It is worth noting that' → 'Notably,' 或直接陈述事实。",
            })

    return issues


def check(source: Path, output: Path, manifest_path: Path, report: Path, issues_docx: Optional[Path], risk_report_docx: Optional[Path] = None) -> int:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    issues: List[Dict[str, str]] = []
    source_ref = reference_texts(source)
    output_ref = reference_texts(output)
    if source_ref != output_ref:
        issues.append({"level": "blocking", "issue": "参考文献列表发生变化，需要恢复原文。"})

    before = manifest.get("source_stats", {})
    after = source_stats(output)
    # Use endnote_addin_cite for the EndNote-specific comparison when available,
    # falling back to the legacy endnote_cite count for older manifests.
    before_endnote = before.get("endnote_addin_cite", before.get("endnote_cite", 0))
    after_endnote = after.get("endnote_addin_cite", after.get("endnote_cite", 0))
    if after_endnote < before_endnote:
        issues.append({"level": "blocking", "issue": "EndNote 引用字段（ADDIN EN.CITE）数量减少，需核对引用格式。"})
    # fldChar decrease is only blocking if EndNote citations also decreased,
    # because fldChar may include image/object fields unrelated to citations.
    if after.get("fldChar", 0) < before.get("fldChar", 0) and after_endnote < before_endnote:
        issues.append({"level": "blocking", "issue": "EndNote/Word 域数量减少，可能丢失引用域。"})

    paragraphs = paragraph_texts_before_refs(output)
    body = "\n".join(paragraphs)
    leftover_tokens = CIT_RE.findall(body)
    if leftover_tokens:
        issues.append({"level": "blocking", "issue": "正文仍残留 CIT 占位符，说明引用域未正确还原。"})

    # Check for leftover format markup markers in the rebuilt body.
    leftover_fmt = FMT_MARKER_RE.findall(body)
    if leftover_fmt:
        issues.append({"level": "blocking", "issue": f"正文仍残留格式标记（<<B>>/<<I>>/<<SUP>>/<<SUB>>），说明格式标记未被正确解析：{leftover_fmt[:10]}"})

    extra_cite_brackets = EXTRA_CITE_BRACKET_RE.findall(body)
    if extra_cite_brackets:
        examples = "；".join(sorted(set(extra_cite_brackets))[:10])
        issues.append({"level": "blocking", "issue": f"检测到引用标记后多余右中括号：{examples}"})

    issues.extend(abbreviation_issues(paragraphs))

    # Italic formatting checks (gene names, statistical symbols).
    issues.extend(italic_issues(output))

    # Figure subfigure reference completeness.
    issues.extend(figure_reference_issues(output))

    # Format detail checks (temperature, ×g, number ranges, unit spacing).
    issues.extend(format_detail_issues(output))

    # AI-style template pattern detection (repetitive phrasing, anthropomorphic
    # subjects, overstated causality, Figure-as-subject overuse).
    issues.extend(template_pattern_issues(output))

    if "GW6471" in body and not re.search(r"\bPPAR[- ]?(?:alpha|β|gamma|delta|α|γ|δ)\b", body, re.I):
        issues.append({"level": "review", "issue": "文中使用 GW6471，但未明确 PPAR 亚型；请核对是否应写作 PPARα 或其他亚型。"})

    if ("DFS" in body and "PFS" in body) or ("disease-free survival" in body.lower() and "progression-free survival" in body.lower()):
        issues.append({"level": "review", "issue": "全文同时出现 DFS 和 PFS，建议核对是否为同一终点并统一术语。"})

    cjk_count = len(CJK_RE.findall(body))
    if cjk_count > 20:
        issues.append({"level": "review", "issue": f"参考文献前仍有 {cjk_count} 个中文字符，需核对是否未译。"})

    expected_numeric = Counter()
    for seg in manifest.get("segments", []):
        expected_numeric.update(seg.get("numeric_citations", []))
    if expected_numeric:
        actual_numeric = Counter(NUMERIC_CITE_RE.findall(body))
        missing = []
        for marker, count in expected_numeric.items():
            if actual_numeric.get(marker, 0) < count:
                missing.append(f"{marker} x{count - actual_numeric.get(marker, 0)}")
        if missing:
            issues.append({"level": "blocking", "issue": "数字文献标记缺失：" + "；".join(missing[:20])})

    manifest_tokens = set(manifest.get("citation_store", {}).keys())
    if manifest_tokens:
        with zipfile.ZipFile(output) as zf:
            xml = zf.read("word/document.xml").decode("utf-8", errors="ignore")
        if xml.count("ADDIN EN.CITE") + xml.count("EndNote") == 0:
            issues.append({"level": "blocking", "issue": "输出文件中未检测到 EndNote 字段文本。"})

    qa = {
        "source": str(source),
        "output": str(output),
        "blocking_count": sum(1 for x in issues if x["level"] == "blocking"),
        "review_count": sum(1 for x in issues if x["level"] != "blocking"),
        "issues": issues,
        "stats": {"source": before, "output": after},
    }
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(qa, ensure_ascii=False, indent=2), encoding="utf-8")
    if issues_docx:
        write_issues_docx(issues_docx, issues)
    if risk_report_docx:
        risk_report = language_risk_scan(issues)
        write_risk_report_docx(risk_report_docx, risk_report)
    return 1 if qa["blocking_count"] else 0


def style_docx_paragraph(paragraph, first_line: bool = False) -> None:
    """Apply formatting to an issues-docx paragraph.

    Font: Times New Roman + SimSun (East Asian), size 12 pt (小四),
    colour black, 1.5× line spacing, 0 pt before/after, no first-line indent
    by default.
    """
    pf = paragraph.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.first_line_indent = Pt(24) if first_line else Pt(0)
    for run in paragraph.runs:
        run.font.name = "Times New Roman"
        run.font.size = Pt(12)
        run.font.color.rgb = RGBColor(0, 0, 0)
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "SimSun")


def write_issues_docx(
    path: Path,
    issues: List[Dict[str, str]],
) -> None:
    def _produce(out_path: Path) -> None:
        doc = Document()
        title = doc.add_paragraph("尚未解决的问题")
        style_docx_paragraph(title, first_line=False)
        if not issues:
            p = doc.add_paragraph("未发现需要人工处理的关键问题。")
            style_docx_paragraph(p, first_line=False)
        for i, item in enumerate(issues, 1):
            p = doc.add_paragraph(f"{i}. [{item['level']}] {item['issue']}")
            style_docx_paragraph(p, first_line=False)

        out_path.parent.mkdir(parents=True, exist_ok=True)
        doc.save(out_path)

    _safe_write_docx(_produce, path)


def make_smoke_translation(template: Path, output: Path) -> None:
    data = json.loads(template.read_text(encoding="utf-8"))
    for seg in data["segments"]:
        text = seg["source_text"]
        normalized = normalized_heading(text)
        if normalized == "摘要":
            translated = "Abstract"
        elif normalized == "关键词":
            translated = "Keywords"
        elif re.match(r"^\d+(\.\d+)*\s*", text):
            translated = re.sub(r"^(\d+(?:\.\d+)*)\s*(.*)$", r"\1 \2", text)
        else:
            translated = f"[SMOKE TEST ONLY - replace with polished English] {text}"
        seg["translated_text"] = translated
    output.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def batch(input_dir: Path, translation_dir: Path, output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    for source in sorted(input_dir.glob("*.docx")):
        stem = source.stem
        translation = translation_dir / stem / "translated_segments.json"
        if not translation.exists():
            print(f"SKIP {source.name}: missing {translation}")
            continue
        out = output_dir / f"{stem}_English_Manuscript.docx"
        build(source, translation, out)
        report = translation.parent / "qa_report.json"
        issues = translation.parent / "unresolved_issues.docx"
        check(source, out, translation.parent / "manifest.json", report, issues)
        print(f"OK {source.name} -> {out}")


def batch_extract(input_dir: Path, work_root: Path) -> None:
    work_root.mkdir(parents=True, exist_ok=True)
    for source in sorted(input_dir.glob("*.docx")):
        workdir = work_root / source.stem
        extract(source, workdir)
        print(f"OK {source.name} -> {workdir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("extract")
    p.add_argument("--input", required=True, type=Path)
    p.add_argument("--workdir", required=True, type=Path)

    p = sub.add_parser("build")
    p.add_argument("--input", required=True, type=Path)
    p.add_argument("--translation", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)

    p = sub.add_parser("check")
    p.add_argument("--source", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--manifest", required=True, type=Path)
    p.add_argument("--report", required=True, type=Path)
    p.add_argument("--issues-docx", type=Path)
    p.add_argument("--risk-report-docx", type=Path)

    p = sub.add_parser("smoke-translation")
    p.add_argument("--template", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)

    p = sub.add_parser("batch")
    p.add_argument("--input-dir", required=True, type=Path)
    p.add_argument("--translation-dir", required=True, type=Path)
    p.add_argument("--output-dir", required=True, type=Path)

    p = sub.add_parser("batch-extract")
    p.add_argument("--input-dir", required=True, type=Path)
    p.add_argument("--work-root", required=True, type=Path)

    args = parser.parse_args()
    if args.cmd == "extract":
        extract(args.input, args.workdir)
    elif args.cmd == "build":
        build(args.input, args.translation, args.output)
    elif args.cmd == "check":
        return check(args.source, args.output, args.manifest, args.report, args.issues_docx, args.risk_report_docx)
    elif args.cmd == "smoke-translation":
        make_smoke_translation(args.template, args.output)
    elif args.cmd == "batch":
        batch(args.input_dir, args.translation_dir, args.output_dir)
    elif args.cmd == "batch-extract":
        batch_extract(args.input_dir, args.work_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
