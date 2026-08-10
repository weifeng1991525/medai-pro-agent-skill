#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test_e2e_mock.py — medical-paper-writer-v2 端到端 Mock 测试（v3）

使用 Mock LLM（ANTHROPIC_MOCK=1）+ 真实 PubMed API，
以测试案例（老年 AML 临床研究，结果图）跑完整 run_paper.py 流程，
断言全部产物存在且结构正确。

v3 更新：
  - 引用格式从 [编号] 上标改为 (Author, Year) 行内引用
  - 参考文献列表按字母序排列，不编号
  - docx 嵌入原始图片
  - 模块引用从 paper_writer/figure_analyzer/section_writer 改为 pipeline/figure_tools/text_utils
  - 非 Mock 模式行为测试（run_paper.py 在无 ANTHROPIC_MOCK 时退出码 0 并提示）

运行方式：
    ANTHROPIC_MOCK=1 python -m pytest tests/test_e2e_mock.py -v

注意：
  - 需要网络访问 PubMed E-utilities（约 12-14 次请求，1-3 分钟）。
  - Mock 仅验证流程编排与产物结构，不验证 AI 写作质量。
  - 图片路径通过环境变量 MPW_TEST_FIGURES_DIR 指定，
    默认为技能包内 test_figures/ 目录。
