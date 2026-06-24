$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($PSScriptRoot)) {
    $RepoRoot = (Get-Location).Path
} else {
    $RepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
}

function Resolve-ProjectFile {
    param([string]$FileName)
    $hits = @(Get-ChildItem -Path $RepoRoot -Recurse -File -Filter $FileName | Sort-Object FullName)
    if ($hits.Count -eq 0) { throw "Required file not found under project root: $FileName" }
    return $hits[0].FullName
}


$BasePath = Resolve-ProjectFile "regression_panel_baseline_2016_2024_nonfinancial_winsor_credit.csv"
$V3Path = Resolve-ProjectFile "ai_scf_greenwashing_panel_v3_loggw.csv"
$BusinessPath = Resolve-ProjectFile "scf_business_stat.csv"
$DigitalDetailPath = Resolve-ProjectFile "scf_digital_detail.csv"
$LowCarbonPath = Resolve-ProjectFile "scf_lowcarbon_regression_panel.csv"

$FinalDataDir = Join-Path $RepoRoot "data\cleaned\final"
$ResultDir = Join-Path $RepoRoot "results\final_empirical"
$DocDir = Join-Path $RepoRoot "docs"
$LogDir = Join-Path $RepoRoot "logs\final_empirical"
foreach ($dir in @($FinalDataDir, $ResultDir, $DocDir, $LogDir)) {
    if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir | Out-Null }
}

$OutPath = Join-Path $FinalDataDir "final_panel_v1.csv"
$QualityPath = Join-Path $DocDir "final_panel_quality_report.md"
$DictPath = Join-Path $DocDir "variable_dictionary_final_panel.md"
$YearSummaryPath = Join-Path $ResultDir "final_panel_year_summary.csv"
$MissingSummaryPath = Join-Path $ResultDir "final_panel_missing_summary.csv"
$LogPath = Join-Path $LogDir "build_final_panel_v1_fast_log.txt"

function Write-Log {
    param([string]$Message)
    $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $Message"
    Add-Content -Path $LogPath -Value $line -Encoding UTF8
    Write-Host $line
}

function To-Double {
    param($Value)
    if ($null -eq $Value) { return $null }
    $s = [string]$Value
    if ([string]::IsNullOrWhiteSpace($s)) { return $null }
    try { return [double]$s } catch { return $null }
}

function To-Int {
    param($Value)
    $x = To-Double $Value
    if ($null -eq $x) { return $null }
    return [int]$x
}

function Format-Num {
    param($Value)
    if ($null -eq $Value) { return "" }
    return ([double]$Value).ToString("G17")
}

function Abs-Val {
    param($Value)
    $x = [double]$Value
    if ($x -lt 0) { return -1.0 * $x }
    return $x
}

function Ln-Positive {
    param($Value)
    $x = To-Double $Value
    if ($null -eq $x -or $x -le 0) { return $null }
    $ln2 = 0.6931471805599453
    $k = 0
    while ($x -gt 1.5) {
        $x = $x / 2.0
        $k++
    }
    while ($x -lt 0.75) {
        $x = $x * 2.0
        $k--
    }
    $z = ($x - 1.0) / ($x + 1.0)
    $z2 = $z * $z
    $term = $z
    $sum = 0.0
    $n = 1
    while ($n -le 99) {
        $sum += $term / $n
        $term = $term * $z2
        $n += 2
    }
    return (2.0 * $sum) + ($k * $ln2)
}

function Ln1p {
    param($Value)
    $x = To-Double $Value
    if ($null -eq $x) { return "" }
    if ($x -lt -1) { return "" }
    return Format-Num (Ln-Positive (1.0 + $x))
}

function Key-Of {
    param($Firm, $Year)
    return "$Firm|$Year"
}

function Get-Percentile {
    param($Values, [double]$P)
    if ($null -eq $Values -or $Values.Count -eq 0) { return $null }
    $sorted = $Values | Sort-Object
    $rawIdx = ($sorted.Count - 1) * $P
    $idx = 0
    while (($idx + 1) -le $rawIdx) { $idx++ }
    if ($idx -lt 0) { $idx = 0 }
    if ($idx -ge $sorted.Count) { $idx = $sorted.Count - 1 }
    return [double]$sorted[$idx]
}

function Add-To-Agg {
    param($Agg, [string]$Name, $Value)
    $v = To-Double $Value
    if ($null -eq $v) { return }
    if (-not $Agg.ContainsKey($Name)) { $Agg[$Name] = 0.0 }
    $Agg[$Name] = [double]$Agg[$Name] + $v
}

