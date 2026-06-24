# 数据整理状态报告

更新时间：2026-06-11

## 最终推荐使用文件

当前建议优先使用这两个研究回归面板：

基准回归与融资约束机制：

`data\cleaned\regression_panel_baseline_2016_2024_nonfinancial_winsor_credit.csv`

供应链透明度机制：

`data\cleaned\regression_panel_transparency_2016_2024_nonfinancial_winsor_credit.csv`

这两个文件已经处理：

- AI/数字技术赋能供应链金融变量；
- log 口径绿色话语、绿色行动和漂绿变量；
- 融资约束 `SA`；
- 供应链透明度代理；
- 财务控制变量；
- 商业信用机制变量；
- 2016-2024 年窗口；
- ST/*ST/PT、暂停上市、金融企业、总资产异常样本剔除；
- 连续变量 1%/99% 缩尾。

## 样本规模

- 基准回归样本：36,405 行，5,457 家公司。
- 透明度机制样本：36,054 行，5,443 家公司。
- 基准样本中 `AI_SCF=1`：680 行。
- 基准样本中 `Digital_SCF=1`：3,073 行。
- 基准样本中 `Greenwashing_log_w`、`SA_w` 均非缺失。
- 商业信用比例变量覆盖 36,404 行。

年度覆盖率摘要：

`data\logs\quality_summary_by_year.csv`

## 已生成的主要数据文件

| 文件 | 说明 |
|---|---|
| `cleaned/ai_scf_greenwashing_panel_raw.csv` | 初始合并面板 |
| `cleaned/ai_scf_greenwashing_panel_v0.csv` | 技术虚拟变量空白填 0 后的面板 |
| `cleaned/ai_scf_greenwashing_panel_v1.csv` | 加入年度标准化 `Greenwashing` 的面板 |
| `cleaned/ai_scf_greenwashing_panel_v2_controls.csv` | 加入财务控制变量后的中间面板 |
| `cleaned/ai_scf_greenwashing_panel_v3_loggw.csv` | 加入 log 口径漂绿变量的全样本面板 |
| `cleaned/regression_panel_baseline_2016_2024_nonfinancial_winsor_credit.csv` | 当前推荐的基准回归面板 |
| `cleaned/regression_panel_transparency_2016_2024_nonfinancial_winsor_credit.csv` | 当前推荐的透明度机制面板 |

## 漂绿变量当前口径

最终推荐回归面板使用 log 口径漂绿变量：

```text
Greenwashing_log = yearly_z(GreenTalk_log) - yearly_z(GreenAction_log)
Greenwashing_log_w = Greenwashing_log 的 1%/99% 缩尾版本
```

其中：

```text
GreenTalk_log = ln(1 + GSC_word_freq_annual + Carbon_word_freq_annual)
GreenAction_log = GSC_action_score + ln(1 + Env_treat_expense) + ln(1 + Carbon_reduction)
```

说明：

- `Greenwashing_log_w` 是当前推荐用于基准回归和机制检验的被解释变量。
- 旧版 `Greenwashing` 仍保留在中间面板中，构造为 `yearly_z(GreenTalk_raw) - yearly_z(GreenAction_raw)`，可作为后续稳健性或口径对比。
- Python/R 可用后，可以再复核 PowerShell 版 log、年度标准化和缩尾结果，但当前最终面板已经包含可直接回归的 log 口径变量。

## 商业信用机制变量

商业信用机制变量已经从原始 Excel 中按年度合并报表行重新抽取，输出为：

`data\csv_intermediate\commercial_credit_mechanism_annual.csv`

已并入当前推荐回归面板，主要变量包括：

- `ProvidedTradeCredit`
- `ObtainedTradeCredit`
- `OverallBargainingPower`
- `SupplierPower2`
- `CustomerPower2`
- `ProvidedTradeCredit_to_assets`
- `ObtainedTradeCredit_to_assets`
- `NetTradeCredit_to_assets`
- 上述三个比例变量的缩尾版本 `_w`

## 环境限制

本机当前组策略仍阻止：

- Python；
- R；
- Node；
- cscript；
- 新开 PowerShell 进程；
- PowerShell `Add-Type`。

所以本次清洗使用了当前 PowerShell 会话可执行的脚本。所有源数据只读，所有产物写在项目目录。

## 下一步建议

1. 用 `regression_panel_baseline_2016_2024_nonfinancial_winsor_credit.csv` 跑基准回归和融资约束机制。
2. 用 `regression_panel_transparency_2016_2024_nonfinancial_winsor_credit.csv` 跑供应链透明度机制。
3. 后续补滞后一期、替代漂绿口径、替代 AI_SCF 口径和异质性检验。
4. Python/R 可用后，可复核 PowerShell 版 log 和缩尾计算。
