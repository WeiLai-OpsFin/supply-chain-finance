from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
FINAL_DATA_DIR = ROOT / "data" / "cleaned" / "final"
PANEL_PATH = FINAL_DATA_DIR / "final_panel_v2_enhanced.csv"
OUT_PANEL = FINAL_DATA_DIR / "final_panel_v3_hardgreen.csv"
RESULT_DIR = ROOT / "results" / "final_empirical"
REPORT_DIR = ROOT / "docs"
LOG_DIR = ROOT / "logs" / "final_empirical"
RAW_EXTRA = ROOT / "data" / "raw_extra"
COMPANY_INFO = ROOT / "data" / "raw_selected" / "company_info" / "SC_EnterpriseInfo.xlsx"

for directory in [RESULT_DIR, REPORT_DIR, LOG_DIR]:
    directory.mkdir(parents=True, exist_ok=True)

LOG_PATH = LOG_DIR / "hard_green_action_extension_log.txt"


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


def clean_symbol(s: pd.Series) -> pd.Series:
    out = s.astype(str).str.strip()
    out = out.str.replace(r"\.0$", "", regex=True)
    out = out.str.extract(r"(\d+)", expand=False)
    return out.where(out.notna(), np.nan).str.zfill(6)


def normalize_name(s: pd.Series) -> pd.Series:
    out = s.astype(str).str.strip()
    out = out.str.replace("（", "(", regex=False).str.replace("）", ")", regex=False)
    out = out.str.replace(r"\s+", "", regex=True)
    return out


def year_z(df: pd.DataFrame, col: str, fill_missing: float | None = None) -> pd.Series:
    x = pd.to_numeric(df[col], errors="coerce")
    if fill_missing is not None:
        x = x.fillna(fill_missing)
    mean = x.groupby(df["year"]).transform("mean")
    sd = x.groupby(df["year"]).transform("std")
    z = (x - mean) / sd.replace(0, np.nan)
    return z.fillna(0.0)


def read_symbol_year_list(path: Path, symbol_col: str = "BusinessSymbol") -> pd.DataFrame:
    df = pd.read_excel(path, dtype={symbol_col: str})
    needed = ["SgnYear", symbol_col]
    missing = [c for c in needed if c not in df.columns]
    if missing:
        raise ValueError(f"{path.name} missing columns: {missing}")
    out = df[needed].copy()
    out["firm_id"] = clean_symbol(out[symbol_col])
    out["year"] = pd.to_numeric(out["SgnYear"], errors="coerce")
    out = out.dropna(subset=["firm_id", "year"])
    out["year"] = out["year"].astype(int).astype(str)
    return (
        out.groupby(["firm_id", "year"])
        .size()
        .rename("count")
        .reset_index()
    )