function Get-Code-List {
    param($Value)
    if ($null -eq $Value) { return @() }
    $s = [string]$Value
    if ([string]::IsNullOrWhiteSpace($s)) { return @() }
    return @($s -split "[;；,，、\s]+" | Where-Object { $_ -ne "" })
}

function Csv-Escape {
    param($Value)
    if ($null -eq $Value) { return '""' }
    $s = [string]$Value
    $s = $s -replace '"', '""'
    return '"' + $s + '"'
}

function Extra-Set {
    param($ExtrasByKey, [string]$Key, [string]$Name, $Value)
    if (-not $ExtrasByKey.ContainsKey($Key)) { $ExtrasByKey[$Key] = @{} }
    $ExtrasByKey[$Key][$Name] = $Value
}

function Extra-Get {
    param($ExtrasByKey, [string]$Key, [string]$Name)
    if ($ExtrasByKey.ContainsKey($Key) -and $ExtrasByKey[$Key].ContainsKey($Name)) {
        return $ExtrasByKey[$Key][$Name]
    }
    return ""
}

function Row-Get {
    param($Row, [string]$Name)
    if ($null -eq $Row) { return "" }
    return $Row.$Name
}

function Var-Get {
    param($RowMap, $ExtrasByKey, [string]$Key, [string]$Name)
    $extraVal = Extra-Get $ExtrasByKey $Key $Name
    if ($extraVal -ne "") { return $extraVal }
    if ($RowMap.ContainsKey($Key)) { return (Row-Get $RowMap[$Key] $Name) }
    return ""
}

if (Test-Path $LogPath) {
    Add-Content -Path $LogPath -Value "" -Encoding UTF8
    Add-Content -Path $LogPath -Value "===== New run =====" -Encoding UTF8
}

Write-Log "Start fast final-panel build."
Write-Log "Base file: $BasePath"

$rows = @(Import-Csv -Path $BasePath)
$baseHeaders = @($rows[0].PSObject.Properties.Name)
$baseKeys = @{}
$rowMap = @{}
$duplicateCount = 0
foreach ($r in $rows) {
    $key = Key-Of $r.firm_id $r.year
    if ($baseKeys.ContainsKey($key)) { $duplicateCount++ } else { $baseKeys[$key] = 1 }
    $rowMap[$key] = $r
}
Write-Log "Loaded base rows=$($rows.Count), duplicate firm-years=$duplicateCount"

Write-Log "Loading compact v3 map."
$v3Map = @{}
foreach ($r in Import-Csv -Path $V3Path) {
    $key = Key-Of $r.firm_id $r.year
    if ($baseKeys.ContainsKey($key)) { $v3Map[$key] = $r }
}

Write-Log "Aggregating SCF business text statistics."
$bizMap = @{}
foreach ($r in Import-Csv -Path $BusinessPath) {
    $key = Key-Of $r.Symbol $r.EndDate
    if (-not $baseKeys.ContainsKey($key)) { continue }
    if (-not $bizMap.ContainsKey($key)) {
        $bizMap[$key] = @{
            rows = 0
            SCF_keyword_total_biz = 0.0
            SCF_keyword_ratio_biz = 0.0
            SCF_content_words_total = 0.0
            SCF_content_ratio = 0.0
            SCF_sentence_total = 0.0
            SCF_sentence_ratio = 0.0
        }
    }
    $a = $bizMap[$key]
    $a.rows++
    Add-To-Agg $a "SCF_keyword_total_biz" $r.SCFKeyWordTotalNum
    Add-To-Agg $a "SCF_keyword_ratio_biz" $r.SCFKeyWordTotalFreqRatio
    Add-To-Agg $a "SCF_content_words_total" $r.SCFContentTotalWordsNum
    Add-To-Agg $a "SCF_content_ratio" $r.SCFContentTotalWordsRatio
    Add-To-Agg $a "SCF_sentence_total" $r.SCFKeyTotalSentNum
    Add-To-Agg $a "SCF_sentence_ratio" $r.SCFKeyTotalSentRatio
}

