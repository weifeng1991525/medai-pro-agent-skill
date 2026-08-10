#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
stats_validator.py — 统计验证前置模块

在稿件修订前，扫描全文（正文 + 表格）提取所有统计值，
若用户提供原始数据文件（--stats-data），则用 scipy.stats 重新计算
并对比稿件中的值，生成验证报告。

不匹配的统计值自动列入作者核对清单，避免修订过程中发现数值错误导致返工。
"""

from __future__ import annotations

import json
import re
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from docx import Document

from config import STATS_PATTERNS


# ============================================================================
# 1. 从 DOCX 提取统计值
# ============================================================================

def extract_statistics_from_docx(doc_path: str | Path) -> List[Dict[str, Any]]:
    """从稿件中提取所有统计值。

    遍历正文段落和表格单元格，用 STATS_PATTERNS 正则匹配各类统计值。

    返回: [{"value_type": "p_value", "matched_text": "P = 0.03",
            "value": "0.03", "context": "...", "para_index": int,
            "table_info": None|(t,r,c)}, ...]
    """
    doc_path = Path(doc_path)
    doc = Document(str(doc_path))
    results = []

    # 编译正则
    compiled = {name: re.compile(pat, re.IGNORECASE) for name, pat in STATS_PATTERNS.items()}

    # 正文段落
    for i, para in enumerate(doc.paragraphs):
        text = para.text
        if not text.strip():
            continue
        _extract_stats_from_text(text, i, None, compiled, results)

    # 表格单元格段落
    global_idx = len(doc.paragraphs)
    for t_idx, table in enumerate(doc.tables):
        for r_idx, row in enumerate(table.rows):
            for c_idx, cell in enumerate(row.cells):
                for para in cell.paragraphs:
                    text = para.text
                    if not text.strip():
                        continue
                    _extract_stats_from_text(
                        text, global_idx, (t_idx, r_idx, c_idx),
                        compiled, results
                    )
                    global_idx += 1

    return results


def _extract_stats_from_text(
    text: str,
    para_index: int,
    table_info: Optional[Tuple[int, int, int]],
    compiled: Dict[str, re.Pattern],
    results: List[Dict[str, Any]],
) -> None:
    """从单段文本中提取统计值，追加到 results。"""
    for stat_name, pattern in compiled.items():
        for m in pattern.finditer(text):
            matched_text = m.group(0)
            # 提取数值部分（去掉标签字母和运算符）
            value = re.sub(r'^[A-Za-zχΧ\s=<>²²LjungBox\-]+', '', matched_text).strip()
            if not value:
                value = matched_text

            # 上下文：匹配位置前后各30字符
            start = max(0, m.start() - 30)
            end = min(len(text), m.end() + 30)
            context = text[start:end].strip()

            results.append({
                "value_type": stat_name,
                "matched_text": matched_text,
                "value": value,
                "context": context,
                "para_index": para_index,
                "table_info": list(table_info) if table_info else None,
            })


# ============================================================================
# 2. 用原始数据验证统计值
# ============================================================================

def validate_statistics(
    extracted_stats: List[Dict[str, Any]],
    data_file_path: str | Path,
) -> Dict[str, Any]:
    """用原始数据验证统计值。

    目前支持 CSV/Excel 文件，自动检测列名并尝试匹配统计值类型。
    验证策略：
      - P值：根据数据列进行 t检验/卡方检验，对比稿件中的 P 值
      - r值：计算 Spearman/Pearson 相关系数，对比稿件中的 r 值
      - 其他统计值：标记为 unverifiable（需要更多上下文才能验证）

    返回: {"matched": [...], "mismatched": [...], "unverifiable": [...]}
    """
    data_file_path = Path(data_file_path)

    # 加载数据
    try:
        if data_file_path.suffix.lower() in ('.csv', '.txt'):
            import pandas as pd
            df = pd.read_csv(str(data_file_path))
        elif data_file_path.suffix.lower() in ('.xlsx', '.xls'):
            import pandas as pd
            df = pd.read_excel(str(data_file_path))
        else:
            return {
                "matched": [],
                "mismatched": [],
                "unverifiable": extracted_stats,
                "error": f"不支持的数据文件格式: {data_file_path.suffix}",
            }
    except Exception as e:
        return {
            "matched": [],
            "mismatched": [],
            "unverifiable": extracted_stats,
            "error": f"数据文件加载失败: {e}",
        }

    try:
        from scipy import stats as scipy_stats
    except ImportError:
        return {
            "matched": [],
            "mismatched": [],
            "unverifiable": extracted_stats,
            "error": "scipy 未安装，无法执行统计验证",
        }

    matched = []
    mismatched = []
    unverifiable = []

    # 尝试自动检测数值列
    numeric_cols = [c for c in df.columns if df[c].dtype in ('float64', 'int64', 'float32', 'int32')]

    for stat in extracted_stats:
        stat_type = stat["value_type"]
        stat_value = stat["value"]

        try:
            if stat_type == "p_value" and len(numeric_cols) >= 2:
                # 尝试对前两列数值做 t检验
                col1, col2 = numeric_cols[0], numeric_cols[1]
                data1 = df[col1].dropna()
                data2 = df[col2].dropna()
                if len(data1) > 1 and len(data2) > 1:
                    _, computed_p = scipy_stats.ttest_ind(data1, data2)
                    computed_p_str = f"{computed_p:.3f}"
                    if _values_match(stat_value, computed_p_str):
                        matched.append({**stat, "computed_value": computed_p_str})
                    else:
                        mismatched.append({**stat, "computed_value": computed_p_str})
                else:
                    unverifiable.append(stat)
            elif stat_type == "r_value" and len(numeric_cols) >= 2:
                # 尝试对前两列数值做 Spearman 相关
                col1, col2 = numeric_cols[0], numeric_cols[1]
                data1 = df[col1].dropna()
                data2 = df[col2].dropna()
                if len(data1) > 2 and len(data2) > 2:
                    computed_r, _ = scipy_stats.spearmanr(data1, data2)
                    computed_r_str = f"{computed_r:.2f}"
                    if _values_match(stat_value, computed_r_str):
                        matched.append({**stat, "computed_value": computed_r_str})
                    else:
                        mismatched.append({**stat, "computed_value": computed_r_str})
                else:
                    unverifiable.append(stat)
            else:
                unverifiable.append(stat)
        except Exception:
            unverifiable.append(stat)

    return {
        "matched": matched,
        "mismatched": mismatched,
        "unverifiable": unverifiable,
    }


def _values_match(value1: str, value2: str, tolerance: int = 1) -> bool:
    """比较两个统计值是否匹配（允许小数位差异在 tolerance 以内）。

    策略：提取数值部分，比较到指定小数位。
    """
    # 提取数值
    v1 = re.search(r'-?\d+\.?\d*', value1)
    v2 = re.search(r'-?\d+\.?\d*', value2)
    if not v1 or not v2:
        return value1.strip() == value2.strip()

    try:
        f1 = float(v1.group(0))
        f2 = float(v2.group(0))
        # 比较到 tolerance 位小数
        return abs(f1 - f2) < 10 ** (-tolerance)
    except ValueError:
        return False


# ============================================================================
# 3. 生成验证报告
# ============================================================================

def generate_stats_validation_report(
    validation_result: Dict[str, Any],
    output_path: str | Path,
) -> None:
    """生成统计验证报告 JSON。"""
    report = {
        "matched_count": len(validation_result.get("matched", [])),
        "mismatched_count": len(validation_result.get("mismatched", [])),
        "unverifiable_count": len(validation_result.get("unverifiable", [])),
        "matched": validation_result.get("matched", []),
        "mismatched": validation_result.get("mismatched", []),
        "unverifiable": validation_result.get("unverifiable", []),
    }
    if "error" in validation_result:
        report["error"] = validation_result["error"]

    output_path = Path(output_path)
    output_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"  [统计验证] 报告已生成: {output_path}")
    print(f"    匹配: {report['matched_count']}, 不匹配: {report['mismatched_count']}, 无法验证: {report['unverifiable_count']}")


def stats_validation_to_author_check_items(
    validation_result: Dict[str, Any],
) -> List[str]:
    """将不匹配的统计值转换为作者核对清单条目。"""
    items = []
    for stat in validation_result.get("mismatched", []):
        location = ""
        if stat.get("table_info"):
            t, r, c = stat["table_info"]
            location = f"表格{t+1}第{r+1}行第{c+1}列"
        else:
            location = f"段落{stat.get('para_index', -1) + 1}"

        items.append(
            f"{location} {stat['value_type']} 稿件值={stat['value']}，"
            f"原始数据计算值={stat.get('computed_value', 'N/A')}，请核对"
        )
    return items