def build_citi_by_firm_year() -> tuple[pd.DataFrame, dict]:
    citi_path = RAW_EXTRA / "citi_index" / "GSC_CITIIndex.xlsx"
    if not citi_path.exists() or not COMPANY_INFO.exists():
        return pd.DataFrame(columns=["firm_id", "year", "CITIIndex_raw"]), {"citi_rows": 0, "citi_matched_rows": 0}

    citi = pd.read_excel(citi_path)
    citi = citi[[c for c in ["SgnYear", "InstitutionName", "CITIIndex"] if c in citi.columns]].copy()
    citi["year"] = pd.to_numeric(citi["SgnYear"], errors="coerce")
    citi["name_key"] = normalize_name(citi["InstitutionName"])
    citi["CITIIndex"] = pd.to_numeric(citi["CITIIndex"], errors="coerce")
    citi = citi.dropna(subset=["year", "name_key", "CITIIndex"])
    citi["year"] = citi["year"].astype(int).astype(str)

    info_cols = ["EndDate", "InstitutionName", "BusinessSymbol", "CompanyClassification"]
    info = pd.read_excel(COMPANY_INFO, usecols=info_cols, dtype={"BusinessSymbol": str})
    own = info[info["CompanyClassification"].isna()].copy()
    own["firm_id"] = clean_symbol(own["BusinessSymbol"])
    own["year"] = pd.to_datetime(own["EndDate"], errors="coerce").dt.year
    fallback_year = pd.to_numeric(own["EndDate"].astype(str).str[:4], errors="coerce")
    own["year"] = own["year"].fillna(fallback_year)
    own["name_key"] = normalize_name(own["InstitutionName"])
    own = own.dropna(subset=["firm_id", "year", "name_key"])
    own["year"] = own["year"].astype(int).astype(str)
    own = own[["firm_id", "year", "name_key"]].drop_duplicates()

    merged = citi.merge(own, on=["year", "name_key"], how="left")
    matched = merged.dropna(subset=["firm_id"]).copy()
    out = (
        matched.groupby(["firm_id", "year"])["CITIIndex"]
        .max()
        .rename("CITIIndex_raw")
        .reset_index()
    )
    diagnostics = {
        "citi_rows": int(len(citi)),
        "citi_matched_rows": int(len(matched)),
        "citi_matched_firms": int(out["firm_id"].nunique()) if not out.empty else 0,
    }
    return out, diagnostics


