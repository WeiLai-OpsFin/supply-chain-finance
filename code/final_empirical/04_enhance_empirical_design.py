from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
FINAL_DATA_DIR = ROOT / "data" / "cleaned" / "final"
RAW_SELECTED_DIR = ROOT / "data" / "raw_selected"
PANEL_PATH = FINAL_DATA_DIR / "final_panel_v1_regready.csv"
ENHANCED_PANEL_PATH = FINAL_DATA_DIR / "final_panel_v2_enhanced.csv"
RESULT_DIR = ROOT / "results" / "final_empirical"
REPORT_DIR = ROOT / "docs"
LOG_DIR = ROOT / "logs" / "final_empirical"
LOG_PATH = LOG_DIR / "enhance_empirical_design_log.txt"

RESULT_DIR.mkdir(parents=True, exist_ok=True)
REPORT_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)


def log(message: str) -> None:
    line = f"{pd.Timestamp.now():%Y-%m-%d %H:%M:%S} {message}"
    print(line, flush=True)
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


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


def winsor(s: pd.Series, low: float = 0.01, high: float = 0.99) -> pd.Series:
    q_low, q_high = s.quantile([low, high])
    return s.clip(q_low, q_high)


def normalise_covariates(x: pd.DataFrame) -> pd.DataFrame:
    out = x.copy()
    for col in out.columns:
        sd = out[col].std(ddof=0)
        if not np.isfinite(sd) or sd <= 1e-12:
            out[col] = 0.0
        else:
            out[col] = (out[col] - out[col].mean()) / sd
    return out


def absorb(
    y: np.ndarray,
    x: np.ndarray,
    fe: pd.DataFrame | None,
    weights: np.ndarray | None = None,
    firm_trend: pd.Series | None = None,
    trend_time: pd.Series | None = None,
    max_iter: int = 100,
    tol: float = 1e-10,
) -> tuple[np.ndarray, np.ndarray]:
    mat = np.column_stack([y, x]).astype(float)
    if weights is None:
        weights = np.ones(mat.shape[0])
    weights = weights.astype(float)

    fe_cols = [] if fe is None else list(fe.columns)
    for _ in range(max_iter):
        old = mat.copy()

        for col in fe_cols:
            groups = fe[col].astype(str)
            w = pd.Series(weights)
            wsum = w.groupby(groups, sort=False).transform("sum").to_numpy()
            wsum = np.where(wsum <= 1e-18, np.nan, wsum)
            for j in range(mat.shape[1]):
                wx = pd.Series(weights * mat[:, j])
                mean = wx.groupby(groups, sort=False).transform("sum").to_numpy() / wsum
                mat[:, j] = mat[:, j] - np.nan_to_num(mean, nan=0.0)

        if firm_trend is not None and trend_time is not None:
            firm = firm_trend.astype(str)
            t = pd.to_numeric(trend_time, errors="coerce").to_numpy(dtype=float)
            w = pd.Series(weights)
            wsum = w.groupby(firm, sort=False).transform("sum").to_numpy()
            wt = pd.Series(weights * t).groupby(firm, sort=False).transform("sum").to_numpy()
            t_mean = wt / np.where(wsum <= 1e-18, np.nan, wsum)
            t_center = t - np.nan_to_num(t_mean, nan=0.0)
            denom = pd.Series(weights * t_center * t_center).groupby(firm, sort=False).transform("sum").to_numpy()
            denom = np.where(denom <= 1e-18, np.nan, denom)
            for j in range(mat.shape[1]):
                num = pd.Series(weights * t_center * mat[:, j]).groupby(firm, sort=False).transform("sum").to_numpy()
                slope = num / denom
                mat[:, j] = mat[:, j] - np.nan_to_num(slope, nan=0.0) * t_center

        diff = float(np.nanmax(np.abs(mat - old)))
        if diff < tol:
            break
    return mat[:, 0], mat[:, 1:]


