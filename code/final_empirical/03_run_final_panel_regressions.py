from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
FINAL_DATA_DIR = ROOT / "data" / "cleaned" / "final"
PANEL_PATH = FINAL_DATA_DIR / "final_panel_v1.csv"
REGREADY_PATH = FINAL_DATA_DIR / "final_panel_v1_regready.csv"
RESULT_DIR = ROOT / "results" / "final_empirical"
REPORT_DIR = ROOT / "docs"
LOG_DIR = ROOT / "logs" / "final_empirical"
LOG_PATH = LOG_DIR / "run_final_panel_regressions_log.txt"

RESULT_DIR.mkdir(parents=True, exist_ok=True)
REPORT_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)


def log(message: str) -> None:
    line = f"{pd.Timestamp.now():%Y-%m-%d %H:%M:%S} {message}"
    print(line, flush=True)
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def normal_p_value(t_value: float) -> float:
    if not np.isfinite(t_value):
        return np.nan
    return math.erfc(abs(float(t_value)) / math.sqrt(2.0))


def stars(p: float) -> str:
    if not np.isfinite(p):
        return ""
    if p < 0.01:
        return "***"
    if p < 0.05:
        return "**"
    if p < 0.10:
        return "*"
    return ""


def to_numeric(df: pd.DataFrame, cols: list[str]) -> None:
    for col in cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")