Write-Log "Aggregating digital SCF detail statistics."
$detailMap = @{}
foreach ($r in Import-Csv -Path $DigitalDetailPath) {
    $key = Key-Of $r.Symbol $r.EndDate
    if (-not $baseKeys.ContainsKey($key)) { continue }
    if (-not $detailMap.ContainsKey($key)) {
        $detailMap[$key] = @{
            rows = 0
            DigitalContentWords_total = 0.0
            DigitalContentRatio_total = 0.0
            DigitalSentence_total = 0.0
            DigitalSentenceRatio_total = 0.0
            AI_DigitalContentWords = 0.0
            Blockchain_DigitalContentWords = 0.0
            CloudComputing_DigitalContentWords = 0.0
            BigData_DigitalContentWords = 0.0
            BroadDigital_DigitalContentWords = 0.0
            DigitalApplication_ContentWords = 0.0
            AI_DigitalContentRatio = 0.0
            Blockchain_DigitalContentRatio = 0.0
            CloudComputing_DigitalContentRatio = 0.0
            BigData_DigitalContentRatio = 0.0
            BroadDigital_DigitalContentRatio = 0.0
            DigitalApplication_ContentRatio = 0.0
        }
    }
    $a = $detailMap[$key]
    $a.rows++
    Add-To-Agg $a "DigitalContentWords_total" $r.ContentWordCountNum
    Add-To-Agg $a "DigitalContentRatio_total" $r.ContentWordRatio
    Add-To-Agg $a "DigitalSentence_total" $r.KeyWordSentenceNum
    Add-To-Agg $a "DigitalSentenceRatio_total" $r.ComboKeySentRatio
    $codes = Get-Code-List $r.SCFDigitalCode
    foreach ($c in $codes) {
        if ($c -eq "1") {
            Add-To-Agg $a "AI_DigitalContentWords" $r.ContentWordCountNum
            Add-To-Agg $a "AI_DigitalContentRatio" $r.ContentWordRatio
        } elseif ($c -eq "2") {
            Add-To-Agg $a "Blockchain_DigitalContentWords" $r.ContentWordCountNum
            Add-To-Agg $a "Blockchain_DigitalContentRatio" $r.ContentWordRatio
        } elseif ($c -eq "3") {
            Add-To-Agg $a "CloudComputing_DigitalContentWords" $r.ContentWordCountNum
            Add-To-Agg $a "CloudComputing_DigitalContentRatio" $r.ContentWordRatio
        } elseif ($c -eq "4") {
            Add-To-Agg $a "BigData_DigitalContentWords" $r.ContentWordCountNum
            Add-To-Agg $a "BigData_DigitalContentRatio" $r.ContentWordRatio
        } elseif ($c -eq "5") {
            Add-To-Agg $a "BroadDigital_DigitalContentWords" $r.ContentWordCountNum
            Add-To-Agg $a "BroadDigital_DigitalContentRatio" $r.ContentWordRatio
        } elseif ($c -eq "6") {
            Add-To-Agg $a "DigitalApplication_ContentWords" $r.ContentWordCountNum
            Add-To-Agg $a "DigitalApplication_ContentRatio" $r.ContentWordRatio
        }
    }
}

Write-Log "Loading low-carbon extension map."
$lowMap = @{}
foreach ($r in Import-Csv -Path $LowCarbonPath) {
    $key = Key-Of $r.firm_id $r.year
    if ($baseKeys.ContainsKey($key)) { $lowMap[$key] = $r }
}

$extras = @{}
$v3Fields = @(
    "SCF_keyword_total","SCF_keyword_ratio",
    "GSC_word_freq_annual","GSC_sentence_freq_annual",
    "Carbon_word_freq_annual","Carbon_sentence_freq_annual",
    "GreenTalk_raw","GSC_action_score","Env_treat_expense",
    "Carbon_reduction","GreenAction_raw","Greenwashing_raw"
)
$bizFields = @(
    "SCF_business_rows","SCF_keyword_total_biz","SCF_keyword_ratio_biz",
    "SCF_content_words_total","SCF_content_ratio","SCF_sentence_total","SCF_sentence_ratio"
)
$detailFields = @(
    "DigitalDetail_rows","DigitalContentWords_total","DigitalContentRatio_total",
    "DigitalSentence_total","DigitalSentenceRatio_total",
    "AI_DigitalContentWords","AI_DigitalContentRatio",
    "Blockchain_DigitalContentWords","Blockchain_DigitalContentRatio",
    "CloudComputing_DigitalContentWords","CloudComputing_DigitalContentRatio",
    "BigData_DigitalContentWords","BigData_DigitalContentRatio",
    "BroadDigital_DigitalContentWords","BroadDigital_DigitalContentRatio",
    "DigitalApplication_ContentWords","DigitalApplication_ContentRatio"
)
$derivedTextFields = @(
    "SCF_keyword_log","SCF_keyword_any","SCF_keyword_ratio_log",
    "SCF_content_ratio_log","SCF_sentence_ratio_log",
    "DigitalContentWords_log","DigitalContentRatio_log",
    "AI_DigitalContentWords_log","AI_DigitalContentRatio_log",
    "BigData_DigitalContentRatio_log","Blockchain_DigitalContentRatio_log",
    "CloudComputing_DigitalContentRatio_log"
)
$lowFields = @(
    "CEmission","CemissionIntensity","ln_CEmission","ln_CemissionIntensity",
    "ln_CemissionIntensity_w","ln_CEmission_w","CemissionIntensity_w","CEmission_w",
    "Firm_AITechnology","FirmDigitalTotal","ln_FirmDigitalTotal","FirmDigitalAny",
    "FirmDigitalTotal_w","ln_FirmDigitalTotal_w","DigitalSCF_x_FirmDigital","GreenSupplyChainDemo"
)