def fit_ols_cluster(
    df: pd.DataFrame,
    y_col: str,
    x_cols: list[str],
    controls: list[str],
    fe_cols: list[str],
    cluster_col: str,
    model_id: str,
    label: str,
    focal_terms: list[str],
    weight_col: str | None = None,
    firm_trend: bool = False,
) -> tuple[list[dict], dict]:
    needed = list(dict.fromkeys([y_col] + x_cols + controls + fe_cols + [cluster_col, "year", "firm_id"]))
    if weight_col:
        needed.append(weight_col)
    d = df[needed].copy()
    for col in [y_col] + x_cols + controls + ([weight_col] if weight_col else []):
        if col:
            d[col] = pd.to_numeric(d[col], errors="coerce")
    d = d.dropna(subset=[y_col] + x_cols + controls + fe_cols + [cluster_col])
    if weight_col:
        d = d.dropna(subset=[weight_col])
        d = d[d[weight_col] > 0]
    d = d.reset_index(drop=True)
    if d.empty:
        raise ValueError(f"{model_id} has no usable rows.")

    reg_cols = x_cols + controls
    y = d[y_col].to_numpy(dtype=float)
    x = d[reg_cols].to_numpy(dtype=float)
    w = d[weight_col].to_numpy(dtype=float) if weight_col else np.ones(len(d))

    if fe_cols or firm_trend:
        y_use, x_use = absorb(
            y,
            x,
            d[fe_cols] if fe_cols else None,
            weights=w,
            firm_trend=d["firm_id"] if firm_trend else None,
            trend_time=d["year"] if firm_trend else None,
        )
        names = reg_cols
    else:
        y_use = y
        x_use = np.column_stack([np.ones(len(d)), x])
        names = ["const"] + reg_cols

    sd = np.nanstd(x_use, axis=0)
    keep = np.array([(name == "const") or (val > 1e-12) for name, val in zip(names, sd)])
    dropped = [name for name, is_keep in zip(names, keep) if not is_keep]
    x_use = x_use[:, keep]
    names = [name for name, is_keep in zip(names, keep) if is_keep]

    sw = np.sqrt(w)
    xw = x_use * sw[:, None]
    yw = y_use * sw
    xtx_inv = np.linalg.pinv(xw.T @ xw)
    beta = xtx_inv @ (xw.T @ yw)
    resid = y_use - x_use @ beta

    clusters, inv = np.unique(d[cluster_col].astype(str).to_numpy(), return_inverse=True)
    g = len(clusters)
    k = x_use.shape[1]
    score = np.zeros((g, k))
    np.add.at(score, inv, x_use * (w * resid)[:, None])
    meat = score.T @ score
    n = len(d)
    correction = (g / max(g - 1, 1)) * ((n - 1) / max(n - k, 1)) if g > 1 else 1.0
    vcov = xtx_inv @ meat @ xtx_inv * correction
    se = np.sqrt(np.maximum(np.diag(vcov), 0.0))

    y_mean = np.average(y_use, weights=w)
    sst = float(np.sum(w * (y_use - y_mean) ** 2))
    ssr = float(np.sum(w * resid**2))
    r2 = np.nan if sst <= 0 else 1.0 - ssr / sst

    rows = []
    for name, coef, serr in zip(names, beta, se):
        t = float(coef / serr) if serr > 0 else np.nan
        p = p_norm(t)
        rows.append(
            {
                "model": model_id,
                "label": label,
                "outcome": y_col,
                "term": name,
                "coef": float(coef),
                "se_cluster_firm": float(serr),
                "t": t,
                "p_norm": p,
                "stars": stars(p),
                "n": int(n),
                "clusters": int(g),
                "r2_within_or_ols": r2,
                "fixed_effects": "+".join(fe_cols) if fe_cols else "none",
                "firm_trend": firm_trend,
                "weights": weight_col or "none",
                "controls": "+".join(controls) if controls else "none",
                "dropped_terms": "+".join(dropped),
            }
        )

    summary = {
        "model": model_id,
        "label": label,
        "outcome": y_col,
        "n": int(n),
        "clusters": int(g),
        "r2_within_or_ols": r2,
        "fixed_effects": "+".join(fe_cols) if fe_cols else "none",
        "firm_trend": firm_trend,
        "weights": weight_col or "none",
        "key_terms": "; ".join(focal_terms),
    }
    return rows, summary


def residual_greenwashing_fe(df: pd.DataFrame, controls: list[str]) -> pd.Series:
    use = ["GreenTalk_log_w", "GreenAction_log_w"] + controls + ["firm_id", "year"]
    d = df[use].copy()
    for col in ["GreenTalk_log_w", "GreenAction_log_w"] + controls:
        d[col] = pd.to_numeric(d[col], errors="coerce")
    valid = d.dropna().index
    work = d.loc[valid].reset_index(drop=True)
    y = work["GreenTalk_log_w"].to_numpy(dtype=float)
    x_cols = ["GreenAction_log_w"] + controls
    x = work[x_cols].to_numpy(dtype=float)
    y_res, x_res = absorb(y, x, work[["firm_id", "year"]])
    beta = np.linalg.pinv(x_res.T @ x_res) @ (x_res.T @ y_res)
    resid = y_res - x_res @ beta
    out = pd.Series(np.nan, index=df.index, dtype=float)
    out.loc[valid] = resid
    return out


