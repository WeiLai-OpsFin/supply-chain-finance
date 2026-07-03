import argparse
import csv
import math
import os
import re
import shutil
import zipfile
from collections import OrderedDict
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET


def now_stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def compact_stamp() -> str:
    return datetime.now().strftime("%Y%m%d%H%M%S%f")[:-3]


def parse_args(*extra_specs):
    parser = argparse.ArgumentParser()
    parser.add_argument("--ProjectDataDir", "--project-data-dir", default="data")
    for flags, kwargs in extra_specs:
        parser.add_argument(*flags, **kwargs)
    return parser.parse_args()


def bool_arg(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def ensure_parent(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)


def write_lines(path: Path, lines):
    ensure_parent(path)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for line in flatten_lines(lines):
            f.write(str(line))
            f.write("\n")


def flatten_lines(items):
    for item in items:
        if item is None:
            continue
        if isinstance(item, (list, tuple)):
            yield from flatten_lines(item)
        else:
            yield item


def read_csv_rows(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return [OrderedDict(row) for row in csv.DictReader(f)]


def iter_csv_rows(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def write_csv_rows(path: Path, rows, fieldnames):
    ensure_parent(path)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=list(fieldnames),
            quoting=csv.QUOTE_ALL,
            lineterminator="\n",
            extrasaction="ignore",
        )
        writer.writeheader()
        for row in rows:
            writer.writerow({name: csv_value(row.get(name, "")) for name in fieldnames})


def write_csv_dicts(path: Path, rows):
    rows = list(rows)
    if not rows:
        write_csv_rows(path, [], [])
        return
    write_csv_rows(path, rows, rows[0].keys())


def csv_value(value):
    if value is None:
        return ""
    if isinstance(value, float):
        if math.isnan(value):
            return ""
        return format_num(value)
    return value


def format_num(value):
    if value is None:
        return ""
    try:
        x = float(value)
    except (TypeError, ValueError):
        return str(value)
    if math.isnan(x):
        return ""
    return format(x, ".17g")


def to_num(value):
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def is_nonmissing(value) -> bool:
    return value is not None and bool(re.search(r"\S", str(value)))


def get_year(value) -> str:
    if value is None:
        return ""
    match = re.search(r"(\d{4})", str(value))
    return match.group(1) if match else ""


def first_nonempty(a, b):
    return a if is_nonmissing(a) else b


def max_value(a, b):
    x = to_num(a)
    y = to_num(b)
    x = 0 if x is None else x
    y = 0 if y is None else y
    return x if x >= y else y


def ps_int(value):
    return int(round(value))


def cutoff(values):
    vals = sorted(v for v in values if v is not None)
    n = len(vals)
    if n <= 0:
        return None
    return {
        "p01": vals[ps_int((n - 1) * 0.01)],
        "p99": vals[ps_int((n - 1) * 0.99)],
        "n": n,
    }


def winsor(value, cut):
    x = to_num(value)
    if x is None or cut is None:
        return ""
    lo = float(cut["p01"])
    hi = float(cut["p99"])
    if x < lo:
        x = lo
    if x > hi:
        x = hi
    return x


def ln_value(x):
    x = to_num(x)
    if x is None or x <= 0:
        return None
    return math.log(x)


def sqrt_value(x):
    if x <= 0:
        return 0.0
    return math.sqrt(x)


def make_manifest(root: Path):
    rows = []
    if not root.exists():
        return rows
    for file in sorted(p for p in root.rglob("*") if p.is_file()):
        stat = file.stat()
        rows.append(
            OrderedDict(
                FullName=str(file),
                Length=str(stat.st_size),
                LastWriteTime=datetime.fromtimestamp(stat.st_mtime).isoformat(sep=" ", timespec="seconds"),
            )
        )
    return rows


def safe_extract_archive(archive: Path, target: Path):
    target.mkdir(parents=True, exist_ok=True)
    if archive.suffix.lower() == ".zip":
        with zipfile.ZipFile(archive) as zf:
            zf.extractall(target)
    else:
        shutil.unpack_archive(str(archive), str(target))


def unescape_xml_text(text):
    if text is None:
        return ""
    return (
        str(text)
        .replace("&#xa;", " ")
    )


def cell_text(cell):
    for elem in cell.iter():
        tag = elem.tag.rsplit("}", 1)[-1]
        if tag == "t" and elem.text is not None:
            return unescape_xml_text(elem.text)
    for elem in cell.iter():
        tag = elem.tag.rsplit("}", 1)[-1]
        if tag == "v" and elem.text is not None:
            return unescape_xml_text(elem.text)
    return ""


def iter_xlsx_sheet_rows(sheet_path: Path):
    tree = ET.parse(sheet_path)
    root = tree.getroot()
    for row in root.iter():
        if row.tag.rsplit("}", 1)[-1] != "row":
            continue
        cells = [cell_text(c) for c in row if c.tag.rsplit("}", 1)[-1] == "c"]
        yield cells


def convert_xlsx_to_csv_file(xlsx_path: Path, output_csv: Path, tmp_dir: Path):
    name = xlsx_path.stem
    work = tmp_dir / f"{name}_{compact_stamp()}"
    work.mkdir(parents=True, exist_ok=True)
    safe_extract_archive(xlsx_path, work)
    sheet = work / "xl" / "worksheets" / "sheet1.xml"
    if not sheet.exists():
        raise FileNotFoundError(f"sheet1.xml not found in {xlsx_path}")

    rows_out = []
    for row_num, values in enumerate(iter_xlsx_sheet_rows(sheet), start=1):
        if row_num in {2, 3}:
            continue
        if any(v != "" for v in values):
            rows_out.append(values)

    ensure_parent(output_csv)
    with output_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, quoting=csv.QUOTE_ALL, lineterminator="\n")
        writer.writerows(rows_out)


def key_of(firm, year):
    return f"{firm}|{year}"


def add_field(panel, key, name, value):
    if key not in panel:
        panel[key] = OrderedDict()
    panel[key][name] = value


def split_codes(value):
    if value is None:
        return []
    s = str(value).strip()
    if not s:
        return []
    return [x for x in re.split(r"[;,，；、\s锛岋紱銆乗]+", s) if x]


def is_financial_industry(code, name, short_name=""):
    code = "" if code is None else str(code)
    name = "" if name is None else str(name)
    short_name = "" if short_name is None else str(short_name)
    industry_pat = r"閲戣瀺|閾惰|淇濋櫓|璇佸埜|璧勬湰甯傚満|璐у竵閲戣瀺"
    short_pat = r"閾惰|璇佸埜|淇濋櫓|閲戣瀺|淇℃墭|鏈熻揣"
    return bool(re.search(r"^J", code) or re.search(industry_pat, name) or re.search(short_pat, short_name))


def extract_selected_zips():
    args = parse_args((("--SourceRoot", "--source-root"), {"default": "external_data_source"}))
    source_root = Path(args.SourceRoot)
    data_dir = Path(args.ProjectDataDir)
    raw_dir = data_dir / "raw_selected"
    raw_dir.mkdir(parents=True, exist_ok=True)

    items = [
        ("scf_digital_detail", source_root / "渚涘簲閾鹃噾铻峔渚涘簲閾鹃噾铻嶆暟瀛楀寲鎯呭喌鏄庣粏琛?73439582(浠呬緵鍖楀笀棣欐腐娴镐細澶у浣跨敤).zip"),
        ("scf_business_stat", source_root / "渚涘簲閾鹃噾铻峔渚涘簲閾鹃噾铻嶄笟鍔＄粺璁¤〃121435451(浠呬緵鍖楀笀棣欐腐娴镐細澶у浣跨敤).zip"),
        ("commercial_credit", source_root / "渚涘簲閾鹃噾铻峔鍟嗕笟淇＄敤鍙婅瘽璇潈琛?21722233(浠呬緵鍖楀笀棣欐腐娴镐細澶у浣跨敤).zip"),
        ("sc_concentration", source_root / "渚涘簲閾綷渚涘簲閾鹃泦涓害鎸囨爣琛?11339418(浠呬緵鍖楀笀棣欐腐娴镐細澶у浣跨敤).zip"),
        ("gsc_wordfreq_stat", source_root / "缁胯壊渚涘簲閾綷涓婂競鍏徃缁胯壊渚涘簲閾捐瘝棰戠粺璁¤〃091020326(浠呬緵鍖楀笀棣欐腐娴镐細澶у浣跨敤).zip"),
        ("carbon_wordfreq_stat", source_root / "缁胯壊渚涘簲閾綷涓婂競鍏徃纰充俊鎭瘝棰戠粺璁¤〃100002303(浠呬緵鍖楀笀棣欐腐娴镐細澶у浣跨敤).zip"),
        ("gsc_management", source_root / "缁胯壊渚涘簲閾綷涓婂競鍏徃缁胯壊渚涘簲閾剧鐞嗘寚鏍囪〃101839030(浠呬緵鍖楀笀棣欐腐娴镐細澶у浣跨敤).zip"),
        ("finconst_sa", source_root / "缁忚惀鍥板" / "铻嶈祫绾︽潫鈥擲A鎸囨暟110018397(浠呬緵鍖楀笀棣欐腐娴镐細澶у浣跨敤).zip"),
        ("environment_cost", source_root / "纰充腑鍜孿涓婂競鍏徃鐜娌荤悊璐圭敤(骞?105349362(浠呬緵鍖楀笀棣欐腐娴镐細澶у浣跨敤).zip"),
        ("carbon_reduction", source_root / "纰充腑鍜孿涓婂競鍏徃纰冲噺鎺掓儏鍐?骞?213224456(浠呬緵鍖楀笀棣欐腐娴镐細澶у浣跨敤).zip"),
        ("fin_index", source_root / "缁忚惀鍥板" / "璐㈠姟鎸囨爣212423654(浠呬緵鍖楀笀棣欐腐娴镐細澶у浣跨敤).zip"),
        ("company_info", source_root / "鍏徃鍩烘湰淇℃伅" / "鍏徃鍩烘湰淇℃伅琛?70126286(浠呬緵鍖楀笀棣欐腐娴镐細澶у浣跨敤).zip"),
    ]
    for name, archive in items:
        if not archive.exists():
            print(f"WARNING: Missing source zip: {archive}")
            continue
        safe_extract_archive(archive, raw_dir / name)

    write_csv_rows(data_dir / "logs" / "raw_selected_file_manifest.csv", make_manifest(raw_dir), ["FullName", "Length", "LastWriteTime"])


def convert_xlsx_to_csv():
    args = parse_args(
        (("--MaxXlsxBytes", "--max-xlsx-bytes"), {"default": 10000000, "type": int}),
        (("--OnlyFolders", "--only-folders"), {"default": ""}),
    )
    data_dir = Path(args.ProjectDataDir)
    raw_dir = data_dir / "raw_selected"
    csv_dir = data_dir / "csv_intermediate"
    tmp_dir = data_dir / "logs" / "xlsx_xml_tmp"
    csv_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir.mkdir(parents=True, exist_ok=True)

    only_folders = [x for x in str(args.OnlyFolders).split(";") if x]
    env_only = os.environ.get("ONLY_FOLDERS", "").strip()
    if env_only:
        only_folders = [x for x in env_only.split(";") if x]
    max_bytes = int(os.environ.get("MAX_XLSX_BYTES", args.MaxXlsxBytes) or args.MaxXlsxBytes)

    for file in sorted(raw_dir.rglob("*.xlsx")):
        parent = file.parent.name
        if only_folders and parent not in only_folders:
            continue
        if file.stat().st_size > max_bytes:
            print(f"Skipping large file for Python bridge: {file}")
            continue
        out = csv_dir / f"{parent}.csv"
        print(f"Converting {file} -> {out}")
        convert_xlsx_to_csv_file(file, out, tmp_dir)

    write_csv_rows(data_dir / "logs" / "csv_intermediate_manifest.csv", make_manifest(csv_dir), ["FullName", "Length", "LastWriteTime"])


def build_panel_from_csv():
    args = parse_args((("--UseCommercialCredit", "--use-commercial-credit"), {"default": "false"}))
    data_dir = Path(args.ProjectDataDir)
    use_commercial_credit = bool_arg(args.UseCommercialCredit)
    csv_dir = data_dir / "csv_intermediate"
    clean_dir = data_dir / "cleaned"
    log_dir = data_dir / "logs"
    clean_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)
    panel = {}

    scf_path = csv_dir / "scf_digital_detail.csv"
    if scf_path.exists():
        for row in iter_csv_rows(scf_path):
            symbol = row.get("Symbol", "")
            year = get_year(row.get("EndDate"))
            if symbol == "" or year == "":
                continue
            key = key_of(symbol, year)
            dtype = str(row.get("SCFDigitalType", ""))
            dcode = re.sub(r"\.0$", "", str(row.get("SCFDigitalCode", "")))
            content = str(row.get("SCFDigitalContent", ""))
            codes = split_codes(dcode)
            is_ai = 1 if re.search(r"浜哄伐鏅鸿兘|AI", dtype) or re.search(r"浜哄伐鏅鸿兘|AI", content) or "1" in codes else 0
            is_big = 1 if re.search(r"澶ф暟鎹?", dtype) or re.search(r"澶ф暟鎹?", content) or "4" in codes else 0
            is_chain = 1 if re.search(r"鍖哄潡閾?", dtype) or re.search(r"鍖哄潡閾?", content) or "2" in codes else 0
            is_cloud = 1 if re.search(r"浜戣绠梶浜戞妧鏈?", dtype) or re.search(r"浜戣绠梶浜戞妧鏈?", content) or "3" in codes else 0
            is_digital = 1 if is_nonmissing(dtype) or is_nonmissing(dcode) or is_nonmissing(content) else 0
            add_field(panel, key, "firm_id", symbol)
            add_field(panel, key, "year", year)
            add_field(panel, key, "AI_SCF", max_value(first_nonempty(panel[key].get("AI_SCF"), 0), is_ai))
            add_field(panel, key, "BigData_SCF", max_value(first_nonempty(panel[key].get("BigData_SCF"), 0), is_big))
            add_field(panel, key, "Blockchain_SCF", max_value(first_nonempty(panel[key].get("Blockchain_SCF"), 0), is_chain))
            add_field(panel, key, "CloudComputing_SCF", max_value(first_nonempty(panel[key].get("CloudComputing_SCF"), 0), is_cloud))
            add_field(panel, key, "Digital_SCF", max_value(first_nonempty(panel[key].get("Digital_SCF"), 0), is_digital))

    simple_sources = [
        ("scf_business_stat.csv", [("SCF_keyword_total", "SCFKeyWordTotalNum"), ("SCF_keyword_ratio", "SCFKeyWordTotalFreqRatio")]),
        ("gsc_wordfreq_stat.csv", [("GSC_word_freq_annual", "AnnRprtTtlWrdFrqncy"), ("GSC_sentence_freq_annual", "AnnRprtTtlSntnncFrqncy")]),
        ("carbon_wordfreq_stat.csv", [("Carbon_word_freq_annual", "ARCITtlWrdFrqncy"), ("Carbon_sentence_freq_annual", "ARCITtlSntnncFrqncy")]),
    ]
    for file_name, mappings in simple_sources:
        path = csv_dir / file_name
        if not path.exists():
            continue
        for row in iter_csv_rows(path):
            symbol = row.get("Symbol", "")
            year = get_year(row.get("EndDate"))
            if symbol == "" or year == "":
                continue
            key = key_of(symbol, year)
            add_field(panel, key, "firm_id", symbol)
            add_field(panel, key, "year", year)
            for out_name, source_name in mappings:
                add_field(panel, key, out_name, to_num(row.get(source_name)))

    mgmt_path = csv_dir / "gsc_management.csv"
    if mgmt_path.exists():
        vars_ = ["IsGSCManStr", "IsGSCManOrg", "IsImpGreSupMan", "IsGreenProduction", "IsGreenProduct", "IsGreenInfoDis", "IsPublishCSRReport", "IsGreenOutput"]
        for row in iter_csv_rows(mgmt_path):
            symbol = row.get("Symbol", "")
            year = get_year(row.get("EndDate"))
            if symbol == "" or year == "":
                continue
            key = key_of(symbol, year)
            score = sum(to_num(row.get(v)) or 0 for v in vars_)
            add_field(panel, key, "firm_id", symbol)
            add_field(panel, key, "year", year)
            add_field(panel, key, "GSC_action_score", score)
            for field in ["FundUtilizeRate", "InventoryUtilizeRate", "AssetUtilizeRate"]:
                add_field(panel, key, field, to_num(row.get(field)))

    env_path = csv_dir / "environment_cost.csv"
    if env_path.exists():
        for row in iter_csv_rows(env_path):
            symbol = row.get("Symbol", "")
            year = get_year(row.get("EndDate"))
            if symbol == "" or year == "":
                continue
            key = key_of(symbol, year)
            add_field(panel, key, "firm_id", symbol)
            add_field(panel, key, "year", year)
            old = to_num(first_nonempty(panel[key].get("Env_treat_expense"), 0)) or 0
            new = to_num(row.get("Amount"))
            if new is not None:
                add_field(panel, key, "Env_treat_expense", old + new)

    reduction_path = csv_dir / "carbon_reduction.csv"
    if reduction_path.exists():
        for row in iter_csv_rows(reduction_path):
            symbol = row.get("Symbol", "")
            year = get_year(row.get("EndDate"))
            if symbol == "" or year == "":
                continue
            key = key_of(symbol, year)
            add_field(panel, key, "firm_id", symbol)
            add_field(panel, key, "year", year)
            add_field(panel, key, "Carbon_reduction", first_nonempty(to_num(row.get("CEmissRed")), to_num(row.get("CO2EmissRed"))))

    sa_path = csv_dir / "finconst_sa.csv"
    if sa_path.exists():
        for row in iter_csv_rows(sa_path):
            symbol = row.get("Symbol", "")
            year = get_year(row.get("Enddate")) or get_year(row.get("EndDate"))
            if symbol == "" or year == "":
                continue
            key = key_of(symbol, year)
            add_field(panel, key, "firm_id", symbol)
            add_field(panel, key, "year", year)
            for field in ["SA", "STPT", "IsSuspend", "BusinessYear"]:
                add_field(panel, key, field, to_num(row.get(field)))

    conc_path = csv_dir / "sc_concentration.csv"
    if conc_path.exists():
        for row in iter_csv_rows(conc_path):
            symbol = row.get("Symbol", "")
            year = get_year(row.get("EndDate"))
            if symbol == "" or year == "":
                continue
            key = key_of(symbol, year)
            scc = to_num(row.get("SupplyChainConcentration"))
            add_field(panel, key, "firm_id", symbol)
            add_field(panel, key, "year", year)
            add_field(panel, key, "SupplyChainConcentration", scc)
            if scc is not None:
                add_field(panel, key, "Transparency_proxy", -1 * scc)
            add_field(panel, key, "CustomerConcentration", to_num(row.get("CustomerConcentration")))
            add_field(panel, key, "PurchaseConcentration", to_num(row.get("PurchaseConcentration")))

    credit_path = csv_dir / "commercial_credit.csv"
    if use_commercial_credit and credit_path.exists():
        for row in iter_csv_rows(credit_path):
            symbol = row.get("Symbol", "")
            year = get_year(row.get("EndDate"))
            if symbol == "" or year == "":
                continue
            key = key_of(symbol, year)
            add_field(panel, key, "firm_id", symbol)
            add_field(panel, key, "year", year)
            for field in ["ProvidedTradeCredit", "ObtainedTradeCredit", "OverallBargainingPower", "IndustryCompetition1", "IndustryCompetition2"]:
                add_field(panel, key, field, to_num(row.get(field)))

    fin_path = csv_dir / "fin_index.csv"
    if fin_path.exists():
        for row in iter_csv_rows(fin_path):
            symbol = row.get("Symbol", "")
            year = get_year(row.get("EndDate"))
            if symbol == "" or year == "":
                continue
            if row.get("StateType", "") not in {"", "A"}:
                continue
            key = key_of(symbol, year)
            add_field(panel, key, "firm_id", symbol)
            add_field(panel, key, "year", year)
            for field in ["ShortName", "IndustryCode", "IndustryName"]:
                add_field(panel, key, field, row.get(field, ""))
            for field in ["TotalAssets", "TotalLiabilities", "OperatingRevenue", "OperatingNetCashFlow", "ROA", "AssetLiabilityRatio", "TangibleAssetRatio", "CurrentRatio", "OperatingRevenueGrowth", "BankLoanRatio"]:
                add_field(panel, key, field, to_num(row.get(field)))

    for key, row in panel.items():
        gsc_talk = max(to_num(first_nonempty(row.get("GSC_word_freq_annual"), 0)) or 0, 0)
        carbon_talk = max(to_num(first_nonempty(row.get("Carbon_word_freq_annual"), 0)) or 0, 0)
        action_score = to_num(first_nonempty(row.get("GSC_action_score"), 0)) or 0
        env_expense = max(to_num(first_nonempty(row.get("Env_treat_expense"), 0)) or 0, 0)
        carbon_reduction = max(to_num(first_nonempty(row.get("Carbon_reduction"), 0)) or 0, 0)
        green_talk = gsc_talk + carbon_talk
        green_action = action_score + (env_expense / 1_000_000) + (carbon_reduction / 1_000)
        row["GreenTalk_raw"] = green_talk
        row["GreenAction_raw"] = green_action
        row["Greenwashing_raw"] = green_talk - green_action

    cols = [
        "firm_id", "year", "ShortName", "IndustryCode", "IndustryName",
        "AI_SCF", "Digital_SCF", "BigData_SCF", "Blockchain_SCF", "CloudComputing_SCF",
        "SCF_keyword_total", "SCF_keyword_ratio",
        "GSC_word_freq_annual", "GSC_sentence_freq_annual", "Carbon_word_freq_annual", "Carbon_sentence_freq_annual",
        "GreenTalk_raw", "GSC_action_score", "Env_treat_expense", "Carbon_reduction", "GreenAction_raw", "Greenwashing_raw",
        "SA", "Transparency_proxy", "SupplyChainConcentration", "CustomerConcentration", "PurchaseConcentration",
        "ProvidedTradeCredit", "ObtainedTradeCredit", "OverallBargainingPower",
        "TotalAssets", "TotalLiabilities", "OperatingRevenue", "OperatingNetCashFlow", "ROA", "AssetLiabilityRatio",
        "TangibleAssetRatio", "CurrentRatio", "OperatingRevenueGrowth", "BankLoanRatio",
        "STPT", "IsSuspend", "BusinessYear", "IndustryCompetition1", "IndustryCompetition2",
    ]
    panel_path = clean_dir / "ai_scf_greenwashing_panel_raw.csv"
    write_csv_rows(panel_path, (panel[k] for k in sorted(panel)), cols)
    write_lines(log_dir / "build_panel_from_csv_log.txt", [
        f"Created: {now_stamp()}",
        f"Panel rows: {len(panel)}",
        f"Output: {panel_path}",
        "Note: Greenwashing_raw is provisional. The final standardized Greenwashing variable is built by Python/R when that runtime is available.",
    ])