Write-Log "Building extension values by firm-year."
$matchV3 = 0
$matchBiz = 0
$matchDetail = 0
$matchLow = 0
foreach ($r in $rows) {
    $key = Key-Of $r.firm_id $r.year
    $extras[$key] = @{}

    if ($v3Map.ContainsKey($key)) {
        $matchV3++
        $v3 = $v3Map[$key]
        foreach ($f in $v3Fields) { $extras[$key][$f] = $v3.$f }
    } else {
        foreach ($f in $v3Fields) { $extras[$key][$f] = "" }
    }
    $extras[$key]["SCF_keyword_log"] = Ln1p $extras[$key]["SCF_keyword_total"]
    $scfTotal = To-Double $extras[$key]["SCF_keyword_total"]
    if ($null -ne $scfTotal -and $scfTotal -gt 0) { $extras[$key]["SCF_keyword_any"] = "1" } else { $extras[$key]["SCF_keyword_any"] = "0" }
    $extras[$key]["SCF_keyword_ratio_log"] = Ln1p $extras[$key]["SCF_keyword_ratio"]

    if ($bizMap.ContainsKey($key)) {
        $matchBiz++
        $b = $bizMap[$key]
        $extras[$key]["SCF_business_rows"] = [string]$b.rows
        foreach ($f in @("SCF_keyword_total_biz","SCF_keyword_ratio_biz","SCF_content_words_total","SCF_content_ratio","SCF_sentence_total","SCF_sentence_ratio")) {
            $extras[$key][$f] = Format-Num $b[$f]
        }
    } else {
        foreach ($f in $bizFields) { $extras[$key][$f] = "" }
    }
    $extras[$key]["SCF_content_ratio_log"] = Ln1p $extras[$key]["SCF_content_ratio"]
    $extras[$key]["SCF_sentence_ratio_log"] = Ln1p $extras[$key]["SCF_sentence_ratio"]

    if ($detailMap.ContainsKey($key)) {
        $matchDetail++
        $d = $detailMap[$key]
        $extras[$key]["DigitalDetail_rows"] = [string]$d.rows
        foreach ($f in @("DigitalContentWords_total","DigitalContentRatio_total","DigitalSentence_total","DigitalSentenceRatio_total","AI_DigitalContentWords","AI_DigitalContentRatio","Blockchain_DigitalContentWords","Blockchain_DigitalContentRatio","CloudComputing_DigitalContentWords","CloudComputing_DigitalContentRatio","BigData_DigitalContentWords","BigData_DigitalContentRatio","BroadDigital_DigitalContentWords","BroadDigital_DigitalContentRatio","DigitalApplication_ContentWords","DigitalApplication_ContentRatio")) {
            $extras[$key][$f] = Format-Num $d[$f]
        }
    } else {
        foreach ($f in $detailFields) { $extras[$key][$f] = "" }
    }
    $extras[$key]["DigitalContentWords_log"] = Ln1p $extras[$key]["DigitalContentWords_total"]
    $extras[$key]["DigitalContentRatio_log"] = Ln1p $extras[$key]["DigitalContentRatio_total"]
    $extras[$key]["AI_DigitalContentWords_log"] = Ln1p $extras[$key]["AI_DigitalContentWords"]
    $extras[$key]["AI_DigitalContentRatio_log"] = Ln1p $extras[$key]["AI_DigitalContentRatio"]
    $extras[$key]["BigData_DigitalContentRatio_log"] = Ln1p $extras[$key]["BigData_DigitalContentRatio"]
    $extras[$key]["Blockchain_DigitalContentRatio_log"] = Ln1p $extras[$key]["Blockchain_DigitalContentRatio"]
    $extras[$key]["CloudComputing_DigitalContentRatio_log"] = Ln1p $extras[$key]["CloudComputing_DigitalContentRatio"]

    if ($lowMap.ContainsKey($key)) {
        $matchLow++
        $low = $lowMap[$key]
        foreach ($f in $lowFields) { $extras[$key][$f] = $low.$f }
    } else {
        foreach ($f in $lowFields) { $extras[$key][$f] = "" }
    }
}
Write-Log "Matched rows: v3=$matchV3, business=$matchBiz, digital_detail=$matchDetail, lowcarbon=$matchLow"

