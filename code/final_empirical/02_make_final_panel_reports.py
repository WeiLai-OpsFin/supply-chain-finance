from collections import OrderedDict

from final_panel_builder import key_of, now_stamp, read_csv_rows, repo_root, write_csv_rows, write_lines


def is_nonmissing(value) -> bool:
    return value is not None and str(value).strip() != ""


def main():
    root = repo_root()
    final_data_dir = root / "data" / "cleaned" / "final"
    result_dir = root / "results" / "final_empirical"
    doc_dir = root / "docs"
    for path in [final_data_dir, result_dir, doc_dir]:
        path.mkdir(parents=True, exist_ok=True)

    panel_path = final_data_dir / "final_panel_v1.csv"
    quality_path = doc_dir / "final_panel_quality_report.md"
    dict_path = doc_dir / "variable_dictionary_final_panel.md"
    year_summary_path = result_dir / "final_panel_year_summary.csv"
    missing_summary_path = result_dir / "final_panel_missing_summary.csv"
    checkpoint_path = doc_dir / "resume_checkpoint.md"

    print("Reading final panel for reports...")
    rows = read_csv_rows(panel_path)
    row_count = len(rows)

    firms = set()
    keys = set()
    duplicate_count = 0
    years = OrderedDict()
    digital_ones = 0
    ai_ones = 0
    lag_digital_nonmissing = 0
    lag_ai_nonmissing = 0
    resid_nonmissing = 0
    low_carbon_nonmissing = 0
    firm_digital_nonmissing = 0

    check_vars = [
        "Digital_SCF", "AI_SCF", "Greenwashing_log_w", "Greenwashing_resid_w",
        "HighGreenwashing_q75_year", "GreenTalk_log_w", "GreenAction_log_w",
        "L1_Digital_SCF", "L1_AI_SCF", "L1_ln_TotalAssets_w", "L1_ROA_w",
        "SCF_keyword_ratio", "DigitalContentRatio_total", "SA_w",
        "Transparency_proxy_w", "ProvidedTradeCredit_to_assets_w",
        "ln_CemissionIntensity_w", "ln_FirmDigitalTotal_w", "GreenSupplyChainDemo",
    ]
    nonmissing = {v: 0 for v in check_vars}

    for row in rows:
        key = key_of(row.get("firm_id"), row.get("year"))
        if key in keys:
            duplicate_count += 1
        else:
            keys.add(key)
        firms.add(str(row.get("firm_id", "")))
        year = str(row.get("year", ""))
        years.setdefault(year, {
            "n": 0,
            "firms": set(),
            "Digital_SCF_1": 0,
            "AI_SCF_1": 0,
            "Greenwashing_nonmissing": 0,
            "Residual_greenwashing_nonmissing": 0,
            "LowCarbon_nonmissing": 0,
        })
        ys = years[year]
        ys["n"] += 1
        ys["firms"].add(str(row.get("firm_id", "")))
        if str(row.get("Digital_SCF")) == "1":
            digital_ones += 1
            ys["Digital_SCF_1"] += 1
        if str(row.get("AI_SCF")) == "1":
            ai_ones += 1
            ys["AI_SCF_1"] += 1
        if is_nonmissing(row.get("Greenwashing_log_w")):
            ys["Greenwashing_nonmissing"] += 1
        if is_nonmissing(row.get("Greenwashing_resid_w")):
            resid_nonmissing += 1
            ys["Residual_greenwashing_nonmissing"] += 1
        if is_nonmissing(row.get("L1_Digital_SCF")):
            lag_digital_nonmissing += 1
        if is_nonmissing(row.get("L1_AI_SCF")):
            lag_ai_nonmissing += 1
        if is_nonmissing(row.get("ln_CemissionIntensity_w")):
            low_carbon_nonmissing += 1
            ys["LowCarbon_nonmissing"] += 1
        if is_nonmissing(row.get("ln_FirmDigitalTotal_w")):
            firm_digital_nonmissing += 1
        for var in check_vars:
            if is_nonmissing(row.get(var)):
                nonmissing[var] += 1

    year_rows = []
    for year in sorted(years):
        ys = years[year]
        year_rows.append(OrderedDict(
            year=year,
            n=ys["n"],
            firms=len(ys["firms"]),
            Digital_SCF_1=ys["Digital_SCF_1"],
            AI_SCF_1=ys["AI_SCF_1"],
            Greenwashing_nonmissing=ys["Greenwashing_nonmissing"],
            Residual_greenwashing_nonmissing=ys["Residual_greenwashing_nonmissing"],
            LowCarbon_nonmissing=ys["LowCarbon_nonmissing"],
        ))
    write_csv_rows(year_summary_path, year_rows, ["year", "n", "firms", "Digital_SCF_1", "AI_SCF_1", "Greenwashing_nonmissing", "Residual_greenwashing_nonmissing", "LowCarbon_nonmissing"])

    missing_rows = []
    for var in check_vars:
        non = nonmissing[var]
        missing_rows.append(OrderedDict(variable=var, nonmissing=non, missing=row_count - non, nonmissing_rate=(non / row_count if row_count else 0)))
    write_csv_rows(missing_summary_path, missing_rows, ["variable", "nonmissing", "missing", "nonmissing_rate"])

    year_list = ", ".join(sorted(years))
    write_lines(quality_path, [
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
        f"| Rows | {row_count} |",
        f"| Firms | {len(firms)} |",
        f"| Years | {year_list} |",
        f"| Duplicate firm-years | {duplicate_count} |",
        f"| Digital_SCF = 1 firm-years | {digital_ones} |",
        f"| AI_SCF = 1 firm-years | {ai_ones} |",
        f"| Nonmissing L1_Digital_SCF | {lag_digital_nonmissing} |",
        f"| Nonmissing L1_AI_SCF | {lag_ai_nonmissing} |",
        f"| Nonmissing residual greenwashing | {resid_nonmissing} |",
        f"| Low-carbon outcome matched rows | {low_carbon_nonmissing} |",
        f"| Corporate digital transformation matched rows | {firm_digital_nonmissing} |",
        "",
        "## Added variable blocks",
        "",
        "- Main treatment timing: Digital_SCF, AI_SCF, lagged L1 variables, adoption year, post-adoption flags, and event time.",
        "- Text-intensity robustness: SCF keyword frequency/ratio, digital SCF content ratio, and technology-specific ratios.",
        "- Greenwashing alternatives: log-difference greenwashing, within-year residual greenwashing, and within-year high-greenwashing dummies.",
        "- Extension outcomes: carbon emission intensity, total carbon emissions, green supply chain demo, and corporate digital transformation.",
        "",
        "## Important caveats",
        "",
        "- Digital_SCF is better suited as the main treatment than AI_SCF because AI observations are sparse.",
        "- SCF_keyword_ratio and digital-content ratios are already normalized by source text length; a standalone total annual-report word-count control is still unavailable in current cleaned files.",
        "- Greenwashing_resid_w is a first-pass within-year residual of GreenTalk_log_w on GreenAction_log_w. It is useful as an alternative outcome, not as a complete identification fix.",
        "- Low-carbon variables cover fewer matched rows and should be used as extension outcomes.",
        "- Event-study designs still need careful pre-trend discussion.",
    ])

    write_lines(dict_path, [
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

    write_lines(checkpoint_path, [
        "# Resume Checkpoint",
        "",
        "Current status: final empirical mother panel v1 has been created.",
        "",
        "Key file:",
        "- data/cleaned/final/final_panel_v1.csv",
        "",
        "Do not rerun the full builder unless variables need to be reconstructed. Use this panel for the next regression stage.",
        "",
        "Next recommended task:",
        "1. Run clean baseline models using L1_Digital_SCF as main treatment.",
        "2. Compare Greenwashing_log_w, Greenwashing_resid_w, GreenTalk_log_w, and GreenAction_log_w.",
        "3. Add text-intensity robustness using SCF_keyword_ratio and DigitalContentRatio_log.",
        "4. Keep AI_SCF as extension rather than the only main treatment.",
    ])
    print("Reports written.")


if __name__ == "__main__":
    main()