def entropy_balance_weights(df: pd.DataFrame, treatment_col: str, covariates: list[str]) -> pd.Series:
    d = df[[treatment_col] + covariates].copy()
    for col in d.columns:
        d[col] = pd.to_numeric(d[col], errors="coerce")
    valid = d.dropna().index
    d = d.loc[valid]
    treated = d[treatment_col] == 1
    controls = d[treatment_col] == 0
    out = pd.Series(np.nan, index=df.index, dtype=float)
    if treated.sum() < 20 or controls.sum() < 20:
        return out

    z = normalise_covariates(d[covariates])
    target = z.loc[treated].mean().to_numpy(dtype=float)
    zc = z.loc[controls].to_numpy(dtype=float)
    lam = np.zeros(zc.shape[1])
    ok = False
    for _ in range(200):
        eta = zc @ lam
        eta = np.clip(eta, -40, 40)
        raw = np.exp(eta)
        w = raw / raw.sum()
        mean = w @ zc
        diff = mean - target
        if np.max(np.abs(diff)) < 1e-7:
            ok = True
            break
        centered = zc - mean
        hess = (centered * w[:, None]).T @ centered
        hess = hess + np.eye(hess.shape[0]) * 1e-8
        try:
            step = np.linalg.solve(hess, diff)
        except np.linalg.LinAlgError:
            step = np.linalg.pinv(hess) @ diff
        lam = lam - step
        if np.max(np.abs(step)) < 1e-8:
            ok = True
            break

    eta = np.clip(zc @ lam, -40, 40)
    raw = np.exp(eta)
    control_weights = raw / raw.mean()
    out.loc[d.loc[treated].index] = 1.0
    out.loc[d.loc[controls].index] = control_weights
    # Trim extreme weights for a conservative first pass.
    cap = np.nanquantile(out.loc[d.loc[controls].index], 0.99)
    out = out.clip(upper=cap)
    return out


def merge_company_location(df: pd.DataFrame) -> pd.DataFrame:
    info_path = RAW_SELECTED_DIR / "company_info" / "SC_EnterpriseInfo.xlsx"
    if not info_path.exists():
        df["ProvinceName"] = np.nan
        df["CityName"] = np.nan
        return df
    log("Reading company info for province/city controls.")
    cols = ["BusinessSymbol", "EndDate", "CompanyClassification", "ProvinceName", "CityName"]
    info = pd.read_excel(info_path, usecols=lambda c: c in cols, dtype={"BusinessSymbol": str})
    info = info.rename(columns={"BusinessSymbol": "firm_id"})
    info["firm_id"] = info["firm_id"].astype(str).str.zfill(6)
    info["year"] = pd.to_datetime(info["EndDate"], errors="coerce").dt.year
    fallback_year = pd.to_numeric(info["EndDate"].astype(str).str[:4], errors="coerce")
    info["year"] = info["year"].fillna(fallback_year).astype("Int64")
    own = info[info["CompanyClassification"].isna()].copy()
    if own.empty or own["ProvinceName"].notna().sum() < 100:
        own = info.copy()
    own = own.dropna(subset=["firm_id", "year"])
    own["year"] = own["year"].astype(int).astype(str)
    loc = (
        own.dropna(subset=["ProvinceName"])
        .sort_values(["firm_id", "year"])
        .drop_duplicates(["firm_id", "year"], keep="first")[["firm_id", "year", "ProvinceName", "CityName"]]
    )
    return df.merge(loc, on=["firm_id", "year"], how="left")