Write-Log "Computing residual greenwashing and high-greenwashing dummies."
$stats = @{}
foreach ($r in $rows) {
    $yr = [string]$r.year
    $x = To-Double $r.GreenAction_log_w
    $y = To-Double $r.GreenTalk_log_w
    if ($null -eq $x -or $null -eq $y) { continue }
    if (-not $stats.ContainsKey($yr)) { $stats[$yr] = @{ n=0; sumX=0.0; sumY=0.0; sumXX=0.0; sumXY=0.0 } }
    $s = $stats[$yr]
    $s.n++
    $s.sumX += $x
    $s.sumY += $y
    $s.sumXX += $x * $x
    $s.sumXY += $x * $y
}
$coef = @{}
foreach ($yr in $stats.Keys) {
    $s = $stats[$yr]
    $den = $s.sumXX - ($s.sumX * $s.sumX / $s.n)
    if ((Abs-Val $den) -lt 1e-12) { $b = 0.0 } else { $b = ($s.sumXY - ($s.sumX * $s.sumY / $s.n)) / $den }
    $a = ($s.sumY / $s.n) - $b * ($s.sumX / $s.n)
    $coef[$yr] = @{ a=$a; b=$b }
}
$residsAll = @()
$gwByYear = @{}
$residByYear = @{}
foreach ($r in $rows) {
    $key = Key-Of $r.firm_id $r.year
    $yr = [string]$r.year
    $x = To-Double $r.GreenAction_log_w
    $y = To-Double $r.GreenTalk_log_w
    if ($null -ne $x -and $null -ne $y -and $coef.ContainsKey($yr)) {
        $resid = $y - ($coef[$yr].a + $coef[$yr].b * $x)
        $extras[$key]["Greenwashing_resid"] = Format-Num $resid
        $residsAll += $resid
        if (-not $residByYear.ContainsKey($yr)) { $residByYear[$yr] = @() }
        $residByYear[$yr] += $resid
    } else {
        $extras[$key]["Greenwashing_resid"] = ""
    }
    $gw = To-Double $r.Greenwashing_log_w
    if ($null -ne $gw) {
        if (-not $gwByYear.ContainsKey($yr)) { $gwByYear[$yr] = @() }
        $gwByYear[$yr] += $gw
    }
}
$p1 = Get-Percentile $residsAll 0.01
$p99 = Get-Percentile $residsAll 0.99
$gwQ75 = @{}
$residQ75 = @{}
foreach ($yr in $gwByYear.Keys) { $gwQ75[$yr] = Get-Percentile $gwByYear[$yr] 0.75 }
foreach ($yr in $residByYear.Keys) { $residQ75[$yr] = Get-Percentile $residByYear[$yr] 0.75 }
foreach ($r in $rows) {
    $key = Key-Of $r.firm_id $r.year
    $yr = [string]$r.year
    $rv = To-Double $extras[$key]["Greenwashing_resid"]
    if ($null -eq $rv) {
        $extras[$key]["Greenwashing_resid_w"] = ""
        $extras[$key]["HighGreenwashing_resid_q75_year"] = ""
    } else {
        if ($rv -lt $p1) { $rv = $p1 }
        if ($rv -gt $p99) { $rv = $p99 }
        $extras[$key]["Greenwashing_resid_w"] = Format-Num $rv
        if ($residQ75.ContainsKey($yr) -and $rv -ge $residQ75[$yr]) { $extras[$key]["HighGreenwashing_resid_q75_year"] = "1" } else { $extras[$key]["HighGreenwashing_resid_q75_year"] = "0" }
    }
    $gw = To-Double $r.Greenwashing_log_w
    if ($null -eq $gw -or -not $gwQ75.ContainsKey($yr)) {
        $extras[$key]["HighGreenwashing_q75_year"] = ""
    } elseif ($gw -ge $gwQ75[$yr]) {
        $extras[$key]["HighGreenwashing_q75_year"] = "1"
    } else {
        $extras[$key]["HighGreenwashing_q75_year"] = "0"
    }
}

