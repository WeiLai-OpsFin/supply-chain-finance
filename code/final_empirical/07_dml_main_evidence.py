from __future__ import annotations

import importlib.util
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import ElasticNetCV, LassoCV
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


ROOT = Path(__file__).resolve().parents[2]
PANEL_PATH = ROOT / "data" / "cleaned" / "final" / "final_panel_v3_hardgreen.csv"
RESULT_DIR = ROOT / "results" / "final_empirical"
REPORT_DIR = ROOT / "docs"
LOG_DIR = ROOT / "logs" / "final_empirical"

for directory in [RESULT_DIR, REPORT_DIR, LOG_DIR]:
    directory.mkdir(parents=True, exist_ok=True)

LOG_PATH = LOG_DIR / "dml_main_evidence_log.txt"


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


def learner_factories(seed: int) -> dict[str, object]:
    return {
        "random_forest": RandomForestRegressor(
            n_estimators=100,
            max_depth=8,
            min_samples_leaf=40,
            max_features=0.75,
            random_state=seed,
            n_jobs=-1,
        ),
        "gradient_boosting": HistGradientBoostingRegressor(
            max_iter=160,
            max_leaf_nodes=31,
            min_samples_leaf=35,
            learning_rate=0.06,
            l2_regularization=0.02,
            random_state=seed,
        ),
        "lasso": make_pipeline(
            StandardScaler(),
            LassoCV(cv=3, random_state=seed, max_iter=8000, alphas=60),
        ),
        "elastic_net": make_pipeline(
            StandardScaler(),
            ElasticNetCV(
                cv=3,
                random_state=seed,
                max_iter=8000,
                l1_ratio=[0.15, 0.5, 0.85],
                alphas=50,
            ),
        ),
    }


@dataclass(frozen=True)
class DMLSpec:
    spec_id: str
    section: str
    treatment: str
    outcome: str
    outcome_label: str
    control_set: str
    fe_set: str