def build_enhanced_panel() -> pd.DataFrame:
    log("Reading regression-ready panel.")
    df = pd.read_csv(PANEL_PATH, dtype={"firm_id": str, "year": str, "IndustryCode": str}, low_memory=False)
    df["firm_id"] = df["firm_id"].astype(str).str.zfill(6)
    df["year_int"] = pd.to_numeric(df["year"], errors="coerce").astype("Int64")
    numeric_cols = [
        "Digital_SCF",
        "AI_SCF",
        "Greenwashing_log_w",
        "Greenwashing_resid_w",
        "GreenTalk_log_w",
        "GreenAction_log_w",
        "L1_Digital_SCF",
        "F1_Digital_SCF",
        "L1_ln_TotalAssets_w",
        "L1_ROA_w",
        "L1_AssetLiabilityRatio_w",
        "L1_CurrentRatio_w",
        "L1_OperatingRevenueGrowth_w",
        "L1_BankLoanRatio_w",
        "L1_CashFlowToAssets_w",
        "L1_SA_w",
        "L1_SCF_keyword_ratio_zfill",
        "L1_DigitalContentRatio_log_zfill",
    ]
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.sort_values(["firm_id", "year_int"]).reset_index(drop=True)
    df["Persistent_Digital_SCF"] = ((df["Digital_SCF"] == 1) & (df.groupby("firm_id")["Digital_SCF"].shift(1) == 1)).astype(float)
    df["L1_Persistent_Digital_SCF"] = df.groupby("firm_id")["Persistent_Digital_SCF"].shift(1)
    df["F1_Persistent_Digital_SCF"] = df.groupby("firm_id")["Persistent_Digital_SCF"].shift(-1)

    first_persistent = (
        df.loc[df["Persistent_Digital_SCF"] == 1]
        .groupby("firm_id")["year_int"]
        .min()
        .rename("FirstPersistentYear")
    )
    df = df.merge(first_persistent, on="firm_id", how="left")
    df["FirstPersistentYear"] = pd.to_numeric(df["FirstPersistentYear"], errors="coerce")
    df["PostPersistent_Digital_SCF"] = ((df["FirstPersistentYear"].notna()) & (df["year_int"] >= df["FirstPersistentYear"])).astype(float)
    df["Persistent_EventTime"] = df["year_int"] - df["FirstPersistentYear"]
    df.loc[df["FirstPersistentYear"].isna(), "Persistent_EventTime"] = np.nan

    df["L1_Greenwashing_log_w"] = df.groupby("firm_id")["Greenwashing_log_w"].shift(1)
    df["L2_Greenwashing_log_w"] = df.groupby("firm_id")["Greenwashing_log_w"].shift(2)
    df["PreTrend_Greenwashing"] = df["L1_Greenwashing_log_w"] - df["L2_Greenwashing_log_w"]

    controls_for_resid = [
        "L1_ln_TotalAssets_w",
        "L1_ROA_w",
        "L1_AssetLiabilityRatio_w",
        "L1_CurrentRatio_w",
        "L1_OperatingRevenueGrowth_w",
        "L1_BankLoanRatio_w",
        "L1_CashFlowToAssets_w",
        "L1_SA_w",
    ]
    log("Computing firm-year FE residual greenwashing.")
    resid = residual_greenwashing_fe(df, controls_for_resid)
    df["Greenwashing_resid_fey"] = resid
    df["Greenwashing_resid_fey_w"] = winsor(df["Greenwashing_resid_fey"])
    q75 = df.groupby("year")["Greenwashing_resid_fey_w"].transform(lambda x: x.quantile(0.75))
    df["HighGreenwashing_resid_fey_q75_year"] = (df["Greenwashing_resid_fey_w"] >= q75).astype(float)

    for k in [-3, -2, 0, 1, 2, 3]:
        if k == -3:
            df["P_event_m3"] = ((df["Persistent_EventTime"] <= -3) & df["Persistent_EventTime"].notna()).astype(float)
        elif k == -2:
            df["P_event_m2"] = (df["Persistent_EventTime"] == -2).astype(float)
        elif k == 0:
            df["P_event_p0"] = (df["Persistent_EventTime"] == 0).astype(float)
        elif k == 1:
            df["P_event_p1"] = (df["Persistent_EventTime"] == 1).astype(float)
        elif k == 2:
            df["P_event_p2"] = (df["Persistent_EventTime"] == 2).astype(float)
        elif k == 3:
            df["P_event_p3"] = ((df["Persistent_EventTime"] >= 3) & df["Persistent_EventTime"].notna()).astype(float)

    df = merge_company_location(df)
    df["industry_year"] = df["IndustryCode"].fillna("missing").astype(str) + "_" + df["year"].astype(str)
    df["province_year"] = df["ProvinceName"].fillna("missing").astype(str) + "_" + df["year"].astype(str)

    eb_covariates = [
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
    log("Computing entropy-balancing-style observation weights.")
    df["EB_weight_L1_Digital"] = entropy_balance_weights(df, "L1_Digital_SCF", eb_covariates)
    df["EB_weight_L1_Persistent"] = entropy_balance_weights(df, "L1_Persistent_Digital_SCF", eb_covariates)
    df.to_csv(ENHANCED_PANEL_PATH, index=False, encoding="utf-8-sig")
    log(f"Enhanced panel written: {ENHANCED_PANEL_PATH}")
    return df


def run_enhanced_regressions(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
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
    dynamic_controls = controls + ["L1_Greenwashing_log_w", "PreTrend_Greenwashing"]
    specs = [
        ("H01", "Improved residual GW, baseline Digital dummy", "Greenwashing_resid_fey_w", ["L1_Digital_SCF"], controls, ["firm_id", "year"], None, False, ["L1_Digital_SCF"]),
        ("H02", "Improved residual GW, digital content ratio", "Greenwashing_resid_fey_w", ["L1_DigitalContentRatio_log_zfill"], controls, ["firm_id", "year"], None, False, ["L1_DigitalContentRatio_log_zfill"]),
        ("H03", "Improved residual GW, persistent treatment", "Greenwashing_resid_fey_w", ["L1_Persistent_Digital_SCF"], controls, ["firm_id", "year"], None, False, ["L1_Persistent_Digital_SCF"]),
        ("H04", "Improved residual GW, post first persistent disclosure", "Greenwashing_resid_fey_w", ["PostPersistent_Digital_SCF"], controls, ["firm_id", "year"], None, False, ["PostPersistent_Digital_SCF"]),
        ("H05", "Firm + industry-year FE", "Greenwashing_resid_fey_w", ["L1_Digital_SCF"], controls, ["firm_id", "industry_year"], None, False, ["L1_Digital_SCF"]),
        ("H06", "Firm + province-year FE", "Greenwashing_resid_fey_w", ["L1_Digital_SCF"], controls, ["firm_id", "province_year"], None, False, ["L1_Digital_SCF"]),
        ("H07", "Firm + year FE + firm trend", "Greenwashing_resid_fey_w", ["L1_Digital_SCF"], controls, ["firm_id", "year"], None, True, ["L1_Digital_SCF"]),
        ("H08", "Dynamic controls: lagged GW and pretrend", "Greenwashing_resid_fey_w", ["L1_Digital_SCF"], dynamic_controls, ["firm_id", "year"], None, False, ["L1_Digital_SCF"]),
        ("H09", "EB-weighted baseline Digital dummy", "Greenwashing_resid_fey_w", ["L1_Digital_SCF"], dynamic_controls, ["firm_id", "year"], "EB_weight_L1_Digital", False, ["L1_Digital_SCF"]),
        ("H10", "EB-weighted persistent treatment", "Greenwashing_resid_fey_w", ["L1_Persistent_Digital_SCF"], dynamic_controls, ["firm_id", "year"], "EB_weight_L1_Persistent", False, ["L1_Persistent_Digital_SCF"]),
        ("H11", "Green talk with persistent treatment", "GreenTalk_log_w", ["L1_Persistent_Digital_SCF"], controls, ["firm_id", "year"], None, False, ["L1_Persistent_Digital_SCF"]),
        ("H12", "Green action with persistent treatment", "GreenAction_log_w", ["L1_Persistent_Digital_SCF"], controls, ["firm_id", "year"], None, False, ["L1_Persistent_Digital_SCF"]),
        ("H13", "Future persistent placebo", "Greenwashing_resid_fey_w", ["F1_Persistent_Digital_SCF"], controls, ["firm_id", "year"], None, False, ["F1_Persistent_Digital_SCF"]),
    ]
    coef_rows: list[dict] = []
    model_rows: list[dict] = []
    for spec in specs:
        log(f"Running {spec[0]}: {spec[1]}")
        rows, summary = fit_ols_cluster(
            df,
            y_col=spec[2],
            x_cols=spec[3],
            controls=spec[4],
            fe_cols=spec[5],
            cluster_col="firm_id",
            model_id=spec[0],
            label=spec[1],
            weight_col=spec[6],
            firm_trend=spec[7],
            focal_terms=spec[8],
        )
        coef_rows.extend(rows)
        model_rows.append(summary)

    event_terms = ["P_event_m3", "P_event_m2", "P_event_p0", "P_event_p1", "P_event_p2", "P_event_p3"]
    for outcome, mid, label in [
        ("Greenwashing_resid_fey_w", "PE01", "Persistent event: residual greenwashing"),
        ("GreenTalk_log_w", "PE02", "Persistent event: green talk"),
        ("GreenAction_log_w", "PE03", "Persistent event: green action"),
    ]:
        log(f"Running {mid}: {label}")
        rows, summary = fit_ols_cluster(
            df,
            y_col=outcome,
            x_cols=event_terms,
            controls=controls,
            fe_cols=["firm_id", "year"],
            cluster_col="firm_id",
            model_id=mid,
            label=label,
            focal_terms=event_terms,
        )
        coef_rows.extend(rows)
        model_rows.append(summary)

    coef_df = pd.DataFrame(coef_rows)
    model_df = pd.DataFrame(model_rows)
    coef_df.to_csv(RESULT_DIR / "enhanced_regression_coefficients.csv", index=False, encoding="utf-8-sig")
    model_df.to_csv(RESULT_DIR / "enhanced_regression_model_summary.csv", index=False, encoding="utf-8-sig")
    key_terms = {
        "L1_Digital_SCF",
        "L1_DigitalContentRatio_log_zfill",
        "L1_Persistent_Digital_SCF",
        "PostPersistent_Digital_SCF",
        "F1_Persistent_Digital_SCF",
        "P_event_m3",
        "P_event_m2",
        "P_event_p0",
        "P_event_p1",
        "P_event_p2",
        "P_event_p3",
    }
    key_df = coef_df[coef_df["term"].isin(key_terms)].copy()
    key_df.to_csv(RESULT_DIR / "enhanced_regression_key_summary.csv", index=False, encoding="utf-8-sig")
    coef_df[coef_df["term"].isin(["P_event_m3", "P_event_m2", "P_event_p0", "P_event_p1", "P_event_p2", "P_event_p3"])].to_csv(
        RESULT_DIR / "enhanced_persistent_event_coefficients.csv", index=False, encoding="utf-8-sig"
    )
    return coef_df, key_df


def not_yet_did_events(df: pd.DataFrame, outcome: str) -> pd.DataFrame:
    out = []
    event_ks = [-3, -2, 0, 1, 2, 3]
    cohorts = sorted(df["FirstPersistentYear"].dropna().astype(int).unique())
    wide = df.pivot_table(index="firm_id", columns="year_int", values=outcome, aggfunc="first")
    first_year = df.groupby("firm_id")["FirstPersistentYear"].first()
    for k in event_ks:
        cohort_rows = []
        for g in cohorts:
            base_year = g - 1
            event_year = g + k
            if base_year not in wide.columns or event_year not in wide.columns:
                continue
            treated_firms = first_year[first_year == g].index
            control_firms = first_year[(first_year.isna()) | (first_year > event_year)].index
            t_delta = (wide.loc[wide.index.intersection(treated_firms), event_year] - wide.loc[wide.index.intersection(treated_firms), base_year]).dropna()
            c_delta = (wide.loc[wide.index.intersection(control_firms), event_year] - wide.loc[wide.index.intersection(control_firms), base_year]).dropna()
            if len(t_delta) < 5 or len(c_delta) < 20:
                continue
            att = float(t_delta.mean() - c_delta.mean())
            se = math.sqrt(float(t_delta.var(ddof=1) / len(t_delta) + c_delta.var(ddof=1) / len(c_delta)))
            cohort_rows.append({"k": k, "cohort": g, "att": att, "se": se, "n_treated": len(t_delta), "n_control": len(c_delta)})
        if not cohort_rows:
            continue
        cr = pd.DataFrame(cohort_rows)
        weights = cr["n_treated"] / cr["n_treated"].sum()
        att = float((weights * cr["att"]).sum())
        se = float(math.sqrt(((weights**2) * (cr["se"] ** 2)).sum()))
        t = att / se if se > 0 else np.nan
        p = p_norm(t)
        out.append(
            {
                "outcome": outcome,
                "event_time": k,
                "att_not_yet_did": att,
                "se_approx": se,
                "t": t,
                "p_norm": p,
                "stars": stars(p),
                "cohorts": len(cr),
                "treated_firm_changes": int(cr["n_treated"].sum()),
                "control_firm_changes": int(cr["n_control"].sum()),
            }
        )
    return pd.DataFrame(out)


def placebo_permutations(df: pd.DataFrame, reps: int = 200, seed: int = 20260614) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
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
    base = df.copy()
    treated_map = base.groupby("firm_id")["FirstPersistentYear"].first().dropna()
    treated_firms = treated_map.index.to_numpy()
    actual_years = treated_map.astype(int).to_numpy()
    all_firms = base["firm_id"].drop_duplicates().to_numpy()

    rows = []
    for rep in range(reps):
        if rep % 25 == 0:
            log(f"Placebo repetition {rep}/{reps}")
        # Placebo A: shuffle adoption years among actually persistent-treated firms.
        perm_years = rng.permutation(actual_years)
        year_map = dict(zip(treated_firms, perm_years))
        work = base[["firm_id", "year", "year_int", "Greenwashing_resid_fey_w"] + controls].copy()
        work["PlaceboPostYear"] = work["firm_id"].map(year_map)
        work["PlaceboPost"] = ((work["PlaceboPostYear"].notna()) & (work["year_int"] >= work["PlaceboPostYear"])).astype(float)
        try:
            coef, _ = fit_ols_cluster(work, "Greenwashing_resid_fey_w", ["PlaceboPost"], controls, ["firm_id", "year_int"], "firm_id", "PB_year", "placebo year", ["PlaceboPost"])
            hit = [r for r in coef if r["term"] == "PlaceboPost"][0]
            rows.append({"placebo_type": "shuffle_year_among_treated", "rep": rep, "coef": hit["coef"], "t": hit["t"]})
        except Exception as exc:  # noqa: BLE001
            rows.append({"placebo_type": "shuffle_year_among_treated", "rep": rep, "coef": np.nan, "t": np.nan, "error": str(exc)})

        # Placebo B: random treated firms, preserving treated count and adoption-year distribution.
        fake_firms = rng.choice(all_firms, size=len(treated_firms), replace=False)
        fake_years = rng.permutation(actual_years)
        fake_map = dict(zip(fake_firms, fake_years))
        work["PlaceboPostYear"] = work["firm_id"].map(fake_map)
        work["PlaceboPost"] = ((work["PlaceboPostYear"].notna()) & (work["year_int"] >= work["PlaceboPostYear"])).astype(float)
        try:
            coef, _ = fit_ols_cluster(work, "Greenwashing_resid_fey_w", ["PlaceboPost"], controls, ["firm_id", "year_int"], "firm_id", "PB_group", "placebo group", ["PlaceboPost"])
            hit = [r for r in coef if r["term"] == "PlaceboPost"][0]
            rows.append({"placebo_type": "random_treated_firms", "rep": rep, "coef": hit["coef"], "t": hit["t"]})
        except Exception as exc:  # noqa: BLE001
            rows.append({"placebo_type": "random_treated_firms", "rep": rep, "coef": np.nan, "t": np.nan, "error": str(exc)})
    out = pd.DataFrame(rows)
    out.to_csv(RESULT_DIR / "enhanced_placebo_permutations.csv", index=False, encoding="utf-8-sig")
    return out


def write_report(df: pd.DataFrame, key: pd.DataFrame, did: pd.DataFrame, placebo: pd.DataFrame) -> None:
    def fmt(model: str, term: str) -> str:
        hit = key[(key["model"] == model) & (key["term"] == term)]
        if hit.empty:
            return "not estimated"
        r = hit.iloc[0]
        return f"{r['coef']:.4f}{r['stars']} (t={r['t']:.2f}, N={int(r['n'])})"

    placebo_summary = (
        placebo.groupby("placebo_type")["coef"]
        .agg(["count", "mean", "std", lambda x: np.nanquantile(x, 0.025), lambda x: np.nanquantile(x, 0.975)])
        .rename(columns={"<lambda_0>": "p2_5", "<lambda_1>": "p97_5"})
        .reset_index()
    )
    placebo_summary.to_csv(RESULT_DIR / "enhanced_placebo_summary.csv", index=False, encoding="utf-8-sig")

    treated_persistent = int(df.groupby("firm_id")["FirstPersistentYear"].first().notna().sum())
    lines = [
        "# Enhanced Empirical Design Report",
        "",
        f"Generated: {pd.Timestamp.now():%Y-%m-%d %H:%M:%S}",
        "",
        "## What Changed",
        "",
        "- Built `Persistent_Digital_SCF`: equals 1 only after two consecutive Digital_SCF disclosures.",
        "- Built `FirstPersistentYear` and `PostPersistent_Digital_SCF` for cleaner adoption timing.",
        "- Built `Greenwashing_resid_fey_w`: residual greenwashing from GreenTalk on GreenAction plus controls with firm and year fixed effects.",
        "- Added true `IndustryCode x year` and `ProvinceName x year` fixed-effect specifications.",
        "- Added firm-specific linear trends.",
        "- Added entropy-balancing-style weights using lagged firm traits, lagged greenwashing, and pre-trend greenwashing.",
        "- Added persistent-event and not-yet-treated DID diagnostics.",
        "",
        "## Data Diagnostics",
        "",
        f"- Enhanced panel rows: {len(df):,}.",
        f"- Firms: {df['firm_id'].nunique():,}.",
        f"- Firms with first persistent Digital_SCF disclosure: {treated_persistent:,}.",
        f"- Province matched rows: {int(df['ProvinceName'].notna().sum()):,}.",
        f"- EB weights for L1_Digital_SCF nonmissing rows: {int(df['EB_weight_L1_Digital'].notna().sum()):,}.",
        "",
        "## Stronger Model Results",
        "",
        "| Model | Key coefficient |",
        "|---|---:|",
        f"| H01 improved residual GW, baseline Digital dummy | {fmt('H01', 'L1_Digital_SCF')} |",
        f"| H02 digital content ratio | {fmt('H02', 'L1_DigitalContentRatio_log_zfill')} |",
        f"| H03 persistent treatment | {fmt('H03', 'L1_Persistent_Digital_SCF')} |",
        f"| H04 post first persistent disclosure | {fmt('H04', 'PostPersistent_Digital_SCF')} |",
        f"| H05 firm + industry-year FE | {fmt('H05', 'L1_Digital_SCF')} |",
        f"| H06 firm + province-year FE | {fmt('H06', 'L1_Digital_SCF')} |",
        f"| H07 firm trend | {fmt('H07', 'L1_Digital_SCF')} |",
        f"| H08 lagged GW + pretrend controls | {fmt('H08', 'L1_Digital_SCF')} |",
        f"| H09 EB weighted | {fmt('H09', 'L1_Digital_SCF')} |",
        f"| H10 EB weighted persistent | {fmt('H10', 'L1_Persistent_Digital_SCF')} |",
        f"| H13 future persistent placebo | {fmt('H13', 'F1_Persistent_Digital_SCF')} |",
        "",
        "## Interpretation",
        "",
        "- If H01-H06 remain positive, the disclosure-risk result is robust to cleaner residual greenwashing and stronger fixed effects.",
        "- If H07 or H08 weakens, that means firm-specific trends or pre-existing greenwashing dynamics explain part of the association. This is not a failure; it is exactly the identification risk the analysis should acknowledge.",
        "- Persistent treatment is more conservative than one-year Digital_SCF and should be used for event-study/DID-style evidence.",
        "- If future persistent placebo is still significant, do not claim strong causality.",
        "",
        "## Not-Yet-Treated DID Diagnostic",
        "",
        "Saved to `results/final_empirical/enhanced_notyet_did_event.csv`. This is a transparent cohort-based diagnostic rather than a final Callaway-Sant'Anna estimator.",
        "",
        "## Placebo Diagnostics",
        "",
        "Saved to `results/final_empirical/enhanced_placebo_permutations.csv` and `results/final_empirical/enhanced_placebo_summary.csv`.",
    ]

    for _, r in placebo_summary.iterrows():
        lines.append(f"- {r['placebo_type']}: mean={r['mean']:.4f}, sd={r['std']:.4f}, 95% interval=[{r['p2_5']:.4f}, {r['p97_5']:.4f}]")

    lines += [
        "",
        "## Analysis Strategy After This Upgrade",
        "",
        "- Main analysis should still avoid claiming that Digital_SCF causally increases or reduces greenwashing.",
        "- The stronger and safer claim is: digital supply chain finance is consistently associated with intensified green disclosure and higher measured greenwashing risk, especially through green talk.",
        "- journal upgrade still needs harder green-action data and a formal staggered DID estimator if possible.",
    ]
    (REPORT_DIR / "enhanced_empirical_design_report.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    df = build_enhanced_panel()
    coef, key = run_enhanced_regressions(df)
    log("Running not-yet-treated DID diagnostics.")
    did_frames = [
        not_yet_did_events(df, "Greenwashing_resid_fey_w"),
        not_yet_did_events(df, "GreenTalk_log_w"),
        not_yet_did_events(df, "GreenAction_log_w"),
    ]
    did = pd.concat(did_frames, ignore_index=True)
    did.to_csv(RESULT_DIR / "enhanced_notyet_did_event.csv", index=False, encoding="utf-8-sig")
    log("Running placebo permutations.")
    placebo = placebo_permutations(df, reps=200)
    write_report(df, key, did, placebo)
    log("Enhanced empirical design completed.")


if __name__ == "__main__":
    main()