Write-Log "Computing adoption timing and lags."
$firstDigital = @{}
$firstAI = @{}
foreach ($r in $rows) {
    $fid = [string]$r.firm_id
    $yr = To-Int $r.year
    if ([string]$r.Digital_SCF -eq "1") {
        if (-not $firstDigital.ContainsKey($fid) -or $yr -lt $firstDigital[$fid]) { $firstDigital[$fid] = $yr }
    }
    if ([string]$r.AI_SCF -eq "1") {
        if (-not $firstAI.ContainsKey($fid) -or $yr -lt $firstAI[$fid]) { $firstAI[$fid] = $yr }
    }
}
$lagVars = @(
    "Digital_SCF","AI_SCF","BigData_SCF","Blockchain_SCF","CloudComputing_SCF",
    "SCF_keyword_log","SCF_keyword_ratio","SCF_keyword_ratio_log",
    "DigitalContentRatio_log","AI_DigitalContentRatio_log",
    "ln_TotalAssets_w","ROA_w","AssetLiabilityRatio_w","CurrentRatio_w",
    "OperatingRevenueGrowth_w","BankLoanRatio_w","CashFlowToAssets_w","SA_w",
    "SupplyChainConcentration_w","Transparency_proxy_w"
)
foreach ($r in $rows) {
    $key = Key-Of $r.firm_id $r.year
    $fid = [string]$r.firm_id
    $yr = To-Int $r.year
    if ($firstDigital.ContainsKey($fid)) {
        $fy = $firstDigital[$fid]
        $extras[$key]["Digital_FirstYear"] = [string]$fy
        $event = $yr - $fy
        $extras[$key]["Digital_EventTime"] = [string]$event
        if ($event -ge 0) { $extras[$key]["Post_Digital_SCF"] = "1" } else { $extras[$key]["Post_Digital_SCF"] = "0" }
    } else {
        $extras[$key]["Digital_FirstYear"] = ""
        $extras[$key]["Digital_EventTime"] = ""
        $extras[$key]["Post_Digital_SCF"] = "0"
    }
    if ($firstAI.ContainsKey($fid)) {
        $fy = $firstAI[$fid]
        $extras[$key]["AI_FirstYear"] = [string]$fy
        $event = $yr - $fy
        $extras[$key]["AI_EventTime"] = [string]$event
        if ($event -ge 0) { $extras[$key]["Post_AI_SCF"] = "1" } else { $extras[$key]["Post_AI_SCF"] = "0" }
    } else {
        $extras[$key]["AI_FirstYear"] = ""
        $extras[$key]["AI_EventTime"] = ""
        $extras[$key]["Post_AI_SCF"] = "0"
    }
    $prevKey = Key-Of $fid ($yr - 1)
    $nextKey = Key-Of $fid ($yr + 1)
    $prev = $null
    $next = $null
    if ($rowMap.ContainsKey($prevKey)) { $prev = $rowMap[$prevKey] }
    if ($rowMap.ContainsKey($nextKey)) { $next = $rowMap[$nextKey] }

    if ($null -ne $prev) {
        $extras[$key]["L1_Digital_SCF"] = $prev.Digital_SCF
        $extras[$key]["L1_AI_SCF"] = $prev.AI_SCF
        $extras[$key]["L1_BigData_SCF"] = $prev.BigData_SCF
        $extras[$key]["L1_Blockchain_SCF"] = $prev.Blockchain_SCF
        $extras[$key]["L1_CloudComputing_SCF"] = $prev.CloudComputing_SCF
        $extras[$key]["L1_ln_TotalAssets_w"] = $prev.ln_TotalAssets_w
        $extras[$key]["L1_ROA_w"] = $prev.ROA_w
        $extras[$key]["L1_AssetLiabilityRatio_w"] = $prev.AssetLiabilityRatio_w
        $extras[$key]["L1_CurrentRatio_w"] = $prev.CurrentRatio_w
        $extras[$key]["L1_OperatingRevenueGrowth_w"] = $prev.OperatingRevenueGrowth_w
        $extras[$key]["L1_BankLoanRatio_w"] = $prev.BankLoanRatio_w
        $extras[$key]["L1_CashFlowToAssets_w"] = $prev.CashFlowToAssets_w
        $extras[$key]["L1_SA_w"] = $prev.SA_w
        $extras[$key]["L1_SupplyChainConcentration_w"] = $prev.SupplyChainConcentration_w
        $extras[$key]["L1_Transparency_proxy_w"] = $prev.Transparency_proxy_w
    } else {
        foreach ($v in @("Digital_SCF","AI_SCF","BigData_SCF","Blockchain_SCF","CloudComputing_SCF","ln_TotalAssets_w","ROA_w","AssetLiabilityRatio_w","CurrentRatio_w","OperatingRevenueGrowth_w","BankLoanRatio_w","CashFlowToAssets_w","SA_w","SupplyChainConcentration_w","Transparency_proxy_w")) {
            $extras[$key]["L1_$v"] = ""
        }
    }
    if ($extras.ContainsKey($prevKey)) {
        $extras[$key]["L1_SCF_keyword_log"] = $extras[$prevKey]["SCF_keyword_log"]
        $extras[$key]["L1_SCF_keyword_ratio"] = $extras[$prevKey]["SCF_keyword_ratio"]
        $extras[$key]["L1_SCF_keyword_ratio_log"] = $extras[$prevKey]["SCF_keyword_ratio_log"]
        $extras[$key]["L1_DigitalContentRatio_log"] = $extras[$prevKey]["DigitalContentRatio_log"]
        $extras[$key]["L1_AI_DigitalContentRatio_log"] = $extras[$prevKey]["AI_DigitalContentRatio_log"]
    } else {
        $extras[$key]["L1_SCF_keyword_log"] = ""
        $extras[$key]["L1_SCF_keyword_ratio"] = ""
        $extras[$key]["L1_SCF_keyword_ratio_log"] = ""
        $extras[$key]["L1_DigitalContentRatio_log"] = ""
        $extras[$key]["L1_AI_DigitalContentRatio_log"] = ""
    }
    if ($null -ne $next) {
        $extras[$key]["F1_Digital_SCF"] = $next.Digital_SCF
        $extras[$key]["F1_AI_SCF"] = $next.AI_SCF
    } else {
        $extras[$key]["F1_Digital_SCF"] = ""
        $extras[$key]["F1_AI_SCF"] = ""
    }
}