def prepare_panel(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["firm_id"] = out["firm_id"].astype(str).str.zfill(6)
    out["year"] = out["year"].astype(str)
    out["year_int"] = pd.to_numeric(out.get("year_int", out["year"]), errors="coerce")
    out = out.sort_values(["firm_id", "year_int"]).reset_index(drop=True)

    lag_candidates = [
        "GreenTalk_log_w",
        "GreenAction_log_w",
        "HardGreenActionIndex",
        "ln_FirmDigitalTotal_w",
        "FirmDigitalAny",
        "SCF_keyword_ratio_log_zfill",
        "DigitalContentRatio_log_zfill",
        "AI_DigitalContentRatio_log_zfill",
    ]
    for col in lag_candidates:
        if col in out.columns:
            out[f"L1_{col}"] = out.groupby("firm_id")[col].shift(1)

    for col in ["IndustryCode", "ProvinceName"]:
        if col not in out.columns:
            out[col] = "missing"
    out["industry_year"] = out["IndustryCode"].fillna("missing").astype(str) + "_" + out["year"].astype(str)
    out["province_year"] = out["ProvinceName"].fillna("missing").astype(str) + "_" + out["year"].astype(str)
    return out


def select_controls(df: pd.DataFrame, control_set: str, treatment: str) -> list[str]:
    base = [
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
    ]
    history = [
        "L1_Greenwashing_log_w",
        "L2_Greenwashing_log_w",
        "PreTrend_Greenwashing",
        "L1_GreenTalk_log_w",
        "L1_GreenAction_log_w",
    ]
    digital_general = [
        "L1_ln_FirmDigitalTotal_w",
        "L1_FirmDigitalAny",
    ]
    text_controls = [
        "L1_SCF_keyword_log_zfill",
        "L1_SCF_keyword_ratio_log_zfill",
        "L1_DigitalContentRatio_log_zfill",
        "L1_AI_DigitalContentRatio_log_zfill",
    ]
    hard_green = [
        "L1_HardGreenActionIndex",
        "OfficialGreenActionEver",
    ]
    if control_set == "rich":
        controls = base + history + digital_general
    elif control_set == "text_augmented":
        controls = base + history + digital_general + text_controls
    elif control_set == "hard_augmented":
        controls = base + history + digital_general + hard_green
    else:
        controls = base + history

    controls = [c for c in controls if c in df.columns and c != treatment]
    return list(dict.fromkeys(controls))


def fe_columns(df: pd.DataFrame, fe_set: str) -> list[str]:
    if fe_set == "firm_year":
        return ["firm_id", "year"]
    if fe_set == "firm_industryyear":
        return ["firm_id", "industry_year"]
    if fe_set == "firm_provinceyear":
        return ["firm_id", "province_year"]
    return ["firm_id", "year"]


def residualize_for_dml(
    df: pd.DataFrame,
    outcome: str,
    treatment: str,
    controls: list[str],
    fe_set: str,
) -> tuple[pd.DataFrame, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    needed = [outcome, treatment, "firm_id", "year"] + controls + fe_columns(df, fe_set)
    needed = list(dict.fromkeys(needed))
    d0 = df[needed].copy()
    for col in [outcome, treatment] + controls:
        d0[col] = pd.to_numeric(d0[col], errors="coerce")
    d0 = d0.dropna(subset=[outcome, treatment] + controls + fe_columns(df, fe_set) + ["firm_id"]).reset_index(drop=True)
    if d0.empty:
        raise ValueError("no usable rows after dropping missing values")

    y = d0[outcome].to_numpy(dtype=float)
    x = d0[[treatment] + controls].to_numpy(dtype=float)
    y_fe, x_fe = MOD.absorb(y, x, d0[fe_columns(df, fe_set)])
    d_fe = x_fe[:, 0]
    z_fe = x_fe[:, 1:]
    groups = d0["firm_id"].astype(str).to_numpy()
    if z_fe.shape[1] == 0:
        raise ValueError("no controls available for ML residualization")
    if np.nanstd(d_fe) <= 1e-12:
        raise ValueError("treatment has no residual variation")
    return d0, y_fe, d_fe, z_fe, groups


def dml_from_predictions(y_tilde: np.ndarray, d_tilde: np.ndarray, groups: np.ndarray) -> dict:
    denom = float(np.sum(d_tilde * d_tilde))
    if denom <= 1e-12:
        return {"coef": np.nan, "se_cluster_firm": np.nan, "t": np.nan, "p_norm": np.nan, "stars": ""}
    theta = float(np.sum(d_tilde * y_tilde) / denom)
    se = cluster_se_no_intercept(d_tilde, y_tilde, theta, groups)
    t = theta / se if np.isfinite(se) and se > 0 else np.nan
    p = p_norm(t)
    return {"coef": theta, "se_cluster_firm": se, "t": t, "p_norm": p, "stars": stars(p)}


def run_spec(df: pd.DataFrame, spec: DMLSpec, seed: int = 20260614, folds: int = 5) -> list[dict]:
    controls = select_controls(df, spec.control_set, spec.treatment)
    d0, y_fe, d_fe, z_fe, groups = residualize_for_dml(df, spec.outcome, spec.treatment, controls, spec.fe_set)
    n = len(d0)
    n_folds = min(folds, pd.Series(groups).nunique())
    splitter = GroupKFold(n_splits=n_folds)

    pred_y = {name: np.zeros(n, dtype=float) for name in learner_factories(seed).keys()}
    pred_d = {name: np.zeros(n, dtype=float) for name in learner_factories(seed).keys()}

    for fold, (train_idx, test_idx) in enumerate(splitter.split(z_fe, y_fe, groups)):
        for name, y_model in learner_factories(seed + fold).items():
            d_model = learner_factories(seed + 1000 + fold)[name]
            y_model.fit(z_fe[train_idx], y_fe[train_idx])
            d_model.fit(z_fe[train_idx], d_fe[train_idx])
            pred_y[name][test_idx] = y_model.predict(z_fe[test_idx])
            pred_d[name][test_idx] = d_model.predict(z_fe[test_idx])

    pred_y["ensemble_mean"] = np.mean(np.column_stack([pred_y[k] for k in ["random_forest", "gradient_boosting", "lasso", "elastic_net"]]), axis=1)
    pred_d["ensemble_mean"] = np.mean(np.column_stack([pred_d[k] for k in ["random_forest", "gradient_boosting", "lasso", "elastic_net"]]), axis=1)

    rows = []
    for learner in ["random_forest", "gradient_boosting", "lasso", "elastic_net", "ensemble_mean"]:
        estimates = dml_from_predictions(y_fe - pred_y[learner], d_fe - pred_d[learner], groups)
        rows.append(
            {
                "spec_id": spec.spec_id,
                "section": spec.section,
                "learner": learner,
                "outcome": spec.outcome,
                "outcome_label": spec.outcome_label,
                "treatment": spec.treatment,
                "control_set": spec.control_set,
                "fe_set": spec.fe_set,
                "n": int(n),
                "clusters": int(pd.Series(groups).nunique()),
                "n_controls": int(len(controls)),
                "controls": "; ".join(controls),
                **estimates,
            }
        )
    return rows


def build_specs(df: pd.DataFrame) -> list[DMLSpec]:
    outcomes = [
        ("Greenwashing_resid_fey_w", "Residual greenwashing"),
        ("Greenwashing_hardofficial_w", "Hard-official greenwashing"),
        ("GreenTalk_log_w", "Green talk"),
        ("GreenAction_log_w", "Green action"),
        ("HardGreenActionIndex", "Hard green action"),
    ]
    specs: list[DMLSpec] = []
    for i, (outcome, label) in enumerate(outcomes, start=1):
        if outcome in df.columns:
            specs.append(DMLSpec(f"MAIN{i:02d}", "main_digital_dummy", "L1_Digital_SCF", outcome, label, "rich", "firm_year"))

    alt_treatments = [
        ("L1_DigitalContentRatio_log_zfill", "digital_intensity"),
        ("L1_AI_SCF", "ai_extension"),
    ]
    for treatment, section in alt_treatments:
        if treatment in df.columns:
            for j, (outcome, label) in enumerate(outcomes, start=1):
                if outcome in df.columns:
                    specs.append(DMLSpec(f"{section.upper()}{j:02d}", section, treatment, outcome, label, "rich", "firm_year"))

    if "L1_Digital_SCF" in df.columns:
        for k, outcome in enumerate(["Greenwashing_resid_fey_w", "Greenwashing_hardofficial_w"], start=1):
            if outcome in df.columns:
                specs.append(DMLSpec(f"TEXTAUG{k:02d}", "text_augmented_controls", "L1_Digital_SCF", outcome, outcome, "text_augmented", "firm_year"))
                specs.append(DMLSpec(f"INDYEAR{k:02d}", "high_dimensional_fe", "L1_Digital_SCF", outcome, outcome, "rich", "firm_industryyear"))

    placebo_treatments = [
        ("F1_Digital_SCF", "future_digital_placebo"),
        ("F1_Persistent_Digital_SCF", "future_persistent_placebo"),
    ]
    for treatment, section in placebo_treatments:
        if treatment in df.columns:
            for j, outcome in enumerate(["Greenwashing_resid_fey_w", "Greenwashing_hardofficial_w"], start=1):
                if outcome in df.columns:
                    specs.append(DMLSpec(f"{section.upper()}{j:02d}", section, treatment, outcome, outcome, "rich", "firm_year"))
    return specs


def summarize_for_summary(results: pd.DataFrame) -> pd.DataFrame:
    core = results[results["learner"].isin(["random_forest", "gradient_boosting", "lasso", "elastic_net"])].copy()
    if core.empty:
        return pd.DataFrame()
    grouped = (
        core.groupby(["section", "outcome", "outcome_label", "treatment", "control_set", "fe_set"], dropna=False)
        .agg(
            coef_mean=("coef", "mean"),
            coef_min=("coef", "min"),
            coef_max=("coef", "max"),
            significant_10pct=("p_norm", lambda s: int((pd.to_numeric(s, errors="coerce") < 0.10).sum())),
            significant_5pct=("p_norm", lambda s: int((pd.to_numeric(s, errors="coerce") < 0.05).sum())),
            significant_1pct=("p_norm", lambda s: int((pd.to_numeric(s, errors="coerce") < 0.01).sum())),
            learners=("learner", "count"),
            n=("n", "first"),
            clusters=("clusters", "first"),
        )
        .reset_index()
    )
    ensemble = results[results["learner"] == "ensemble_mean"][
        ["section", "outcome", "treatment", "control_set", "fe_set", "coef", "se_cluster_firm", "t", "p_norm", "stars"]
    ].rename(
        columns={
            "coef": "ensemble_coef",
            "se_cluster_firm": "ensemble_se",
            "t": "ensemble_t",
            "p_norm": "ensemble_p",
            "stars": "ensemble_stars",
        }
    )
    return grouped.merge(ensemble, on=["section", "outcome", "treatment", "control_set", "fe_set"], how="left")


def fmt_row(df: pd.DataFrame, section: str, outcome: str, treatment: str) -> str:
    hit = df[(df["section"] == section) & (df["outcome"] == outcome) & (df["treatment"] == treatment)]
    if hit.empty:
        return "not estimated"
    r = hit.iloc[0]
    return (
        f"{r['ensemble_coef']:.4f}{r['ensemble_stars']} "
        f"(t={r['ensemble_t']:.2f}; learners sig. at 10%: {int(r['significant_10pct'])}/{int(r['learners'])}; N={int(r['n'])})"
    )


def write_report(results: pd.DataFrame, summary: pd.DataFrame) -> None:
    lines = [
        "# DML v4 Main Evidence Report",
        "",
        f"Generated: {pd.Timestamp.now():%Y-%m-%d %H:%M:%S}",
        "",
        "## Purpose",
        "",
        "This module upgrades DML from a simple robustness check to a main supplementary evidence chain. It is designed to test whether the Digital_SCF result survives flexible controls for observable selection, nonlinearities, and model misspecification.",
        "",
        "## DML Design",
        "",
        "- The panel is first residualized by firm and year fixed effects unless otherwise specified.",
        "- Five-fold cross-fitting is grouped by firm, so the same firm is not used for both training and prediction in a fold.",
        "- Learners include random forest, gradient boosting, Lasso, Elastic Net, and an equal-weight ensemble of those four learners.",
        "- The rich control set includes lagged financial traits, financing constraint, supply-chain concentration, transparency proxy, historical greenwashing, green-talk/action history, and general corporate digitalization.",
        "- Text-augmented specifications additionally control SCF keyword intensity and digital-content intensity.",
        "",
        "## Main Digital_SCF Evidence",
        "",
        "| Outcome | Ensemble DML result |",
        "|---|---:|",
        f"| Residual greenwashing | {fmt_row(summary, 'main_digital_dummy', 'Greenwashing_resid_fey_w', 'L1_Digital_SCF')} |",
        f"| Hard-official greenwashing | {fmt_row(summary, 'main_digital_dummy', 'Greenwashing_hardofficial_w', 'L1_Digital_SCF')} |",
        f"| Green talk | {fmt_row(summary, 'main_digital_dummy', 'GreenTalk_log_w', 'L1_Digital_SCF')} |",
        f"| Green action | {fmt_row(summary, 'main_digital_dummy', 'GreenAction_log_w', 'L1_Digital_SCF')} |",
        f"| Hard green action | {fmt_row(summary, 'main_digital_dummy', 'HardGreenActionIndex', 'L1_Digital_SCF')} |",
        "",
        "## Alternative Treatment Evidence",
        "",
        "| Treatment / Outcome | Ensemble DML result |",
        "|---|---:|",
        f"| Digital-content intensity -> residual greenwashing | {fmt_row(summary, 'digital_intensity', 'Greenwashing_resid_fey_w', 'L1_DigitalContentRatio_log_zfill')} |",
        f"| Digital-content intensity -> green talk | {fmt_row(summary, 'digital_intensity', 'GreenTalk_log_w', 'L1_DigitalContentRatio_log_zfill')} |",
        f"| AI_SCF -> residual greenwashing | {fmt_row(summary, 'ai_extension', 'Greenwashing_resid_fey_w', 'L1_AI_SCF')} |",
        f"| AI_SCF -> green talk | {fmt_row(summary, 'ai_extension', 'GreenTalk_log_w', 'L1_AI_SCF')} |",
        "",
        "## Tougher Specifications",
        "",
        "| Specification | Ensemble DML result |",
        "|---|---:|",
        f"| Text-augmented controls, residual greenwashing | {fmt_row(summary, 'text_augmented_controls', 'Greenwashing_resid_fey_w', 'L1_Digital_SCF')} |",
        f"| Text-augmented controls, hard-official greenwashing | {fmt_row(summary, 'text_augmented_controls', 'Greenwashing_hardofficial_w', 'L1_Digital_SCF')} |",
        f"| Firm + industry-year residualization, residual greenwashing | {fmt_row(summary, 'high_dimensional_fe', 'Greenwashing_resid_fey_w', 'L1_Digital_SCF')} |",
        f"| Firm + industry-year residualization, hard-official greenwashing | {fmt_row(summary, 'high_dimensional_fe', 'Greenwashing_hardofficial_w', 'L1_Digital_SCF')} |",
        "",
        "## DML Placebo",
        "",
        "| Placebo | Ensemble DML result |",
        "|---|---:|",
        f"| Future Digital_SCF -> residual greenwashing | {fmt_row(summary, 'future_digital_placebo', 'Greenwashing_resid_fey_w', 'F1_Digital_SCF')} |",
        f"| Future persistent Digital_SCF -> residual greenwashing | {fmt_row(summary, 'future_persistent_placebo', 'Greenwashing_resid_fey_w', 'F1_Persistent_Digital_SCF')} |",
        f"| Future Digital_SCF -> hard-official greenwashing | {fmt_row(summary, 'future_digital_placebo', 'Greenwashing_hardofficial_w', 'F1_Digital_SCF')} |",
        f"| Future persistent Digital_SCF -> hard-official greenwashing | {fmt_row(summary, 'future_persistent_placebo', 'Greenwashing_hardofficial_w', 'F1_Persistent_Digital_SCF')} |",
        "",
        "## Analysis Interpretation",
        "",
        "- DML can be moved into the main analysis as machine-learning-based supplementary evidence.",
        "- It should be described as mitigating nonlinear observable selection and model misspecification, not as proving causality.",
        "- The main value is whether the full pattern survives: greenwashing/talk positive, green action and hard action insignificant.",
        "- If future-treatment placebo remains significant, the analysis must still acknowledge selection or anticipation.",
    ]
    (REPORT_DIR / "dml_v4_main_evidence_report.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    log("Reading v3 hard-green panel.")
    df = pd.read_csv(PANEL_PATH, dtype={"firm_id": str, "year": str, "IndustryCode": str}, low_memory=False)
    df = prepare_panel(df)

    specs = build_specs(df)
    log(f"Prepared {len(specs)} DML specifications.")
    all_rows: list[dict] = []
    for idx, spec in enumerate(specs, start=1):
        log(f"Running {idx}/{len(specs)}: {spec.spec_id} {spec.section} {spec.treatment} -> {spec.outcome}")
        try:
            all_rows.extend(run_spec(df, spec))
        except Exception as exc:  # noqa: BLE001
            all_rows.append(
                {
                    "spec_id": spec.spec_id,
                    "section": spec.section,
                    "learner": "ERROR",
                    "outcome": spec.outcome,
                    "outcome_label": spec.outcome_label,
                    "treatment": spec.treatment,
                    "control_set": spec.control_set,
                    "fe_set": spec.fe_set,
                    "coef": np.nan,
                    "se_cluster_firm": np.nan,
                    "t": np.nan,
                    "p_norm": np.nan,
                    "stars": "",
                    "n": 0,
                    "clusters": 0,
                    "n_controls": 0,
                    "controls": "",
                    "error": str(exc),
                }
            )
            log(f"ERROR in {spec.spec_id}: {exc}")

    results = pd.DataFrame(all_rows)
    results.to_csv(RESULT_DIR / "dml_v4_all_learners.csv", index=False, encoding="utf-8-sig")
    summary = summarize_for_summary(results[results["learner"] != "ERROR"].copy())
    summary.to_csv(RESULT_DIR / "dml_v4_summary_table.csv", index=False, encoding="utf-8-sig")
    write_report(results, summary)
    log("DML v4 main evidence completed.")


if __name__ == "__main__":
    main()
