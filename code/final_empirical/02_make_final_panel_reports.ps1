$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($PSScriptRoot)) {
    $RepoRoot = (Get-Location).Path
} else {
    $RepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
}

$FinalDataDir = Join-Path $RepoRoot "data\cleaned\final"
$ResultDir = Join-Path $RepoRoot "results\final_empirical"
$DocDir = Join-Path $RepoRoot "docs"
foreach ($dir in @($FinalDataDir, $ResultDir, $DocDir)) {
    if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir | Out-Null }
}

$PanelPath = Join-Path $FinalDataDir "final_panel_v1.csv"
$QualityPath = Join-Path $DocDir "final_panel_quality_report.md"
$DictPath = Join-Path $DocDir "variable_dictionary_final_panel.md"
$YearSummaryPath = Join-Path $ResultDir "final_panel_year_summary.csv"
$MissingSummaryPath = Join-Path $ResultDir "final_panel_missing_summary.csv"
$CheckpointPath = Join-Path $DocDir "resume_checkpoint.md"


function Key-Of {
    param($Firm, $Year)
    return "$Firm|$Year"
}

function Is-NonMissing {
    param($Value)
    if ($null -eq $Value) { return $false }
    if ([string]::IsNullOrWhiteSpace([string]$Value)) { return $false }
    return $true
}

function Add-Count {
    param($Map, [string]$Key)
    if (-not $Map.ContainsKey($Key)) { $Map[$Key] = 0 }
    $Map[$Key] = $Map[$Key] + 1
}

Write-Host "Reading final panel for reports..."
$rows = @(Import-Csv -Path $PanelPath)
$rowCount = $rows.Count

$firms = @{}
$keys = @{}
$duplicateCount = 0
$years = @{}
$digitalOnes = 0
$aiOnes = 0
$lagDigitalNonmissing = 0
$lagAINonmissing = 0
$residNonmissing = 0
$lowCarbonNonmissing = 0
$firmDigitalNonmissing = 0

$checkVars = @(
    "Digital_SCF","AI_SCF","Greenwashing_log_w","Greenwashing_resid_w",
    "HighGreenwashing_q75_year","GreenTalk_log_w","GreenAction_log_w",
    "L1_Digital_SCF","L1_AI_SCF","L1_ln_TotalAssets_w","L1_ROA_w",
    "SCF_keyword_ratio","DigitalContentRatio_total","SA_w","Transparency_proxy_w",
    "ProvidedTradeCredit_to_assets_w","ln_CemissionIntensity_w","ln_FirmDigitalTotal_w","GreenSupplyChainDemo"
)
$nonMissing = @{}
foreach ($v in $checkVars) { $nonMissing[$v] = 0 }

foreach ($r in $rows) {
    $key = Key-Of $r.firm_id $r.year
    if ($keys.ContainsKey($key)) { $duplicateCount++ } else { $keys[$key] = 1 }
    $firms[[string]$r.firm_id] = 1
    $yr = [string]$r.year
    if (-not $years.ContainsKey($yr)) {
        $years[$yr] = @{
            n = 0
            firms = @{}
            Digital_SCF_1 = 0
            AI_SCF_1 = 0
            Greenwashing_nonmissing = 0
            Residual_greenwashing_nonmissing = 0
            LowCarbon_nonmissing = 0
        }
    }
    $ys = $years[$yr]
    $ys.n++
    $ys.firms[[string]$r.firm_id] = 1

    if ([string]$r.Digital_SCF -eq "1") { $digitalOnes++; $ys.Digital_SCF_1++ }
    if ([string]$r.AI_SCF -eq "1") { $aiOnes++; $ys.AI_SCF_1++ }
    if (Is-NonMissing $r.Greenwashing_log_w) { $ys.Greenwashing_nonmissing++ }
    if (Is-NonMissing $r.Greenwashing_resid_w) { $residNonmissing++; $ys.Residual_greenwashing_nonmissing++ }
    if (Is-NonMissing $r.L1_Digital_SCF) { $lagDigitalNonmissing++ }
    if (Is-NonMissing $r.L1_AI_SCF) { $lagAINonmissing++ }
    if (Is-NonMissing $r.ln_CemissionIntensity_w) { $lowCarbonNonmissing++; $ys.LowCarbon_nonmissing++ }
    if (Is-NonMissing $r.ln_FirmDigitalTotal_w) { $firmDigitalNonmissing++ }

    foreach ($v in $checkVars) {
        if (Is-NonMissing $r.$v) { $nonMissing[$v] = $nonMissing[$v] + 1 }
    }
}

$yearLines = @('"year","n","firms","Digital_SCF_1","AI_SCF_1","Greenwashing_nonmissing","Residual_greenwashing_nonmissing","LowCarbon_nonmissing"')
foreach ($yr in ($years.Keys | Sort-Object)) {
    $ys = $years[$yr]
    $yearLines += ('"{0}","{1}","{2}","{3}","{4}","{5}","{6}","{7}"' -f $yr,$ys.n,$ys.firms.Count,$ys.Digital_SCF_1,$ys.AI_SCF_1,$ys.Greenwashing_nonmissing,$ys.Residual_greenwashing_nonmissing,$ys.LowCarbon_nonmissing)
}
Set-Content -Path $YearSummaryPath -Value $yearLines -Encoding UTF8

$missingLines = @('"variable","nonmissing","missing","nonmissing_rate"')
foreach ($v in $checkVars) {
    $non = $nonMissing[$v]
    $miss = $rowCount - $non
    $rate = if ($rowCount -gt 0) { $non / $rowCount } else { 0 }
    $missingLines += ('"{0}","{1}","{2}","{3}"' -f $v,$non,$miss,$rate)
}
Set-Content -Path $MissingSummaryPath -Value $missingLines -Encoding UTF8

$yearList = ($years.Keys | Sort-Object) -join ", "
$qualityLines = @(
    "# Final Panel Quality Report",
    "",
    "Generated: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')",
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
    "| Rows | $rowCount |",
    "| Firms | $($firms.Count) |",
    "| Years | $yearList |",
    "| Duplicate firm-years | $duplicateCount |",
    "| Digital_SCF = 1 firm-years | $digitalOnes |",
    "| AI_SCF = 1 firm-years | $aiOnes |",
    "| Nonmissing L1_Digital_SCF | $lagDigitalNonmissing |",
    "| Nonmissing L1_AI_SCF | $lagAINonmissing |",
    "| Nonmissing residual greenwashing | $residNonmissing |",
    "| Low-carbon outcome matched rows | $lowCarbonNonmissing |",
    "| Corporate digital transformation matched rows | $firmDigitalNonmissing |",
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
    "- Event-study designs still need careful pre-trend discussion."
)
Set-Content -Path $QualityPath -Value $qualityLines -Encoding UTF8

$dictLines = @(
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
    "| SCF_keyword_log | ln(1 + SCF keyword total), computed in PowerShell with an arithmetic log approximation | Continuous SCF intensity |",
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
    "6. Extension outcomes: carbon intensity, green supply chain demo, and corporate digital transformation."
)
Set-Content -Path $DictPath -Value $dictLines -Encoding UTF8

$checkpointLines = @(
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
    "4. Keep AI_SCF as extension rather than the only main treatment."
)
Set-Content -Path $CheckpointPath -Value $checkpointLines -Encoding UTF8

Write-Host "Reports written."
