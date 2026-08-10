#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
run_paper.py — 论文写作技能入口脚本（Agent 驱动架构 v3）

v3 更新：
  - 移除 ANTHROPIC_API_KEY 依赖（AI 任务由 Agent 自身能力完成）
  - 移除 --api-key 参数
  - 保留 ANTHROPIC_MOCK=1 用于机械管线 Mock 测试
  - --max-lit 默认值改为 15（支持 ≥25 篇引用目标）

使用方式：
  1. Agent 驱动模式（正常使用）：
     Agent 按 SKILL.md 工作流逐步执行 AI 任务（图分析、分节写作、
     翻译、八维度审查），然后调用 pipeline.run_mechanical_pipeline()
     完成机械任务（文献检索、引用处理、docx 构建、QC、打包）。

  2. Mock 测试模式：
     ANTHROPIC_MOCK=1 python run_paper.py --figures 图1.png ... [选项]
     使用 Mock LLM 生成占位文本，验证机械管线流程正确性。

  3. 机械管线独立模式：
     已有图分析结果和各节文本时，可直接调用 pipeline 模块。

参数说明：
  --figures     结果图路径列表（按图编号顺序，支持 jpg/png/tiff）
  --output      输出目录（默认：./output）
  --no-english  只生成中文稿
  --context     研究背景提示
  --force       强制重新检索文献（忽略缓存）
  --max-lit     每个PubMed查询的最大文献数（默认：15）

