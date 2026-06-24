from pathlib import Path
import re

import numpy as np
import pandas as pd


PROJECT_DATA = Path(r"data")
RAW = PROJECT_DATA / "raw_selected"
CLEAN = PROJECT_DATA / "cleaned"
CLEAN.mkdir(parents=True, exist_ok=True)


def read_csmar_xlsx(path: Path) -> pd.DataFrame:
    df = pd.read_excel(path, header=0, dtype=str)
    if len(df) >= 2:
        df = df.iloc[2:].copy()
    return df.dropna(how="all")


def year_from(value) -> str:
    if pd.isna(value):
        return ""
    m = re.search(r"\d{4}", str(value))
    return m.group(0) if m else ""


def norm_symbol(value) -> str:
    if pd.isna(value):
        return ""
    s = re.sub(r"\D", "", str(value))
    return s.zfill(6) if s else ""


def to_num(s):
    return pd.to_numeric(s, errors="coerce")


def z_by_year(df: pd.DataFrame, col: str) -> pd.Series:
    x = df[col].astype(float)
    return x.groupby(df["year"]).transform(lambda s: (s - s.mean()) / s.std(ddof=0) if s.std(ddof=0) else 0)


def clean_green_talk() -> pd.DataFrame:
    gsc = read_csmar_xlsx(RAW / "gsc_wordfreq_stat" / "GSC_WordFreqStat.xlsx")
    carbon = read_csmar_xlsx(RAW / "carbon_wordfreq_stat" / "GSC_CarbonInfoWordFreqStat.xlsx")

    for df in [gsc, carbon]:
        df["firm_id"] = df["Symbol"].map(norm_symbol)
        df["year"] = df["EndDate"].map(year_from)

    gsc["GSC_word_freq_annual"] = to_num(gsc["AnnRprtTtlWrdFrqncy"])
    gsc["GSC_sentence_freq_annual"] = to_num(gsc["AnnRprtTtlSntnncFrqncy"])
    carbon["Carbon_word_freq_annual"] = to_num(carbon["ARCITtlWrdFrqncy"])
    carbon["Carbon_sentence_freq_annual"] = to_num(carbon["ARCITtlSntnncFrqncy"])

    out = gsc[["firm_id", "year", "GSC_word_freq_annual", "GSC_sentence_freq_annual"]].merge(
        carbon[["firm_id", "year", "Carbon_word_freq_annual", "Carbon_sentence_freq_annual"]],
        on=["firm_id", "year"],
        how="outer",
    )
    for c in ["GSC_word_freq_annual", "Carbon_word_freq_annual"]:
        out[c] = out[c].fillna(0)
    out["GreenTalk_raw"] = np.log1p(out["GSC_word_freq_annual"] + out["Carbon_word_freq_annual"])
    out["GreenTalk_z"] = z_by_year(out, "GreenTalk_raw")
    return out


def clean_green_action() -> pd.DataFrame:
    mgmt = read_csmar_xlsx(RAW / "gsc_management" / "GSC_ManagementIndex.xlsx")
    env = read_csmar_xlsx(RAW / "environment_cost" / "CNE_EnvirTreatExpenseY.xlsx")
    reduction = read_csmar_xlsx(RAW / "carbon_reduction" / "CNE_CEmissReduceY.xlsx")

    for df in [mgmt, env, reduction]:
        df["firm_id"] = df["Symbol"].map(norm_symbol)
        df["year"] = df["EndDate"].map(year_from)

    action_cols = [
        "IsGSCManStr",
        "IsGSCManOrg",
        "IsImpGreSupMan",
        "IsGreenProduction",
        "IsGreenProduct",
        "IsGreenInfoDis",
        "IsPublishCSRReport",
        "IsGreenOutput",
    ]
    for col in action_cols:
        mgmt[col] = to_num(mgmt[col]).fillna(0)
    mgmt["GSC_action_score"] = mgmt[action_cols].sum(axis=1)

    env["Env_treat_expense"] = to_num(env["Amount"])
    env = env.groupby(["firm_id", "year"], as_index=False)["Env_treat_expense"].sum()

    reduction["Carbon_reduction"] = to_num(reduction["CEmissRed"]).combine_first(to_num(reduction["CO2EmissRed"]))
    reduction = reduction.groupby(["firm_id", "year"], as_index=False)["Carbon_reduction"].sum()

    out = mgmt[["firm_id", "year", "GSC_action_score"]].merge(env, on=["firm_id", "year"], how="outer")
    out = out.merge(reduction, on=["firm_id", "year"], how="outer")
    for c in ["GSC_action_score", "Env_treat_expense", "Carbon_reduction"]:
        out[c] = out[c].fillna(0)
    out["GreenAction_raw"] = (
        out["GSC_action_score"]
        + np.log1p(out["Env_treat_expense"].clip(lower=0))
        + np.log1p(out["Carbon_reduction"].clip(lower=0))
    )
    out["GreenAction_z"] = z_by_year(out, "GreenAction_raw")
    return out


def main():
    talk = clean_green_talk()
    action = clean_green_action()
    out = talk.merge(action, on=["firm_id", "year"], how="outer")
    out["GreenTalk_z"] = out["GreenTalk_z"].fillna(0)
    out["GreenAction_z"] = out["GreenAction_z"].fillna(0)
    out["Greenwashing"] = out["GreenTalk_z"] - out["GreenAction_z"]
    out.to_csv(CLEAN / "02_greenwashing_variables.csv", index=False, encoding="utf-8-sig")
    print(f"wrote {CLEAN / '02_greenwashing_variables.csv'} rows={len(out)}")


if __name__ == "__main__":
    main()