$extraHeaders = @(
    "SCF_keyword_total",
    "SCF_keyword_ratio",
    "SCF_keyword_log",
    "SCF_keyword_any",
    "SCF_keyword_ratio_log",
    "DigitalContentRatio_total",
    "DigitalContentRatio_log",
    "AI_DigitalContentRatio",
    "AI_DigitalContentRatio_log",
    "BigData_DigitalContentRatio",
    "Blockchain_DigitalContentRatio",
    "CloudComputing_DigitalContentRatio",
    "Greenwashing_resid",
    "Greenwashing_resid_w",
    "HighGreenwashing_q75_year",
    "HighGreenwashing_resid_q75_year",
    "Digital_FirstYear",
    "Post_Digital_SCF",
    "Digital_EventTime",
    "AI_FirstYear",
    "Post_AI_SCF",
    "AI_EventTime",
    "ln_CemissionIntensity_w",
    "ln_CEmission_w",
    "CemissionIntensity_w",
    "CEmission_w",
    "FirmDigitalTotal_w",
    "ln_FirmDigitalTotal_w",
    "FirmDigitalAny",
    "GreenSupplyChainDemo"
) + ($lagVars | ForEach-Object { "L1_$_" }) + @("F1_Digital_SCF","F1_AI_SCF")
$extraHeaders = @($extraHeaders | Select-Object -Unique)
$finalHeaders = @($baseHeaders + $extraHeaders)

Write-Log "Writing final CSV."
$headerLine = (($finalHeaders | ForEach-Object { Csv-Escape $_ }) -join ",")
Set-Content -Path $OutPath -Value $headerLine -Encoding UTF8
$chunk = @()
$chunkSize = 5000
$written = 0
foreach ($r in $rows) {
    $key = Key-Of $r.firm_id $r.year
    $vals = @("") * $finalHeaders.Count
    $idx = 0
    foreach ($h in $baseHeaders) {
        $vals[$idx] = Csv-Escape $r.$h
        $idx++
    }
    foreach ($h in $extraHeaders) {
        $vals[$idx] = Csv-Escape (Extra-Get $extras $key $h)
        $idx++
    }
    $chunk += ($vals -join ",")
    $written++
    if ($chunk.Count -ge $chunkSize) {
        Add-Content -Path $OutPath -Value $chunk -Encoding UTF8
        $chunk = @()
    }
}
if ($chunk.Count -gt 0) { Add-Content -Path $OutPath -Value $chunk -Encoding UTF8 }
Write-Log "CSV rows written: $written"

Write-Log "Creating quality summaries and reports."
$firmSet = @{}
$years = @()
foreach ($r in $rows) {
    $firmSet[[string]$r.firm_id] = 1
    if ($years -notcontains [string]$r.year) { $years += [string]$r.year }
}
$years = $years | Sort-Object
$digitalOnes = @($rows | Where-Object { [string]$_.Digital_SCF -eq "1" }).Count
$aiOnes = @($rows | Where-Object { [string]$_.AI_SCF -eq "1" }).Count
$lagDigitalNonmissing = 0
$lagAINonmissing = 0
$residNonmissing = 0
$lowCarbonNonmissing = 0
$firmDigitalNonmissing = 0
foreach ($r in $rows) {
    $key = Key-Of $r.firm_id $r.year
    if ((Extra-Get $extras $key "L1_Digital_SCF") -ne "") { $lagDigitalNonmissing++ }
    if ((Extra-Get $extras $key "L1_AI_SCF") -ne "") { $lagAINonmissing++ }
    if ((Extra-Get $extras $key "Greenwashing_resid_w") -ne "") { $residNonmissing++ }
    if ((Extra-Get $extras $key "ln_CemissionIntensity_w") -ne "") { $lowCarbonNonmissing++ }
    if ((Extra-Get $extras $key "ln_FirmDigitalTotal_w") -ne "") { $firmDigitalNonmissing++ }
}