示例：
  # Mock 测试
  ANTHROPIC_MOCK=1 python run_paper.py --figures figures/*.jpg --output ./output

  # 指定输出目录
  ANTHROPIC_MOCK=1 python run_paper.py --figures figures/*.jpg --output ./my_output

输出文件：
  output/paper_cn.docx      — 中文稿件（含嵌入原始图片）
  output/paper_en.docx      — 英文稿件（如需要）
  output/references.xlsx    — 参考文献表（按字母序）
  output/references.nbib    — 完整参考文献NBIB文件
  output/qc_report.md       — 正则QC报告
  output/paper_output.zip   — 所有文件打包
"""

import os
import sys
import argparse
import glob
import re
from typing import List

# 添加当前目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def parse_args():
    parser = argparse.ArgumentParser(
        description="医学科研论文自动写作工具（Agent 驱动架构 v3）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__
    )

    parser.add_argument(
        '--figures', '-f',
        nargs='+',
        required=True,
        help='结果图路径列表（按图编号顺序）'
    )
    parser.add_argument(
        '--output', '-o',
        default='./output',
        help='输出目录（默认：./output）'
    )
    parser.add_argument(
        '--no-english',
        action='store_true',
        default=False,
        help='只生成中文稿（默认同时生成英文稿）'
    )
    parser.add_argument(
        '--context', '-c',
        default='',
        help='研究背景提示（帮助AI更准确分析图片与检索文献）'
    )
    parser.add_argument(
        '--force',
        action='store_true',
        default=False,
        help='强制重新检索文献（忽略缓存）'
    )
    parser.add_argument(
        '--max-lit',
        type=int,
        default=15,
        help='每个PubMed查询的最大文献数（默认：15，范围1-25）'
    )

    return parser.parse_args()


def _natural_sort_key(path):
    """自然排序键：文件名中的数字按数值比较（Figure2 排在 Figure10 前）"""
    basename = os.path.basename(path)
    return [int(t) if t.isdigit() else t.lower()
            for t in re.split(r'(\d+)', basename)]


def validate_figures(figure_paths):
    """验证图片文件是否存在，过滤目录，按自然顺序排序"""
    valid_paths = []
    for path in figure_paths:
        # 支持通配符
        expanded = glob.glob(path)
        if expanded:
            valid_paths.extend(expanded)
        elif os.path.exists(path):
            valid_paths.append(path)
        else:
            print(f"⚠️ 图片文件不存在: {path}")

    # 过滤目录路径
    valid_paths = [p for p in valid_paths if os.path.isfile(p)]

    if not valid_paths:
        print("❌ 没有找到有效的图片文件")
        sys.exit(1)

    # 自然排序（确保图2在图10前面）
    valid_paths.sort(key=_natural_sort_key)
    return valid_paths


def main():
    args = parse_args()

    # --max-lit 上限校验
    if args.max_lit < 1 or args.max_lit > 25:
        print(f"❌ --max-lit 必须在 1-25 之间（当前: {args.max_lit}）")
        sys.exit(1)

    # Mock 模式检测
    mock_mode = os.environ.get('ANTHROPIC_MOCK') == '1'
    if mock_mode:
        print("🧪 ANTHROPIC_MOCK=1：使用 Mock LLM 生成占位文本（仅用于流程测试）")
    else:
        print("ℹ️ Agent 驱动架构：AI 任务由 Agent 自身能力完成")
        print("   本脚本在 Mock 模式下运行机械管线测试")
        print("   正常使用时由 Agent 按 SKILL.md 工作流调用 pipeline 模块")
        # 非 Mock 模式下提示用户
        print("\n   如需测试机械管线，请设置环境变量：")
        print("   export ANTHROPIC_MOCK=1")
        sys.exit(0)

    # 验证图片
    figure_paths = validate_figures(args.figures)
    print(f"✅ 找到 {len(figure_paths)} 张结果图:")
    for i, p in enumerate(figure_paths, 1):
        print(f"   图{i}: {p}")

    # 确定是否需要英文稿
    need_english = not args.no_english

    # 获取资源目录
    script_dir = os.path.dirname(os.path.abspath(__file__))
    resources_dir = os.path.join(script_dir, "resources")

    if not os.path.exists(resources_dir):
        print(f"❌ 资源目录不存在: {resources_dir}")
        sys.exit(1)

    print(f"\n📁 输出目录: {args.output}")
    print(f"📚 资源目录: {resources_dir}")
    print(f"🌐 生成英文稿: {'是' if need_english else '否'}")
    print(f"🔄 强制重新检索: {'是' if args.force else '否（使用缓存）'}")
    print(f"📖 每查询最大文献数: {args.max_lit}")

    # Mock 模式：使用 mock_llm 生成占位文本，然后运行机械管线
    try:
        zip_path = _run_mock_pipeline(
            figure_paths=figure_paths,
            output_dir=args.output,
            resources_dir=resources_dir,
            need_english=need_english,
            context=args.context,
            force_regen=args.force,
            max_lit_per_query=args.max_lit
        )
        print(f"\n🎉 完成！最终文件: {zip_path}")

    except KeyboardInterrupt:
        print("\n⚠️ 用户中断，已保存的内容在缓存中，下次运行可继续")
        sys.exit(0)
    except Exception as e:
        print(f"\n❌ 运行失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


def _run_mock_pipeline(
    figure_paths: List[str],
    output_dir: str,
    resources_dir: str,
    need_english: bool,
    context: str,
    force_regen: bool,
    max_lit_per_query: int
) -> str:
    """Mock 模式：使用 mock_llm 生成占位文本，然后运行机械管线。

    此函数仅在 ANTHROPIC_MOCK=1 时调用，用于验证机械管线流程正确性。
    """
    from mock_llm import MockAnthropic, _build_response
    from figure_tools import FigureResult, create_figure_result, get_combined_results_summary
    from text_utils import load_prompts, parse_abstract_and_keywords, parse_title
    from pipeline import run_mechanical_pipeline

    client = MockAnthropic()
    prompts = load_prompts(resources_dir)
    print(f"✅ 加载提示词: {list(prompts.keys())}")

    # =========================================================================
    print("\n" + "=" * 60)
    print("[Mock] Step 1: 图分析（Mock 占位）")
    print("=" * 60)

    figures = []
    for i, fig_path in enumerate(figure_paths, 1):
        print(f"  [Mock] 分析图{i}: {os.path.basename(fig_path)}")
        # Mock 图分析：两步调用模拟
        prompt1 = f"【图题】请分析图{i}【图例说明】"
        resp1 = _build_response(prompt1, has_image=True)
        # 解析 Mock 响应
        fig_title_cn = _extract_marker(resp1, "【图题】")
        fig_caption_cn = _extract_marker(resp1, "【图例说明】")
        sub_figs_str = _extract_marker(resp1, "【小图标签】")
        methods_str = _extract_marker(resp1, "【实验方法】")

        prompt2 = f"【结果主题】图{i}【结果描述】"
        resp2 = _build_response(prompt2, has_image=True)
        result_desc_cn = _extract_marker(resp2, "【结果描述】")

        # Mock 英文图题
        prompt3 = f"【英文图题】图{i}【英文图例说明】"
        resp3 = _build_response(prompt3, has_image=False)
        fig_title_en = _extract_marker(resp3, "【英文图题】")
        fig_caption_en = _extract_marker(resp3, "【英文图例说明】")

        fig = create_figure_result(
            fig_num=i,
            fig_path=fig_path,
            fig_title_cn=fig_title_cn,
            fig_caption_cn=fig_caption_cn,
            result_desc_cn=result_desc_cn,
            sub_figures=sub_figs_str.split(",") if sub_figs_str else [],
            methods_hint=methods_str.split(",") if methods_str else [],
            fig_title_en=fig_title_en,
            fig_caption_en=fig_caption_en
        )
        figures.append(fig)
        print(f"  ✅ 图{i}分析完成: {fig_title_cn[:40]}...")

    results_summary = get_combined_results_summary(figures)

    # =========================================================================
    print("\n" + "=" * 60)
    print("[Mock] Step 2: 文献检索（真实 PubMed API）")
    print("=" * 60)

    from text_utils import search_literature_for_intro, search_literature_for_discussion

    intro_lit_text, intro_all_lits, intro_pmid_to_lit = search_literature_for_intro(
        results_summary, max_per_query=max_lit_per_query
    )
    print(f"  引言文献池: {len(intro_all_lits)} 篇")

    intro_pmids_set = set(intro_pmid_to_lit.keys())
    disc_lit_text, disc_all_lits, disc_pmid_to_lit = search_literature_for_discussion(
        results_summary, intro_pmids_set, max_per_query=max_lit_per_query
    )
    print(f"  讨论文献池: {len(disc_all_lits)} 篇")

    # =========================================================================
    print("\n" + "=" * 60)
    print("[Mock] Step 3: 分节写作（Mock 占位）")
    print("=" * 60)

    # 方法
    methods_prompt = f"{prompts.get('METHODS', '')}\n\n研究结果如下：\n{results_summary}\n\n涉及的实验方法包括：{', '.join(get_all_methods_from_figs(figures))}"
    methods_cn = _call_mock(client, methods_prompt)

    # 引言
    intro_prompt = f"{prompts.get('INTRODUCTION', '')}\n\n实验结果如下：\n{results_summary}\n\n文献如下（每条包含PMID和摘要摘录）：\n{intro_lit_text}\n\n【重要引用规则】：\n- 只在该文献的摘要内容明确支持你所写的具体论点时，才在该论点后标注[PMID:xxx]\n- 禁止在泛泛的总结性语句、推论性语句后引用文献\n- 每个[PMID:xxx]必须能在上方文献列表中找到对应条目\n- 不要引用文献列表中没有的PMID"
    introduction_cn = _call_mock(client, intro_prompt)

    # 讨论
    disc_prompt = f"{prompts.get('DISCUSSION_MAIN', '')}\n\n研究结果如下：\n{results_summary}\n\n文献如下（每条包含PMID和摘要摘录）：\n{disc_lit_text}\n\n【重要引用规则】：\n- 只在该文献的摘要内容明确支持你所写的具体论点时，才在该论点后标注[PMID:xxx]\n- 禁止在泛泛的总结性语句后引用文献\n- 禁止在推论性语句后引用文献\n- 每个[PMID:xxx]必须能在上方文献列表中找到对应条目\n- 不要引用文献列表中没有的PMID\n- 目标引用约15篇文献，分散在各段落中"
    disc_main = _call_mock(client, disc_prompt)
    disc_end_prompt = f"{prompts.get('DISCUSSION_END', '')}\n\n研究结果如下：\n{results_summary}"
    disc_end = _call_mock(client, disc_end_prompt)
    discussion_cn = disc_main + "\n\n" + disc_end

    # 结果（直接从图分析结果构建）
    results_cn = "\n\n".join(
        f"3.{fig.fig_num}. {fig.fig_title_cn}\n\n{fig.result_desc_cn}"
        for fig in figures
    )

    # 中文摘要
    abs_cn_prompt = f"{prompts.get('ABSTRACT_CN', '')}\n\n方法：\n{methods_cn[:2000]}\n\n结果：\n{results_summary}\n\n讨论：\n{discussion_cn[:2000]}"
    abstract_cn = _call_mock(client, abs_cn_prompt)

    # 英文摘要 + 关键词
    abs_en_prompt = f"{prompts.get('ABSTRACT_EN', '')}\n\n中文摘要如下：\n{abstract_cn}"
    abs_en_raw = _call_mock(client, abs_en_prompt)
    abstract_en, keywords_cn, keywords_en = parse_abstract_and_keywords(abs_en_raw)

    # 题目
    title_prompt = f"{prompts.get('TITLE', '')}\n\n摘要如下：\n{abstract_cn}"
    title_raw = _call_mock(client, title_prompt)
    title_cn, title_en = parse_title(title_raw)

    print(f"  中文题目: {title_cn}")
    print(f"  英文题目: {title_en}")

    # =========================================================================
    if need_english:
        print("\n" + "=" * 60)
        print("[Mock] Step 4: 英文翻译（Mock 占位）")
        print("=" * 60)

        translate_template = prompts.get("TRANSLATE", "")
        introduction_en = _call_mock(client, f"{translate_template}\n\n中文稿件如下：\n{introduction_cn}")
        methods_en = _call_mock(client, f"{translate_template}\n\n中文稿件如下：\n{methods_cn}")
        results_en = _call_mock(client, f"{translate_template}\n\n中文稿件如下：\n{results_cn}")
        discussion_en = _call_mock(client, f"{translate_template}\n\n中文稿件如下：\n{discussion_cn}")
    else:
        introduction_en = methods_en = results_en = discussion_en = ""

    # =========================================================================
    print("\n" + "=" * 60)
    print("[Mock] Step 5: 运行机械管线")
    print("=" * 60)

    sections = {
        "introduction_cn": introduction_cn,
        "methods_cn": methods_cn,
        "results_cn": results_cn,
        "discussion_cn": discussion_cn,
        "abstract_cn": abstract_cn,
        "abstract_en": abstract_en,
        "keywords_cn": keywords_cn,
        "keywords_en": keywords_en,
        "title_cn": title_cn,
        "title_en": title_en,
        "introduction_en": introduction_en,
        "methods_en": methods_en,
        "results_en": results_en,
        "discussion_en": discussion_en,
    }

    # 文献缓存保存（供机械管线使用）
    import json
    from text_utils import serialize_literature_cache

    os.makedirs(output_dir, exist_ok=True)
    intro_cache_path = os.path.join(output_dir, "literature_intro_cache.json")
    with open(intro_cache_path, 'w', encoding='utf-8') as f:
        json.dump(serialize_literature_cache(intro_lit_text, intro_pmid_to_lit),
                  f, ensure_ascii=False, indent=2)

    disc_cache_path = os.path.join(output_dir, "literature_disc_cache.json")
    with open(disc_cache_path, 'w', encoding='utf-8') as f:
        json.dump(serialize_literature_cache(disc_lit_text, disc_pmid_to_lit),
                  f, ensure_ascii=False, indent=2)

    # 运行机械管线（force_regen=True 跳过文献缓存，因为上面已检索）
    zip_path = run_mechanical_pipeline(
        figure_paths=figure_paths,
        output_dir=output_dir,
        resources_dir=resources_dir,
        figures=figures,
        sections=sections,
        need_english=need_english,
        force_regen=True,  # 跳过文献缓存（已在上面检索）
        max_lit_per_query=max_lit_per_query
    )

    return zip_path


def _extract_marker(text: str, marker: str) -> str:
    """从 Mock 响应中提取标记后的内容"""
    if marker not in text:
        return ""
    start = text.find(marker) + len(marker)
    rest = text[start:].strip()
    # 取到下一个标记或行尾
    next_marker_idx = len(rest)
    for m in ["【图题】", "【图例说明】", "【小图标签】", "【实验方法】",
              "【结果主题】", "【结果描述】", "【英文图题】", "【英文图例说明】"]:
        idx = rest.find(m)
        if idx != -1 and idx < next_marker_idx:
            next_marker_idx = idx
    return rest[:next_marker_idx].strip()


def _call_mock(client, prompt: str) -> str:
    """调用 Mock 客户端生成文本"""
    resp = client.messages.create(
        model="mock",
        max_tokens=4000,
        messages=[{"role": "user", "content": prompt}]
    )
    return resp.content[0].text


def get_all_methods_from_figs(figures):
    """从图分析结果中提取所有方法"""
    from figure_tools import get_all_methods
    return get_all_methods(figures)


if __name__ == "__main__":
    main()
