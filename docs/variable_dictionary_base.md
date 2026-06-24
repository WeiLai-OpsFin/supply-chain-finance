# 变量字典

## 主键

| 变量名 | 中文名 | 来源 | 构造方式 | 频率 |
|---|---|---|---|---|
| `firm_id` | 证券代码 | 各表 `Symbol` | 保留 6 位证券代码 | 公司-年度 |
| `year` | 年份 | 各表 `EndDate` / `Enddate` | 提取前四位年份 | 公司-年度 |

## 核心解释变量

| 变量名 | 中文名 | 来源 | 原始字段 | 构造方式 |
|---|---|---|---|---|
| `AI_SCF` | AI赋能供应链金融 | `SCF_FINDigitalDetail.xlsx` | `SCFDigitalType`, `SCFDigitalCode`, `SCFDigitalContent` | 企业-年份中出现人工智能/AI/人工智能技术编码则取 1 |
| `Digital_SCF` | 数字化供应链金融 | `SCF_FINDigitalDetail.xlsx` | `SCFDigitalType`, `SCFDigitalCode`, `SCFDigitalContent` | 企业-年份存在任一供应链金融数字化记录则取 1 |
| `BigData_SCF` | 大数据赋能供应链金融 | 同上 | 同上 | 出现大数据技术则取 1 |
| `Blockchain_SCF` | 区块链赋能供应链金融 | 同上 | 同上 | 出现区块链技术则取 1 |
| `CloudComputing_SCF` | 云计算赋能供应链金融 | 同上 | 同上 | 出现云计算技术则取 1 |
| `SCF_keyword_total` | 供应链金融关键词总词频 | `SCF_BusinessStats.xlsx` | `SCFKeyWordTotalNum` | 直接取值 |
| `SCF_keyword_ratio` | 供应链金融关键词词频占比 | `SCF_BusinessStats.xlsx` | `SCFKeyWordTotalFreqRatio` | 直接取值 |

## 被解释变量

| 变量名 | 中文名 | 来源 | 原始字段 | 构造方式 |
|---|---|---|---|---|
| `GSC_word_freq_annual` | 年报绿色供应链词频 | `GSC_WordFreqStat.xlsx` | `AnnRprtTtlWrdFrqncy` | 直接取值 |
| `Carbon_word_freq_annual` | 年报碳信息词频 | `GSC_CarbonInfoWordFreqStat.xlsx` | `ARCITtlWrdFrqncy` | 直接取值 |
| `GSC_action_score` | 绿色供应链行动得分 | `GSC_ManagementIndex.xlsx` | 多个绿色管理虚拟变量 | 对绿色管理、绿色生产、绿色产品、绿色披露等虚拟变量求和 |
| `Env_treat_expense` | 环境治理费用 | `CNE_EnvirTreatExpenseY.xlsx` | `Amount` | 企业-年份求和 |
| `Carbon_reduction` | 碳减排量 | `CNE_CEmissReduceY.xlsx` | `CEmissRed`, `CO2EmissRed` | 优先使用 `CEmissRed`，缺失时使用 `CO2EmissRed` |
| `GreenTalk_log` | log 口径绿色话语强度 | 绿色供应链词频、碳词频 | 上述两个词频 | `ln(1 + GSC_word_freq_annual + Carbon_word_freq_annual)` |
| `GreenAction_log` | log 口径绿色行动强度 | 绿色管理、环境治理费用、碳减排 | 上述行动变量 | `GSC_action_score + ln(1 + Env_treat_expense) + ln(1 + Carbon_reduction)` |
| `GreenTalk_log_z` | 年度标准化绿色话语 | 清洗脚本生成 | `GreenTalk_log` | 分年份标准化 |
| `GreenAction_log_z` | 年度标准化绿色行动 | 清洗脚本生成 | `GreenAction_log` | 分年份标准化 |
| `Greenwashing_log` | log 口径漂绿 | 清洗脚本生成 | `GreenTalk_log_z`, `GreenAction_log_z` | `GreenTalk_log_z - GreenAction_log_z` |
| `Greenwashing_log_w` | 缩尾后 log 口径漂绿 | 最终回归面板 | `Greenwashing_log` | 在 2016-2024 非金融基准样本内按 1%/99% 缩尾 |