def finalize_core_panel():
    args = parse_args()
    data_dir = Path(args.ProjectDataDir)
    clean_dir = data_dir / "cleaned"
    in_path = clean_dir / "ai_scf_greenwashing_panel_raw.csv"
    out_path = clean_dir / "ai_scf_greenwashing_panel_v0.csv"
    log_path = data_dir / "logs" / "finalize_core_panel_log.txt"
    flag_cols = ["AI_SCF", "Digital_SCF", "BigData_SCF", "Blockchain_SCF", "CloudComputing_SCF"]
    rows = read_csv_rows(in_path)
    for row in rows:
        for col in flag_cols:
            if not is_nonmissing(row.get(col)):
                row[col] = "0"
    write_csv_rows(out_path, rows, rows[0].keys() if rows else [])
    stats = {
        "rows": len(rows),
        "ai": sum(1 for r in rows if r.get("AI_SCF") == "1"),
        "digital": sum(1 for r in rows if r.get("Digital_SCF") == "1"),
        "green": sum(1 for r in rows if is_nonmissing(r.get("GreenTalk_raw"))),
        "sa": sum(1 for r in rows if is_nonmissing(r.get("SA"))),
        "trans": sum(1 for r in rows if is_nonmissing(r.get("SupplyChainConcentration"))),
    }
    write_lines(log_path, [
        f"Created: {now_stamp()}",
        f"Input: {in_path}",
        f"Output: {out_path}",
        f"Rows: {stats['rows']}",
        f"AI_SCF rows: {stats['ai']}",
        f"Digital_SCF rows: {stats['digital']}",
        f"GreenTalk_raw nonmissing rows: {stats['green']}",
        f"SA nonmissing rows: {stats['sa']}",
        f"SupplyChainConcentration nonmissing rows: {stats['trans']}",
        "Note: AI/Digital technology flags are filled to 0 where no SCF digital record is present.",
        "Note: Greenwashing_raw is provisional. Final standardized Greenwashing is built in Python.",
    ])


