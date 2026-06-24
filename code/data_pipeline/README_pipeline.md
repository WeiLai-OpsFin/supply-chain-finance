# Data Cleaning Pipeline

This folder contains reproducible cleaning code for the main/journal 0.7 data panel.

## Source Rule

Source data are read from:

`external_data_source`

Do not modify, move, rename, or delete anything in that source directory.

All copied raw extracts, intermediate CSVs, cleaned panels, dictionaries, and logs are written under:

`data`

## Current Environment Note

On 2026-06-11, local `python.exe`, `py.exe`, `node.exe`, and `Rscript.exe` were blocked by Windows group policy. Therefore the project includes:

- Python scripts as the main reproducible research pipeline.
- PowerShell bridge scripts that can run in the current environment to extract selected zip files and convert simple CSMAR `.xlsx` files to CSV.

## Suggested Run Order

PowerShell bridge:

```powershell
.\00_extract_selected_zips.ps1
.\01_convert_xlsx_to_csv.ps1
.\02_build_panel_from_csv.ps1
.\03_finalize_core_panel.ps1
.\04_standardize_greenwashing_ps.ps1
.\05_merge_fin_controls.ps1
.\06_make_quality_summary.ps1
.\07_build_log_greenwashing.ps1
.\09_make_regression_panels_fast.ps1
.\10_winsorize_regression_panels_fast.ps1
.\11_filter_financial_firms.ps1
.\12_extract_trade_credit_mechanism.ps1
.\13_merge_trade_credit_mechanism.ps1
.\14_make_transparency_credit_panel.ps1
```

Python main pipeline, once Python is available:

```powershell
python 01_clean_scf.py
python 02_clean_greenwashing.py
python 03_build_panel.py
```

## Main Outputs

- `raw_selected/`: copied, extracted source tables needed for this analysis.
- `csv_intermediate/`: one CSV per selected CSMAR Excel table.
- `cleaned/ai_scf_greenwashing_panel_raw.csv`: first firm-year research panel.
- `cleaned/ai_scf_greenwashing_panel_v1.csv`: panel with yearly standardized greenwashing.
- `cleaned/ai_scf_greenwashing_panel_v2_controls.csv`: intermediate panel with financial controls.
- `cleaned/ai_scf_greenwashing_panel_v3_loggw.csv`: full sample panel with log greenwashing variables.
- `cleaned/regression_panel_baseline_2016_2024_nonfinancial_winsor_credit.csv`: current recommended baseline and financing-constraint panel.
- `cleaned/regression_panel_transparency_2016_2024_nonfinancial_winsor_credit.csv`: current recommended supply-chain transparency mechanism panel.
- `variable_dictionary.md`: variable source and construction notes.
- `data_cleaning_log.md`: source choices, status, and known gaps.

## Current Recommended File

Use this file first for baseline regressions:

```text
data\cleaned\regression_panel_baseline_2016_2024_nonfinancial_winsor_credit.csv
```

Use this file for the supply-chain transparency mechanism:

```text
data\cleaned\regression_panel_transparency_2016_2024_nonfinancial_winsor_credit.csv
```

Quality summary:

```text
data\logs\quality_summary_by_year.csv
```
