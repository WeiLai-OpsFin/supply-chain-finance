# Supply Chain Finance Data and Empirical Code

This repository contains cleaned data, reproducible data-processing code, and empirical scripts for studying digital supply chain finance and corporate greenwashing among Chinese listed firms.

## Research Question

Does digital supply chain finance reduce corporate greenwashing, or does it mainly increase firms' green disclosure and promotion?

## Data

- Scope: Chinese listed firms, 2016-2024.
- Final panel: 36,405 firm-year observations from 5,457 firms.
- Main regression sample: 27,800 firm-year observations from 5,264 firms.
- Unit of observation: firm-year.
- Raw source files are not included. The repository includes cleaned panels that can be used directly.

## Key Findings

- Digital supply chain finance is significantly positively associated with greenwashing in firm and year fixed-effect regressions.
- The association is concentrated in green talk: green disclosure and green wording increase.
- Green action does not show a statistically significant increase in the main decomposition regression.
- These results should be interpreted as fixed-effect associations, not as a completed causal identification design.

![Key coefficient chart](docs/figures/key_coefficients.png)

## Repository Layout

- `code/data_pipeline/`: scripts that extract, clean, merge, winsorize, and document the base panel.
- `code/final_empirical/`: scripts that build the final panel and run fixed-effect, robustness, hard-green-action, and DML analyses.
- `data/cleaned/base/`: cleaned base panels and regression panels.
- `data/cleaned/final/`: final analysis panels used by the empirical scripts.
- `results/final_empirical/`: compact CSV outputs from the final empirical runs.
- `docs/`: data status notes, cleaning logs, variable dictionaries, reports, and figures.

## Reproducible Workflow

Use Python 3.12 or a recent Python 3 release. The repository includes cleaned panels and final empirical outputs, so raw source files are not needed for the main regressions.

Install dependencies:

```powershell
python -m pip install -r requirements.txt
```

Run the baseline fixed-effect regressions from the repository root:

```powershell
python code/final_empirical/03_run_final_panel_regressions.py
```

Regenerate the README coefficient chart:

```powershell
python code/final_empirical/10_make_readme_coefficient_chart.py
```

Optional final-panel diagnostics can be run with:

```powershell
powershell -ExecutionPolicy Bypass -File code/final_empirical/02_make_final_panel_reports.ps1
```

Enhanced robustness and extension modules are in `code/final_empirical/04_*` through `09_*`.

## Main Data Files

- `data/cleaned/final/final_panel_v1.csv`
- `data/cleaned/final/final_panel_v1_regready.csv`
- `data/cleaned/final/final_panel_v2_enhanced.csv`
- `data/cleaned/final/final_panel_v3_hardgreen.csv`

## Main Result Files

- `results/final_empirical/final_regression_key_summary.csv`
- `results/final_empirical/final_regression_coefficients.csv`
- `results/final_empirical/final_regression_model_summary.csv`
- `results/final_empirical/final_event_study_coefficients.csv`
- `results/final_empirical/final_panel_descriptive_stats.csv`

## Raw Inputs Used

The raw files used to construct the cleaned panels are not included in this repository. The cleaning pipeline used the following source tables:

- `SC_EnterpriseInfo.xlsx`: listed-company basic information.
- `SC_ConcentrationIndex.xlsx`: supply chain concentration indicators.
- `SCF_BusinessStats.xlsx`: supply chain finance business text statistics.
- `SCF_FINDigitalDetail.xlsx`: digital supply chain finance detail records.
- `SCF_TradeCreditPower.xlsx`: trade credit and commercial credit measures.
- `BDT_FinIndex.xlsx`: financial index controls.
- `BDT_FinConstSA.xlsx`: SA financing-constraint measures.
- `GSC_ManagementIndex.xlsx`: green supply chain management indicators.
- `GSC_WordFreqStat.xlsx`: green supply chain word-frequency statistics.
- `GSC_CarbonInfoWordFreqStat.xlsx`: carbon-information word-frequency statistics.
- `CNE_CEmissReduceY.xlsx`: carbon-emission reduction data.
- `CNE_EnvirTreatExpenseY.xlsx`: environmental treatment expense data.
- `GSC_ManaDemoEntList.xlsx`: green supply chain demonstration enterprise list.
- `GSC_GreenFactoriesList.xlsx`: green factory list.
- `GSC_CITIIndex.xlsx`: CITI index data.

## Notes

- Source research drafts and manuscript files are intentionally excluded.
- Raw source tables, browser profiles, package caches, temporary render files, and local dependency folders are excluded.
- Cleaned analysis panels are included so the empirical scripts can be run directly.
- The repository does not require modifying any original local data source.