def standardize_greenwashing():
    args = parse_args()
    data_dir = Path(args.ProjectDataDir)
    clean_dir = data_dir / "cleaned"
    in_path = clean_dir / "ai_scf_greenwashing_panel_v0.csv"
    out_path = clean_dir / "ai_scf_greenwashing_panel_v1.csv"
    log_path = data_dir / "logs" / "standardize_greenwashing_log.txt"
    rows = read_csv_rows(in_path)
    grouped = {}
    for row in rows:
        year = str(row.get("year", ""))
        if not re.fullmatch(r"\d{4}", year):
            continue
        talk = to_num(row.get("GreenTalk_raw")) or 0
        action = to_num(row.get("GreenAction_raw")) or 0
        grouped.setdefault(year, {"talk": [], "action": []})
        grouped[year]["talk"].append(talk)
        grouped[year]["action"].append(action)

    stats = {}
    for year, values in grouped.items():
        talk = values["talk"]
        action = values["action"]
        mt = sum(talk) / len(talk)
        ma = sum(action) / len(action)
        vt = max(sum(x * x for x in talk) / len(talk) - mt * mt, 0)
        va = max(sum(x * x for x in action) / len(action) - ma * ma, 0)
        stats[year] = {"mt": mt, "ma": ma, "sdt": sqrt_value(vt), "sda": sqrt_value(va)}

    for row in rows:
        year = str(row.get("year", ""))
        talk = to_num(row.get("GreenTalk_raw")) or 0
        action = to_num(row.get("GreenAction_raw")) or 0
        st = stats.get(year, {})
        tz = (talk - st["mt"]) / st["sdt"] if st.get("sdt") else 0
        az = (action - st["ma"]) / st["sda"] if st.get("sda") else 0
        row["GreenTalk_z"] = tz
        row["GreenAction_z"] = az
        row["Greenwashing"] = tz - az
    fieldnames = list(rows[0].keys()) if rows else []
    write_csv_rows(out_path, rows, fieldnames)
    write_lines(log_path, [
        f"Created: {now_stamp()}",
        f"Input: {in_path}",
        f"Output: {out_path}",
        f"Rows: {len(rows)}",
        f"Greenwashing nonmissing rows: {sum(1 for r in rows if is_nonmissing(r.get('Greenwashing')))}",
        "Construction: Greenwashing = yearly_z(GreenTalk_raw) - yearly_z(GreenAction_raw).",
        "GreenTalk_raw = GSC_word_freq_annual + Carbon_word_freq_annual.",
        "GreenAction_raw = GSC_action_score + Env_treat_expense/1,000,000 + Carbon_reduction/1,000.",
        "Note: This is the Python standardized panel.",
    ])


