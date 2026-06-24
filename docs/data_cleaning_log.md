# 数据清洗日志

## 基本原则

- 源数据目录：`external_data_source`
- 项目输出目录：`data`
- 本次只读取源数据，并把需要用到的压缩包解压到项目目录的 `raw_selected/` 副本中。
- 没有修改、移动或删除源数据目录中的任何文件。

## 当前环境限制

2026-06-11 测试发现：

- `python.exe` 被 Windows 组策略阻止；
- `py.exe` 被 Windows 组策略阻止；
- `node.exe` 被 Windows 组策略阻止；
- `Rscript.exe` 被 Windows 组策略阻止。

因此，本目录中保留了 Python 主清洗脚本，但本次实际可运行部分优先使用 PowerShell 和 `tar`。

## 已筛选的数据表

| 模块 | 项目内目录 | 原始表 | 用途 |
|---|---|---|---|
| AI赋能供应链金融 | `raw_selected/scf_digital_detail` | `SCF_FINDigitalDetail.xlsx` | 构造 `AI_SCF`、`Digital_SCF`、技术分类 |
| 供应链金融强度 | `raw_selected/scf_business_stat` | `SCF_BusinessStats.xlsx` | 供应链金融词频和内容强度 |
| 商业信用/话语权 | `raw_selected/commercial_credit` | `SCF_TradeCreditPower.xlsx` | 商业信用、上下游话语权、行业竞争 |
| 供应链透明度代理 | `raw_selected/sc_concentration` | `SC_ConcentrationIndex.xlsx` | 供应链集中度，构造透明度代理 |
| 绿色话语 | `raw_selected/gsc_wordfreq_stat` | `GSC_WordFreqStat.xlsx` | 绿色供应链词频 |
| 碳话语 | `raw_selected/carbon_wordfreq_stat` | `GSC_CarbonInfoWordFreqStat.xlsx` | 碳信息词频 |
| 绿色行动 | `raw_selected/gsc_management` | `GSC_ManagementIndex.xlsx` | 绿色供应链管理行动 |
| 环境投入 | `raw_selected/environment_cost` | `CNE_EnvirTreatExpenseY.xlsx` | 环境治理费用 |
| 碳减排行动 | `raw_selected/carbon_reduction` | `CNE_CEmissReduceY.xlsx` | 碳减排量 |
| 融资约束 | `raw_selected/finconst_sa` | `BDT_FinConstSA.xlsx` | `SA` 指数 |
| 控制变量 | `raw_selected/fin_index` | `BDT_FinIndex.xlsx` | 资产规模、负债率、ROA、成长性等 |
| 公司信息 | `raw_selected/company_info` | `SC_EnterpriseInfo.xlsx` | 公司基础信息备选 |

## 变量构造状态

- `AI_SCF`：由供应链金融数字化明细表中的 `SCFDigitalType`、`SCFDigitalCode`、`SCFDigitalContent` 识别。
- `Digital_SCF`：只要企业-年份存在供应链金融数字化记录即为 1。
- `GreenTalk_log`：`ln(1 + 绿色供应链词频 + 碳信息词频)`。
- `GreenAction_log`：`绿色供应链管理行动 + ln(1 + 环境治理费用) + ln(1 + 碳减排量)`。
- `Greenwashing_log`：分年份标准化后构造为 `GreenTalk_log_z - GreenAction_log_z`。
- `Greenwashing_log_w`：最终推荐回归面板中使用的 1%/99% 缩尾版漂绿变量。
- `FC`：先用 `SA` 指数。
- `Transparency`：第一版用供应链集中度取负作为代理，即 `Transparency_proxy = -SupplyChainConcentration`。
- `ProvidedTradeCredit_to_assets`、`ObtainedTradeCredit_to_assets`、`NetTradeCredit_to_assets`：商业信用机制变量，最终回归面板中已提供缩尾版 `_w`。

## 后续可升级事项

1. 当 Python/R 可运行后，复核 PowerShell 版 log、年度标准化和缩尾结果。
2. 检查 `Greenwashing` 指标是否需要更多绿色行动口径，例如绿色工厂、绿色园区、绿色示范企业。
3. 补充滞后一期、替代 `AI_SCF` 口径、替代漂绿口径和异质性检验脚本。
4. 如果审稿人质疑透明度代理，补充主要客户/供应商披露完整度指标。

## 2026-06-11 继续清洗结果

已生成中间面板：

```text
cleaned/ai_scf_greenwashing_panel_v2_controls.csv
```

该面板包含：

- AI/数字化供应链金融变量；
- 绿色话语、绿色行动和年度标准化漂绿变量；
- 融资约束 `SA`；
- 供应链透明度代理；
- 财务控制变量。

已生成质量摘要：

```text
logs/quality_summary_by_year.csv
```

关键规模：

- 公司-年份记录：74,212 行；
- 年份范围：2000-2025；
- `AI_SCF=1`：719 行；
- `Digital_SCF=1`：3,367 行；
- `SA` 非缺失：72,660 行；
- `TotalAssets` 非缺失：72,663 行；
- `SupplyChainConcentration` 非缺失：69,047 行。

注意：

- 本节记录的是中间面板 `v2_controls` 的状态，不是最终推荐回归面板。
- 中间面板中的 `Greenwashing` 是早期年度标准化口径，构造为 `yearly_z(GreenTalk_raw) - yearly_z(GreenAction_raw)`。
- 早期转换得到的 `commercial_credit.csv` 不完整，最终使用的是重新抽取的 `commercial_credit_mechanism_annual.csv`。
- 财务控制变量已经由 `fin_index.csv` 合并到 `v2_controls` 面板。

## 2026-06-11 最终规范化处理

已进一步完成：

1. 生成 log 口径漂绿变量：

```text
cleaned/ai_scf_greenwashing_panel_v3_loggw.csv
```

2. 生成 2016-2024、非金融、剔除 ST/暂停上市/总资产异常、连续变量 1%/99% 缩尾后的回归面板：

```text
cleaned/regression_panel_baseline_2016_2024_nonfinancial_winsor_credit.csv
cleaned/regression_panel_transparency_2016_2024_nonfinancial_winsor_credit.csv
```

3. 完整抽取商业信用年度机制变量：

```text
csv_intermediate/commercial_credit_mechanism_annual.csv
```

4. 将商业信用机制变量并入最终推荐面板。

最终推荐面板规模：

- 基准回归面板：36,405 行，5,457 家公司；
- 供应链透明度机制面板：36,054 行，5,443 家公司；
- 基准面板中 `AI_SCF=1`：680 行；
- 基准面板中 `Digital_SCF=1`：3,073 行；
- 基准面板中 `ProvidedTradeCredit_to_assets_w` 非缺失：36,404 行；
- 主键 `firm_id + year` 重复值：0。

金融企业剔除采用公司层面规则：如果某公司任一年行业代码以 `J` 开头，或行业名称/证券简称显示为金融、银行、保险、证券、信托、期货等，则该公司在回归样本中整体剔除。
