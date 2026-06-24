from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold


ROOT = Path(__file__).resolve().parents[2]
PANEL_PATH = ROOT / "data" / "cleaned" / "final" / "final_panel_v3_hardgreen.csv"
RESULT_DIR = ROOT / "results" / "final_empirical"
REPORT_DIR = ROOT / "docs"
LOG_DIR = ROOT / "logs" / "final_empirical"

for directory in [RESULT_DIR, REPORT_DIR, LOG_DIR]:
    directory.mkdir(parents=True, exist_ok=True)

LOG_PATH = LOG_DIR / "dml_control_tiers_log.txt"


def log(message: str) -> None:
    line = f"{pd.Timestamp.now():%Y-%m-%d %H:%M:%S} {message}"
    print(line, flush=True)
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not import {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


DML = load_module("dml_main_evidence", ROOT / "code" / "final_empirical" / "07_dml_main_evidence.py")
MOD = load_module("enhanced_empirical_design", ROOT / "code" / "final_empirical" / "04_enhance_empirical_design.py")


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


def add_zfill_controls(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    out = df.copy()
    for col in cols:
        if col in out.columns:
            zcol = f"{col}_dmlfill"
            mcol = f"{col}_missing"
            out[mcol] = out[col].isna().astype(float)
            out[zcol] = pd.to_numeric(out[col], errors="coerce").fillna(0.0)
    return out


def available(df: pd.DataFrame, cols: list[str], treatment: str) -> list[str]:
    return [c for c in cols if c in df.columns and c != treatment]


def control_sets(df: pd.DataFrame, treatment: str) -> dict[str, list[str]]:
    base_finance = [
        "L1_ln_TotalAssets_w",
        "L1_ROA_w",
        "L1_AssetLiabilityRatio_w",
        "L1_CurrentRatio_w",
        "L1_OperatingRevenueGrowth_w",
        "L1_BankLoanRatio_w",
        "L1_CashFlowToAssets_w",
        "L1_SA_w",
    ]
    dynamic_history = base_finance + [
        "L1_Greenwashing_log_w",
        "PreTrend_Greenwashing",
    ]
    decomposed_history = dynamic_history + [
        "L1_GreenTalk_log_w",
        "L1_GreenAction_log_w",
    ]
    supply_general = decomposed_history + [
        "L1_SupplyChainConcentration_w",
        "L1_Transparency_proxy_w",
        "L1_ln_FirmDigitalTotal_w_dmlfill",
        "L1_ln_FirmDigitalTotal_w_missing",
        "L1_FirmDigitalAny_dmlfill",
        "L1_FirmDigitalAny_missing",
    ]
    text_augmented = supply_general + [
        "L1_SCF_keyword_log_zfill",
        "L1_SCF_keyword_ratio_log_zfill",
        "L1_DigitalContentRatio_log_zfill",
        "L1_AI_DigitalContentRatio_log_zfill",
    ]
    return {
        "A_finance_only": available(df, base_finance, treatment),
        "B_dynamic_history": available(df, dynamic_history, treatment),
        "C_decomposed_history": available(df, decomposed_history, treatment),
        "D_supply_general_digital": available(df, supply_general, treatment),
        "E_text_augmented": available(df, text_augmented, treatment),
    }


def residualize(
    df: pd.DataFrame,
    outcome: str,
    treatment: str,
    controls: list[str],
    fe_cols: list[str],
) -> tuple[pd.DataFrame, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    needed = list(dict.fromkeys([outcome, treatment, "firm_id", "year"] + controls + fe_cols))
    d0 = df[needed].copy()
    for col in [outcome, treatment] + controls:
        d0[col] = pd.to_numeric(d0[col], errors="coerce")
    d0 = d0.dropna(subset=[outcome, treatment] + controls + fe_cols + ["firm_id"]).reset_index(drop=True)
    if d0.empty:
        raise ValueError("no usable rows")
    y = d0[outcome].to_numpy(dtype=float)
    x = d0[[treatment] + controls].to_numpy(dtype=float)
    y_fe, x_fe = MOD.absorb(y, x, d0[fe_cols])
    d_fe = x_fe[:, 0]
    z_fe = x_fe[:, 1:]
    groups = d0["firm_id"].astype(str).to_numpy()
    if z_fe.shape[1] == 0:
        raise ValueError("no controls")
    if np.nanstd(d_fe) <= 1e-12:
        raise ValueError("no treatment residual variation")
    return d0, y_fe, d_fe, z_fe, groups


def estimate_from_tildes(y_tilde: np.ndarray, d_tilde: np.ndarray, groups: np.ndarray) -> dict:
    denom = float(np.sum(d_tilde * d_tilde))
    if denom <= 1e-12:
        return {"coef": np.nan, "se_cluster_firm": np.nan, "t": np.nan, "p_norm": np.nan, "stars": ""}
    theta = float(np.sum(d_tilde * y_tilde) / denom)
    se = DML.cluster_se_no_intercept(d_tilde, y_tilde, theta, groups)
    t = theta / se if np.isfinite(se) and se > 0 else np.nan
    p = p_norm(t)
    return {"coef": theta, "se_cluster_firm": se, "t": t, "p_norm": p, "stars": stars(p)}


def run_one(
    df: pd.DataFrame,
    tier: str,
    outcome: str,
    treatment: str,
    controls: list[str],
    seed: int = 20260614,
) -> list[dict]:
    d0, y_fe, d_fe, z_fe, groups = residualize(df, outcome, treatment, controls, ["firm_id", "year"])
    n = len(d0)
    splitter = GroupKFold(n_splits=5)
    learner_names = ["random_forest", "gradient_boosting", "lasso", "elastic_net"]
    pred_y = {name: np.zeros(n, dtype=float) for name in learner_names}
    pred_d = {name: np.zeros(n, dtype=float) for name in learner_names}

    for fold, (train_idx, test_idx) in enumerate(splitter.split(z_fe, y_fe, groups)):
        for name, y_model in DML.learner_factories(seed + fold).items():
            d_model = DML.learner_factories(seed + 1000 + fold)[name]
            y_model.fit(z_fe[train_idx], y_fe[train_idx])
            d_model.fit(z_fe[train_idx], d_fe[train_idx])
            pred_y[name][test_idx] = y_model.predict(z_fe[test_idx])
            pred_d[name][test_idx] = d_model.predict(z_fe[test_idx])

    pred_y["ensemble_mean"] = np.mean(np.column_stack([pred_y[k] for k in learner_names]), axis=1)
    pred_d["ensemble_mean"] = np.mean(np.column_stack([pred_d[k] for k in learner_names]), axis=1)

    rows = []
    for learner in learner_names + ["ensemble_mean"]:
        est = estimate_from_tildes(y_fe - pred_y[learner], d_fe - pred_d[learner], groups)
        rows.append(
            {
                "tier": tier,
                "outcome": outcome,
                "treatment": treatment,
                "learner": learner,
                "n": int(n),
                "clusters": int(pd.Series(groups).nunique()),
                "n_controls": int(len(controls)),
                "controls": "; ".join(controls),
                **est,
            }
        )
    return rows


def summarize(results: pd.DataFrame) -> pd.DataFrame:
    core = results[results["learner"].isin(["random_forest", "gradient_boosting", "lasso", "elastic_net"])].copy()
    grouped = (
        core.groupby(["tier", "outcome", "treatment"], dropna=False)
        .agg(
            coef_mean=("coef", "mean"),
            coef_min=("coef", "min"),
            coef_max=("coef", "max"),
            significant_10pct=("p_norm", lambda s: int((pd.to_numeric(s, errors="coerce") < 0.10).sum())),
            significant_5pct=("p_norm", lambda s: int((pd.to_numeric(s, errors="coerce") < 0.05).sum())),
            learners=("learner", "count"),
            n=("n", "first"),
            clusters=("clusters", "first"),
            n_controls=("n_controls", "first"),
        )
        .reset_index()
    )
    ens = results[results["learner"] == "ensemble_mean"][
        ["tier", "outcome", "treatment", "coef", "se_cluster_firm", "t", "p_norm", "stars"]
    ].rename(columns={"coef": "ensemble_coef", "se_cluster_firm": "ensemble_se", "t": "ensemble_t", "p_norm": "ensemble_p", "stars": "ensemble_stars"})
    return grouped.merge(ens, on=["tier", "outcome", "treatment"], how="left")


def fmt(summary: pd.DataFrame, tier: str, outcome: str) -> str:
    hit = summary[(summary["tier"] == tier) & (summary["outcome"] == outcome)]
    if hit.empty:
        return "not estimated"
    r = hit.iloc[0]
    return f"{r['ensemble_coef']:.4f}{r['ensemble_stars']} (t={r['ensemble_t']:.2f}; sig learners {int(r['significant_10pct'])}/{int(r['learners'])}; N={int(r['n'])})"


def write_report(summary: pd.DataFrame) -> None:
    tiers = ["A_finance_only", "B_dynamic_history", "C_decomposed_history", "D_supply_general_digital", "E_text_augmented"]
    outcomes = [
        ("Greenwashing_resid_fey_w", "Residual greenwashing"),
        ("Greenwashing_hardofficial_w", "Hard-official greenwashing"),
        ("GreenTalk_log_w", "Green talk"),
        ("GreenAction_log_w", "Green action"),
        ("HardGreenActionIndex", "Hard green action"),
    ]
    lines = [
        "# DML Control-Tier Sensitivity Report",
        "",
        f"Generated: {pd.Timestamp.now():%Y-%m-%d %H:%M:%S}",
        "",
        "## Why This Was Run",
        "",
        "The v4 all-learner DML table showed that the main Digital_SCF effect disappears after adding a very rich control set. This sensitivity report separates the issue into control tiers so the analysis can describe DML honestly instead of overclaiming.",
        "",
        "## Control Tiers",
        "",
        "- A_finance_only: lagged financial controls and SA.",
        "- B_dynamic_history: adds lagged greenwashing and greenwashing pre-trend.",
        "- C_decomposed_history: adds lagged green talk and lagged green action.",
        "- D_supply_general_digital: adds supply-chain concentration, transparency, and general corporate digitalization with missing indicators.",
        "- E_text_augmented: adds SCF keyword and digital-content text controls.",
        "",
        "## Ensemble DML Results By Tier",
        "",
    ]
    for outcome, label in outcomes:
        lines += [f"### {label}", "", "| Control tier | Ensemble result |", "|---|---:|"]
        for tier in tiers:
            lines.append(f"| {tier} | {fmt(summary, tier, outcome)} |")
        lines.append("")

    lines += [
        "## Interpretation",
        "",
        "- If the result appears in A/B but weakens in C-E, the correct interpretation is that DML is useful as a diagnostic but not a clean second main causal proof.",
        "- C-E are very demanding because they condition on prior green disclosure behavior, general digitalization, and text intensity. These may absorb pre-existing disclosure style and part of the same disclosure process.",
        "- The analysis can still include DML in the main text, but should frame it as nuanced machine-learning evidence: baseline DML supports the disclosure-amplification pattern, while richer DML reveals that observable disclosure dynamics and selection explain a meaningful share.",
    ]
    (REPORT_DIR / "dml_control_tier_sensitivity_report.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    log("Reading v3 hard-green panel.")
    df = pd.read_csv(PANEL_PATH, dtype={"firm_id": str, "year": str, "IndustryCode": str}, low_memory=False)
    df = DML.prepare_panel(df)
    df = add_zfill_controls(df, ["L1_ln_FirmDigitalTotal_w", "L1_FirmDigitalAny"])

    treatment = "L1_Digital_SCF"
    outcomes = [
        "Greenwashing_resid_fey_w",
        "Greenwashing_hardofficial_w",
        "GreenTalk_log_w",
        "GreenAction_log_w",
        "HardGreenActionIndex",
    ]
    rows: list[dict] = []
    tiers = control_sets(df, treatment)
    total = len(tiers) * len(outcomes)
    counter = 0
    for tier, controls in tiers.items():
        for outcome in outcomes:
            if outcome not in df.columns:
                continue
            counter += 1
            log(f"Running {counter}/{total}: {tier} {treatment} -> {outcome} with {len(controls)} controls")
            try:
                rows.extend(run_one(df, tier, outcome, treatment, controls))
            except Exception as exc:  # noqa: BLE001
                rows.append({"tier": tier, "outcome": outcome, "treatment": treatment, "learner": "ERROR", "error": str(exc)})
                log(f"ERROR {tier} {outcome}: {exc}")

    results = pd.DataFrame(rows)
    results.to_csv(RESULT_DIR / "dml_control_tier_all_learners.csv", index=False, encoding="utf-8-sig")
    summary = summarize(results[results["learner"] != "ERROR"].copy())
    summary.to_csv(RESULT_DIR / "dml_control_tier_summary.csv", index=False, encoding="utf-8-sig")
    write_report(summary)
    log("DML control-tier sensitivity completed.")


if __name__ == "__main__":
    main()