def merge_fin_controls():
    args = parse_args()
    data_dir = Path(args.ProjectDataDir)
    clean_dir = data_dir / "cleaned"
    csv_dir = data_dir / "csv_intermediate"
    in_panel = clean_dir / "ai_scf_greenwashing_panel_v1.csv"
    fin_path = csv_dir / "fin_index.csv"
    out_panel = clean_dir / "ai_scf_greenwashing_panel_v2_controls.csv"
    log_path = data_dir / "logs" / "merge_fin_controls_log.txt"
    rows = read_csv_rows(in_panel)
    panel = {key_of(r.get("firm_id"), r.get("year")): r for r in rows}
    matched = 0
    fin_rows = 0
    for fin in iter_csv_rows(fin_path):
        fin_rows += 1
        if fin.get("StateType", "") not in {"", "A"}:
            continue
        symbol = str(fin.get("Symbol", ""))
        year = get_year(fin.get("EndDate"))
        row = panel.get(key_of(symbol, year))
        if symbol == "" or year == "" or row is None:
            continue
        for field in ["ShortName", "IndustryCode", "IndustryName", "TotalAssets", "TotalLiabilities", "OperatingRevenue", "OperatingNetCashFlow", "ROA", "AssetLiabilityRatio", "TangibleAssetRatio", "CurrentRatio", "OperatingRevenueGrowth", "BankLoanRatio"]:
            row[field] = fin.get(field, "")
        matched += 1
    write_csv_rows(out_panel, rows, rows[0].keys() if rows else [])
    write_lines(log_path, [
        f"Created: {now_stamp()}",
        f"Input panel: {in_panel}",
        f"Finance source: {fin_path}",
        f"Output panel: {out_panel}",
        f"Panel rows: {len(rows)}",
        f"Finance rows scanned: {fin_rows}",
        f"Matched finance rows: {matched}",
        f"TotalAssets nonmissing rows: {sum(1 for r in rows if is_nonmissing(r.get('TotalAssets')))}",
        f"ROA nonmissing rows: {sum(1 for r in rows if is_nonmissing(r.get('ROA')))}",
        "Note: Only annual consolidated rows with StateType=A are used when StateType is present.",
    ])