$summaryLines = @('"year","n","firms","Digital_SCF_1","AI_SCF_1","Greenwashing_nonmissing","Residual_greenwashing_nonmissing","LowCarbon_nonmissing"')
foreach ($yr in $years) {
    $n = 0; $fset = @{}; $d1=0; $a1=0; $gwN=0; $resN=0; $lowN=0
    foreach ($r in $rows) {
        if ([string]$r.year -ne [string]$yr) { continue }
        $n++; $fset[[string]$r.firm_id] = 1
        if ([string]$r.Digital_SCF -eq "1") { $d1++ }
        if ([string]$r.AI_SCF -eq "1") { $a1++ }
        if ($r.Greenwashing_log_w -ne "") { $gwN++ }
        $key = Key-Of $r.firm_id $r.year
        if ((Extra-Get $extras $key "Greenwashing_resid_w") -ne "") { $resN++ }
        if ((Extra-Get $extras $key "ln_CemissionIntensity_w") -ne "") { $lowN++ }
    }
    $summaryLines += ('"{0}","{1}","{2}","{3}","{4}","{5}","{6}","{7}"' -f $yr,$n,$fset.Count,$d1,$a1,$gwN,$resN,$lowN)
}
Set-Content -Path $YearSummaryPath -Value $summaryLines -Encoding UTF8

$checkVars = @(
    "Digital_SCF","AI_SCF","Greenwashing_log_w","Greenwashing_resid_w",
    "HighGreenwashing_q75_year","GreenTalk_log_w","GreenAction_log_w",
    "L1_Digital_SCF","L1_AI_SCF","L1_ln_TotalAssets_w","L1_ROA_w",
    "SCF_keyword_ratio","DigitalContentRatio_total","SA_w","Transparency_proxy_w",
    "ProvidedTradeCredit_to_assets_w","ln_CemissionIntensity_w","ln_FirmDigitalTotal_w","GreenSupplyChainDemo"
)
$missingLines = @('"variable","nonmissing","missing","nonmissing_rate"')
foreach ($v in $checkVars) {
    $non = 0
    foreach ($r in $rows) {
        $key = Key-Of $r.firm_id $r.year
        $val = Var-Get $rowMap $extras $key $v
        if ($val -ne "" -and $null -ne $val) { $non++ }
    }
    $miss = $rows.Count - $non
    $rate = if ($rows.Count -gt 0) { $non / $rows.Count } else { 0 }
    $missingLines += ('"{0}","{1}","{2}","{3}"' -f $v,$non,$miss,$rate)
}
Set-Content -Path $MissingSummaryPath -Value $missingLines -Encoding UTF8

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
    "| Rows | $($rows.Count) |",
    "| Firms | $($firmSet.Count) |",
    "| Years | $($years -join ', ') |",
    "| Duplicate firm-years in base | $duplicateCount |",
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
    "- Main treatment timing: Digital_SCF, AI_SCF, lagged L1_* variables, adoption year, post-adoption flags, and event time.",
    "- Text-intensity robustness: SCF keyword frequency/ratio, SCF content ratio, digital SCF content ratio, and technology-specific ratios.",
    "- Greenwashing alternatives: log-difference greenwashing, residual greenwashing, and within-year high-greenwashing dummies.",
    "- Extension outcomes: carbon emission intensity, total carbon emissions, green supply chain demo, and corporate digital transformation.",
    "",
    "## Important caveats",
    "",
    "- Digital_SCF remains better suited as the main treatment than AI_SCF because AI observations are sparse.",
    "- SCF_keyword_ratio and digital-content ratios are already normalized by source text length, but a standalone total annual-report word-count control is not available in current cleaned files.",
    "- Greenwashing_resid_w is a first-pass within-year residual of GreenTalk_log_w on GreenAction_log_w. It is useful as an alternative outcome, not as a full solution to identification.",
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
    "| SCF_keyword_ratio | SCF keyword frequency ratio normalized by source text length | Text-length-adjusted robustness |",
    "| SCF_keyword_log | ln(1 + SCF keyword total), computed with a pure PowerShell log approximation due local policy restrictions | Continuous SCF intensity |",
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

Write-Log "Final panel written: $OutPath"
Write-Log "Quality report written: $QualityPath"
Write-Log "Dictionary written: $DictPath"
Write-Log "Done."
