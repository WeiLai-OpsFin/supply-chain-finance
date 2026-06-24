# Supply Chain Finance Data and Empirical Code

This repository contains the reproducible data-processing pipeline, analysis-ready datasets, and empirical scripts for studying digital supply chain finance and corporate greenwashing among Chinese listed firms.

## Repository Layout

- `code/data_pipeline/`: scripts that extract, clean, merge, winsorize, and document the base panel.
- `code/final_empirical/`: scripts that build the final panel and run fixed-effect, robustness, hard-green-action, and DML analyses.
- `data/cleaned/base/`: cleaned base panels and regression panels.
- `data/cleaned/final/`: final analysis panels used by the empirical scripts.
- `results/final_empirical/`: compact CSV outputs from the final empirical runs.
- `docs/`: data status notes, cleaning logs, and variable dictionaries.

## Reproducible Workflow

Use Windows PowerShell and Python 3.12. The repository includes cleaned panels and final empirical outputs. Raw source files are not included.

1. Use the included cleaned panels in `data/cleaned/base/` and `data/cleaned/final/`.
2. Re-run final panel diagnostics with `code/final_empirical/02_make_final_panel_reports.ps1`.
3. Run baseline regressions with `code/final_empirical/03_run_final_panel_regressions.py`.
4. Run enhanced robustness and extension modules with scripts `04_*` through `09_*`.
5. To rebuild everything from raw files, obtain the raw inputs listed below and place them in the same folder names expected by `code/data_pipeline/`.

Python scripts can be run with:

```powershell
E:\Python312\python.exe code\final_empirical\03_run_final_panel_regressions.py
```

## Main Data Files

- `data/cleaned/final/final_panel_v1.csv`
- `data/cleaned/final/final_panel_v1_regready.csv`
- `data/cleaned/final/final_panel_v2_enhanced.csv`
- `data/cleaned/final/final_panel_v3_hardgreen.csv`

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

- The source research drafts and manuscript files are intentionally excluded.
- Raw source tables, browser profiles, package caches, temporary render files, and local dependency folders are excluded.
- Cleaned analysis panels are included so the empirical scripts can be run directly.
- The repository does not require modifying any original local data source.
