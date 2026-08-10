# NSFC Budget Generator

## When To Use
当需要生成国家自然科学基金预算说明文本与配套测算表，并做一致性核对时使用。

中文触发词：`国自然预算`、`NSFC 预算`、`预算说明`、`预算表`、`XLSX 对账`、`经费测算`。

## Scope
- 做：根据研究内容与总额生成预算说明 DOCX 与预算对账 XLSX，并做金额一致性校验。
- 不做：整套申请书填充（应使用专门的申请书填充技能）。

## Inputs
- 研究内容文本、预算总额（元），可选输出路径。
- 随技能附带的模板与示例：`2026预算原模版.docx`、`地区基金完成例子-35W.docx`、`面上项目完成例子-48W.docx`。

## Outputs
- 预算说明 DOCX 与 Excel 对账工作簿。

## Quick Start
```bash
python generate_budget.py --help
python generate_budget.py --research "<research text>" --amount 480000 --output <budget.docx> --excel <budget.xlsx>
```

## Workflow
1. 准备研究内容文本，确定预算总额。
2. 运行入口命令生成预算说明 DOCX 与对账 XLSX。
3. 脚本内置双重核对（按“万元”小计求和 与 按“单价×数量”求积两条路径），生成后请检查终端是否报告对账一致。

## Performance Guardrails
- 直接从入口命令开始，不要预扫描无关文件。
- 参数不清楚时先运行 `--help`。
- 硬失败后最多重试一次，然后返回确切的报错信息。
- 文本产物统一使用 UTF-8 无 BOM，避免编码问题。

## Scientific Caveats
- 预算明细的单价与数量为示例性测算，实际申报需按单位财务规定与项目实际据实编制。
- 各分项“单价×数量”应与该项小计金额一致；如调整明细，请同步保持算式与小计、总额三者一致。