def make_quality_summary():
    args = parse_args()
    data_dir = Path(args.ProjectDataDir)
    panel_path = data_dir / "cleaned" / "ai_scf_greenwashing_panel_v2_controls.csv"
    out_path = data_dir / "logs" / "quality_summary_by_year.csv"
    stats = OrderedDict()
    for row in iter_csv_rows(panel_path):
        year = str(row.get("year", ""))
        if not re.fullmatch(r"\d{4}", year):
            continue
        s = stats.setdefault(year, OrderedDict(year=year, rows=0, ai_scf_rows=0, digital_scf_rows=0, greenwashing_rows=0, sa_rows=0, total_assets_rows=0, transparency_rows=0, main_sample_rows=0))
        s["rows"] += 1
        if row.get("AI_SCF") == "1":
            s["ai_scf_rows"] += 1
        if row.get("Digital_SCF") == "1":
            s["digital_scf_rows"] += 1
        if is_nonmissing(row.get("Greenwashing")):
            s["greenwashing_rows"] += 1
        if is_nonmissing(row.get("SA")):
            s["sa_rows"] += 1
        if is_nonmissing(row.get("TotalAssets")):
            s["total_assets_rows"] += 1
        if is_nonmissing(row.get("SupplyChainConcentration")):
            s["transparency_rows"] += 1
        if is_nonmissing(row.get("Greenwashing")) and is_nonmissing(row.get("SA")) and is_nonmissing(row.get("TotalAssets")):
            s["main_sample_rows"] += 1
    fields = ["year", "rows", "ai_scf_rows", "digital_scf_rows", "greenwashing_rows", "sa_rows", "total_assets_rows", "transparency_rows", "main_sample_rows"]
    write_csv_rows(out_path, [stats[y] for y in sorted(stats)], fields)


def build_log_greenwashing():
    args = parse_args()
    data_dir = Path(args.ProjectDataDir)
    clean_dir = data_dir / "cleaned"
    in_path = clean_dir / "ai_scf_greenwashing_panel_v2_controls.csv"
    out_path = clean_dir / "ai_scf_greenwashing_panel_v3_loggw.csv"
    log_path = data_dir / "logs" / "build_log_greenwashing_log.txt"
    rows = read_csv_rows(in_path)

    def measures(row):
        gsc = max(to_num(row.get("GSC_word_freq_annual")) or 0, 0)
        carbon = max(to_num(row.get("Carbon_word_freq_annual")) or 0, 0)
        action = max(to_num(row.get("GSC_action_score")) or 0, 0)
        env = max(to_num(row.get("Env_treat_expense")) or 0, 0)
        reduction = max(to_num(row.get("Carbon_reduction")) or 0, 0)
        return math.log1p(gsc + carbon), action + math.log1p(env) + math.log1p(reduction)

    grouped = {}
    for row in rows:
        year = str(row.get("year", ""))
        if not re.fullmatch(r"\d{4}", year):
            continue
        talk, action = measures(row)
        grouped.setdefault(year, {"talk": [], "action": []})
        grouped[year]["talk"].append(talk)
        grouped[year]["action"].append(action)
    stats = {}
    for year, values in grouped.items():
        talk = values["talk"]
        action = values["action"]
        mt = sum(talk) / len(talk)
        ma = sum(action) / len(action)
        vt = max(sum(x * x for x in talk) / len(talk) - mt * mt, 0)
        va = max(sum(x * x for x in action) / len(action) - ma * ma, 0)
        stats[year] = {"mt": mt, "ma": ma, "sdt": sqrt_value(vt), "sda": sqrt_value(va)}
    for row in rows:
        year = str(row.get("year", ""))
        talk, action = measures(row)
        st = stats.get(year, {})
        talk_z = (talk - st["mt"]) / st["sdt"] if st.get("sdt") else 0
        action_z = (action - st["ma"]) / st["sda"] if st.get("sda") else 0
        row["GreenTalk_log"] = talk
        row["GreenAction_log"] = action
        row["GreenTalk_log_z"] = talk_z
        row["GreenAction_log_z"] = action_z
        row["Greenwashing_log"] = talk_z - action_z
    write_csv_rows(out_path, rows, rows[0].keys() if rows else [])
    write_lines(log_path, [
        f"Created: {now_stamp()}",
        f"Input: {in_path}",
        f"Output: {out_path}",
        f"Rows: {len(rows)}",
        f"Greenwashing_log nonmissing rows: {sum(1 for r in rows if is_nonmissing(r.get('Greenwashing_log')))}",
        "Construction: Greenwashing_log = yearly_z(GreenTalk_log) - yearly_z(GreenAction_log).",
        "GreenTalk_log = ln(1 + GSC_word_freq_annual + Carbon_word_freq_annual).",
        "GreenAction_log = GSC_action_score + ln(1 + Env_treat_expense) + ln(1 + Carbon_reduction).",
        "Source data directory was not modified.",
    ])


def add_derived_fields(row):
    ta = to_num(row.get("TotalAssets"))
    row["ln_TotalAssets"] = math.log(ta) if ta is not None and ta > 0 else ""
    cash = to_num(row.get("OperatingNetCashFlow"))
    row["CashFlowToAssets"] = cash / ta if cash is not None and ta not in (None, 0) else ""
    return row


