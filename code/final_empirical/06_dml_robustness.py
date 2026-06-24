from __future__ import annotations

import importlib.util
import math
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import GroupKFold


ROOT = Path(__file__).resolve().parents[2]
PANEL_PATH = ROOT / "data" / "cleaned" / "final" / "final_panel_v3_hardgreen.csv"
RESULT_DIR = ROOT / "results" / "final_empirical"
REPORT_DIR = ROOT / "docs"
LOG_DIR = ROOT / "logs" / "final_empirical"
for directory in [RESULT_DIR, REPORT_DIR, LOG_DIR]:
    directory.mkdir(parents=True, exist_ok=True)
LOG_PATH = LOG_DIR / "dml_robustness_log.txt"


def log(message: str) -> None:
    line = f"{pd.Timestamp.now():%Y-%m-%d %H:%M:%S} {message}"
    print(line, flush=True)
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_enhanced_module():
    path = ROOT / "code" / "final_empirical" / "04_enhance_empirical_design.py"
    spec = importlib.util.spec_from_file_location("enhanced_empirical_design", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not import {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MOD = load_enhanced_module()


def p_norm(t_value: float) -> float:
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


def cluster_se_no_intercept(d: np.ndarray, y: np.ndarray, theta: float, groups: np.ndarray) -> float:
    resid = y - theta * d
    bread = float(np.sum(d * d))
    if bread <= 1e-12:
        return np.nan
    tmp = pd.DataFrame({"g": groups, "score": d * resid})
    meat = float((tmp.groupby("g")["score"].sum() ** 2).sum())
    n = len(tmp)
    g = tmp["g"].nunique()
    correction = (g / max(g - 1, 1)) * ((n - 1) / max(n - 1, 1))
    return math.sqrt(correction * meat / (bread * bread))


def rf_model(seed: int) -> RandomForestRegressor:
    return RandomForestRegressor(
        n_estimators=120,
        max_depth=8,
        min_samples_leaf=40,
        max_features=0.75,
        random_state=seed,
        n_jobs=-1,
    )


def run_rf_dml(
    df: pd.DataFrame,
    outcome: str,
    treatment: str,
    controls: list[str],
    label: str,
    seed: int = 20260614,
) -> dict:
    needed = [outcome, treatment, "firm_id", "year"] + controls
    d0 = df[needed].copy()
    for col in [outcome, treatment] + controls:
        d0[col] = pd.to_numeric(d0[col], errors="coerce")
    d0 = d0.dropna(subset=needed).reset_index(drop=True)
    if d0.empty:
        raise ValueError(f"{label} has no usable rows")

    y = d0[outcome].to_numpy(dtype=float)
    x = d0[[treatment] + controls].to_numpy(dtype=float)
    y_fe, x_fe = MOD.absorb(y, x, d0[["firm_id", "year"]])
    d_fe = x_fe[:, 0]
    z_fe = x_fe[:, 1:]
    groups = d0["firm_id"].astype(str).to_numpy()

    if np.nanstd(d_fe) <= 1e-12:
        raise ValueError(f"{label} treatment has no residual variation")

    y_hat = np.zeros(len(d0), dtype=float)
    d_hat = np.zeros(len(d0), dtype=float)
    splitter = GroupKFold(n_splits=5)
    for fold, (train_idx, test_idx) in enumerate(splitter.split(z_fe, y_fe, groups)):
        ym = rf_model(seed + fold)
        dm = rf_model(seed + 100 + fold)
        ym.fit(z_fe[train_idx], y_fe[train_idx])
        dm.fit(z_fe[train_idx], d_fe[train_idx])
        y_hat[test_idx] = ym.predict(z_fe[test_idx])
        d_hat[test_idx] = dm.predict(z_fe[test_idx])

    y_tilde = y_fe - y_hat
    d_tilde = d_fe - d_hat
    denom = float(np.sum(d_tilde * d_tilde))
    if denom <= 1e-12:
        raise ValueError(f"{label} has near-zero DML treatment residual")
    theta = float(np.sum(d_tilde * y_tilde) / denom)
    se = cluster_se_no_intercept(d_tilde, y_tilde, theta, groups)
    t = theta / se if np.isfinite(se) and se > 0 else np.nan
    p = p_norm(t)
    return {
        "model": label,
        "outcome": outcome,
        "treatment": treatment,
        "coef": theta,
        "se_cluster_firm": se,
        "t": t,
        "p_norm": p,
        "stars": stars(p),
        "n": int(len(d0)),
        "clusters": int(pd.Series(groups).nunique()),
        "controls": "; ".join(controls),
        "fixed_effect_residualization": "firm_id+year",
        "ml_method": "RandomForestRegressor cross-fit by firm groups",
    }


def write_report(res: pd.DataFrame) -> None:
    def fmt(model: str) -> str:
        hit = res[res["model"] == model]
        if hit.empty:
            return "not estimated"
        r = hit.iloc[0]
        return f"{r['coef']:.4f}{r['stars']} (t={r['t']:.2f}, N={int(r['n'])})"

    lines = [
        "# Random-Forest DML Robustness Report",
        "",
        f"Generated: {pd.Timestamp.now():%Y-%m-%d %H:%M:%S}",
        "",
        "## Design",
        "",
        "- Residualized outcome, treatment, and controls by firm and year fixed effects first.",
        "- Used five-fold GroupKFold by firm, so the same firm does not appear in both train and test folds.",
        "- Used random forests to flexibly partial out lagged firm traits, lagged greenwashing, and pre-trend greenwashing.",
        "- Estimated the final coefficient from cross-fitted residuals with firm-clustered standard errors.",
        "",
        "## Key Results",
        "",
        "| Model | Coefficient |",
        "|---|---:|",
        f"| DML01 residual greenwashing | {fmt('DML01')} |",
        f"| DML02 hard official greenwashing | {fmt('DML02')} |",
        f"| DML03 green talk | {fmt('DML03')} |",
        f"| DML04 green action | {fmt('DML04')} |",
        "",
        "## Interpretation",
        "",
        "- This is a robustness check for flexible controls, not a cure for reverse causality.",
        "- If the DML coefficients remain positive for greenwashing/talk but not for action, it reinforces the disclosure-amplification interpretation.",
    ]
    (REPORT_DIR / "dml_robustness_report.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    log("Reading hard-green panel.")
    df = pd.read_csv(PANEL_PATH, dtype={"firm_id": str, "year": str}, low_memory=False)
    df["firm_id"] = df["firm_id"].astype(str).str.zfill(6)

    controls = [
        "L1_ln_TotalAssets_w",
        "L1_ROA_w",
        "L1_AssetLiabilityRatio_w",
        "L1_CurrentRatio_w",
        "L1_OperatingRevenueGrowth_w",
        "L1_BankLoanRatio_w",
        "L1_CashFlowToAssets_w",
        "L1_SA_w",
        "L1_Greenwashing_log_w",
        "PreTrend_Greenwashing",
    ]
    specs = [
        ("DML01", "Greenwashing_resid_fey_w"),
        ("DML02", "Greenwashing_hardofficial_w"),
        ("DML03", "GreenTalk_log_w"),
        ("DML04", "GreenAction_log_w"),
    ]
    rows = []
    for label, outcome in specs:
        log(f"Running {label}: {outcome}")
        rows.append(run_rf_dml(df, outcome, "L1_Digital_SCF", controls, label))

    res = pd.DataFrame(rows)
    res.to_csv(RESULT_DIR / "dml_robustness_summary.csv", index=False, encoding="utf-8-sig")
    write_report(res)
    log("DML robustness completed.")


if __name__ == "__main__":
    main()
