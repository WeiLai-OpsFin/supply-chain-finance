# Variable Dictionary: Final Panel for main2026 v1

Recommended data file: data/cleaned/final/final_panel_v1.csv

| Variable | Meaning | Suggested use |
|---|---|---|
| firm_id | Listed firm security code | Panel key |
| year | Fiscal year | Panel key |
| Digital_SCF | Digital-enabled supply chain finance dummy | Recommended main treatment |
| AI_SCF | AI-enabled supply chain finance dummy | AI-era extension / technology split |
| BigData_SCF / Blockchain_SCF / CloudComputing_SCF | Technology-split SCF dummies | Technology heterogeneity |
| SCF_keyword_ratio | SCF keyword frequency ratio normalized by source text length | Text-length-adjusted robustness |
| SCF_keyword_log | ln(1 + SCF keyword total), computed in PowerShell with an arithmetic log approximation | Continuous SCF intensity |
| DigitalContentRatio_log | ln(1 + digital SCF content ratio) | Continuous digital SCF intensity |
| L1_Digital_SCF | One-year lag of Digital_SCF | Preferred baseline timing |
| L1_AI_SCF | One-year lag of AI_SCF | Lagged AI extension |
| Greenwashing_log_w | Winsorized log-based greenwashing measure | Main outcome candidate |
| Greenwashing_resid_w | Winsorized within-year residual greenwashing measure | Alternative outcome |
| HighGreenwashing_q75_year | Within-year top-quartile greenwashing dummy | Binary robustness |
| GreenTalk_log_w | Winsorized green-talk measure | Decomposition outcome |
| GreenAction_log_w | Winsorized green-action measure | Decomposition outcome |
| SA_w | Winsorized SA financing-constraint index | Mechanism/control |
| Transparency_proxy_w | Winsorized negative supply-chain concentration proxy | Transparency mechanism |
| ln_CemissionIntensity_w | Winsorized log carbon-emission intensity | Hard green extension outcome |
| GreenSupplyChainDemo | Green supply chain demonstration enterprise indicator | Hard green extension outcome |
| ln_FirmDigitalTotal_w | Winsorized log corporate digital transformation score | Complementary digital outcome |

## Recommended empirical ordering

1. Baseline: Greenwashing_log_w on L1_Digital_SCF with firm and year fixed effects, clustered by firm.
2. Decomposition: GreenTalk_log_w and GreenAction_log_w.
3. Text robustness: SCF_keyword_ratio, SCF_keyword_log, DigitalContentRatio_log.
4. Alternative outcomes: Greenwashing_resid_w and HighGreenwashing_q75_year.
5. Adoption/event designs: Digital_EventTime and Post_Digital_SCF with transparent pre-trend caveats.
6. Extension outcomes: carbon intensity, green supply chain demo, and corporate digital transformation.