说明：当前推荐回归面板使用 `Greenwashing_log_w` 作为被解释变量。旧版 `Greenwashing` 仍保留在中间面板中，可作为后续稳健性或口径对比。

## 机制变量

| 变量名 | 中文名 | 来源 | 原始字段 | 构造方式 |
|---|---|---|---|---|
| `SA` | 融资约束 SA 指数 | `BDT_FinConstSA.xlsx` | `SA` | 直接取值 |
| `SupplyChainConcentration` | 供应链集中度 | `SC_ConcentrationIndex.xlsx` | `SupplyChainConcentration` | 直接取值 |
| `Transparency_proxy` | 供应链透明度代理 | `SC_ConcentrationIndex.xlsx` | `SupplyChainConcentration` | 第一版用 `-SupplyChainConcentration` |
| `ProvidedTradeCredit` | 企业提供的商业信用 | `SCF_TradeCreditPower.xlsx` | `ProvidedTradeCredit` | 直接取值 |
| `ObtainedTradeCredit` | 企业获得的商业信用 | `SCF_TradeCreditPower.xlsx` | `ObtainedTradeCredit` | 直接取值 |
| `OverallBargainingPower` | 整体话语权 | `SCF_TradeCreditPower.xlsx` | `OverallBargainingPower` | 直接取值 |
| `ProvidedTradeCredit_to_assets` | 提供商业信用/总资产 | `SCF_TradeCreditPower.xlsx` + 回归面板 `TotalAssets` | `ProvidedTradeCredit`, `TotalAssets` | `ProvidedTradeCredit / TotalAssets` |
| `ObtainedTradeCredit_to_assets` | 获得商业信用/总资产 | 同上 | `ObtainedTradeCredit`, `TotalAssets` | `ObtainedTradeCredit / TotalAssets` |
| `NetTradeCredit_to_assets` | 净获得商业信用/总资产 | 同上 | `ObtainedTradeCredit`, `ProvidedTradeCredit`, `TotalAssets` | `(ObtainedTradeCredit - ProvidedTradeCredit) / TotalAssets` |
| `*_w` | 缩尾变量 | 最终回归面板 | 对应连续变量 | 在 2016-2024 非金融基准样本内按 1%/99% 缩尾 |

## 控制变量

| 变量名 | 中文名 | 来源 | 原始字段 | 构造方式 |
|---|---|---|---|---|
| `TotalAssets` | 总资产 | `BDT_FinIndex.xlsx` | `TotalAssets` | 直接取值，回归中建议取对数 |
| `TotalLiabilities` | 总负债 | `BDT_FinIndex.xlsx` | `TotalLiabilities` | 直接取值 |
| `OperatingRevenue` | 营业收入 | `BDT_FinIndex.xlsx` | `OperatingRevenue` | 直接取值 |
| `OperatingNetCashFlow` | 经营性净现金流 | `BDT_FinIndex.xlsx` | `OperatingNetCashFlow` | 直接取值 |
| `ROA` | 总资产净利率 | `BDT_FinIndex.xlsx` | `ROA` | 直接取值 |
| `AssetLiabilityRatio` | 资产负债率 | `BDT_FinIndex.xlsx` | `AssetLiabilityRatio` | 直接取值 |
| `TangibleAssetRatio` | 有形资产比例 | `BDT_FinIndex.xlsx` | `TangibleAssetRatio` | 直接取值 |
| `CurrentRatio` | 流动比率 | `BDT_FinIndex.xlsx` | `CurrentRatio` | 直接取值 |
| `OperatingRevenueGrowth` | 营业收入增长率 | `BDT_FinIndex.xlsx` | `OperatingRevenueGrowth` | 直接取值 |
| `BankLoanRatio` | 银行借款比例 | `BDT_FinIndex.xlsx` | `BankLoanRatio` | 直接取值 |
| `STPT` | 是否 ST/*ST/PT | `BDT_FinConstSA.xlsx` | `STPT` | 稳健性中用于剔除 |
| `IsSuspend` | 是否暂停上市 | `BDT_FinConstSA.xlsx` | `IsSuspend` | 稳健性中用于剔除 |
