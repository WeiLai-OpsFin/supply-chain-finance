from pathlib import Path
import re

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


def read_or_empty(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype={"firm_id": str, "year": str}) if path.exists() else pd.DataFrame()


def clean_mechanisms_and_controls() -> pd.DataFrame:
    sa = read_csmar_xlsx(RAW / "finconst_sa" / "BDT_FinConstSA.xlsx")
    conc = read_csmar_xlsx(RAW / "sc_concentration" / "SC_ConcentrationIndex.xlsx")
    credit = read_csmar_xlsx(RAW / "commercial_credit" / "SCF_TradeCreditPower.xlsx")
    fin = read_csmar_xlsx(RAW / "fin_index" / "BDT_FinIndex.xlsx")

    for df in [sa, conc, credit, fin]:
        df["firm_id"] = df["Symbol"].map(norm_symbol)
        end_col = "Enddate" if "Enddate" in df.columns else "EndDate"
        df["year"] = df[end_col].map(year_from)

    sa_keep = sa[["firm_id", "year", "SA", "STPT", "IsSuspend", "BusinessYear"]].copy()
    for c in ["SA", "STPT", "IsSuspend", "BusinessYear"]:
        sa_keep[c] = to_num(sa_keep[c])

    conc_keep = conc[
        [
            "firm_id",
            "year",
            "SupplyChainConcentration",
            "CustomerConcentration",
            "PurchaseConcentration",
            "CustomerConcentrationHHI",
            "PurchaseConcentrationHHI",
        ]
    ].copy()
    for c in conc_keep.columns.difference(["firm_id", "year"]):
        conc_keep[c] = to_num(conc_keep[c])
    conc_keep["Transparency_proxy"] = -conc_keep["SupplyChainConcentration"]

    credit_keep = credit[
        [
            "firm_id",
            "year",
            "ProvidedTradeCredit",
            "ObtainedTradeCredit",
            "OverallBargainingPower",
            "IndustryCompetition1",
            "IndustryCompetition2",
        ]
    ].copy()
    for c in credit_keep.columns.difference(["firm_id", "year"]):
        credit_keep[c] = to_num(credit_keep[c])

    if "StateType" in fin.columns:
        fin = fin[fin["StateType"].eq("A") | fin["StateType"].isna()].copy()
    fin_keep_cols = [
        "firm_id",
        "year",
        "ShortName",
        "IndustryCode",
        "IndustryName",
        "TotalAssets",
        "TotalLiabilities",
        "OperatingRevenue",
        "OperatingNetCashFlow",
        "ROA",
        "AssetLiabilityRatio",
        "TangibleAssetRatio",
        "CurrentRatio",
        "OperatingRevenueGrowth",
        "BankLoanRatio",
    ]
    fin_keep = fin[[c for c in fin_keep_cols if c in fin.columns]].copy()
    for c in fin_keep.columns.difference(["firm_id", "year", "ShortName", "IndustryCode", "IndustryName"]):
        fin_keep[c] = to_num(fin_keep[c])

    out = fin_keep.merge(sa_keep, on=["firm_id", "year"], how="outer")
    out = out.merge(conc_keep, on=["firm_id", "year"], how="outer")
    out = out.merge(credit_keep, on=["firm_id", "year"], how="outer")
    return out


def main():
    scf = read_or_empty(CLEAN / "01_scf_variables.csv")
    green = read_or_empty(CLEAN / "02_greenwashing_variables.csv")
    other = clean_mechanisms_and_controls()

    panel = scf.merge(green, on=["firm_id", "year"], how="outer")
    panel = panel.merge(other, on=["firm_id", "year"], how="left")

    for col in ["AI_SCF", "Digital_SCF", "BigData_SCF", "Blockchain_SCF", "CloudComputing_SCF"]:
        if col in panel:
            panel[col] = panel[col].fillna(0).astype(int)

    panel.to_csv(CLEAN / "ai_scf_greenwashing_panel.csv", index=False, encoding="utf-8-sig")
    print(f"wrote {CLEAN / 'ai_scf_greenwashing_panel.csv'} rows={len(panel)}")


if __name__ == "__main__":
    main()

