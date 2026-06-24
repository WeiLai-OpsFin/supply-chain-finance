from pathlib import Path
import re

import pandas as pd


PROJECT_DATA = Path(r"data")
RAW = PROJECT_DATA / "raw_selected"
CLEAN = PROJECT_DATA / "cleaned"
LOGS = PROJECT_DATA / "logs"
CLEAN.mkdir(parents=True, exist_ok=True)
LOGS.mkdir(parents=True, exist_ok=True)


def read_csmar_xlsx(path: Path) -> pd.DataFrame:
    """Read CSMAR xlsx where row 1 is English names, row 2 labels, row 3 units."""
    df = pd.read_excel(path, header=0, dtype=str)
    if len(df) >= 2:
        df = df.iloc[2:].copy()
    df = df.dropna(how="all")
    return df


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


def clean_scf_digital() -> pd.DataFrame:
    path = RAW / "scf_digital_detail" / "SCF_FINDigitalDetail.xlsx"
    df = read_csmar_xlsx(path)
    df["firm_id"] = df["Symbol"].map(norm_symbol)
    df["year"] = df["EndDate"].map(year_from)

    text = (
        df.get("SCFDigitalType", "").fillna("")
        + " "
        + df.get("SCFDigitalCode", "").fillna("")
        + " "
        + df.get("SCFDigitalContent", "").fillna("")
    )
    df["AI_SCF"] = text.str.contains("人工智能|AI|\\b1\\b", regex=True).astype(int)
    df["Blockchain_SCF"] = text.str.contains("区块链|\\b2\\b", regex=True).astype(int)
    df["CloudComputing_SCF"] = text.str.contains("云计算|\\b3\\b", regex=True).astype(int)
    df["BigData_SCF"] = text.str.contains("大数据|\\b4\\b", regex=True).astype(int)
    df["Digital_SCF"] = (
        df.get("SCFDigitalType", "").fillna("").str.strip().ne("")
        | df.get("SCFDigitalCode", "").fillna("").str.strip().ne("")
        | df.get("SCFDigitalContent", "").fillna("").str.strip().ne("")
    ).astype(int)

    out = (
        df.groupby(["firm_id", "year"], as_index=False)
        .agg(
            AI_SCF=("AI_SCF", "max"),
            Digital_SCF=("Digital_SCF", "max"),
            BigData_SCF=("BigData_SCF", "max"),
            Blockchain_SCF=("Blockchain_SCF", "max"),
            CloudComputing_SCF=("CloudComputing_SCF", "max"),
            scf_digital_records=("AI_SCF", "size"),
            scf_digital_content_words=("ContentWordCountNum", lambda x: to_num(x).sum(skipna=True)),
            scf_digital_sentences=("KeyWordSentenceNum", lambda x: to_num(x).sum(skipna=True)),
        )
    )
    return out


def clean_scf_business_stats() -> pd.DataFrame:
    path = RAW / "scf_business_stat" / "SCF_BusinessStats.xlsx"
    df = read_csmar_xlsx(path)
    df["firm_id"] = df["Symbol"].map(norm_symbol)
    df["year"] = df["EndDate"].map(year_from)
    keep = [
        "SCFKeyWordTotalNum",
        "SCFKeyWordTotalFreqRatio",
        "SCFContentTotalWordsNum",
        "SCFContentTotalWordsRatio",
        "SCFKeyTotalSentNum",
        "SCFKeyTotalSentRatio",
    ]
    for col in keep:
        if col in df:
            df[col] = to_num(df[col])
    return df[["firm_id", "year"] + [c for c in keep if c in df]]


def main():
    scf = clean_scf_digital()
    stats = clean_scf_business_stats()
    panel = scf.merge(stats, on=["firm_id", "year"], how="outer")
    panel.to_csv(CLEAN / "01_scf_variables.csv", index=False, encoding="utf-8-sig")
    print(f"wrote {CLEAN / '01_scf_variables.csv'} rows={len(panel)}")


if __name__ == "__main__":
    main()