def merge_hard_green_actions(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    gf = read_symbol_year_list(RAW_EXTRA / "green_factory" / "GSC_GreenFactoriesList.xlsx")
    gd = read_symbol_year_list(RAW_EXTRA / "gsc_demo" / "GSC_ManaDemoEntList.xlsx")
    citi, citi_diag = build_citi_by_firm_year()

    gf = gf.rename(columns={"count": "GreenFactoryCount"})
    gd = gd.rename(columns={"count": "GSCDemoOfficialCount"})
    out = df.merge(gf, on=["firm_id", "year"], how="left")
    out = out.merge(gd, on=["firm_id", "year"], how="left")
    out = out.merge(citi, on=["firm_id", "year"], how="left")

    for col in ["GreenFactoryCount", "GSCDemoOfficialCount"]:
        out[col] = pd.to_numeric(out[col], errors="coerce").fillna(0.0)

    out["GreenFactoryCurrent"] = (out["GreenFactoryCount"] > 0).astype(float)
    out["GSCDemoOfficialCurrent"] = (out["GSCDemoOfficialCount"] > 0).astype(float)
    out = out.sort_values(["firm_id", "year_int"]).reset_index(drop=True)
    out["GreenFactoryEver"] = out.groupby("firm_id")["GreenFactoryCurrent"].cummax()
    out["GSCDemoOfficialEver"] = out.groupby("firm_id")["GSCDemoOfficialCurrent"].cummax()
    out["OfficialGreenActionCurrent"] = ((out["GreenFactoryCurrent"] == 1) | (out["GSCDemoOfficialCurrent"] == 1)).astype(float)
    out["OfficialGreenActionEver"] = ((out["GreenFactoryEver"] == 1) | (out["GSCDemoOfficialEver"] == 1)).astype(float)

    out["CITIIndex_zero"] = pd.to_numeric(out["CITIIndex_raw"], errors="coerce").fillna(0.0)
    out["CITIIndex_zero_w"] = MOD.winsor(out["CITIIndex_zero"])
    out["CITIIndex_participation"] = out["CITIIndex_raw"].notna().astype(float)

    out["GreenTalk_yrz"] = year_z(out, "GreenTalk_log_w")
    out["GreenAction_yrz"] = year_z(out, "GreenAction_log_w")
    out["GreenFactoryEver_yrz"] = year_z(out, "GreenFactoryEver", fill_missing=0.0)
    out["GSCDemoOfficialEver_yrz"] = year_z(out, "GSCDemoOfficialEver", fill_missing=0.0)
    has_citi_match = bool(out["CITIIndex_raw"].notna().any())
    out["CITIIndex_zero_yrz"] = year_z(out, "CITIIndex_zero", fill_missing=0.0) if has_citi_match else 0.0

    action_components = [
        "GreenAction_yrz",
        "GreenFactoryEver_yrz",
        "GSCDemoOfficialEver_yrz",
    ]
    if has_citi_match:
        action_components.append("CITIIndex_zero_yrz")
    out["HardGreenActionIndex"] = out[action_components].mean(axis=1)
    out["Greenwashing_hardofficial"] = out["GreenTalk_yrz"] - out["HardGreenActionIndex"]
    out["Greenwashing_hardofficial_w"] = MOD.winsor(out["Greenwashing_hardofficial"])
    q75 = out.groupby("year")["Greenwashing_hardofficial_w"].transform(lambda s: s.quantile(0.75))
    out["HighGreenwashing_hardofficial_q75_year"] = (out["Greenwashing_hardofficial_w"] >= q75).astype(float)

    diagnostics = {
        "rows": int(len(out)),
        "green_factory_rows": int(len(gf)),
        "green_factory_firms": int(gf["firm_id"].nunique()),
        "gsc_demo_rows": int(len(gd)),
        "gsc_demo_firms": int(gd["firm_id"].nunique()),
        "panel_green_factory_current": int(out["GreenFactoryCurrent"].sum()),
        "panel_gsc_demo_current": int(out["GSCDemoOfficialCurrent"].sum()),
        "panel_official_action_ever": int(out["OfficialGreenActionEver"].sum()),
        "hard_action_components": "; ".join(action_components),
    }
    diagnostics.update(citi_diag)
    return out, diagnostics


def run_hardgreen_regressions(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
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
        ("HG01", "Hard official GW, baseline Digital dummy", "Greenwashing_hardofficial_w", ["L1_Digital_SCF"], controls, ["firm_id", "year"], None, False, ["L1_Digital_SCF"]),
        ("HG02", "Hard official GW, digital content ratio", "Greenwashing_hardofficial_w", ["L1_DigitalContentRatio_log_zfill"], controls, ["firm_id", "year"], None, False, ["L1_DigitalContentRatio_log_zfill"]),
        ("HG03", "Hard official GW, firm trend", "Greenwashing_hardofficial_w", ["L1_Digital_SCF"], controls, ["firm_id", "year"], None, True, ["L1_Digital_SCF"]),
        ("HG04", "Hard official GW, dynamic controls", "Greenwashing_hardofficial_w", ["L1_Digital_SCF"], dynamic_controls, ["firm_id", "year"], None, False, ["L1_Digital_SCF"]),
        ("HG05", "Residual GW plus official action control", "Greenwashing_resid_fey_w", ["L1_Digital_SCF", "HardGreenActionIndex"], controls, ["firm_id", "year"], None, False, ["L1_Digital_SCF", "HardGreenActionIndex"]),
        ("HG06", "Hard green action index outcome", "HardGreenActionIndex", ["L1_Digital_SCF"], controls, ["firm_id", "year"], None, False, ["L1_Digital_SCF"]),
        ("HG07", "Official green action ever outcome", "OfficialGreenActionEver", ["L1_Digital_SCF"], controls, ["firm_id", "year"], None, False, ["L1_Digital_SCF"]),
        ("HG08", "Green factory ever outcome", "GreenFactoryEver", ["L1_Digital_SCF"], controls, ["firm_id", "year"], None, False, ["L1_Digital_SCF"]),
        ("HG09", "GSC official demo ever outcome", "GSCDemoOfficialEver", ["L1_Digital_SCF"], controls, ["firm_id", "year"], None, False, ["L1_Digital_SCF"]),
        ("HG11", "Green talk with hard action control", "GreenTalk_log_w", ["L1_Digital_SCF", "HardGreenActionIndex"], controls, ["firm_id", "year"], None, False, ["L1_Digital_SCF", "HardGreenActionIndex"]),
        ("HG12", "Green action with official action control", "GreenAction_log_w", ["L1_Digital_SCF", "OfficialGreenActionEver"], controls, ["firm_id", "year"], None, False, ["L1_Digital_SCF", "OfficialGreenActionEver"]),
        ("HG13", "Future persistent placebo on hard official GW", "Greenwashing_hardofficial_w", ["F1_Persistent_Digital_SCF"], controls, ["firm_id", "year"], None, False, ["F1_Persistent_Digital_SCF"]),
    ]
    if pd.to_numeric(df["CITIIndex_raw"], errors="coerce").notna().any():
        specs.insert(
            9,
            ("HG10", "CITI index outcome", "CITIIndex_zero_w", ["L1_Digital_SCF"], controls, ["firm_id", "year"], None, False, ["L1_Digital_SCF"]),
        )

    coef_rows: list[dict] = []
    model_rows: list[dict] = []
    for model, label, outcome, x_cols, model_controls, fe_cols, weight_col, trend, key_terms in specs:
        log(f"Running {model}: {label}")
        try:
            rows, summary = MOD.fit_ols_cluster(
                df,
                y_col=outcome,
                x_cols=x_cols,
                controls=model_controls,
                fe_cols=fe_cols,
                cluster_col="firm_id",
                model_id=model,
                label=label,
                focal_terms=key_terms,
                weight_col=weight_col,
                firm_trend=trend,
            )
            coef_rows.extend(rows)
            model_rows.append(summary)
        except Exception as exc:  # noqa: BLE001
            coef_rows.append({"model": model, "label": label, "outcome": outcome, "term": "ERROR", "coef": np.nan, "t": np.nan, "p_norm": np.nan, "stars": "", "n": 0, "error": str(exc)})

    coefs = pd.DataFrame(coef_rows)
    models = pd.DataFrame(model_rows)
    coefs.to_csv(RESULT_DIR / "hardgreen_regression_key_summary.csv", index=False, encoding="utf-8-sig")
    models.to_csv(RESULT_DIR / "hardgreen_regression_model_summary.csv", index=False, encoding="utf-8-sig")
    return coefs, models


def write_report(df: pd.DataFrame, diagnostics: dict, coefs: pd.DataFrame) -> None:
    desc_cols = [
        "GreenFactoryCurrent",
        "GreenFactoryEver",
        "GSCDemoOfficialCurrent",
        "GSCDemoOfficialEver",
        "OfficialGreenActionEver",
        "CITIIndex_zero",
        "HardGreenActionIndex",
        "Greenwashing_hardofficial_w",
    ]
    desc = df[desc_cols].describe(percentiles=[0.25, 0.5, 0.75, 0.99]).T
    desc.to_csv(RESULT_DIR / "hardgreen_action_descriptive.csv", encoding="utf-8-sig")

    def fmt(model: str, term: str) -> str:
        hit = coefs[(coefs["model"] == model) & (coefs["term"] == term)]
        if hit.empty:
            return "not estimated"
        r = hit.iloc[0]
        if not np.isfinite(pd.to_numeric(r.get("coef"), errors="coerce")):
            return "not estimated"
        return f"{float(r['coef']):.4f}{r.get('stars', '')} (t={float(r['t']):.2f}, N={int(float(r['n']))})"

    lines = [
        "# Hard Green Action Extension Report",
        "",
        f"Generated: {pd.Timestamp.now():%Y-%m-%d %H:%M:%S}",
        "",
        "## What Was Added",
        "",
        "- Added Green Factory official list variables.",
        "- Added official Green Supply Chain Management Demonstration Enterprise variables.",
        "- Added CITI index through exact company-name matching only.",
        "- Built `HardGreenActionIndex` and `Greenwashing_hardofficial_w` as a stricter talk-minus-hard-action proxy.",
        "",
        "## Data Diagnostics",
        "",
        f"- Panel rows: {diagnostics['rows']:,}.",
        f"- Green factory firm-year list rows: {diagnostics['green_factory_rows']:,}; unique listed firms in raw list: {diagnostics['green_factory_firms']:,}.",
        f"- GSC demo firm-year list rows: {diagnostics['gsc_demo_rows']:,}; unique listed firms in raw list: {diagnostics['gsc_demo_firms']:,}.",
        f"- Matched current green-factory panel firm-years: {diagnostics['panel_green_factory_current']:,}.",
        f"- Matched current GSC-demo panel firm-years: {diagnostics['panel_gsc_demo_current']:,}.",
        f"- Panel firm-years with official action ever: {diagnostics['panel_official_action_ever']:,}.",
        f"- CITI raw rows: {diagnostics.get('citi_rows', 0):,}; exact matched rows: {diagnostics.get('citi_matched_rows', 0):,}; matched firms: {diagnostics.get('citi_matched_firms', 0):,}.",
        f"- Hard action index components actually used: {diagnostics['hard_action_components']}.",
        "",
        "## Key Results",
        "",
        "| Model | Key coefficient |",
        "|---|---:|",
        f"| HG01 hard official greenwashing, Digital_SCF | {fmt('HG01', 'L1_Digital_SCF')} |",
        f"| HG02 hard official greenwashing, digital intensity | {fmt('HG02', 'L1_DigitalContentRatio_log_zfill')} |",
        f"| HG03 hard official greenwashing + firm trend | {fmt('HG03', 'L1_Digital_SCF')} |",
        f"| HG04 hard official greenwashing + dynamics | {fmt('HG04', 'L1_Digital_SCF')} |",
        f"| HG05 residual greenwashing after hard action control | {fmt('HG05', 'L1_Digital_SCF')} |",
        f"| HG06 hard green action index outcome | {fmt('HG06', 'L1_Digital_SCF')} |",
        f"| HG07 official action ever outcome | {fmt('HG07', 'L1_Digital_SCF')} |",
        f"| HG08 green factory ever outcome | {fmt('HG08', 'L1_Digital_SCF')} |",
        f"| HG09 GSC official demo ever outcome | {fmt('HG09', 'L1_Digital_SCF')} |",
        f"| HG10 CITI index outcome | {fmt('HG10', 'L1_Digital_SCF')} |",
        f"| HG11 green talk after hard action control | {fmt('HG11', 'L1_Digital_SCF')} |",
        f"| HG12 green action after official action control | {fmt('HG12', 'L1_Digital_SCF')} |",
        f"| HG13 future persistent placebo on hard official GW | {fmt('HG13', 'F1_Persistent_Digital_SCF')} |",
        "",
        "## Interpretation",
        "",
        "- This extension is intended to answer the criticism that the original green-action side is too soft.",
        "- Exact matching keeps the official-list variables conservative; unmatched CITI names are not forced into the panel.",
        "- If digital SCF predicts hard-official greenwashing but not hard green action, the safer story remains disclosure amplification rather than real environmental improvement.",
        "- If the future placebo remains significant, the analysis should still avoid strong causal language.",
    ]
    (REPORT_DIR / "hard_green_action_extension_report.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    log("Reading enhanced panel.")
    df = pd.read_csv(PANEL_PATH, dtype={"firm_id": str, "year": str, "IndustryCode": str}, low_memory=False)
    df["firm_id"] = df["firm_id"].astype(str).str.zfill(6)
    if "year_int" not in df.columns:
        df["year_int"] = pd.to_numeric(df["year"], errors="coerce").astype("Int64")

    log("Merging hard green action sources.")
    df, diagnostics = merge_hard_green_actions(df)
    df.to_csv(OUT_PANEL, index=False, encoding="utf-8-sig")
    log(f"Hard-green panel written: {OUT_PANEL}")

    log("Running hard green action regressions.")
    coefs, _ = run_hardgreen_regressions(df)
    write_report(df, diagnostics, coefs)
    log("Hard green action extension completed.")


if __name__ == "__main__":
    main()