def make_regression_panels():
    args = parse_args()
    data_dir = Path(args.ProjectDataDir)
    clean_dir = data_dir / "cleaned"
    log_dir = data_dir / "logs"
    in_path = clean_dir / "ai_scf_greenwashing_panel_v3_loggw.csv"
    baseline_path = clean_dir / "regression_panel_baseline_2016_2024_winsor.csv"
    trans_path = clean_dir / "regression_panel_transparency_2016_2024_winsor.csv"
    log_path = log_dir / "make_regression_panels_log.txt"
    rows = []
    source_rows = drop_year = drop_st = drop_suspend = drop_financial = drop_assets = drop_core = 0
    for row in iter_csv_rows(in_path):
        source_rows += 1
        year = to_num(row.get("year"))
        if year is None or year < 2016 or year > 2024:
            drop_year += 1
            continue
        if row.get("STPT") in {"1", "1.0"}:
            drop_st += 1
            continue
        if row.get("IsSuspend") in {"1", "1.0"}:
            drop_suspend += 1
            continue
        if is_financial_industry(row.get("IndustryCode"), row.get("IndustryName")):
            drop_financial += 1
            continue
        ta = to_num(row.get("TotalAssets"))
        if ta is None or ta <= 0:
            drop_assets += 1
            continue
        if not is_nonmissing(row.get("Greenwashing_log")) or not is_nonmissing(row.get("SA")):
            drop_core += 1
            continue
        rows.append(add_derived_fields(OrderedDict(row)))
    winsor_vars = ["Greenwashing_log", "GreenTalk_log", "GreenAction_log", "SA", "ln_TotalAssets", "ROA", "AssetLiabilityRatio", "CurrentRatio", "OperatingRevenueGrowth", "BankLoanRatio", "CashFlowToAssets", "SupplyChainConcentration", "Transparency_proxy"]
    cuts = {v: cutoff([to_num(r.get(v)) for r in rows]) for v in winsor_vars}
    for row in rows:
        for v in winsor_vars:
            row[f"{v}_w"] = winsor(row.get(v), cuts.get(v))
    fieldnames = list(rows[0].keys()) if rows else []
    write_csv_rows(baseline_path, rows, fieldnames)
    trans_rows = [r for r in rows if is_nonmissing(r.get("SupplyChainConcentration"))]
    write_csv_rows(trans_path, trans_rows, fieldnames)
    firm_base = {r.get("firm_id") for r in rows}
    firm_trans = {r.get("firm_id") for r in trans_rows}
    write_lines(log_path, [
        f"Created: {now_stamp()}",
        f"Input: {in_path}",
        f"Baseline output: {baseline_path}",
        f"Transparency output: {trans_path}",
        f"Source rows: {source_rows}",
        f"Dropped outside 2016-2024: {drop_year}",
        f"Dropped ST/*ST/PT: {drop_st}",
        f"Dropped suspended listing: {drop_suspend}",
        f"Dropped financial industry: {drop_financial}",
        f"Dropped missing/nonpositive TotalAssets: {drop_assets}",
        f"Dropped missing core variables Greenwashing_log or SA: {drop_core}",
        f"Baseline rows: {len(rows)}",
        f"Baseline firms: {len(firm_base)}",
        f"Transparency rows: {len(trans_rows)}",
        f"Transparency firms: {len(firm_trans)}",
        "Winsorization: 1% and 99% within the cleaned 2016-2024 baseline sample.",
        f"Winsorized variables: {', '.join(winsor_vars)}",
        "Source data directory was not modified.",
    ])


def make_regression_panels_fast():
    args = parse_args()
    data_dir = Path(args.ProjectDataDir)
    clean_dir = data_dir / "cleaned"
    log_dir = data_dir / "logs"
    in_path = clean_dir / "ai_scf_greenwashing_panel_v3_loggw.csv"
    unwinsor_path = clean_dir / "regression_panel_baseline_2016_2024_unwinsor.csv"
    baseline_path = clean_dir / "regression_panel_baseline_2016_2024_winsor.csv"
    trans_path = clean_dir / "regression_panel_transparency_2016_2024_winsor.csv"
    log_path = log_dir / "make_regression_panels_fast_log.txt"
    selected = ["firm_id", "year", "ShortName", "IndustryCode", "IndustryName", "AI_SCF", "Digital_SCF", "BigData_SCF", "Blockchain_SCF", "CloudComputing_SCF", "Greenwashing_log", "GreenTalk_log", "GreenAction_log", "SA", "SupplyChainConcentration", "Transparency_proxy", "TotalAssets", "ln_TotalAssets", "ROA", "AssetLiabilityRatio", "CurrentRatio", "OperatingRevenueGrowth", "BankLoanRatio", "OperatingNetCashFlow", "CashFlowToAssets", "STPT", "IsSuspend", "BusinessYear"]
    winsor_vars = ["Greenwashing_log", "GreenTalk_log", "GreenAction_log", "SA", "ln_TotalAssets", "ROA", "AssetLiabilityRatio", "CurrentRatio", "OperatingRevenueGrowth", "BankLoanRatio", "CashFlowToAssets", "SupplyChainConcentration", "Transparency_proxy"]
    kept = []
    source_rows = drop_year = drop_st = drop_suspend = drop_financial = drop_assets = drop_core = 0
    for row in iter_csv_rows(in_path):
        source_rows += 1
        year = to_num(row.get("year"))
        if year is None or year < 2016 or year > 2024:
            drop_year += 1
            continue
        if row.get("STPT") in {"1", "1.0"}:
            drop_st += 1
            continue
        if row.get("IsSuspend") in {"1", "1.0"}:
            drop_suspend += 1
            continue
        if is_financial_industry(row.get("IndustryCode"), row.get("IndustryName")):
            drop_financial += 1
            continue
        ta = to_num(row.get("TotalAssets"))
        if ta is None or ta <= 0:
            drop_assets += 1
            continue
        if not is_nonmissing(row.get("Greenwashing_log")) or not is_nonmissing(row.get("SA")):
            drop_core += 1
            continue
        out = OrderedDict((c, row.get(c, "")) for c in selected)
        out["ln_TotalAssets"] = math.log(ta)
        cash = to_num(row.get("OperatingNetCashFlow"))
        out["CashFlowToAssets"] = cash / ta if cash is not None and ta != 0 else ""
        kept.append(out)
    write_csv_rows(unwinsor_path, kept, selected)
    cut_map = {v: cutoff([to_num(r.get(v)) for r in kept]) for v in winsor_vars}
    final_header = selected + [f"{v}_w" for v in winsor_vars]
    base_rows = []
    trans_rows = []
    for row in kept:
        out = OrderedDict((c, row.get(c, "")) for c in selected)
        for v in winsor_vars:
            out[f"{v}_w"] = winsor(row.get(v), cut_map.get(v))
        base_rows.append(out)
        if is_nonmissing(row.get("SupplyChainConcentration")):
            trans_rows.append(out)
    write_csv_rows(baseline_path, base_rows, final_header)
    write_csv_rows(trans_path, trans_rows, final_header)
    cut_lines = [f"{v} p01={format_num(cut_map[v]['p01'])} p99={format_num(cut_map[v]['p99'])} n={cut_map[v]['n']}" for v in winsor_vars if cut_map.get(v)]
    write_lines(log_path, [
        f"Created: {now_stamp()}",
        f"Input: {in_path}",
        f"Unwinsor output: {unwinsor_path}",
        f"Baseline winsor output: {baseline_path}",
        f"Transparency winsor output: {trans_path}",
        f"Source rows: {source_rows}",
        f"Dropped outside 2016-2024: {drop_year}",
        f"Dropped ST/*ST/PT: {drop_st}",
        f"Dropped suspended listing: {drop_suspend}",
        f"Dropped financial industry: {drop_financial}",
        f"Dropped missing/nonpositive TotalAssets: {drop_assets}",
        f"Dropped missing core variables Greenwashing_log or SA: {drop_core}",
        f"Baseline rows: {len(base_rows)}",
        f"Baseline firms: {len({r.get('firm_id') for r in base_rows})}",
        f"Transparency rows: {len(trans_rows)}",
        f"Transparency firms: {len({r.get('firm_id') for r in trans_rows})}",
        "Winsorization: 1% and 99% within the cleaned 2016-2024 baseline sample.",
        f"Winsorized variables: {', '.join(winsor_vars)}",
        "",
        "Cutoffs:",
        cut_lines,
        "",
        "Source data directory was not modified.",
    ])


