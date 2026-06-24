from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
RESULT_DIR = ROOT / "results" / "final_empirical"
REPORT_DIR = ROOT / "docs"
LOG_DIR = ROOT / "logs" / "final_empirical"
for directory in [RESULT_DIR, REPORT_DIR, LOG_DIR]:
    directory.mkdir(parents=True, exist_ok=True)


def fmt(coef, t, stars) -> str:
    if pd.isna(coef) or pd.isna(t):
        return ""
    star_text = "" if pd.isna(stars) else str(stars)
    return f"{float(coef):.4f}{star_text}\n({float(t):.2f})"


def make_panel_a(summary: pd.DataFrame) -> pd.DataFrame:
    outcome_order = [
        ("Greenwashing_resid_fey_w", "Residual greenwashing"),
        ("Greenwashing_hardofficial_w", "Hard-official greenwashing"),
        ("GreenTalk_log_w", "Green talk"),
        ("GreenAction_log_w", "Green action"),
        ("HardGreenActionIndex", "Hard green action"),
    ]
    tier_order = [
        ("A_finance_only", "Finance controls"),
        ("B_dynamic_history", "Dynamic controls"),
        ("C_decomposed_history", "Lagged talk/action"),
        ("D_supply_general_digital", "Supply + digital controls"),
        ("E_text_augmented", "Text-augmented controls"),
    ]
    rows = []
    for outcome, label in outcome_order:
        row = {"Outcome": label}
        for tier, tier_label in tier_order:
            hit = summary[(summary["outcome"] == outcome) & (summary["tier"] == tier)]
            if hit.empty:
                row[tier_label] = ""
                row[f"{tier_label} N"] = ""
            else:
                r = hit.iloc[0]
                row[tier_label] = fmt(r["ensemble_coef"], r["ensemble_t"], r.get("ensemble_stars", ""))
                row[f"{tier_label} N"] = int(r["n"])
        rows.append(row)
    return pd.DataFrame(rows)


def make_panel_b(v4: pd.DataFrame) -> pd.DataFrame:
    rows = []
    keep = [
        ("future_digital_placebo", "Greenwashing_resid_fey_w", "F1_Digital_SCF", "Future Digital_SCF -> residual greenwashing"),
        ("future_persistent_placebo", "Greenwashing_resid_fey_w", "F1_Persistent_Digital_SCF", "Future persistent Digital_SCF -> residual greenwashing"),
        ("future_digital_placebo", "Greenwashing_hardofficial_w", "F1_Digital_SCF", "Future Digital_SCF -> hard-official greenwashing"),
        ("future_persistent_placebo", "Greenwashing_hardofficial_w", "F1_Persistent_Digital_SCF", "Future persistent Digital_SCF -> hard-official greenwashing"),
    ]
    for section, outcome, treatment, label in keep:
        hit = v4[(v4["section"] == section) & (v4["outcome"] == outcome) & (v4["treatment"] == treatment)]
        if hit.empty:
            rows.append({"Placebo": label, "Ensemble DML": "", "N": ""})
        else:
            r = hit.iloc[0]
            rows.append(
                {
                    "Placebo": label,
                    "Ensemble DML": fmt(r["ensemble_coef"], r["ensemble_t"], r.get("ensemble_stars", "")),
                    "Sig learners at 10%": f"{int(r['significant_10pct'])}/{int(r['learners'])}",
                    "N": int(r["n"]),
                }
            )
    return pd.DataFrame(rows)


def main() -> None:
    control_summary = pd.read_csv(RESULT_DIR / "dml_control_tier_summary.csv")
    v4_summary = pd.read_csv(RESULT_DIR / "dml_v4_summary_table.csv")
    panel_a = make_panel_a(control_summary)
    panel_b = make_panel_b(v4_summary)
    panel_a.to_csv(RESULT_DIR / "table6_dml_panel_a_control_tiers.csv", index=False, encoding="utf-8-sig")
    panel_b.to_csv(RESULT_DIR / "table6_dml_panel_b_placebo.csv", index=False, encoding="utf-8-sig")

    note = [
        "# Table 6 DML Notes",
        "",
        "Recommended title: Table 6. Double Machine Learning Evidence.",
        "",
        "Panel A reports ensemble DML estimates under increasingly demanding control sets. Each cell reports coefficient and t-statistic in parentheses. The ensemble averages predictions from random forest, gradient boosting, Lasso, and Elastic Net. All specifications residualize variables by firm and year fixed effects and use firm-grouped five-fold cross-fitting.",
        "",
        "Panel B reports DML placebo estimates using future Digital_SCF variables. Significant future-treatment coefficients should be interpreted as evidence of selection or anticipation, not as a causal effect.",
        "",
        "Recommended main-text interpretation: baseline and dynamic DML support the disclosure-amplification pattern, but richer DML controls absorb much of the association. Therefore, DML should be written as nuanced machine-learning evidence rather than a clean causal proof.",
    ]
    (REPORT_DIR / "table6_dml_notes.md").write_text("\n".join(note), encoding="utf-8")


if __name__ == "__main__":
    main()
