# Final Panel Quality Report

Generated: 2026-06-14 15:16:51

## Recommended file

- data/cleaned/final/final_panel_v1.csv

## Construction principle

- Base sample: nonfinancial, non-ST/non-PT, nonsuspended Chinese listed firms from 2016-2024.
- Unit of observation: firm-year.
- Original data resources were used read-only; no source files were modified or moved.
- The panel keeps the current unbalanced structure rather than forcing a balanced panel.
- Continuous controls and main greenwashing variables inherit 1%/99% winsorization from the prior regression panel.

## Core quality checks

| Item | Value |
|---|---:|
| Rows | 36405 |
| Firms | 5457 |
| Years | 2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024 |
| Duplicate firm-years | 0 |
| Digital_SCF = 1 firm-years | 3073 |
| AI_SCF = 1 firm-years | 680 |
| Nonmissing L1_Digital_SCF | 30663 |
| Nonmissing L1_AI_SCF | 30663 |
| Nonmissing residual greenwashing | 36405 |
| Low-carbon outcome matched rows | 15626 |
| Corporate digital transformation matched rows | 15626 |

## Added variable blocks

- Main treatment timing: Digital_SCF, AI_SCF, lagged L1 variables, adoption year, post-adoption flags, and event time.
- Text-intensity robustness: SCF keyword frequency/ratio, digital SCF content ratio, and technology-specific ratios.
- Greenwashing alternatives: log-difference greenwashing, within-year residual greenwashing, and within-year high-greenwashing dummies.
- Extension outcomes: carbon emission intensity, total carbon emissions, green supply chain demo, and corporate digital transformation.

## Important caveats

- Digital_SCF is better suited as the main treatment than AI_SCF because AI observations are sparse.
- SCF_keyword_ratio and digital-content ratios are already normalized by source text length; a standalone total annual-report word-count control is still unavailable in current cleaned files.
- Greenwashing_resid_w is a first-pass within-year residual of GreenTalk_log_w on GreenAction_log_w. It is useful as an alternative outcome, not as a complete identification fix.
- Low-carbon variables cover fewer matched rows and should be used as extension outcomes.
- Event-study designs still need careful pre-trend discussion.
