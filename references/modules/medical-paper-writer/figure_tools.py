#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
figure_tools.py — 论文结果图分析工具模块（Agent 驱动架构）

职责：
  提供 FigureResult 数据结构与图分析结果的缓存管理工具，
  供 Agent 在完成图分析（AI 任务）后保存/加载结果。

与原 figure_analyzer.py 的区别：
  - 移除了 make_llm_client() 和 analyze_single_figure()（LLM 调用）
  - 图分析由 Agent 自身视觉能力完成，本模块仅提供数据结构与缓存工具
  - 保留 FigureResult、encode_image_base64、_file_md5、缓存逻辑等机械功能

输出文件：
  output/figure_analysis.json — 所有图的分析结果（JSON 格式，含图片 MD5 清单）
"""

import os
import json
import base64
import hashlib
import re
from dataclasses import dataclass, field, asdict
from typing import List, Optional, Dict


# ============================================================================
# 数据类
# ============================================================================

@dataclass
class FigureResult:
    """单张图的分析结果"""
    fig_num: int           # 图编号（1, 2, 3...）
    fig_path: str          # 图文件路径
    fig_title_cn: str      # 中文图题（主要结论式）
    fig_caption_cn: str    # 中文图例说明（含各小图说明、缩写、统计标记）
    result_desc_cn: str    # 中文结果描述（一段话，客观描述）
    sub_figures: List[str] = field(default_factory=list)  # 小图标签 [A, B, C...]
    methods_hint: List[str] = field(default_factory=list) # 涉及的实验方法提示
    fig_title_en: str = ""    # 英文图题（英文稿使用）
    fig_caption_en: str = ""  # 英文图例说明（英文稿使用）


# ============================================================================
# 图片工具函数
# ============================================================================

def _file_md5(path: str) -> str:
    """计算文件 MD5，用于缓存图片清单校验"""
    h = hashlib.md5()
    try:
        with open(path, 'rb') as f:
            for chunk in iter(lambda: f.read(65536), b''):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return ""


def encode_image_base64(image_path: str) -> tuple:
    """将图片编码为base64，返回 (base64_data, media_type)"""
    ext = os.path.splitext(image_path)[1].lower()
    media_type_map = {
        '.jpg': 'image/jpeg',
        '.jpeg': 'image/jpeg',
        '.png': 'image/png',
        '.gif': 'image/gif',
        '.webp': 'image/webp',
        '.tif': 'image/tiff',
        '.tiff': 'image/tiff',
    }
    media_type = media_type_map.get(ext, 'image/jpeg')
    # TIFF 需转为 JPEG（python-docx 不支持 TIFF 嵌入）
    if ext in ('.tif', '.tiff'):
        try:
            from PIL import Image
            import io
            img = Image.open(image_path)
            buf = io.BytesIO()
            img.convert('RGB').save(buf, format='JPEG')
            data = base64.standard_b64encode(buf.getvalue()).decode('utf-8')
            return data, 'image/jpeg'
        except Exception:
            pass
    with open(image_path, 'rb') as f:
        data = base64.standard_b64encode(f.read()).decode('utf-8')
    return data, media_type


def get_image_dimensions(image_path: str) -> tuple:
    """获取图片宽高（像素），返回 (width, height)。

    用于 docx 嵌入时判断单栏/双栏。
    """
    try:
        from PIL import Image
        img = Image.open(image_path)
        return img.size  # (width, height)
    except Exception:
        return (0, 0)


def is_two_column_figure(image_path: str, threshold: float = 1.5) -> bool:
    """判断图片是否为双栏图（宽高比 > threshold）。

    单栏图宽约 8cm，双栏图宽约 16cm。
    宽高比 > 1.5 通常为双栏组合图。
    """
    w, h = get_image_dimensions(image_path)
    if w == 0 or h == 0:
        return False
    return (w / h) > threshold


# ============================================================================
# 缓存管理（供 Agent 调用）
# ============================================================================

def save_figure_results(
    results: List[FigureResult],
    output_dir: str,
    figure_paths: List[str]
) -> str:
    """保存图分析结果到 JSON 缓存。

    供 Agent 在完成图分析后调用。

    参数：
      results: FigureResult 列表
      output_dir: 输出目录
      figure_paths: 原始图片路径列表（用于生成 MD5 清单）

    返回：
      缓存文件路径
    """
    cache_path = os.path.join(output_dir, "figure_analysis.json")
    current_manifest = {
        os.path.basename(p): _file_md5(p) for p in figure_paths
    }

    os.makedirs(output_dir, exist_ok=True)
    with open(cache_path, 'w', encoding='utf-8') as f:
        json.dump({
            "image_manifest": current_manifest,
            "figures": [asdict(r) for r in results]
        }, f, ensure_ascii=False, indent=2)

    print(f"✅ 图分析结果已保存: {cache_path}")
    return cache_path


def load_figure_results(
    output_dir: str,
    figure_paths: List[str],
    force_reanalyze: bool = False
) -> Optional[List[FigureResult]]:
    """加载缓存的图分析结果。

    供 Agent 在开始图分析前调用，检查是否有有效缓存。

    参数：
      output_dir: 输出目录
      figure_paths: 原始图片路径列表（用于校验缓存有效性）
      force_reanalyze: 是否强制忽略缓存

    返回：
      FigureResult 列表（有有效缓存时），或 None（无缓存/缓存失效时）
    """
    cache_path = os.path.join(output_dir, "figure_analysis.json")
    current_manifest = {
        os.path.basename(p): _file_md5(p) for p in figure_paths
    }

    if not force_reanalyze and os.path.exists(cache_path):
        with open(cache_path, 'r', encoding='utf-8') as f:
            cached_raw = json.load(f)
        cached_manifest = {}
        cached_items = cached_raw
        if isinstance(cached_raw, dict):
            cached_manifest = cached_raw.get("image_manifest", {})
            cached_items = cached_raw.get("figures", [])
        if cached_manifest and cached_manifest != current_manifest:
            print("  ⚠️ 图片文件已变化，缓存自动失效，需重新分析")
            return None
        elif len(cached_items) != len(figure_paths):
            print("  ⚠️ 图片数量与缓存不一致，需重新分析")
            return None
        elif cached_items:
            print(f"✅ 加载缓存的图分析结果: {cache_path}")
            results = []
            for item in cached_items:
                known = {k: v for k, v in item.items()
                         if k in FigureResult.__dataclass_fields__}
                results.append(FigureResult(**known))
            return results

    return None


# ============================================================================
# 结果汇总工具
# ============================================================================

def get_all_methods(figures: List[FigureResult]) -> List[str]:
    """从所有图的分析结果中提取不重复的实验方法列表"""
    methods = []
    seen = set()
    for fig in figures:
        for m in fig.methods_hint:
            if m not in seen:
                seen.add(m)
                methods.append(m)
    return methods


def get_combined_results_summary(figures: List[FigureResult]) -> str:
    """生成所有结果的综合摘要，用于后续各部分写作"""
    lines = []
    for fig in figures:
        lines.append(f"=== 图{fig.fig_num}: {fig.fig_title_cn} ===")
        lines.append(fig.result_desc_cn)
        lines.append("")
    return "\n".join(lines)


def create_figure_result(
    fig_num: int,
    fig_path: str,
    fig_title_cn: str,
    fig_caption_cn: str,
    result_desc_cn: str,
    sub_figures: Optional[List[str]] = None,
    methods_hint: Optional[List[str]] = None,
    fig_title_en: str = "",
    fig_caption_en: str = ""
) -> FigureResult:
    """创建 FigureResult 对象（供 Agent 构造分析结果时调用）。

    参数：
      fig_num: 图编号
      fig_path: 图文件路径
      fig_title_cn: 中文图题（主要结论式）
      fig_caption_cn: 中文图例说明
      result_desc_cn: 中文结果描述
      sub_figures: 小图标签列表 [A, B, C...]
      methods_hint: 涉及的实验方法列表
      fig_title_en: 英文图题
      fig_caption_en: 英文图例说明

    返回：
      FigureResult 对象
    """
    return FigureResult(
        fig_num=fig_num,
        fig_path=fig_path,
        fig_title_cn=fig_title_cn,
        fig_caption_cn=fig_caption_cn,
        result_desc_cn=result_desc_cn,
        sub_figures=sub_figures or [],
        methods_hint=methods_hint or [],
        fig_title_en=fig_title_en,
        fig_caption_en=fig_caption_en
    )
