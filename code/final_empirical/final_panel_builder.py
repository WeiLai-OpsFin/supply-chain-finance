import csv
import math
import re
from collections import OrderedDict
from datetime import datetime
from pathlib import Path


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def now_stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def resolve_project_file(root: Path, file_name: str) -> Path:
    hits = sorted(p for p in root.rglob(file_name) if p.is_file())
    if not hits:
        raise FileNotFoundError(f"Required file not found under project root: {file_name}")
    return hits[0]


def ensure_parent(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)


def read_csv_rows(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return [OrderedDict(row) for row in csv.DictReader(f)]


def iter_csv_rows(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def csv_value(value):
    if value is None:
        return ""
    if isinstance(value, float):
        if math.isnan(value):
            return ""
        return format_num(value)
    return value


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


def write_lines(path: Path, lines):
    ensure_parent(path)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for line in flatten(lines):
            f.write(str(line))
            f.write("\n")


def append_lines(path: Path, lines):
    ensure_parent(path)
    with path.open("a", encoding="utf-8", newline="\n") as f:
        for line in flatten(lines):
            f.write(str(line))
            f.write("\n")


def flatten(items):
    for item in items:
        if item is None:
            continue
        if isinstance(item, (list, tuple)):
            yield from flatten(item)
        else:
            yield item


class Logger:
    def __init__(self, path: Path):
        self.path = path
        if path.exists():
            append_lines(path, ["", "===== New run ====="])

    def write(self, message: str):
        line = f"{now_stamp()} {message}"
        append_lines(self.path, [line])
        print(line)


def to_double(value):
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def to_int(value):
    x = to_double(value)
    return None if x is None else int(x)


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


def abs_val(value):
    x = float(value)
    return -x if x < 0 else x


def ln_positive(value):
    x = to_double(value)
    if x is None or x <= 0:
        return None
    ln2 = 0.6931471805599453
    k = 0
    while x > 1.5:
        x /= 2.0
        k += 1
    while x < 0.75:
        x *= 2.0
        k -= 1
    z = (x - 1.0) / (x + 1.0)
    z2 = z * z
    term = z
    total = 0.0
    n = 1
    while n <= 99:
        total += term / n
        term *= z2
        n += 2
    return (2.0 * total) + (k * ln2)


def ln1p(value):
    x = to_double(value)
    if x is None or x < -1:
        return ""
    return format_num(ln_positive(1.0 + x))


def key_of(firm, year):
    return f"{firm}|{year}"


def percentile_floor(values, p):
    vals = sorted(v for v in values if v is not None)
    if not vals:
        return None
    raw_idx = (len(vals) - 1) * p
    idx = 0
    while idx + 1 <= raw_idx:
        idx += 1
    idx = max(0, min(idx, len(vals) - 1))
    return float(vals[idx])


def add_to_agg(agg, name, value):
    v = to_double(value)
    if v is None:
        return
    agg[name] = float(agg.get(name, 0.0)) + v


def get_code_list(value):
    if value is None:
        return []
    s = str(value).strip()
    if not s:
        return []
    return [x for x in re.split(r"[;,，；、\s锛岋紱銆乗閿涘被鈧箺]+", s) if x]


def unique_preserve(values):
    seen = set()
    out = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        out.append(value)
    return out


def row_get(row, name):
    return "" if row is None else row.get(name, "")


def extra_set(extras, key, name, value):
    extras.setdefault(key, {})[name] = value


def extra_get(extras, key, name):
    return extras.get(key, {}).get(name, "")


def var_get(row_map, extras, key, name):
    value = extra_get(extras, key, name)
    if value != "":
        return value
    if key in row_map:
        return row_map[key].get(name, "")
    return ""


def load_inputs(root: Path, logger: Logger, filter_maps_to_base: bool):
    base_path = resolve_project_file(root, "regression_panel_baseline_2016_2024_nonfinancial_winsor_credit.csv")
    v3_path = resolve_project_file(root, "ai_scf_greenwashing_panel_v3_loggw.csv")
    business_path = resolve_project_file(root, "scf_business_stat.csv")
    digital_detail_path = resolve_project_file(root, "scf_digital_detail.csv")
    low_carbon_path = resolve_project_file(root, "scf_lowcarbon_regression_panel.csv")

    logger.write(f"Base file: {base_path}")
    rows = read_csv_rows(base_path)
    if not rows:
        raise ValueError("Base panel is empty.")
    base_headers = list(rows[0].keys())
    base_keys = {}
    row_map = {}
    duplicate_count = 0
    for row in rows:
        key = key_of(row.get("firm_id"), row.get("year"))
        if key in base_keys:
            duplicate_count += 1
        else:
            base_keys[key] = 1
        row_map[key] = row
    logger.write(f"Loaded base rows={len(rows)}, duplicate firm-years={duplicate_count}")

    v3_map = {}
    for row in iter_csv_rows(v3_path):
        key = key_of(row.get("firm_id"), row.get("year"))
        if not filter_maps_to_base or key in base_keys:
            v3_map[key] = row

    biz_map = {}
    for row in iter_csv_rows(business_path):
        key = key_of(row.get("Symbol"), row.get("EndDate"))
        if filter_maps_to_base and key not in base_keys:
            continue
        agg = biz_map.setdefault(key, {
            "rows": 0,
            "SCF_keyword_total_biz": 0.0,
            "SCF_keyword_ratio_biz": 0.0,
            "SCF_content_words_total": 0.0,
            "SCF_content_ratio": 0.0,
            "SCF_sentence_total": 0.0,
            "SCF_sentence_ratio": 0.0,
        })
        agg["rows"] += 1
        add_to_agg(agg, "SCF_keyword_total_biz", row.get("SCFKeyWordTotalNum"))
        add_to_agg(agg, "SCF_keyword_ratio_biz", row.get("SCFKeyWordTotalFreqRatio"))
        add_to_agg(agg, "SCF_content_words_total", row.get("SCFContentTotalWordsNum"))
        add_to_agg(agg, "SCF_content_ratio", row.get("SCFContentTotalWordsRatio"))
        add_to_agg(agg, "SCF_sentence_total", row.get("SCFKeyTotalSentNum"))
        add_to_agg(agg, "SCF_sentence_ratio", row.get("SCFKeyTotalSentRatio"))

    detail_map = {}
    for row in iter_csv_rows(digital_detail_path):
        key = key_of(row.get("Symbol"), row.get("EndDate"))
        if filter_maps_to_base and key not in base_keys:
            continue
        agg = detail_map.setdefault(key, {
            "rows": 0,
            "DigitalContentWords_total": 0.0,
            "DigitalContentRatio_total": 0.0,
            "DigitalSentence_total": 0.0,
            "DigitalSentenceRatio_total": 0.0,
            "AI_DigitalContentWords": 0.0,
            "Blockchain_DigitalContentWords": 0.0,
            "CloudComputing_DigitalContentWords": 0.0,
            "BigData_DigitalContentWords": 0.0,
            "BroadDigital_DigitalContentWords": 0.0,
            "DigitalApplication_ContentWords": 0.0,
            "AI_DigitalContentRatio": 0.0,
            "Blockchain_DigitalContentRatio": 0.0,
            "CloudComputing_DigitalContentRatio": 0.0,
            "BigData_DigitalContentRatio": 0.0,
            "BroadDigital_DigitalContentRatio": 0.0,
            "DigitalApplication_ContentRatio": 0.0,
        })
        agg["rows"] += 1
        add_to_agg(agg, "DigitalContentWords_total", row.get("ContentWordCountNum"))
        add_to_agg(agg, "DigitalContentRatio_total", row.get("ContentWordRatio"))
        add_to_agg(agg, "DigitalSentence_total", row.get("KeyWordSentenceNum"))
        add_to_agg(agg, "DigitalSentenceRatio_total", row.get("ComboKeySentRatio"))
        for code in get_code_list(row.get("SCFDigitalCode")):
            if code == "1":
                add_to_agg(agg, "AI_DigitalContentWords", row.get("ContentWordCountNum"))
                add_to_agg(agg, "AI_DigitalContentRatio", row.get("ContentWordRatio"))
            elif code == "2":
                add_to_agg(agg, "Blockchain_DigitalContentWords", row.get("ContentWordCountNum"))
                add_to_agg(agg, "Blockchain_DigitalContentRatio", row.get("ContentWordRatio"))
            elif code == "3":
                add_to_agg(agg, "CloudComputing_DigitalContentWords", row.get("ContentWordCountNum"))
                add_to_agg(agg, "CloudComputing_DigitalContentRatio", row.get("ContentWordRatio"))
            elif code == "4":
                add_to_agg(agg, "BigData_DigitalContentWords", row.get("ContentWordCountNum"))
                add_to_agg(agg, "BigData_DigitalContentRatio", row.get("ContentWordRatio"))
            elif code == "5":
                add_to_agg(agg, "BroadDigital_DigitalContentWords", row.get("ContentWordCountNum"))
                add_to_agg(agg, "BroadDigital_DigitalContentRatio", row.get("ContentWordRatio"))
            elif code == "6":
                add_to_agg(agg, "DigitalApplication_ContentWords", row.get("ContentWordCountNum"))
                add_to_agg(agg, "DigitalApplication_ContentRatio", row.get("ContentWordRatio"))

    low_map = {}
    for row in iter_csv_rows(low_carbon_path):
        key = key_of(row.get("firm_id"), row.get("year"))
        if not filter_maps_to_base or key in base_keys:
            low_map[key] = row

    return {
        "paths": (base_path, v3_path, business_path, digital_detail_path, low_carbon_path),
        "rows": rows,
        "base_headers": base_headers,
        "base_keys": base_keys,
        "row_map": row_map,
        "duplicate_count": duplicate_count,
        "v3_map": v3_map,
        "biz_map": biz_map,
        "detail_map": detail_map,
        "low_map": low_map,
    }


V3_FIELDS = [
    "SCF_keyword_total", "SCF_keyword_ratio",
    "GSC_word_freq_annual", "GSC_sentence_freq_annual",
    "Carbon_word_freq_annual", "Carbon_sentence_freq_annual",
    "GreenTalk_raw", "GSC_action_score", "Env_treat_expense",
    "Carbon_reduction", "GreenAction_raw", "Greenwashing_raw",
]

BIZ_FIELDS = [
    "SCF_keyword_total_biz", "SCF_keyword_ratio_biz",
    "SCF_content_words_total", "SCF_content_ratio",
    "SCF_sentence_total", "SCF_sentence_ratio",
]

DETAIL_FIELDS = [
    "DigitalDetail_rows", "DigitalContentWords_total", "DigitalContentRatio_total",
    "DigitalSentence_total", "DigitalSentenceRatio_total",
    "AI_DigitalContentWords", "AI_DigitalContentRatio",
    "Blockchain_DigitalContentWords", "Blockchain_DigitalContentRatio",
    "CloudComputing_DigitalContentWords", "CloudComputing_DigitalContentRatio",
    "BigData_DigitalContentWords", "BigData_DigitalContentRatio",
    "BroadDigital_DigitalContentWords", "BroadDigital_DigitalContentRatio",
    "DigitalApplication_ContentWords", "DigitalApplication_ContentRatio",
]

LOW_FIELDS = [
    "CEmission", "CemissionIntensity", "ln_CEmission", "ln_CemissionIntensity",
    "ln_CemissionIntensity_w", "ln_CEmission_w", "CemissionIntensity_w", "CEmission_w",
    "Firm_AITechnology", "FirmDigitalTotal", "ln_FirmDigitalTotal", "FirmDigitalAny",
    "FirmDigitalTotal_w", "ln_FirmDigitalTotal_w", "DigitalSCF_x_FirmDigital",
    "GreenSupplyChainDemo",
]


def add_extension_values_full(ctx, logger):
    rows = ctx["rows"]
    match_v3 = match_biz = match_detail = match_low = 0
    for row in rows:
        key = key_of(row.get("firm_id"), row.get("year"))
        v3 = ctx["v3_map"].get(key)
        if v3 is not None:
            match_v3 += 1
        for field in V3_FIELDS:
            row[field] = row_get(v3, field)
        row["SCF_keyword_log"] = ln1p(row.get("SCF_keyword_total"))
        row["SCF_keyword_any"] = "1" if (to_double(row.get("SCF_keyword_total")) or 0) > 0 else "0"
        row["SCF_keyword_ratio_log"] = ln1p(row.get("SCF_keyword_ratio"))

        biz = ctx["biz_map"].get(key)
        if biz is not None:
            match_biz += 1
        for field in BIZ_FIELDS:
            row[field] = format_num(biz[field]) if biz is not None and field in biz else ""
        row["SCF_business_rows"] = str(biz["rows"]) if biz is not None else ""
        row["SCF_content_ratio_log"] = ln1p(row.get("SCF_content_ratio"))
        row["SCF_sentence_ratio_log"] = ln1p(row.get("SCF_sentence_ratio"))

        detail = ctx["detail_map"].get(key)
        if detail is not None:
            match_detail += 1
        for field in DETAIL_FIELDS:
            if field == "DigitalDetail_rows":
                row[field] = str(detail["rows"]) if detail is not None else ""
            else:
                row[field] = format_num(detail[field]) if detail is not None and field in detail else ""
        row["DigitalContentWords_log"] = ln1p(row.get("DigitalContentWords_total"))
        row["DigitalContentRatio_log"] = ln1p(row.get("DigitalContentRatio_total"))
        row["AI_DigitalContentWords_log"] = ln1p(row.get("AI_DigitalContentWords"))
        row["AI_DigitalContentRatio_log"] = ln1p(row.get("AI_DigitalContentRatio"))
        row["BigData_DigitalContentRatio_log"] = ln1p(row.get("BigData_DigitalContentRatio"))
        row["Blockchain_DigitalContentRatio_log"] = ln1p(row.get("Blockchain_DigitalContentRatio"))
        row["CloudComputing_DigitalContentRatio_log"] = ln1p(row.get("CloudComputing_DigitalContentRatio"))

        low = ctx["low_map"].get(key)
        if low is not None:
            match_low += 1
        for field in LOW_FIELDS:
            row[field] = row_get(low, field)
    logger.write(f"Matches: v3={match_v3}, business={match_biz}, detail={match_detail}, lowcarbon={match_low}")


def add_extension_values_fast(ctx, logger):
    rows = ctx["rows"]
    extras = {}
    match_v3 = match_biz = match_detail = match_low = 0
    for row in rows:
        key = key_of(row.get("firm_id"), row.get("year"))
        extras[key] = {}

        v3 = ctx["v3_map"].get(key)
        if v3 is not None:
            match_v3 += 1
        for field in V3_FIELDS:
            extra_set(extras, key, field, row_get(v3, field))
        extra_set(extras, key, "SCF_keyword_log", ln1p(extra_get(extras, key, "SCF_keyword_total")))
        total = to_double(extra_get(extras, key, "SCF_keyword_total"))
        extra_set(extras, key, "SCF_keyword_any", "1" if total is not None and total > 0 else "0")
        extra_set(extras, key, "SCF_keyword_ratio_log", ln1p(extra_get(extras, key, "SCF_keyword_ratio")))

        biz = ctx["biz_map"].get(key)
        if biz is not None:
            match_biz += 1
            extra_set(extras, key, "SCF_business_rows", str(biz["rows"]))
            for field in BIZ_FIELDS:
                extra_set(extras, key, field, format_num(biz[field]))
        else:
            for field in ["SCF_business_rows"] + BIZ_FIELDS:
                extra_set(extras, key, field, "")
        extra_set(extras, key, "SCF_content_ratio_log", ln1p(extra_get(extras, key, "SCF_content_ratio")))
        extra_set(extras, key, "SCF_sentence_ratio_log", ln1p(extra_get(extras, key, "SCF_sentence_ratio")))

        detail = ctx["detail_map"].get(key)
        if detail is not None:
            match_detail += 1
            extra_set(extras, key, "DigitalDetail_rows", str(detail["rows"]))
            for field in [f for f in DETAIL_FIELDS if f != "DigitalDetail_rows"]:
                extra_set(extras, key, field, format_num(detail[field]))
        else:
            for field in DETAIL_FIELDS:
                extra_set(extras, key, field, "")
        extra_set(extras, key, "DigitalContentWords_log", ln1p(extra_get(extras, key, "DigitalContentWords_total")))
        extra_set(extras, key, "DigitalContentRatio_log", ln1p(extra_get(extras, key, "DigitalContentRatio_total")))
        extra_set(extras, key, "AI_DigitalContentWords_log", ln1p(extra_get(extras, key, "AI_DigitalContentWords")))
        extra_set(extras, key, "AI_DigitalContentRatio_log", ln1p(extra_get(extras, key, "AI_DigitalContentRatio")))
        extra_set(extras, key, "BigData_DigitalContentRatio_log", ln1p(extra_get(extras, key, "BigData_DigitalContentRatio")))
        extra_set(extras, key, "Blockchain_DigitalContentRatio_log", ln1p(extra_get(extras, key, "Blockchain_DigitalContentRatio")))
        extra_set(extras, key, "CloudComputing_DigitalContentRatio_log", ln1p(extra_get(extras, key, "CloudComputing_DigitalContentRatio")))

        low = ctx["low_map"].get(key)
        if low is not None:
            match_low += 1
        for field in LOW_FIELDS:
            extra_set(extras, key, field, row_get(low, field))
    logger.write(f"Matched rows: v3={match_v3}, business={match_biz}, digital_detail={match_detail}, lowcarbon={match_low}")
    return extras


def compute_residual_full(rows):
    stats = {}
    valid = 0
    for row in rows:
        year = str(row.get("year", ""))
        x = to_double(row.get("GreenAction_log_w"))
        y = to_double(row.get("GreenTalk_log_w"))
        if x is None or y is None:
            continue
        s = stats.setdefault(year, {"n": 0, "sumX": 0.0, "sumY": 0.0, "sumXX": 0.0, "sumXY": 0.0})
        s["n"] += 1
        s["sumX"] += x
        s["sumY"] += y
        s["sumXX"] += x * x
        s["sumXY"] += x * y
        valid += 1
    coef = {}
    for year, s in stats.items():
        if s["n"] < 2:
            continue
        den = s["sumXX"] - (s["sumX"] * s["sumX"] / s["n"])
        b = 0.0 if abs_val(den) < 1e-12 else (s["sumXY"] - (s["sumX"] * s["sumY"] / s["n"])) / den
        a = (s["sumY"] / s["n"]) - b * (s["sumX"] / s["n"])
        coef[year] = {"a": a, "b": b}
    resids = []
    for row in rows:
        year = str(row.get("year", ""))
        x = to_double(row.get("GreenAction_log_w"))
        y = to_double(row.get("GreenTalk_log_w"))
        if x is None or y is None or year not in coef:
            row["Greenwashing_resid"] = ""
            continue
        resid = y - (coef[year]["a"] + coef[year]["b"] * x)
        row["Greenwashing_resid"] = format_num(resid)
        resids.append(resid)
    p1 = percentile_floor(resids, 0.01)
    p99 = percentile_floor(resids, 0.99)
    for row in rows:
        value = to_double(row.get("Greenwashing_resid"))
        if value is None:
            row["Greenwashing_resid_w"] = ""
            continue
        if p1 is not None and value < p1:
            value = p1
        if p99 is not None and value > p99:
            value = p99
        row["Greenwashing_resid_w"] = format_num(value)
    return {"valid": valid, "success": True, "p1": p1, "p99": p99}


def add_year_top_dummy(rows, source_var, out_var):
    values_by_year = {}
    for row in rows:
        year = str(row.get("year", ""))
        value = to_double(row.get(source_var))
        if value is None:
            continue
        values_by_year.setdefault(year, []).append(value)
    q75 = {year: percentile_floor(values, 0.75) for year, values in values_by_year.items()}
    for row in rows:
        year = str(row.get("year", ""))
        value = to_double(row.get(source_var))
        if value is None or year not in q75:
            row[out_var] = ""
        else:
            row[out_var] = "1" if value >= q75[year] else "0"


def compute_residual_fast(rows, extras):
    stats = {}
    for row in rows:
        year = str(row.get("year", ""))
        x = to_double(row.get("GreenAction_log_w"))
        y = to_double(row.get("GreenTalk_log_w"))
        if x is None or y is None:
            continue
        s = stats.setdefault(year, {"n": 0, "sumX": 0.0, "sumY": 0.0, "sumXX": 0.0, "sumXY": 0.0})
        s["n"] += 1
        s["sumX"] += x
        s["sumY"] += y
        s["sumXX"] += x * x
        s["sumXY"] += x * y
    coef = {}
    for year, s in stats.items():
        den = s["sumXX"] - (s["sumX"] * s["sumX"] / s["n"])
        b = 0.0 if abs_val(den) < 1e-12 else (s["sumXY"] - (s["sumX"] * s["sumY"] / s["n"])) / den
        a = (s["sumY"] / s["n"]) - b * (s["sumX"] / s["n"])
        coef[year] = {"a": a, "b": b}
    all_resids = []
    gw_by_year = {}
    resid_by_year = {}
    for row in rows:
        key = key_of(row.get("firm_id"), row.get("year"))
        year = str(row.get("year", ""))
        x = to_double(row.get("GreenAction_log_w"))
        y = to_double(row.get("GreenTalk_log_w"))
        if x is not None and y is not None and year in coef:
            resid = y - (coef[year]["a"] + coef[year]["b"] * x)
            extra_set(extras, key, "Greenwashing_resid", format_num(resid))
            all_resids.append(resid)
            resid_by_year.setdefault(year, []).append(resid)
        else:
            extra_set(extras, key, "Greenwashing_resid", "")
        gw = to_double(row.get("Greenwashing_log_w"))
        if gw is not None:
            gw_by_year.setdefault(year, []).append(gw)
    p1 = percentile_floor(all_resids, 0.01)
    p99 = percentile_floor(all_resids, 0.99)
    gw_q75 = {year: percentile_floor(vals, 0.75) for year, vals in gw_by_year.items()}
    resid_q75 = {year: percentile_floor(vals, 0.75) for year, vals in resid_by_year.items()}
    for row in rows:
        key = key_of(row.get("firm_id"), row.get("year"))
        year = str(row.get("year", ""))
        rv = to_double(extra_get(extras, key, "Greenwashing_resid"))
        if rv is None:
            extra_set(extras, key, "Greenwashing_resid_w", "")
            extra_set(extras, key, "HighGreenwashing_resid_q75_year", "")
        else:
            if p1 is not None and rv < p1:
                rv = p1
            if p99 is not None and rv > p99:
                rv = p99
            extra_set(extras, key, "Greenwashing_resid_w", format_num(rv))
            extra_set(extras, key, "HighGreenwashing_resid_q75_year", "1" if year in resid_q75 and rv >= resid_q75[year] else "0")
        gw = to_double(row.get("Greenwashing_log_w"))
        if gw is None or year not in gw_q75:
            extra_set(extras, key, "HighGreenwashing_q75_year", "")
        else:
            extra_set(extras, key, "HighGreenwashing_q75_year", "1" if gw >= gw_q75[year] else "0")


def add_lags_full(rows):
    first_digital = {}
    first_ai = {}
    for row in rows:
        fid = str(row.get("firm_id", ""))
        year = to_int(row.get("year"))
        if year is None:
            continue
        if str(row.get("Digital_SCF")) == "1" and (fid not in first_digital or year < first_digital[fid]):
            first_digital[fid] = year
        if str(row.get("AI_SCF")) == "1" and (fid not in first_ai or year < first_ai[fid]):
            first_ai[fid] = year
    row_map = {key_of(r.get("firm_id"), r.get("year")): r for r in rows}
    lag_vars = [
        "Digital_SCF", "AI_SCF", "BigData_SCF", "Blockchain_SCF", "CloudComputing_SCF",
        "SCF_keyword_log", "SCF_keyword_ratio", "SCF_keyword_ratio_log",
        "DigitalContentRatio_total", "DigitalContentRatio_log",
        "AI_DigitalContentRatio", "AI_DigitalContentRatio_log",
        "ln_TotalAssets_w", "ROA_w", "AssetLiabilityRatio_w", "CurrentRatio_w",
        "OperatingRevenueGrowth_w", "BankLoanRatio_w", "CashFlowToAssets_w", "SA_w",
        "SupplyChainConcentration_w", "Transparency_proxy_w",
        "ProvidedTradeCredit_to_assets_w", "ObtainedTradeCredit_to_assets_w",
        "NetTradeCredit_to_assets_w",
    ]
    for row in rows:
        fid = str(row.get("firm_id", ""))
        year = to_int(row.get("year"))
        row["Digital_FirstYear"] = str(first_digital[fid]) if fid in first_digital else ""
        row["AI_FirstYear"] = str(first_ai[fid]) if fid in first_ai else ""
        if fid in first_digital and year is not None:
            event = year - first_digital[fid]
            row["Post_Digital_SCF"] = "1" if event >= 0 else "0"
            row["Digital_EventTime"] = str(event)
        else:
            row["Post_Digital_SCF"] = "0"
            row["Digital_EventTime"] = ""
        if fid in first_ai and year is not None:
            event = year - first_ai[fid]
            row["Post_AI_SCF"] = "1" if event >= 0 else "0"
            row["AI_EventTime"] = str(event)
        else:
            row["Post_AI_SCF"] = "0"
            row["AI_EventTime"] = ""
        prev = row_map.get(key_of(fid, year - 1)) if year is not None else None
        next_row = row_map.get(key_of(fid, year + 1)) if year is not None else None
        for var in lag_vars:
            row[f"L1_{var}"] = row_get(prev, var)
        row["F1_Digital_SCF"] = row_get(next_row, "Digital_SCF")
        row["F1_AI_SCF"] = row_get(next_row, "AI_SCF")


def add_lags_fast(rows, extras, row_map):
    first_digital = {}
    first_ai = {}
    for row in rows:
        fid = str(row.get("firm_id", ""))
        year = to_int(row.get("year"))
        if year is None:
            continue
        if str(row.get("Digital_SCF")) == "1" and (fid not in first_digital or year < first_digital[fid]):
            first_digital[fid] = year
        if str(row.get("AI_SCF")) == "1" and (fid not in first_ai or year < first_ai[fid]):
            first_ai[fid] = year
    base_lag_vars = [
        "Digital_SCF", "AI_SCF", "BigData_SCF", "Blockchain_SCF", "CloudComputing_SCF",
        "ln_TotalAssets_w", "ROA_w", "AssetLiabilityRatio_w", "CurrentRatio_w",
        "OperatingRevenueGrowth_w", "BankLoanRatio_w", "CashFlowToAssets_w", "SA_w",
        "SupplyChainConcentration_w", "Transparency_proxy_w",
    ]
    for row in rows:
        key = key_of(row.get("firm_id"), row.get("year"))
        fid = str(row.get("firm_id", ""))
        year = to_int(row.get("year"))
        if fid in first_digital and year is not None:
            event = year - first_digital[fid]
            extra_set(extras, key, "Digital_FirstYear", str(first_digital[fid]))
            extra_set(extras, key, "Digital_EventTime", str(event))
            extra_set(extras, key, "Post_Digital_SCF", "1" if event >= 0 else "0")
        else:
            extra_set(extras, key, "Digital_FirstYear", "")
            extra_set(extras, key, "Digital_EventTime", "")
            extra_set(extras, key, "Post_Digital_SCF", "0")
        if fid in first_ai and year is not None:
            event = year - first_ai[fid]
            extra_set(extras, key, "AI_FirstYear", str(first_ai[fid]))
            extra_set(extras, key, "AI_EventTime", str(event))
            extra_set(extras, key, "Post_AI_SCF", "1" if event >= 0 else "0")
        else:
            extra_set(extras, key, "AI_FirstYear", "")
            extra_set(extras, key, "AI_EventTime", "")
            extra_set(extras, key, "Post_AI_SCF", "0")
        prev_key = key_of(fid, year - 1) if year is not None else ""
        next_key = key_of(fid, year + 1) if year is not None else ""
        prev = row_map.get(prev_key)
        next_row = row_map.get(next_key)
        for var in base_lag_vars:
            extra_set(extras, key, f"L1_{var}", row_get(prev, var))
        if prev_key in extras:
            for src in ["SCF_keyword_log", "SCF_keyword_ratio", "SCF_keyword_ratio_log", "DigitalContentRatio_log", "AI_DigitalContentRatio_log"]:
                extra_set(extras, key, f"L1_{src}", extra_get(extras, prev_key, src))
        else:
            for src in ["SCF_keyword_log", "SCF_keyword_ratio", "SCF_keyword_ratio_log", "DigitalContentRatio_log", "AI_DigitalContentRatio_log"]:
                extra_set(extras, key, f"L1_{src}", "")
        extra_set(extras, key, "F1_Digital_SCF", row_get(next_row, "Digital_SCF"))
        extra_set(extras, key, "F1_AI_SCF", row_get(next_row, "AI_SCF"))


def summary_counts(rows, extras=None):
    extras = extras or {}
    firm_set = {str(r.get("firm_id", "")) for r in rows}
    years = sorted({str(r.get("year", "")) for r in rows})
    row_map = {key_of(r.get("firm_id"), r.get("year")): r for r in rows}
    return {
        "firm_set": firm_set,
        "years": years,
        "digital_ones": sum(1 for r in rows if str(r.get("Digital_SCF")) == "1"),
        "ai_ones": sum(1 for r in rows if str(r.get("AI_SCF")) == "1"),
        "lag_digital": sum(1 for r in rows if var_get(row_map, extras, key_of(r.get("firm_id"), r.get("year")), "L1_Digital_SCF") != ""),
        "lag_ai": sum(1 for r in rows if var_get(row_map, extras, key_of(r.get("firm_id"), r.get("year")), "L1_AI_SCF") != ""),
        "resid": sum(1 for r in rows if var_get(row_map, extras, key_of(r.get("firm_id"), r.get("year")), "Greenwashing_resid_w") != ""),
        "low": sum(1 for r in rows if var_get(row_map, extras, key_of(r.get("firm_id"), r.get("year")), "ln_CemissionIntensity_w") != ""),
        "firm_digital": sum(1 for r in rows if var_get(row_map, extras, key_of(r.get("firm_id"), r.get("year")), "ln_FirmDigitalTotal_w") != ""),
    }


CHECK_VARS = [
    "Digital_SCF", "AI_SCF", "Greenwashing_log_w", "Greenwashing_resid_w",
    "HighGreenwashing_q75_year", "GreenTalk_log_w", "GreenAction_log_w",
    "L1_Digital_SCF", "L1_AI_SCF", "L1_ln_TotalAssets_w", "L1_ROA_w",
    "SCF_keyword_ratio", "DigitalContentRatio_total", "SA_w", "Transparency_proxy_w",
    "ProvidedTradeCredit_to_assets_w", "ln_CemissionIntensity_w",
    "ln_FirmDigitalTotal_w", "GreenSupplyChainDemo",
]


def write_year_and_missing_summaries(rows, result_dir, extras=None):
    extras = extras or {}
    row_map = {key_of(r.get("firm_id"), r.get("year")): r for r in rows}
    years = sorted({str(r.get("year", "")) for r in rows})
    year_rows = []
    for year in years:
        yr_rows = [r for r in rows if str(r.get("year", "")) == year]
        year_rows.append(OrderedDict(
            year=year,
            n=len(yr_rows),
            firms=len({r.get("firm_id") for r in yr_rows}),
            Digital_SCF_1=sum(1 for r in yr_rows if str(r.get("Digital_SCF")) == "1"),
            AI_SCF_1=sum(1 for r in yr_rows if str(r.get("AI_SCF")) == "1"),
            Greenwashing_nonmissing=sum(1 for r in yr_rows if r.get("Greenwashing_log_w", "") != ""),
            Residual_greenwashing_nonmissing=sum(1 for r in yr_rows if var_get(row_map, extras, key_of(r.get("firm_id"), r.get("year")), "Greenwashing_resid_w") != ""),
            LowCarbon_nonmissing=sum(1 for r in yr_rows if var_get(row_map, extras, key_of(r.get("firm_id"), r.get("year")), "ln_CemissionIntensity_w") != ""),
        ))
    write_csv_rows(result_dir / "final_panel_year_summary.csv", year_rows, ["year", "n", "firms", "Digital_SCF_1", "AI_SCF_1", "Greenwashing_nonmissing", "Residual_greenwashing_nonmissing", "LowCarbon_nonmissing"])

    missing_rows = []
    for var in CHECK_VARS:
        non = sum(1 for r in rows if var_get(row_map, extras, key_of(r.get("firm_id"), r.get("year")), var) not in ("", None))
        missing_rows.append(OrderedDict(variable=var, nonmissing=non, missing=len(rows) - non, nonmissing_rate=(non / len(rows) if rows else 0)))
    write_csv_rows(result_dir / "final_panel_missing_summary.csv", missing_rows, ["variable", "nonmissing", "missing", "nonmissing_rate"])


def write_quality_and_dict(doc_dir, counts, duplicate_count, full: bool):
    if full:
        added_block = [
            "## New variable blocks",
            "",
            "- Treatment variables: `Digital_SCF`, `AI_SCF`, technology split dummies, SCF keyword intensity, SCF keyword ratio, digital-content intensity and ratio.",
            "- Lagged treatment and controls: `L1_*` variables are filled only when the same firm has the previous calendar year in the panel.",
            "- Adoption timing: `Digital_FirstYear`, `AI_FirstYear`, `Post_Digital_SCF`, `Post_AI_SCF`, `Digital_EventTime`, `AI_EventTime`.",
            "- Greenwashing alternatives: `Greenwashing_log_w`, `Greenwashing_resid_w`, `HighGreenwashing_q75_year`, `HighGreenwashing_resid_q75_year`.",
            "- Harder green/digital extension outcomes: carbon emission intensity, total carbon emissions, green supply chain demonstration dummy, and corporate digital transformation measures.",
        ]
        caveat = "Greenwashing_resid_w is a first residual measure from GreenTalk_log_w regressed on GreenAction_log_w, financial controls, SA, and year dummies. It is an alternative outcome, not a final causal cure."
    else:
        added_block = [
            "## Added variable blocks",
            "",
            "- Main treatment timing: Digital_SCF, AI_SCF, lagged L1_* variables, adoption year, post-adoption flags, and event time.",
            "- Text-intensity robustness: SCF keyword frequency/ratio, SCF content ratio, digital SCF content ratio, and technology-specific ratios.",
            "- Greenwashing alternatives: log-difference greenwashing, residual greenwashing, and within-year high-greenwashing dummies.",
            "- Extension outcomes: carbon emission intensity, total carbon emissions, green supply chain demo, and corporate digital transformation.",
        ]
        caveat = "Greenwashing_resid_w is a first-pass within-year residual of GreenTalk_log_w on GreenAction_log_w. It is useful as an alternative outcome, not as a full solution to identification."

    write_lines(doc_dir / "final_panel_quality_report.md", [
        "# Final Panel Quality Report",
        "",
        f"Generated: {now_stamp()}",
        "",
        "## Recommended file",
        "",
        "- data/cleaned/final/final_panel_v1.csv",
        "",
        "## Construction principle",
        "",
        "- Base sample: nonfinancial, non-ST/non-PT, nonsuspended Chinese listed firms from 2016-2024.",
        "- Unit of observation: firm-year.",
        "- Original data resources were used read-only; no source files were modified or moved.",
        "- The panel keeps the current unbalanced structure rather than forcing a balanced panel.",
        "- Continuous controls and main greenwashing variables inherit 1%/99% winsorization from the prior regression panel.",
        "",
        "## Core quality checks",
        "",
        "| Item | Value |",
        "|---|---:|",
        f"| Rows | {counts['rows']} |",
        f"| Firms | {len(counts['firm_set'])} |",
        f"| Years | {', '.join(counts['years'])} |",
        f"| Duplicate firm-years in base | {duplicate_count} |",
        f"| Digital_SCF = 1 firm-years | {counts['digital_ones']} |",
        f"| AI_SCF = 1 firm-years | {counts['ai_ones']} |",
        f"| Nonmissing L1_Digital_SCF | {counts['lag_digital']} |",
        f"| Nonmissing L1_AI_SCF | {counts['lag_ai']} |",
        f"| Nonmissing residual greenwashing | {counts['resid']} |",
        f"| Low-carbon outcome matched rows | {counts['low']} |",
        f"| Corporate digital transformation matched rows | {counts['firm_digital']} |",
        "",
        added_block,
        "",
        "## Important caveats",
        "",
        "- Digital_SCF remains better suited as the main treatment than AI_SCF because AI observations are sparse.",
        "- SCF_keyword_ratio and digital-content ratios are already normalized by source text length, but a standalone total annual-report word-count control is not available in current cleaned files.",
        f"- {caveat}",
        "- Low-carbon variables cover fewer matched rows and should be used as extension outcomes.",
        "- Event-study designs still need careful pre-trend discussion.",
    ])

    write_lines(doc_dir / "variable_dictionary_final_panel.md", [
        "# Variable Dictionary: Final Panel for main2026 v1",
        "",
        "Recommended data file: data/cleaned/final/final_panel_v1.csv",
        "",
        "| Variable | Meaning | Suggested use |",
        "|---|---|---|",
        "| firm_id | Listed firm security code | Panel key |",
        "| year | Fiscal year | Panel key |",
        "| Digital_SCF | Digital-enabled supply chain finance dummy | Recommended main treatment |",
        "| AI_SCF | AI-enabled supply chain finance dummy | AI-era extension / technology split |",
        "| BigData_SCF / Blockchain_SCF / CloudComputing_SCF | Technology-split SCF dummies | Technology heterogeneity |",
        "| SCF_keyword_ratio | SCF keyword frequency ratio normalized by source text length | Text-length-adjusted robustness |",
        "| SCF_keyword_log | ln(1 + SCF keyword total), computed in Python | Continuous SCF intensity |",
        "| DigitalContentRatio_log | ln(1 + digital SCF content ratio) | Continuous digital SCF intensity |",
        "| L1_Digital_SCF | One-year lag of Digital_SCF | Preferred baseline timing |",
        "| L1_AI_SCF | One-year lag of AI_SCF | Lagged AI extension |",
        "| Greenwashing_log_w | Winsorized log-based greenwashing measure | Main outcome candidate |",
        "| Greenwashing_resid_w | Winsorized within-year residual greenwashing measure | Alternative outcome |",
        "| HighGreenwashing_q75_year | Within-year top-quartile greenwashing dummy | Binary robustness |",
        "| GreenTalk_log_w | Winsorized green-talk measure | Decomposition outcome |",
        "| GreenAction_log_w | Winsorized green-action measure | Decomposition outcome |",
        "| SA_w | Winsorized SA financing-constraint index | Mechanism/control |",
        "| Transparency_proxy_w | Winsorized negative supply-chain concentration proxy | Transparency mechanism |",
        "| ln_CemissionIntensity_w | Winsorized log carbon-emission intensity | Hard green extension outcome |",
        "| GreenSupplyChainDemo | Green supply chain demonstration enterprise indicator | Hard green extension outcome |",
        "| ln_FirmDigitalTotal_w | Winsorized log corporate digital transformation score | Complementary digital outcome |",
        "",
        "## Recommended empirical ordering",
        "",
        "1. Baseline: Greenwashing_log_w on L1_Digital_SCF with firm and year fixed effects, clustered by firm.",
        "2. Decomposition: GreenTalk_log_w and GreenAction_log_w.",
        "3. Text robustness: SCF_keyword_ratio, SCF_keyword_log, DigitalContentRatio_log.",
        "4. Alternative outcomes: Greenwashing_resid_w and HighGreenwashing_q75_year.",
        "5. Adoption/event designs: Digital_EventTime and Post_Digital_SCF with transparent pre-trend caveats.",
        "6. Extension outcomes: carbon intensity, green supply chain demo, and corporate digital transformation.",
    ])


def build_final_panel_full():
    root = repo_root()
    final_dir = root / "data" / "cleaned" / "final"
    result_dir = root / "results" / "final_empirical"
    doc_dir = root / "docs"
    log_dir = root / "logs" / "final_empirical"
    for path in [final_dir, result_dir, doc_dir, log_dir]:
        path.mkdir(parents=True, exist_ok=True)
    logger = Logger(log_dir / "build_final_panel_v1_log.txt")
    logger.write("Start building final panel v1.")
    ctx = load_inputs(root, logger, filter_maps_to_base=False)
    logger.write("Merging extension variables.")
    add_extension_values_full(ctx, logger)
    logger.write("Adding residual greenwashing and yearly high-greenwashing dummies.")
    compute_residual_full(ctx["rows"])
    add_year_top_dummy(ctx["rows"], "Greenwashing_log_w", "HighGreenwashing_q75_year")
    add_year_top_dummy(ctx["rows"], "Greenwashing_resid_w", "HighGreenwashing_resid_q75_year")
    logger.write("Adding adoption timing and lag/lead variables.")
    add_lags_full(ctx["rows"])
    logger.write("Creating quality summaries.")
    write_year_and_missing_summaries(ctx["rows"], result_dir)
    logger.write("Exporting final panel.")
    out_path = final_dir / "final_panel_v1.csv"
    write_csv_rows(out_path, ctx["rows"], ctx["rows"][0].keys())
    counts = summary_counts(ctx["rows"])
    counts["rows"] = len(ctx["rows"])
    logger.write("Writing reports.")
    write_quality_and_dict(doc_dir, counts, ctx["duplicate_count"], full=True)
    logger.write(f"Final panel exported: {out_path}")
    logger.write(f"Quality report exported: {doc_dir / 'final_panel_quality_report.md'}")
    logger.write(f"Variable dictionary exported: {doc_dir / 'variable_dictionary_final_panel.md'}")
    logger.write("Done.")


def build_final_panel_fast():
    root = repo_root()
    final_dir = root / "data" / "cleaned" / "final"
    result_dir = root / "results" / "final_empirical"
    doc_dir = root / "docs"
    log_dir = root / "logs" / "final_empirical"
    for path in [final_dir, result_dir, doc_dir, log_dir]:
        path.mkdir(parents=True, exist_ok=True)
    logger = Logger(log_dir / "build_final_panel_v1_fast_log.txt")
    logger.write("Start fast final-panel build.")
    ctx = load_inputs(root, logger, filter_maps_to_base=True)
    logger.write("Building extension values by firm-year.")
    extras = add_extension_values_fast(ctx, logger)
    logger.write("Computing residual greenwashing and high-greenwashing dummies.")
    compute_residual_fast(ctx["rows"], extras)
    logger.write("Computing adoption timing and lags.")
    add_lags_fast(ctx["rows"], extras, ctx["row_map"])

    lag_vars = [
        "Digital_SCF", "AI_SCF", "BigData_SCF", "Blockchain_SCF", "CloudComputing_SCF",
        "SCF_keyword_log", "SCF_keyword_ratio", "SCF_keyword_ratio_log",
        "DigitalContentRatio_log", "AI_DigitalContentRatio_log",
        "ln_TotalAssets_w", "ROA_w", "AssetLiabilityRatio_w", "CurrentRatio_w",
        "OperatingRevenueGrowth_w", "BankLoanRatio_w", "CashFlowToAssets_w", "SA_w",
        "SupplyChainConcentration_w", "Transparency_proxy_w",
    ]
    extra_headers = unique_preserve([
        "SCF_keyword_total", "SCF_keyword_ratio", "SCF_keyword_log", "SCF_keyword_any",
        "SCF_keyword_ratio_log", "DigitalContentRatio_total", "DigitalContentRatio_log",
        "AI_DigitalContentRatio", "AI_DigitalContentRatio_log",
        "BigData_DigitalContentRatio", "Blockchain_DigitalContentRatio",
        "CloudComputing_DigitalContentRatio", "Greenwashing_resid",
        "Greenwashing_resid_w", "HighGreenwashing_q75_year",
        "HighGreenwashing_resid_q75_year", "Digital_FirstYear",
        "Post_Digital_SCF", "Digital_EventTime", "AI_FirstYear",
        "Post_AI_SCF", "AI_EventTime", "ln_CemissionIntensity_w",
        "ln_CEmission_w", "CemissionIntensity_w", "CEmission_w",
        "FirmDigitalTotal_w", "ln_FirmDigitalTotal_w", "FirmDigitalAny",
        "GreenSupplyChainDemo",
    ] + [f"L1_{v}" for v in lag_vars] + ["F1_Digital_SCF", "F1_AI_SCF"])
    final_headers = ctx["base_headers"] + extra_headers
    out_path = final_dir / "final_panel_v1.csv"
    logger.write("Writing final CSV.")
    output_rows = []
    for row in ctx["rows"]:
        key = key_of(row.get("firm_id"), row.get("year"))
        out = OrderedDict((h, row.get(h, "")) for h in ctx["base_headers"])
        for h in extra_headers:
            out[h] = extra_get(extras, key, h)
        output_rows.append(out)
    write_csv_rows(out_path, output_rows, final_headers)
    logger.write(f"CSV rows written: {len(output_rows)}")
    logger.write("Creating quality summaries and reports.")
    write_year_and_missing_summaries(ctx["rows"], result_dir, extras)
    counts = summary_counts(ctx["rows"], extras)
    counts["rows"] = len(ctx["rows"])
    write_quality_and_dict(doc_dir, counts, ctx["duplicate_count"], full=False)
    logger.write(f"Final panel written: {out_path}")
    logger.write(f"Quality report written: {doc_dir / 'final_panel_quality_report.md'}")
    logger.write(f"Dictionary written: {doc_dir / 'variable_dictionary_final_panel.md'}")
    logger.write("Done.")