def winsorize_regression_panels_fast():
    args = parse_args()
    data_dir = Path(args.ProjectDataDir)
    clean_dir = data_dir / "cleaned"
    log_dir = data_dir / "logs"
    unwinsor_path = Path(os.environ.get("UNWINSOR_INPUT_PATH") or clean_dir / "regression_panel_baseline_2016_2024_unwinsor.csv")
    baseline_path = Path(os.environ.get("BASELINE_WINSOR_OUTPUT_PATH") or clean_dir / "regression_panel_baseline_2016_2024_winsor.csv")
    trans_path = Path(os.environ.get("TRANSPARENCY_WINSOR_OUTPUT_PATH") or clean_dir / "regression_panel_transparency_2016_2024_winsor.csv")
    log_path = Path(os.environ.get("WINSOR_LOG_PATH") or log_dir / "winsorize_regression_panels_fast_log.txt")
    rows = read_csv_rows(unwinsor_path)
    header = list(rows[0].keys()) if rows else []
    winsor_vars = ["Greenwashing_log", "GreenTalk_log", "GreenAction_log", "SA", "ln_TotalAssets", "ROA", "AssetLiabilityRatio", "CurrentRatio", "OperatingRevenueGrowth", "BankLoanRatio", "CashFlowToAssets", "SupplyChainConcentration", "Transparency_proxy"]
    cut_map = {v: cutoff([to_num(r.get(v)) for r in rows]) for v in winsor_vars if v in header}
    final_header = header + [f"{v}_w" for v in winsor_vars]
    base_rows = []
    trans_rows = []
    for row in rows:
        out = OrderedDict((c, row.get(c, "")) for c in header)
        for v in winsor_vars:
            out[f"{v}_w"] = winsor(row.get(v), cut_map.get(v))
        base_rows.append(out)
        if is_nonmissing(row.get("SupplyChainConcentration")):
            trans_rows.append(out)
    write_csv_rows(baseline_path, base_rows, final_header)
    write_csv_rows(trans_path, trans_rows, final_header)
    cut_lines = [f"{v} p01={format_num(cut_map[v]['p01'])} p99={format_num(cut_map[v]['p99'])} n={cut_map[v]['n']}" for v in winsor_vars if cut_map.get(v)]
    write_lines(log_path, [
        f"Created: {now_stamp()}",
        f"Input unwinsor panel: {unwinsor_path}",
        f"Baseline winsor output: {baseline_path}",
        f"Transparency winsor output: {trans_path}",
        f"Baseline rows: {len(base_rows)}",
        f"Baseline firms: {len({r.get('firm_id') for r in base_rows})}",
        f"Transparency rows: {len(trans_rows)}",
        f"Transparency firms: {len({r.get('firm_id') for r in trans_rows})}",
        "Winsorization: 1% and 99% within the cleaned 2016-2024 baseline sample.",
        f"Winsorized variables: {', '.join(winsor_vars)}",
        "",
        "Cutoffs:",
        cut_lines,
        "",
        "Source data directory was not modified.",
    ])


def filter_financial_firms():
    args = parse_args()
    data_dir = Path(args.ProjectDataDir)
    clean_dir = data_dir / "cleaned"
    log_dir = data_dir / "logs"
    source_panel = clean_dir / "ai_scf_greenwashing_panel_v3_loggw.csv"
    in_path = clean_dir / "regression_panel_baseline_2016_2024_unwinsor.csv"
    out_path = clean_dir / "regression_panel_baseline_2016_2024_unwinsor_nonfinancial.csv"
    log_path = log_dir / "filter_financial_firms_log.txt"
    financial = set()
    for row in iter_csv_rows(source_panel):
        fid = row.get("firm_id", "")
        if fid and is_financial_industry(row.get("IndustryCode"), row.get("IndustryName"), row.get("ShortName")):
            financial.add(fid)
    rows = read_csv_rows(in_path)
    kept = [r for r in rows if r.get("firm_id", "") not in financial]
    write_csv_rows(out_path, kept, rows[0].keys() if rows else [])
    write_lines(log_path, [
        f"Created: {now_stamp()}",
        f"Source panel for firm-level financial identification: {source_panel}",
        f"Input unwinsor panel: {in_path}",
        f"Output nonfinancial unwinsor panel: {out_path}",
        f"Financial firms identified: {len(financial)}",
        f"Input rows: {len(rows)}",
        f"Dropped financial-firm rows: {len(rows) - len(kept)}",
        f"Kept rows: {len(kept)}",
        f"Kept firms: {len({r.get('firm_id') for r in kept})}",
        "Rule: drop a firm if any row has IndustryCode starting with J, financial industry name, or financial short name.",
        "Source data directory was not modified.",
    ])


def extract_trade_credit_mechanism():
    args = parse_args()
    data_dir = Path(args.ProjectDataDir)
    raw_xlsx = data_dir / "raw_selected" / "commercial_credit" / "SCF_TradeCreditPower.xlsx"
    tmp_root = data_dir / "logs" / "xlsx_xml_tmp"
    out_path = data_dir / "csv_intermediate" / "commercial_credit_mechanism_annual.csv"
    log_path = data_dir / "logs" / "extract_trade_credit_mechanism_log.txt"
    tmp_root.mkdir(parents=True, exist_ok=True)
    sheet = None
    existing = sorted([p for p in tmp_root.iterdir() if p.is_dir() and re.search("SCF_TradeCreditPower", p.name)], key=lambda p: p.stat().st_mtime, reverse=True) if tmp_root.exists() else []
    for folder in existing:
        candidate = folder / "xl" / "worksheets" / "sheet1.xml"
        if candidate.exists():
            sheet = candidate
            break
    if sheet is None:
        work = tmp_root / f"SCF_TradeCreditPower_mechanism_{compact_stamp()}"
        work.mkdir(parents=True, exist_ok=True)
        safe_extract_archive(raw_xlsx, work)
        sheet = work / "xl" / "worksheets" / "sheet1.xml"
    header = ["firm_id", "year", "ShortName", "IndustryCode", "IndustryName", "IndustryCompetition1", "IndustryCompetition2", "ProvidedTradeCredit", "ObtainedTradeCredit", "OverallBargainingPower", "SupplierPower2", "CustomerPower2"]
    rows = []
    row_num = 0
    kept = 0
    for cells in iter_xlsx_sheet_rows(sheet):
        row_num += 1
        if row_num <= 3:
            continue
        if len(cells) < 25:
            continue
        symbol = cells[1] if len(cells) > 1 else ""
        short_name = cells[2] if len(cells) > 2 else ""
        end_date = cells[3] if len(cells) > 3 else ""
        state_type = cells[4] if len(cells) > 4 else ""
        industry_code = cells[5] if len(cells) > 5 else ""
        industry_name = cells[6] if len(cells) > 6 else ""
        if symbol == "" or not re.search(r"-12-31", end_date) or state_type not in {"1", "1.0"}:
            continue
        values = [
            symbol, get_year(end_date), short_name, industry_code, industry_name,
            cells[14], cells[15], cells[17], cells[18], cells[22], cells[23], cells[24],
        ]
        rows.append(OrderedDict(zip(header, values)))
        kept += 1
    write_csv_rows(out_path, rows, header)
    write_lines(log_path, [
        f"Created: {now_stamp()}",
        f"Input xlsx: {raw_xlsx}",
        f"Worksheet xml: {sheet}",
        f"Output: {out_path}",
        f"Rows scanned including header/unit rows: {row_num}",
        f"Annual consolidated rows kept: {kept}",
        f"Fields kept: {', '.join(header)}",
        "Source data directory was not modified.",
    ])