"""

import os
import sys
import json
import re
import zipfile
import subprocess

import pytest

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SKILL_DIR)

# 测试图片目录：优先环境变量，其次技能包 test_figures/
FIGURES_DIR = os.environ.get(
    "MPW_TEST_FIGURES_DIR",
    os.path.join(SKILL_DIR, "test_figures")
)

CONTEXT = ("老年急性髓系白血病患者治疗强度与全因死亡的关系："
           "基于倾向评分重叠加权的观察性研究")


def _collect_figures():
    """收集测试图片（自然排序）"""
    if not os.path.isdir(FIGURES_DIR):
        return []
    exts = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".gif", ".webp")
    files = [os.path.join(FIGURES_DIR, f) for f in os.listdir(FIGURES_DIR)
             if f.lower().endswith(exts)]
    from run_paper import _natural_sort_key
    return sorted(files, key=_natural_sort_key)


FIGURES = _collect_figures()


@pytest.fixture(scope="module")
def e2e_output(tmp_path_factory):
    """运行完整 Mock 端到端流程，返回输出目录"""
    out_dir = tmp_path_factory.mktemp("e2e_output")
    env = os.environ.copy()
    env["ANTHROPIC_MOCK"] = "1"
    env.pop("ANTHROPIC_API_KEY", None)  # 确保走 Mock 路径

    cmd = [
        sys.executable, os.path.join(SKILL_DIR, "run_paper.py"),
        "--figures", *FIGURES,
        "--context", CONTEXT,
        "--output", str(out_dir),
    ]
    proc = subprocess.run(
        cmd, env=env, capture_output=True, text=True, timeout=1800,
        cwd=SKILL_DIR,
    )
    print(proc.stdout[-4000:])
    if proc.returncode != 0:
        print("STDERR:", proc.stderr[-3000:])
    assert proc.returncode == 0, f"run_paper.py 失败（退出码 {proc.returncode}）"
    return str(out_dir)


@pytest.mark.skipif(len(FIGURES) == 0, reason="未找到测试图片")
class TestE2EMock:
    """端到端产物结构断言（v3）"""

    def test_main_outputs_exist(self, e2e_output):
        for fname in ["paper_cn.docx", "paper_en.docx", "references.xlsx",
                      "references.nbib", "qc_report.md", "paper_output.zip"]:
            path = os.path.join(e2e_output, fname)
            assert os.path.exists(path), f"缺少产物: {fname}"
            assert os.path.getsize(path) > 0, f"产物为空: {fname}"

    def test_sections_exist(self, e2e_output):
        sections_dir = os.path.join(e2e_output, "sections")
        for fname in ["results_cn.txt", "methods_cn.txt", "introduction_cn.txt",
                      "discussion_cn.txt", "abstract_cn.txt", "abstract_en.txt",
                      "keywords_cn.txt", "keywords_en.txt", "title.txt",
                      "references_cn.txt", "references_en.txt",
                      "introduction_en.txt", "methods_en.txt",
                      "results_en.txt", "discussion_en.txt"]:
            path = os.path.join(sections_dir, fname)
            assert os.path.exists(path), f"缺少章节: {fname}"
            with open(path, encoding="utf-8") as f:
                assert f.read().strip(), f"章节为空: {fname}"

    def test_caches_exist(self, e2e_output):
        for fname in ["figure_analysis.json", "literature_intro_cache.json",
                      "literature_disc_cache.json"]:
            path = os.path.join(e2e_output, fname)
            assert os.path.exists(path), f"缺少缓存: {fname}"

    def test_figure_analysis_structure(self, e2e_output):
        with open(os.path.join(e2e_output, "figure_analysis.json"), encoding="utf-8") as f:
            data = json.load(f)
        assert "image_manifest" in data and "figures" in data
        figs = data["figures"]
        assert len(figs) == len(FIGURES)
        for fig in figs:
            assert fig["fig_title_cn"]
            assert fig["fig_caption_cn"]
            assert fig["result_desc_cn"]
            # v2 新增：英文图题
            assert "fig_title_en" in fig
            assert "fig_caption_en" in fig

    def test_docx_cn_structure(self, e2e_output):
        from docx import Document
        doc = Document(os.path.join(e2e_output, "paper_cn.docx"))
        full = "\n".join(p.text for p in doc.paragraphs)
        # 章节齐全
        for marker in ["摘要", "关键词", "Abstract", "Keywords",
                       "1. 引言", "2. 材料与方法", "3. 结果", "4. 讨论",
                       "参考文献", "作者贡献", "利益冲突", "数据可用性"]:
            assert marker in full, f"中文稿缺少: {marker}"
        # 中文图题
        assert "图1." in full or "图1" in full

    def test_docx_en_structure(self, e2e_output):
        from docx import Document
        doc = Document(os.path.join(e2e_output, "paper_en.docx"))
        full = "\n".join(p.text for p in doc.paragraphs)
        for marker in ["Abstract", "Keywords", "Introduction", "Methods",
                       "Results", "Discussion", "References",
                       "Author Contributions", "Conflict of Interest",
                       "Data Availability"]:
            assert marker in full, f"英文稿缺少: {marker}"
        # 英文图题（不应出现中文图题格式"图1."）
        assert "Figure 1." in full or "Figure 1 " in full or "Figure 1:" in full
        assert "图1." not in full

    # ==================================================================
    # v3 引用格式测试
    # ==================================================================

    def test_author_year_inline_in_docx(self, e2e_output):
        """v3：正文引用为 (Author, Year) 行内格式，不上标"""
        from docx import Document
        doc = Document(os.path.join(e2e_output, "paper_cn.docx"))
        full = "\n".join(p.text for p in doc.paragraphs)

        # 应存在 author-year 行内引用
        ay_pattern = r'\([A-Z][a-z]+(?:-[A-Z][a-z]+)?(?:,\s*[A-Z][a-z]+(?:-[A-Z][a-z]+)?)?(?:,\s*et al\.)?,\s*[12]\d{3}[a-z]?\)'
        citations = re.findall(ay_pattern, full)
        assert len(citations) > 0, "中文稿未找到 author-year 行内引用"

        # 不应有上标编号引用 [1] [2] 等
        for p in doc.paragraphs:
            for run in p.runs:
                if re.match(r'^\[\d+(?:[,\-]\d+)*\]$', run.text) and run.font.superscript:
                    pytest.fail(f"发现上标编号引用: {run.text}")

    def test_no_numbered_references(self, e2e_output):
        """v3：参考文献列表不编号（无 [1] [2] 等前缀）"""
        sections_dir = os.path.join(e2e_output, "sections")
        with open(os.path.join(sections_dir, "references_cn.txt"), encoding="utf-8") as f:
            refs = f.read()
        # 不应有 [数字] 开头的参考文献行
        numbered_lines = re.findall(r'^\[\d+\]', refs, re.MULTILINE)
        assert len(numbered_lines) == 0, f"参考文献列表仍有编号: {numbered_lines[:5]}"

    def test_references_alphabetical_order(self, e2e_output):
        """v3：参考文献按第一作者姓氏字母序排列"""
        sections_dir = os.path.join(e2e_output, "sections")
        with open(os.path.join(sections_dir, "references_cn.txt"), encoding="utf-8") as f:
            refs = f.read()
        lines = [l.strip() for l in refs.split('\n') if l.strip() and l.strip() != "参考文献"]
        assert len(lines) > 0, "参考文献列表为空"

        # 提取每行第一作者姓氏（Vancouver 格式：姓氏 名首字母, ...）
        # 支持 Unicode 姓氏（如 Döhner, Lübbert）
        surnames = []
        for line in lines:
            m = re.match(r'^([A-Z\u00C0-\u017F][\w\u00C0-\u017F\-]*)', line)
            if m:
                surnames.append(m.group(1).lower())
            else:
                surnames.append("zzz")  # 无法解析的排最后
        # 验证字母序
        assert surnames == sorted(surnames), \
            f"参考文献未按字母序排列: {surnames[:10]}"

    def test_citation_reference_consistency(self, e2e_output):
        """v3：正文 author-year 引用与参考文献列表一致（或降级模式有警告）"""
        sections_dir = os.path.join(e2e_output, "sections")
        with open(os.path.join(sections_dir, "references_cn.txt"), encoding="utf-8") as f:
            refs = f.read()

        # 收集正文中的 author-year 引用
        ay_pattern = r'\([A-Z][a-z]+(?:-[A-Z][a-z]+)?(?:,\s*[A-Z][a-z]+(?:-[A-Z][a-z]+)?)?(?:,\s*et al\.)?,\s*[12]\d{3}[a-z]?\)'
        body_citations = set()
        for fname in ["introduction_cn.txt", "methods_cn.txt",
                      "results_cn.txt", "discussion_cn.txt"]:
            with open(os.path.join(sections_dir, fname), encoding="utf-8") as f:
                body_citations.update(re.findall(ay_pattern, f.read()))

        # 检查是否有残留 [PMID:xxx] 或 [数字] 引用
        all_body = ""
        for fname in ["introduction_cn.txt", "methods_cn.txt",
                      "results_cn.txt", "discussion_cn.txt"]:
            with open(os.path.join(sections_dir, fname), encoding="utf-8") as f:
                all_body += f.read()
        pmid_residual = re.findall(r'\[PMID[:：]?\s*\d+\]', all_body, re.IGNORECASE)
        assert len(pmid_residual) == 0, f"正文残留 [PMID:xxx] 标记: {pmid_residual[:5]}"

        if body_citations:
            # 正常模式：正文有 author-year 引用
            # 验证参考文献列表非空
            ref_lines = [l for l in refs.split('\n') if l.strip() and l.strip() != "参考文献"]
            assert len(ref_lines) > 0, "有正文引用但参考文献列表为空"
        else:
            # 降级模式：QC 报告必须有流程级警告
            with open(os.path.join(e2e_output, "qc_report.md"), encoding="utf-8") as f:
                qc = f.read()
            assert "未检测到任何" in qc or "[PMID" in qc, "降级模式缺少 QC 警告"

    def test_nbib_matches_references(self, e2e_output):
        """v3：NBIB 条目数与参考文献列表行数一致（无编号格式）"""
        with open(os.path.join(e2e_output, "references.nbib"), encoding="utf-8") as f:
            nbib = f.read()
        nbib_count = nbib.count("PMID- ")
        sections_dir = os.path.join(e2e_output, "sections")
        with open(os.path.join(sections_dir, "references_cn.txt"), encoding="utf-8") as f:
            ref_count = len([l for l in f.read().split('\n')
                             if l.strip() and l.strip() != "参考文献"])
        assert nbib_count == ref_count, \
            f"NBIB {nbib_count} 条与参考文献 {ref_count} 条不一致"

    def test_xlsx_matches_references(self, e2e_output):
        """v3：XLSX 行数与参考文献数一致，PMID 列非空"""
        from openpyxl import load_workbook
        wb = load_workbook(os.path.join(e2e_output, "references.xlsx"))
        ws = wb.active
        sections_dir = os.path.join(e2e_output, "sections")
        with open(os.path.join(sections_dir, "references_cn.txt"), encoding="utf-8") as f:
            ref_count = len([l for l in f.read().split('\n')
                             if l.strip() and l.strip() != "参考文献"])
        assert ws.max_row - 1 == ref_count, \
            f"XLSX {ws.max_row - 1} 行与参考文献 {ref_count} 条不一致"
        # PMID 列非空
        for row in range(2, ws.max_row + 1):
            assert ws.cell(row=row, column=2).value, f"XLSX 第 {row} 行 PMID 为空"

    def test_xlsx_alphabetical_order(self, e2e_output):
        """v3：XLSX 参考文献按字母序排列"""
        from openpyxl import load_workbook
        wb = load_workbook(os.path.join(e2e_output, "references.xlsx"))
        ws = wb.active
        # Authors 列（第3列）应按字母序
        authors = []
        for row in range(2, ws.max_row + 1):
            val = ws.cell(row=row, column=3).value
            if val:
                # 提取第一作者姓氏（支持 Unicode）
                m = re.match(r'^([A-Z\u00C0-\u017F][\w\u00C0-\u017F\-]*)', val)
                authors.append(m.group(1).lower() if m else "zzz")
        assert authors == sorted(authors), \
            f"XLSX 未按字母序排列: {authors[:10]}"

    # ==================================================================
    # v3 图片嵌入测试
    # ==================================================================

    def test_figure_embedded_in_docx(self, e2e_output):
        """v3：docx 文件中应包含嵌入的原始图片"""
        from docx import Document
        doc = Document(os.path.join(e2e_output, "paper_cn.docx"))
        # 检查文档中是否有图片（通过 InlineShape）
        assert len(doc.inline_shapes) > 0, "中文稿未嵌入任何图片"
        assert len(doc.inline_shapes) >= len(FIGURES), \
            f"中文稿嵌入图片数 {len(doc.inline_shapes)} < 输入图片数 {len(FIGURES)}"

    def test_figure_embedded_in_en_docx(self, e2e_output):
        """v3：英文稿也应包含嵌入的原始图片（Mock 翻译可能合并小节，至少 1 张）"""
        from docx import Document
        doc = Document(os.path.join(e2e_output, "paper_en.docx"))
        assert len(doc.inline_shapes) > 0, "英文稿未嵌入任何图片"
        # Mock 翻译可能将多个结果小节合并为一段，导致图片数 < 输入数
        # 正常 Agent 模式下每个小节后都会嵌入对应图片
        # 此处仅验证至少有图片嵌入（Mock 限制）

    # ==================================================================
    # 打包与 QC 测试
    # ==================================================================

    def test_zip_completeness(self, e2e_output):
        with zipfile.ZipFile(os.path.join(e2e_output, "paper_output.zip")) as zf:
            names = zf.namelist()
        for expected in ["paper_cn.docx", "paper_en.docx", "references.xlsx",
                         "references.nbib", "qc_report.md",
                         "cache/figure_analysis.json",
                         "cache/literature_intro_cache.json",
                         "cache/literature_disc_cache.json"]:
            assert expected in names, f"ZIP 缺少: {expected}"
        assert any(n.startswith("sections/") for n in names), "ZIP 缺少 sections/"

    def test_qc_report_no_chinese_context_false_positives(self, e2e_output):
        """中文语境修复点：QC 报告不应出现已知误报"""
        with open(os.path.join(e2e_output, "qc_report.md"), encoding="utf-8") as f:
            qc = f.read()
        # 临床研究不应报"缺少试剂货号"
        assert "缺少试剂货号" not in qc, "临床场景误报试剂货号"
        # R 4.3.2软件 应被识别，不报"未找到统计软件说明"
        assert "未找到统计软件说明" not in qc, "R 4.3.2软件 未被识别"
        # 含"伦理委员会批准/知情同意"不应报伦理缺失
        assert "未找到伦理声明" not in qc, "伦理声明关键词未被识别"

    # ==================================================================
    # v3 非 Mock 模式行为测试
    # ==================================================================

    def test_non_mock_mode_exits_gracefully(self, tmp_path):
        """v3：无 ANTHROPIC_MOCK 时 run_paper.py 退出码 0 并提示 Agent 驱动模式"""
        env = os.environ.copy()
        env.pop("ANTHROPIC_MOCK", None)
        env.pop("ANTHROPIC_API_KEY", None)
        cmd = [
            sys.executable, os.path.join(SKILL_DIR, "run_paper.py"),
            "--figures", *FIGURES,
            "--output", str(tmp_path / "non_mock_out"),
        ]
        proc = subprocess.run(
            cmd, env=env, capture_output=True, text=True, timeout=60,
            cwd=SKILL_DIR,
        )
        # 非 Mock 模式应退出码 0（提示用户后退出）
        assert proc.returncode == 0, \
            f"非 Mock 模式应退出码 0，实际 {proc.returncode}\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
        # 输出应包含 Agent 驱动提示
        assert "Agent" in proc.stdout or "ANTHROPIC_MOCK" in proc.stdout, \
            f"非 Mock 模式未显示 Agent 驱动提示:\n{proc.stdout}"

    def test_no_api_key_required_in_mock(self, e2e_output):
        """v3：Mock 模式不依赖 ANTHROPIC_API_KEY（已在 fixture 中 pop）"""
        # 如果 e2e_output fixture 成功完成，说明 Mock 模式不需要 API key
        assert os.path.exists(os.path.join(e2e_output, "paper_cn.docx")), \
            "Mock 模式在无 API key 下未能生成产物"