def add_regression_ready_vars(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    numeric_cols = [
        "Digital_SCF",
        "AI_SCF",
        "BigData_SCF",
        "Blockchain_SCF",
        "CloudComputing_SCF",
        "L1_Digital_SCF",
        "L1_AI_SCF",
        "L1_BigData_SCF",
        "L1_Blockchain_SCF",
        "L1_CloudComputing_SCF",
        "F1_Digital_SCF",
        "Post_Digital_SCF",
        "Digital_EventTime",
        "AI_EventTime",
        "Greenwashing_log_w",
        "Greenwashing_resid_w",
        "HighGreenwashing_q75_year",
        "HighGreenwashing_resid_q75_year",
        "GreenTalk_log_w",
        "GreenAction_log_w",
        "L1_ln_TotalAssets_w",
        "L1_ROA_w",
        "L1_AssetLiabilityRatio_w",
        "L1_CurrentRatio_w",
        "L1_OperatingRevenueGrowth_w",
        "L1_BankLoanRatio_w",
        "L1_CashFlowToAssets_w",
        "L1_SA_w",
        "L1_SupplyChainConcentration_w",
        "L1_Transparency_proxy_w",
        "SCF_keyword_log",
        "SCF_keyword_ratio",
        "L1_SCF_keyword_log",
        "L1_SCF_keyword_ratio",
        "L1_SCF_keyword_ratio_log",
        "DigitalContentRatio_log",
        "L1_DigitalContentRatio_log",
        "AI_DigitalContentRatio_log",
        "L1_AI_DigitalContentRatio_log",
        "ln_CemissionIntensity_w",
        "ln_CEmission_w",
        "ln_FirmDigitalTotal_w",
        "GreenSupplyChainDemo",
    ]
    to_numeric(df, numeric_cols)

    has_lag_row = df["L1_Digital_SCF"].notna()
    for col in [
        "L1_SCF_keyword_log",
        "L1_SCF_keyword_ratio",
        "L1_SCF_keyword_ratio_log",
        "L1_DigitalContentRatio_log",
        "L1_AI_DigitalContentRatio_log",
    ]:
        out = f"{col}_zfill"
        df[out] = df[col]
        df.loc[has_lag_row & df[out].isna(), out] = 0.0

    for col in ["SCF_keyword_log", "SCF_keyword_ratio", "DigitalContentRatio_log", "AI_DigitalContentRatio_log"]:
        out = f"{col}_zfill"
        df[out] = df[col].fillna(0.0)

    event = df["Digital_EventTime"]
    df["D_event_m3"] = ((event <= -3) & event.notna()).astype(float)
    df["D_event_m2"] = (event == -2).astype(float)
    # Omit event -1 as the reference period.
    df["D_event_p0"] = (event == 0).astype(float)
    df["D_event_p1"] = (event == 1).astype(float)
    df["D_event_p2"] = (event == 2).astype(float)
    df["D_event_p3"] = ((event >= 3) & event.notna()).astype(float)
    return df


def absorb_fixed_effects(y: np.ndarray, x: np.ndarray, fe: pd.DataFrame, max_iter: int = 80, tol: float = 1e-10):
    mat = pd.DataFrame(np.column_stack([y, x]))
    for _ in range(max_iter):
        old = mat.to_numpy(copy=True)
        for col in fe.columns:
            mat = mat - mat.groupby(fe[col], sort=False).transform("mean")
        diff = np.nanmax(np.abs(mat.to_numpy() - old))
        if diff < tol:
            break
    arr = mat.to_numpy()
    return arr[:, 0], arr[:, 1:]


def fit_ols_cluster(
    df: pd.DataFrame,
    y_col: str,
    x_cols: list[str],
    controls: list[str],
    fe_cols: list[str],
    cluster_col: str,
    model_id: str,
    model_label: str,
    focal_vars: list[str],
) -> tuple[list[dict], dict]:
    needed = list(dict.fromkeys([y_col] + x_cols + controls + fe_cols + [cluster_col]))
    d = df.loc[:, needed].copy()
    for col in [y_col] + x_cols + controls:
        d[col] = pd.to_numeric(d[col], errors="coerce")
    d = d.dropna(subset=[y_col] + x_cols + controls + fe_cols + [cluster_col])
    d = d.reset_index(drop=True)
    if d.empty:
        raise ValueError(f"{model_id} has no usable rows.")

    reg_cols = x_cols + controls
    y = d[y_col].to_numpy(dtype=float)
    x = d[reg_cols].to_numpy(dtype=float)

    if fe_cols:
        y_use, x_use = absorb_fixed_effects(y, x, d[fe_cols])
        param_names = reg_cols
    else:
        x_use = np.column_stack([np.ones(len(d)), x])
        y_use = y
        param_names = ["const"] + reg_cols

    keep = np.array([(name == "const") or (sd > 1e-12) for name, sd in zip(param_names, np.nanstd(x_use, axis=0))])
    dropped = [name for name, is_keep in zip(param_names, keep) if not is_keep]
    x_use = x_use[:, keep]
    param_names = [name for name, is_keep in zip(param_names, keep) if is_keep]

    xtx_inv = np.linalg.pinv(x_use.T @ x_use)
    beta = xtx_inv @ (x_use.T @ y_use)
    resid = y_use - x_use @ beta
    n = len(y_use)
    k = x_use.shape[1]

    clusters, inv = np.unique(d[cluster_col].astype(str).to_numpy(), return_inverse=True)
    g = len(clusters)
    score = np.zeros((g, k))
    np.add.at(score, inv, x_use * resid[:, None])
    meat = score.T @ score
    correction = (g / (g - 1)) * ((n - 1) / max(n - k, 1)) if g > 1 else 1.0
    vcov = xtx_inv @ meat @ xtx_inv * correction
    se = np.sqrt(np.maximum(np.diag(vcov), 0.0))

    sst = float(np.sum((y_use - y_use.mean()) ** 2))
    ssr = float(np.sum(resid**2))
    r2 = np.nan if sst <= 0 else 1.0 - ssr / sst

    coef_rows = []
    for name, b, s in zip(param_names, beta, se):
        t = float(b / s) if s > 0 else np.nan
        p = normal_p_value(t)
        coef_rows.append(
            {
                "model": model_id,
                "label": model_label,
                "outcome": y_col,
                "term": name,
                "coef": float(b),
                "se_cluster_firm": float(s),
                "t": t,
                "p_norm": p,
                "stars": stars(p),
                "n": int(n),
                "clusters": int(g),
                "r2_within_or_ols": r2,
                "fixed_effects": "+".join(fe_cols) if fe_cols else "none",
                "controls": "+".join(controls) if controls else "none",
                "dropped_terms": "+".join(dropped) if dropped else "",
            }
        )

    key_rows = [row for row in coef_rows if row["term"] in focal_vars]
    model_summary = {
        "model": model_id,
        "label": model_label,
        "outcome": y_col,
        "n": int(n),
        "clusters": int(g),
        "r2_within_or_ols": r2,
        "fixed_effects": "+".join(fe_cols) if fe_cols else "none",
        "controls": "+".join(controls) if controls else "none",
        "dropped_terms": "+".join(dropped) if dropped else "",
    }
    return coef_rows, {**model_summary, "key_terms": "; ".join([r["term"] for r in key_rows])}


def main() -> None:
    log("Reading final panel.")
    df = pd.read_csv(PANEL_PATH, dtype={"firm_id": str, "year": str, "IndustryCode": str}, low_memory=False)
    df["year"] = pd.to_numeric(df["year"], errors="coerce").astype("Int64").astype(str)
    df = add_regression_ready_vars(df)
    df.to_csv(REGREADY_PATH, index=False, encoding="utf-8-sig")
    log(f"Regression-ready panel written: {REGREADY_PATH}")

    controls = [
        "L1_ln_TotalAssets_w",
        "L1_ROA_w",
        "L1_AssetLiabilityRatio_w",
        "L1_CurrentRatio_w",
        "L1_OperatingRevenueGrowth_w",
        "L1_BankLoanRatio_w",
        "L1_CashFlowToAssets_w",
        "L1_SA_w",
    ]
    fe_firm_year = ["firm_id", "year"]
    fe_year = ["year"]
    fe_ind_year = ["IndustryCode", "year"]

    specs = [
        ("M01", "Pooled OLS, no controls", "Greenwashing_log_w", ["L1_Digital_SCF"], [], [], ["L1_Digital_SCF"]),
        ("M02", "Pooled OLS with lagged controls", "Greenwashing_log_w", ["L1_Digital_SCF"], controls, [], ["L1_Digital_SCF"]),
        ("M03", "Year FE with lagged controls", "Greenwashing_log_w", ["L1_Digital_SCF"], controls, fe_year, ["L1_Digital_SCF"]),
        ("M04", "Industry + year FE with lagged controls", "Greenwashing_log_w", ["L1_Digital_SCF"], controls, fe_ind_year, ["L1_Digital_SCF"]),
        ("M05", "Firm + year FE with lagged controls", "Greenwashing_log_w", ["L1_Digital_SCF"], controls, fe_firm_year, ["L1_Digital_SCF"]),
        ("M06", "Alternative residual greenwashing", "Greenwashing_resid_w", ["L1_Digital_SCF"], controls, fe_firm_year, ["L1_Digital_SCF"]),
        ("M07", "Green talk decomposition", "GreenTalk_log_w", ["L1_Digital_SCF"], controls, fe_firm_year, ["L1_Digital_SCF"]),
        ("M08", "Green action decomposition", "GreenAction_log_w", ["L1_Digital_SCF"], controls, fe_firm_year, ["L1_Digital_SCF"]),
        ("M09", "High greenwashing LPM", "HighGreenwashing_q75_year", ["L1_Digital_SCF"], controls, fe_firm_year, ["L1_Digital_SCF"]),
        ("M10", "AI_SCF extension", "Greenwashing_log_w", ["L1_AI_SCF"], controls, fe_firm_year, ["L1_AI_SCF"]),
        (
            "M11",
            "Technology split extension",
            "Greenwashing_log_w",
            ["L1_AI_SCF", "L1_BigData_SCF", "L1_Blockchain_SCF", "L1_CloudComputing_SCF"],
            controls,
            fe_firm_year,
            ["L1_AI_SCF", "L1_BigData_SCF", "L1_Blockchain_SCF", "L1_CloudComputing_SCF"],
        ),
        ("M12", "SCF keyword intensity robustness", "Greenwashing_log_w", ["L1_SCF_keyword_log_zfill"], controls, fe_firm_year, ["L1_SCF_keyword_log_zfill"]),
        ("M13", "SCF keyword ratio robustness", "Greenwashing_log_w", ["L1_SCF_keyword_ratio_zfill"], controls, fe_firm_year, ["L1_SCF_keyword_ratio_zfill"]),
        ("M14", "Digital content ratio robustness", "Greenwashing_log_w", ["L1_DigitalContentRatio_log_zfill"], controls, fe_firm_year, ["L1_DigitalContentRatio_log_zfill"]),
        (
            "M15",
            "Digital_SCF controlling for SCF keyword ratio",
            "Greenwashing_log_w",
            ["L1_Digital_SCF", "L1_SCF_keyword_ratio_zfill"],
            controls,
            fe_firm_year,
            ["L1_Digital_SCF", "L1_SCF_keyword_ratio_zfill"],
        ),
        (
            "M16",
            "Digital_SCF controlling for digital text intensity",
            "Greenwashing_log_w",
            ["L1_Digital_SCF", "L1_DigitalContentRatio_log_zfill"],
            controls,
            fe_firm_year,
            ["L1_Digital_SCF", "L1_DigitalContentRatio_log_zfill"],
        ),
        ("M17", "Carbon intensity extension", "ln_CemissionIntensity_w", ["L1_Digital_SCF"], controls, fe_firm_year, ["L1_Digital_SCF"]),
        ("M18", "Corporate digital transformation extension", "ln_FirmDigitalTotal_w", ["L1_Digital_SCF"], controls, fe_firm_year, ["L1_Digital_SCF"]),
        ("M19", "Future treatment placebo", "Greenwashing_log_w", ["F1_Digital_SCF"], controls, fe_firm_year, ["F1_Digital_SCF"]),
        ("M20", "Post adoption Digital_SCF", "Greenwashing_log_w", ["Post_Digital_SCF"], controls, fe_firm_year, ["Post_Digital_SCF"]),
    ]

    coef_rows: list[dict] = []
    model_rows: list[dict] = []
    for spec in specs:
        model_id = spec[0]
        log(f"Running {model_id}: {spec[1]}")
        rows, summary = fit_ols_cluster(
            df=df,
            y_col=spec[2],
            x_cols=spec[3],
            controls=spec[4],
            fe_cols=spec[5],
            cluster_col="firm_id",
            model_id=spec[0],
            model_label=spec[1],
            focal_vars=spec[6],
        )
        coef_rows.extend(rows)
        model_rows.append(summary)

    event_terms = ["D_event_m3", "D_event_m2", "D_event_p0", "D_event_p1", "D_event_p2", "D_event_p3"]
    event_outcomes = [
        ("E01", "Digital event study: greenwashing", "Greenwashing_log_w"),
        ("E02", "Digital event study: green talk", "GreenTalk_log_w"),
        ("E03", "Digital event study: green action", "GreenAction_log_w"),
        ("E04", "Digital event study: residual greenwashing", "Greenwashing_resid_w"),
    ]
    event_rows: list[dict] = []
    for model_id, label, outcome in event_outcomes:
        log(f"Running {model_id}: {label}")
        rows, summary = fit_ols_cluster(
            df=df,
            y_col=outcome,
            x_cols=event_terms,
            controls=controls,
            fe_cols=fe_firm_year,
            cluster_col="firm_id",
            model_id=model_id,
            model_label=label,
            focal_vars=event_terms,
        )
        event_rows.extend([r for r in rows if r["term"] in event_terms])
        model_rows.append(summary)

    coef_df = pd.DataFrame(coef_rows)
    coef_df.to_csv(RESULT_DIR / "final_regression_coefficients.csv", index=False, encoding="utf-8-sig")
    key_terms = {
        "L1_Digital_SCF",
        "L1_AI_SCF",
        "L1_BigData_SCF",
        "L1_Blockchain_SCF",
        "L1_CloudComputing_SCF",
        "L1_SCF_keyword_log_zfill",
        "L1_SCF_keyword_ratio_zfill",
        "L1_DigitalContentRatio_log_zfill",
        "F1_Digital_SCF",
        "Post_Digital_SCF",
    }
    key_df = coef_df[coef_df["term"].isin(key_terms)].copy()
    key_df.to_csv(RESULT_DIR / "final_regression_key_summary.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(model_rows).to_csv(RESULT_DIR / "final_regression_model_summary.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(event_rows).to_csv(RESULT_DIR / "final_event_study_coefficients.csv", index=False, encoding="utf-8-sig")

    desc_vars = [
        "Greenwashing_log_w",
        "Greenwashing_resid_w",
        "GreenTalk_log_w",
        "GreenAction_log_w",
        "L1_Digital_SCF",
        "L1_AI_SCF",
        "L1_SCF_keyword_log_zfill",
        "L1_DigitalContentRatio_log_zfill",
        "ln_CemissionIntensity_w",
        "ln_FirmDigitalTotal_w",
    ]
    desc = df[desc_vars].describe(percentiles=[0.01, 0.25, 0.5, 0.75, 0.99]).T
    desc.to_csv(RESULT_DIR / "final_panel_descriptive_stats.csv", encoding="utf-8-sig")

    write_report(df, key_df, pd.DataFrame(event_rows))
    log("Done.")


def fmt_coef(row: pd.Series) -> str:
    return f"{row['coef']:.4f}{row['stars']} (t={row['t']:.2f}, N={int(row['n'])})"


def get_key(key_df: pd.DataFrame, model: str, term: str) -> str:
    hit = key_df[(key_df["model"] == model) & (key_df["term"] == term)]
    if hit.empty:
        return "not estimated"
    return fmt_coef(hit.iloc[0])


def write_report(df: pd.DataFrame, key_df: pd.DataFrame, event_df: pd.DataFrame) -> None:
    lines = [
        "# Final Regression Trial Report",
        "",
        f"Generated: {pd.Timestamp.now():%Y-%m-%d %H:%M:%S}",
        "",
        "## Data",
        "",
        "- Main data: `data/cleaned/final/final_panel_v1_regready.csv`.",
        "- Unit: firm-year.",
        f"- Rows in mother panel: {len(df):,}.",
        f"- Firms: {df['firm_id'].nunique():,}.",
        f"- Years: {', '.join(map(str, sorted(df['year'].dropna().unique())))}.",
        "- Baseline treatment timing uses `L1_Digital_SCF`.",
        "- Standard errors are clustered at the firm level.",
        "",
        "## Main Results",
        "",
        "| Model | Focal coefficient |",
        "|---|---:|",
        f"| M01 pooled OLS | {get_key(key_df, 'M01', 'L1_Digital_SCF')} |",
        f"| M02 controls | {get_key(key_df, 'M02', 'L1_Digital_SCF')} |",
        f"| M03 year FE | {get_key(key_df, 'M03', 'L1_Digital_SCF')} |",
        f"| M04 industry + year FE | {get_key(key_df, 'M04', 'L1_Digital_SCF')} |",
        f"| M05 firm + year FE | {get_key(key_df, 'M05', 'L1_Digital_SCF')} |",
        "",
        "## Outcome Decomposition",
        "",
        "| Outcome | Firm + year FE coefficient on L1_Digital_SCF |",
        "|---|---:|",
        f"| Greenwashing_log_w | {get_key(key_df, 'M05', 'L1_Digital_SCF')} |",
        f"| Greenwashing_resid_w | {get_key(key_df, 'M06', 'L1_Digital_SCF')} |",
        f"| GreenTalk_log_w | {get_key(key_df, 'M07', 'L1_Digital_SCF')} |",
        f"| GreenAction_log_w | {get_key(key_df, 'M08', 'L1_Digital_SCF')} |",
        f"| HighGreenwashing_q75_year | {get_key(key_df, 'M09', 'L1_Digital_SCF')} |",
        "",
        "## Treatment Robustness",
        "",
        "| Model | Focal coefficient |",
        "|---|---:|",
        f"| M10 L1_AI_SCF | {get_key(key_df, 'M10', 'L1_AI_SCF')} |",
        f"| M12 SCF keyword intensity | {get_key(key_df, 'M12', 'L1_SCF_keyword_log_zfill')} |",
        f"| M13 SCF keyword ratio | {get_key(key_df, 'M13', 'L1_SCF_keyword_ratio_zfill')} |",
        f"| M14 digital content ratio | {get_key(key_df, 'M14', 'L1_DigitalContentRatio_log_zfill')} |",
        f"| M15 L1_Digital_SCF plus SCF keyword ratio | {get_key(key_df, 'M15', 'L1_Digital_SCF')} |",
        f"| M16 L1_Digital_SCF plus digital text intensity | {get_key(key_df, 'M16', 'L1_Digital_SCF')} |",
        "",
        "## Extension Outcomes",
        "",
        "| Outcome | Coefficient on L1_Digital_SCF |",
        "|---|---:|",
        f"| Carbon intensity | {get_key(key_df, 'M17', 'L1_Digital_SCF')} |",
        f"| Corporate digital transformation | {get_key(key_df, 'M18', 'L1_Digital_SCF')} |",
        "",
        "## Placebo / Adoption",
        "",
        "| Model | Focal coefficient |",
        "|---|---:|",
        f"| Future Digital_SCF placebo | {get_key(key_df, 'M19', 'F1_Digital_SCF')} |",
        f"| Post adoption Digital_SCF | {get_key(key_df, 'M20', 'Post_Digital_SCF')} |",
        "",
        "## Interpretation For Analysis Strategy",
        "",
        "- This run treats `Digital_SCF` as the main empirical treatment and keeps `AI_SCF` as an AI-era extension, which is cleaner because AI-only observations are sparse.",
        "- The main journal-safe story should not be written as a strong causal claim yet. These are fixed-effect association estimates with lagged treatment, not a completed causal identification strategy.",
        "- If green talk rises more clearly than green action, the natural main story remains: digital supply chain finance may reshape ESG disclosure behavior, but it does not automatically eliminate greenwashing risk.",
        "- Event-study coefficients are saved separately and should be used mainly to inspect dynamics and pre-trends, not as decisive DID evidence.",
        "",
        "## Output Files",
        "",
        "- `results/final_empirical/final_regression_key_summary.csv`",
        "- `results/final_empirical/final_regression_coefficients.csv`",
        "- `results/final_empirical/final_regression_model_summary.csv`",
        "- `results/final_empirical/final_event_study_coefficients.csv`",
        "- `results/final_empirical/final_panel_descriptive_stats.csv`",
    ]

    event_path = RESULT_DIR / "final_event_study_coefficients.csv"
    if event_path.exists() and not event_df.empty:
        lines += [
            "",
            "## Event Study Note",
            "",
            "Event time -1 is omitted as the reference period. Never-treated observations remain in the sample with all event dummies equal to zero.",
        ]

    (REPORT_DIR / "final_regression_trial_report.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