def merge_trade_credit_mechanism():
    args = parse_args()
    data_dir = Path(args.ProjectDataDir)
    clean_dir = data_dir / "cleaned"
    csv_dir = data_dir / "csv_intermediate"
    log_dir = data_dir / "logs"
    credit_path = csv_dir / "commercial_credit_mechanism_annual.csv"
    baseline_in = clean_dir / "regression_panel_baseline_2016_2024_nonfinancial_winsor.csv"
    trans_in = clean_dir / "regression_panel_transparency_2016_2024_nonfinancial_winsor.csv"
    baseline_out = clean_dir / "regression_panel_baseline_2016_2024_nonfinancial_winsor_credit.csv"
    trans_out = clean_dir / "regression_panel_transparency_2016_2024_nonfinancial_winsor_credit.csv"
    log_path = log_dir / "merge_trade_credit_mechanism_log.txt"
    credit = {key_of(r.get("firm_id"), r.get("year")): r for r in iter_csv_rows(credit_path)}

    def build(input_path, output_path, label):
        in_rows = read_csv_rows(input_path)
        provided_ratio, obtained_ratio, net_ratio = [], [], []
        matched = 0
        for row in in_rows:
            c = credit.get(key_of(row.get("firm_id"), row.get("year")))
            if c is None:
                continue
            ta = to_num(row.get("TotalAssets"))
            provided = to_num(c.get("ProvidedTradeCredit"))
            obtained = to_num(c.get("ObtainedTradeCredit"))
            if ta is None or ta == 0:
                continue
            if provided is not None:
                provided_ratio.append(provided / ta)
            if obtained is not None:
                obtained_ratio.append(obtained / ta)
            if provided is not None and obtained is not None:
                net_ratio.append((obtained - provided) / ta)
            matched += 1
        cuts = {"p": cutoff(provided_ratio), "o": cutoff(obtained_ratio), "n": cutoff(net_ratio)}
        out_rows = []
        matched2 = 0
        for row in in_rows:
            out = OrderedDict(row)
            c = credit.get(key_of(row.get("firm_id"), row.get("year")))
            ta = to_num(row.get("TotalAssets"))
            fields = ["ProvidedTradeCredit", "ObtainedTradeCredit", "OverallBargainingPower", "SupplierPower2", "CustomerPower2", "IndustryCompetition1", "IndustryCompetition2"]
            for f in fields:
                out[f] = ""
            provided_to_assets = obtained_to_assets = net_to_assets = ""
            if c is not None:
                matched2 += 1
                for f in fields:
                    out[f] = c.get(f, "")
                p = to_num(out["ProvidedTradeCredit"])
                o = to_num(out["ObtainedTradeCredit"])
                if ta is not None and ta != 0:
                    if p is not None:
                        provided_to_assets = p / ta
                    if o is not None:
                        obtained_to_assets = o / ta
                    if p is not None and o is not None:
                        net_to_assets = (o - p) / ta
            out["ProvidedTradeCredit_to_assets"] = provided_to_assets
            out["ObtainedTradeCredit_to_assets"] = obtained_to_assets
            out["NetTradeCredit_to_assets"] = net_to_assets
            out["ProvidedTradeCredit_to_assets_w"] = winsor(provided_to_assets, cuts["p"])
            out["ObtainedTradeCredit_to_assets_w"] = winsor(obtained_to_assets, cuts["o"])
            out["NetTradeCredit_to_assets_w"] = winsor(net_to_assets, cuts["n"])
            out_rows.append(out)
        write_csv_rows(output_path, out_rows, out_rows[0].keys() if out_rows else [])

        def cut_line(cut_, var):
            return f"{label} {var} p01={format_num(cut_['p01']) if cut_ else ''} p99={format_num(cut_['p99']) if cut_ else ''} n={cut_['n'] if cut_ else ''}"

        return [
            f"{label} input rows: {len(in_rows)}",
            f"{label} matched first pass rows: {matched}",
            f"{label} matched output rows: {matched2}",
            f"{label} output: {output_path}",
            cut_line(cuts["p"], "ProvidedTradeCredit_to_assets"),
            cut_line(cuts["o"], "ObtainedTradeCredit_to_assets"),
            cut_line(cuts["n"], "NetTradeCredit_to_assets"),
        ]

    baseline_summary = build(baseline_in, baseline_out, "Baseline")
    trans_summary = build(trans_in, trans_out, "Transparency")
    write_lines(log_path, [
        f"Created: {now_stamp()}",
        f"Commercial credit source: {credit_path}",
        f"Commercial credit firm-year rows loaded: {len(credit)}",
        "",
        baseline_summary,
        "",
        trans_summary,
        "",
        "Source data directory was not modified.",
    ])


def make_transparency_credit_panel():
    args = parse_args()
    data_dir = Path(args.ProjectDataDir)
    clean_dir = data_dir / "cleaned"
    log_dir = data_dir / "logs"
    in_path = clean_dir / "regression_panel_baseline_2016_2024_nonfinancial_winsor_credit.csv"
    out_path = clean_dir / "regression_panel_transparency_2016_2024_nonfinancial_winsor_credit.csv"
    log_path = log_dir / "make_transparency_credit_panel_log.txt"
    rows = read_csv_rows(in_path)
    kept = [r for r in rows if is_nonmissing(r.get("SupplyChainConcentration"))]
    write_csv_rows(out_path, kept, rows[0].keys() if rows else [])
    write_lines(log_path, [
        f"Created: {now_stamp()}",
        f"Input baseline credit panel: {in_path}",
        f"Output transparency credit panel: {out_path}",
        f"Input rows: {len(rows)}",
        f"Kept rows with SupplyChainConcentration nonmissing: {len(kept)}",
        f"Kept firms: {len({r.get('firm_id') for r in kept})}",
        "Source data directory was not modified.",
    ])
