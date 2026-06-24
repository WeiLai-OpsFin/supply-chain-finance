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
$LogPath = Join-Path $LogDir "build_final_panel_v1_log.txt"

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
    $ln = Ln-Positive (1.0 + $x)
    return Format-Num $ln
}

function Add-Or-Set {
    param($Obj, [string]$Name, $Value)
    if ($Obj.PSObject.Properties.Name -contains $Name) {
        $Obj.$Name = $Value
    } else {
        $Obj | Add-Member -NotePropertyName $Name -NotePropertyValue $Value
    }
}

function Key-Of {
    param($Firm, $Year)
    return "$Firm|$Year"
}

function Get-Percentile {
    param([double[]]$Values, [double]$P)
    if ($null -eq $Values -or $Values.Count -eq 0) { return $null }
    $sorted = $Values | Sort-Object
    $rawIdx = ($sorted.Count - 1) * $P
    $idx = 0
    while (($idx + 1) -le $rawIdx) { $idx++ }
    if ($idx -lt 0) { $idx = 0 }
    if ($idx -ge $sorted.Count) { $idx = $sorted.Count - 1 }
    return [double]$sorted[$idx]
}

function Solve-LinearSystem {
    param([double[,]]$A, [double[]]$B)
    $n = $B.Length
    $M = New-Object 'double[,]' $n, $n
    $Y = New-Object 'double[]' $n
    for ($i = 0; $i -lt $n; $i++) {
        $Y[$i] = $B[$i]
        for ($j = 0; $j -lt $n; $j++) { $M[$i,$j] = $A[$i,$j] }
    }

    for ($col = 0; $col -lt $n; $col++) {
        $pivot = $col
        $pivotValue = $M[$col,$col]
        $maxAbs = Abs-Val $pivotValue
        for ($r = $col + 1; $r -lt $n; $r++) {
            $candidateValue = $M[$r,$col]
            $v = Abs-Val $candidateValue
            if ($v -gt $maxAbs) {
                $maxAbs = $v
                $pivot = $r
            }
        }
        if ($maxAbs -lt 1e-12) { return $null }
        if ($pivot -ne $col) {
            for ($c = 0; $c -lt $n; $c++) {
                $tmp = $M[$col,$c]
                $M[$col,$c] = $M[$pivot,$c]
                $M[$pivot,$c] = $tmp
            }
            $tmpY = $Y[$col]
            $Y[$col] = $Y[$pivot]
            $Y[$pivot] = $tmpY
        }

        $p = $M[$col,$col]
        for ($c = $col; $c -lt $n; $c++) { $M[$col,$c] = $M[$col,$c] / $p }
        $Y[$col] = $Y[$col] / $p

        for ($r = 0; $r -lt $n; $r++) {
            if ($r -eq $col) { continue }
            $factor = $M[$r,$col]
            if ((Abs-Val $factor) -lt 1e-20) { continue }
            for ($c = $col; $c -lt $n; $c++) {
                $M[$r,$c] = $M[$r,$c] - $factor * $M[$col,$c]
            }
            $Y[$r] = $Y[$r] - $factor * $Y[$col]
        }
    }
    return $Y
}

function Get-XVector {
    param($Row, [string[]]$Predictors, [int[]]$YearDummies)
    $xs = @(1.0)
    foreach ($p in $Predictors) {
        $v = To-Double $Row.$p
        if ($null -eq $v) { return $null }
        $xs += [double]$v
    }
    $yr = To-Int $Row.year
    if ($null -eq $yr) { return $null }
    foreach ($dy in $YearDummies) {
        if ($yr -eq $dy) { $xs += 1.0 } else { $xs += 0.0 }
    }
    return $xs
}

function Add-Residual-Greenwashing {
    param([object[]]$Rows)
    $valid = 0
    $stats = @{}
    foreach ($r in $Rows) {
        $yr = [string]$r.year
        $x = To-Double $r.GreenAction_log_w
        $y = To-Double $r.GreenTalk_log_w
        if ($null -eq $x -or $null -eq $y) { continue }
        if (-not $stats.ContainsKey($yr)) {
            $stats[$yr] = @{ n = 0; sumX = 0.0; sumY = 0.0; sumXX = 0.0; sumXY = 0.0 }
        }
        $s = $stats[$yr]
        $s.n++
        $s.sumX += $x
        $s.sumY += $y
        $s.sumXX += $x * $x
        $s.sumXY += $x * $y
        $valid++
    }

    $coef = @{}
    foreach ($yr in $stats.Keys) {
        $s = $stats[$yr]
        if ($s.n -lt 2) { continue }
        $den = $s.sumXX - ($s.sumX * $s.sumX / $s.n)
        if ((Abs-Val $den) -lt 1e-12) {
            $b = 0.0
        } else {
            $b = ($s.sumXY - ($s.sumX * $s.sumY / $s.n)) / $den
        }
        $a = ($s.sumY / $s.n) - $b * ($s.sumX / $s.n)
        $coef[$yr] = @{ a = $a; b = $b }
    }

    $resids = @()
    foreach ($r in $Rows) {
        $yr = [string]$r.year
        $x = To-Double $r.GreenAction_log_w
        $y = To-Double $r.GreenTalk_log_w
        if ($null -eq $x -or $null -eq $y -or -not $coef.ContainsKey($yr)) {
            Add-Or-Set $r "Greenwashing_resid" ""
            continue
        }
        $fit = $coef[$yr].a + $coef[$yr].b * $x
        $resid = $y - $fit
        Add-Or-Set $r "Greenwashing_resid" (Format-Num $resid)
        $resids += $resid
    }

    $p1 = Get-Percentile -Values $resids -P 0.01
    $p99 = Get-Percentile -Values $resids -P 0.99
    foreach ($r in $Rows) {
        $v = To-Double $r.Greenwashing_resid
        if ($null -eq $v) {
            Add-Or-Set $r "Greenwashing_resid_w" ""
        } else {
            if ($v -lt $p1) { $v = $p1 }
            if ($v -gt $p99) { $v = $p99 }
            Add-Or-Set $r "Greenwashing_resid_w" (Format-Num $v)
        }
    }
    return @{ valid = $valid; success = $true; p1 = $p1; p99 = $p99 }
}

function Add-Year-Top-Dummy {
    param([object[]]$Rows, [string]$SourceVar, [string]$OutVar)
    $valuesByYear = @{}
    foreach ($r in $Rows) {
        $yr = [string]$r.year
        $v = To-Double $r.$SourceVar
        if ($null -eq $v) { continue }
        if (-not $valuesByYear.ContainsKey($yr)) {
            $valuesByYear[$yr] = @()
        }
        $valuesByYear[$yr] += $v
    }

    $q75ByYear = @{}
    foreach ($yr in $valuesByYear.Keys) {
        $q75ByYear[$yr] = Get-Percentile -Values $valuesByYear[$yr] -P 0.75
    }

    foreach ($r in $Rows) {
        $yr = [string]$r.year
        $v = To-Double $r.$SourceVar
        if ($null -eq $v -or -not $q75ByYear.ContainsKey($yr)) {
            Add-Or-Set $r $OutVar ""
        } elseif ($v -ge [double]$q75ByYear[$yr]) {
            Add-Or-Set $r $OutVar "1"
        } else {
            Add-Or-Set $r $OutVar "0"
        }
    }
}

function Get-Code-List {
    param($Value)
    if ($null -eq $Value) { return @() }
    $s = [string]$Value
    if ([string]::IsNullOrWhiteSpace($s)) { return @() }
    return @($s -split "[;锛?锛屻€乗s]+" | Where-Object { $_ -ne "" })
}

function Add-To-Agg {
    param($Agg, [string]$Name, $Value)
    $v = To-Double $Value
    if ($null -eq $v) { return }
    if (-not $Agg.ContainsKey($Name)) { $Agg[$Name] = 0.0 }
    $Agg[$Name] = [double]$Agg[$Name] + $v
}

if (Test-Path $LogPath) {
    Add-Content -Path $LogPath -Value "" -Encoding UTF8
    Add-Content -Path $LogPath -Value "===== New run =====" -Encoding UTF8
}
Write-Log "Start building final panel v1."
Write-Log "Base path: $BasePath"

if (-not (Test-Path $BasePath)) { throw "Base file not found: $BasePath" }

$rows = @(Import-Csv -Path $BasePath)
Write-Log "Loaded base rows: $($rows.Count)"

$baseKeyCheck = @{}
$duplicateCount = 0
foreach ($r in $rows) {
    $key = Key-Of $r.firm_id $r.year
    if ($baseKeyCheck.ContainsKey($key)) { $duplicateCount++ } else { $baseKeyCheck[$key] = 1 }
}
Write-Log "Base duplicate firm-year count: $duplicateCount"

Write-Log "Loading v3 greenwashing/text panel."
$v3Map = @{}
foreach ($r in Import-Csv -Path $V3Path) {
    $key = Key-Of $r.firm_id $r.year
    $v3Map[$key] = $r
}

Write-Log "Loading SCF business text statistics."
$bizMap = @{}
foreach ($r in Import-Csv -Path $BusinessPath) {
    $key = Key-Of $r.Symbol $r.EndDate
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

Write-Log "Loading digital SCF detail statistics."
$detailMap = @{}
foreach ($r in Import-Csv -Path $DigitalDetailPath) {
    $key = Key-Of $r.Symbol $r.EndDate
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
        switch ($c) {
            "1" {
                Add-To-Agg $a "AI_DigitalContentWords" $r.ContentWordCountNum
                Add-To-Agg $a "AI_DigitalContentRatio" $r.ContentWordRatio
            }
            "2" {
                Add-To-Agg $a "Blockchain_DigitalContentWords" $r.ContentWordCountNum
                Add-To-Agg $a "Blockchain_DigitalContentRatio" $r.ContentWordRatio
            }
            "3" {
                Add-To-Agg $a "CloudComputing_DigitalContentWords" $r.ContentWordCountNum
                Add-To-Agg $a "CloudComputing_DigitalContentRatio" $r.ContentWordRatio
            }
            "4" {
                Add-To-Agg $a "BigData_DigitalContentWords" $r.ContentWordCountNum
                Add-To-Agg $a "BigData_DigitalContentRatio" $r.ContentWordRatio
            }
            "5" {
                Add-To-Agg $a "BroadDigital_DigitalContentWords" $r.ContentWordCountNum
                Add-To-Agg $a "BroadDigital_DigitalContentRatio" $r.ContentWordRatio
            }
            "6" {
                Add-To-Agg $a "DigitalApplication_ContentWords" $r.ContentWordCountNum
                Add-To-Agg $a "DigitalApplication_ContentRatio" $r.ContentWordRatio
            }
        }
    }
}

Write-Log "Loading low-carbon and corporate digital transformation extension panel."
$lowMap = @{}
foreach ($r in Import-Csv -Path $LowCarbonPath) {
    $key = Key-Of $r.firm_id $r.year
    $lowMap[$key] = $r
}

$v3Fields = @(
    "SCF_keyword_total",
    "SCF_keyword_ratio",
    "GSC_word_freq_annual",
    "GSC_sentence_freq_annual",
    "Carbon_word_freq_annual",
    "Carbon_sentence_freq_annual",
    "GreenTalk_raw",
    "GSC_action_score",
    "Env_treat_expense",
    "Carbon_reduction",
    "GreenAction_raw",
    "Greenwashing_raw"
)

$bizFields = @(
    "SCF_keyword_total_biz",
    "SCF_keyword_ratio_biz",
    "SCF_content_words_total",
    "SCF_content_ratio",
    "SCF_sentence_total",
    "SCF_sentence_ratio"
)

$detailFields = @(
    "DigitalDetail_rows",
    "DigitalContentWords_total",
    "DigitalContentRatio_total",
    "DigitalSentence_total",
    "DigitalSentenceRatio_total",
    "AI_DigitalContentWords",
    "AI_DigitalContentRatio",
    "Blockchain_DigitalContentWords",
    "Blockchain_DigitalContentRatio",
    "CloudComputing_DigitalContentWords",
    "CloudComputing_DigitalContentRatio",
    "BigData_DigitalContentWords",
    "BigData_DigitalContentRatio",
    "BroadDigital_DigitalContentWords",
    "BroadDigital_DigitalContentRatio",
    "DigitalApplication_ContentWords",
    "DigitalApplication_ContentRatio"
)

$lowFields = @(
    "CEmission",
    "CemissionIntensity",
    "ln_CEmission",
    "ln_CemissionIntensity",
    "ln_CemissionIntensity_w",
    "ln_CEmission_w",
    "CemissionIntensity_w",
    "CEmission_w",
    "Firm_AITechnology",
    "FirmDigitalTotal",
    "ln_FirmDigitalTotal",
    "FirmDigitalAny",
    "FirmDigitalTotal_w",
    "ln_FirmDigitalTotal_w",
    "DigitalSCF_x_FirmDigital",
    "GreenSupplyChainDemo"
)

Write-Log "Merging extension variables."
$matchV3 = 0
$matchBiz = 0
$matchDetail = 0
$matchLow = 0

foreach ($r in $rows) {
    $key = Key-Of $r.firm_id $r.year

    $v3 = $v3Map[$key]
    if ($null -ne $v3) { $matchV3++ }
    foreach ($f in $v3Fields) {
        if ($null -ne $v3) { Add-Or-Set $r $f $v3.$f } else { Add-Or-Set $r $f "" }
    }
    Add-Or-Set $r "SCF_keyword_log" (Ln1p $r.SCF_keyword_total)
    Add-Or-Set $r "SCF_keyword_any" ($(if ((To-Double $r.SCF_keyword_total) -gt 0) { "1" } else { "0" }))
    Add-Or-Set $r "SCF_keyword_ratio_log" (Ln1p $r.SCF_keyword_ratio)

    $biz = $bizMap[$key]
    if ($null -ne $biz) { $matchBiz++ }
    foreach ($f in $bizFields) {
        if ($null -ne $biz -and $biz.ContainsKey($f)) { Add-Or-Set $r $f (Format-Num $biz[$f]) } else { Add-Or-Set $r $f "" }
    }
    if ($null -ne $biz) { Add-Or-Set $r "SCF_business_rows" ([string]$biz.rows) } else { Add-Or-Set $r "SCF_business_rows" "" }
    Add-Or-Set $r "SCF_content_ratio_log" (Ln1p $r.SCF_content_ratio)
    Add-Or-Set $r "SCF_sentence_ratio_log" (Ln1p $r.SCF_sentence_ratio)

    $detail = $detailMap[$key]
    if ($null -ne $detail) { $matchDetail++ }
    foreach ($f in $detailFields) {
        if ($f -eq "DigitalDetail_rows") {
            if ($null -ne $detail) { Add-Or-Set $r $f ([string]$detail.rows) } else { Add-Or-Set $r $f "" }
        } elseif ($null -ne $detail -and $detail.ContainsKey($f)) {
            Add-Or-Set $r $f (Format-Num $detail[$f])
        } else {
            Add-Or-Set $r $f ""
        }
    }
    Add-Or-Set $r "DigitalContentWords_log" (Ln1p $r.DigitalContentWords_total)
    Add-Or-Set $r "DigitalContentRatio_log" (Ln1p $r.DigitalContentRatio_total)
    Add-Or-Set $r "AI_DigitalContentWords_log" (Ln1p $r.AI_DigitalContentWords)
    Add-Or-Set $r "AI_DigitalContentRatio_log" (Ln1p $r.AI_DigitalContentRatio)
    Add-Or-Set $r "BigData_DigitalContentRatio_log" (Ln1p $r.BigData_DigitalContentRatio)
    Add-Or-Set $r "Blockchain_DigitalContentRatio_log" (Ln1p $r.Blockchain_DigitalContentRatio)
    Add-Or-Set $r "CloudComputing_DigitalContentRatio_log" (Ln1p $r.CloudComputing_DigitalContentRatio)

    $low = $lowMap[$key]
    if ($null -ne $low) { $matchLow++ }
    foreach ($f in $lowFields) {
        if ($null -ne $low) { Add-Or-Set $r $f $low.$f } else { Add-Or-Set $r $f "" }
    }
}

Write-Log "Matches: v3=$matchV3, business=$matchBiz, detail=$matchDetail, lowcarbon=$matchLow"

Write-Log "Adding residual greenwashing and yearly high-greenwashing dummies."
$resInfo = Add-Residual-Greenwashing -Rows $rows
Add-Year-Top-Dummy -Rows $rows -SourceVar "Greenwashing_log_w" -OutVar "HighGreenwashing_q75_year"
Add-Year-Top-Dummy -Rows $rows -SourceVar "Greenwashing_resid_w" -OutVar "HighGreenwashing_resid_q75_year"

Write-Log "Adding adoption timing and lag/lead variables."
$byFirm = @{}
foreach ($r in $rows) {
    $fid = [string]$r.firm_id
    if (-not $byFirm.ContainsKey($fid)) {
        $byFirm[$fid] = @()
    }
    $byFirm[$fid] += $r
}

$firstDigital = @{}
$firstAI = @{}
foreach ($fid in $byFirm.Keys) {
    $firmRows = @($byFirm[$fid] | Sort-Object {[int]$_.year})
    foreach ($r in $firmRows) {
        $yr = To-Int $r.year
        if ($null -eq $yr) { continue }
        if (-not $firstDigital.ContainsKey($fid) -and [string]$r.Digital_SCF -eq "1") { $firstDigital[$fid] = $yr }
        if (-not $firstAI.ContainsKey($fid) -and [string]$r.AI_SCF -eq "1") { $firstAI[$fid] = $yr }
    }
}

$rowMap = @{}
foreach ($r in $rows) { $rowMap[(Key-Of $r.firm_id $r.year)] = $r }

$lagVars = @(
    "Digital_SCF",
    "AI_SCF",
    "BigData_SCF",
    "Blockchain_SCF",
    "CloudComputing_SCF",
    "SCF_keyword_log",
    "SCF_keyword_ratio",
    "SCF_keyword_ratio_log",
    "DigitalContentRatio_total",
    "DigitalContentRatio_log",
    "AI_DigitalContentRatio",
    "AI_DigitalContentRatio_log",
    "ln_TotalAssets_w",
    "ROA_w",
    "AssetLiabilityRatio_w",
    "CurrentRatio_w",
    "OperatingRevenueGrowth_w",
    "BankLoanRatio_w",
    "CashFlowToAssets_w",
    "SA_w",
    "SupplyChainConcentration_w",
    "Transparency_proxy_w",
    "ProvidedTradeCredit_to_assets_w",
    "ObtainedTradeCredit_to_assets_w",
    "NetTradeCredit_to_assets_w"
)

foreach ($r in $rows) {
    $fid = [string]$r.firm_id
    $yr = To-Int $r.year
    $fyD = ""
    $fyA = ""
    if ($firstDigital.ContainsKey($fid)) { $fyD = [string]$firstDigital[$fid] }
    if ($firstAI.ContainsKey($fid)) { $fyA = [string]$firstAI[$fid] }
    Add-Or-Set $r "Digital_FirstYear" $fyD
    Add-Or-Set $r "AI_FirstYear" $fyA

    if ($fyD -ne "") {
        $event = $yr - [int]$fyD
        Add-Or-Set $r "Post_Digital_SCF" ($(if ($event -ge 0) { "1" } else { "0" }))
        Add-Or-Set $r "Digital_EventTime" ([string]$event)
    } else {
        Add-Or-Set $r "Post_Digital_SCF" "0"
        Add-Or-Set $r "Digital_EventTime" ""
    }

    if ($fyA -ne "") {
        $event = $yr - [int]$fyA
        Add-Or-Set $r "Post_AI_SCF" ($(if ($event -ge 0) { "1" } else { "0" }))
        Add-Or-Set $r "AI_EventTime" ([string]$event)
    } else {
        Add-Or-Set $r "Post_AI_SCF" "0"
        Add-Or-Set $r "AI_EventTime" ""
    }

    $prev = $null
    $next = $null
    if ($null -ne $yr) {
        $prev = $rowMap[(Key-Of $fid ($yr - 1))]
        $next = $rowMap[(Key-Of $fid ($yr + 1))]
    }
    foreach ($v in $lagVars) {
        if ($null -ne $prev) { Add-Or-Set $r "L1_$v" $prev.$v } else { Add-Or-Set $r "L1_$v" "" }
    }
    foreach ($v in @("Digital_SCF", "AI_SCF")) {
        if ($null -ne $next) { Add-Or-Set $r "F1_$v" $next.$v } else { Add-Or-Set $r "F1_$v" "" }
    }
}

Write-Log "Creating quality summaries."
$firmCount = @($rows | Select-Object -ExpandProperty firm_id -Unique).Count
$years = @($rows | Select-Object -ExpandProperty year -Unique | Sort-Object)
$digitalOnes = @($rows | Where-Object { [string]$_.Digital_SCF -eq "1" }).Count
$aiOnes = @($rows | Where-Object { [string]$_.AI_SCF -eq "1" }).Count
$lagDigitalNonmissing = @($rows | Where-Object { $_.L1_Digital_SCF -ne "" }).Count
$lagAINonmissing = @($rows | Where-Object { $_.L1_AI_SCF -ne "" }).Count
$residNonmissing = @($rows | Where-Object { $_.Greenwashing_resid_w -ne "" }).Count
$lowCarbonNonmissing = @($rows | Where-Object { $_.ln_CemissionIntensity_w -ne "" }).Count
$firmDigitalNonmissing = @($rows | Where-Object { $_.ln_FirmDigitalTotal_w -ne "" }).Count

$yearSummary = @()
foreach ($yr in $years) {
    $yrRows = @($rows | Where-Object { [string]$_.year -eq [string]$yr })
    $yearSummary += [pscustomobject]@{
        year = $yr
        n = $yrRows.Count
        firms = @($yrRows | Select-Object -ExpandProperty firm_id -Unique).Count
        Digital_SCF_1 = @($yrRows | Where-Object { [string]$_.Digital_SCF -eq "1" }).Count
        AI_SCF_1 = @($yrRows | Where-Object { [string]$_.AI_SCF -eq "1" }).Count
        Greenwashing_nonmissing = @($yrRows | Where-Object { $_.Greenwashing_log_w -ne "" }).Count
        Residual_greenwashing_nonmissing = @($yrRows | Where-Object { $_.Greenwashing_resid_w -ne "" }).Count
        LowCarbon_nonmissing = @($yrRows | Where-Object { $_.ln_CemissionIntensity_w -ne "" }).Count
    }
}
$yearSummary | Export-Csv -Path $YearSummaryPath -NoTypeInformation -Encoding UTF8

$checkVars = @(
    "Digital_SCF",
    "AI_SCF",
    "Greenwashing_log_w",
    "Greenwashing_resid_w",
    "HighGreenwashing_q75_year",
    "GreenTalk_log_w",
    "GreenAction_log_w",
    "L1_Digital_SCF",
    "L1_AI_SCF",
    "L1_ln_TotalAssets_w",
    "L1_ROA_w",
    "SCF_keyword_ratio",
    "DigitalContentRatio_total",
    "SA_w",
    "Transparency_proxy_w",
    "ProvidedTradeCredit_to_assets_w",
    "ln_CemissionIntensity_w",
    "ln_FirmDigitalTotal_w",
    "GreenSupplyChainDemo"
)

$missingSummary = @()
foreach ($v in $checkVars) {
    $nonmissing = @($rows | Where-Object { $_.$v -ne "" -and $null -ne $_.$v }).Count
    $missingSummary += [pscustomobject]@{
        variable = $v
        nonmissing = $nonmissing
        missing = $rows.Count - $nonmissing
        nonmissing_rate = if ($rows.Count -gt 0) { $nonmissing / $rows.Count } else { 0 }
    }
}
$missingSummary | Export-Csv -Path $MissingSummaryPath -NoTypeInformation -Encoding UTF8

Write-Log "Exporting final panel."
$rows | Export-Csv -Path $OutPath -NoTypeInformation -Encoding UTF8

Write-Log "Writing reports."
$qualityLines = @(
    "# Final Panel Quality Report",
    "",
    "Generated: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')",
    "",
    "## Recommended file",
    "",
    "- 'data/cleaned/final/final_panel_v1.csv'",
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
    "| Firms | $firmCount |",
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
    "## New variable blocks",
    "",
    "- Treatment variables: 'Digital_SCF', 'AI_SCF', technology split dummies, SCF keyword intensity, SCF keyword ratio, digital-content intensity and ratio.",
    "- Lagged treatment and controls: 'L1_*' variables are filled only when the same firm has the previous calendar year in the panel.",
    "- Adoption timing: 'Digital_FirstYear', 'AI_FirstYear', 'Post_Digital_SCF', 'Post_AI_SCF', 'Digital_EventTime', 'AI_EventTime'.",
    "- Greenwashing alternatives: 'Greenwashing_log_w', 'Greenwashing_resid_w', 'HighGreenwashing_q75_year', 'HighGreenwashing_resid_q75_year'.",
    "- Harder green/digital extension outcomes: carbon emission intensity, total carbon emissions, green supply chain demonstration dummy, and corporate digital transformation measures.",
    "",
    "## Important caveats",
    "",
    "- 'Digital_SCF' is better suited as the main treatment than 'AI_SCF' because AI observations are sparse. 'AI_SCF' should remain as an AI-era extension or technology-split test.",
    "- 'SCF_keyword_ratio' and digital-content ratios are already normalized by text length in the source definition, so they are useful for text-length robustness. A standalone total annual-report word-count control is still not available in the current cleaned files.",
    "- 'Greenwashing_resid_w' is a first residual measure from 'GreenTalk_log_w' regressed on 'GreenAction_log_w', financial controls, SA, and year dummies. It is an alternative outcome, not a final causal cure.",
    "- Low-carbon variables currently cover fewer rows, mostly 2016-2023, so they should be used as extension outcomes rather than replacing the main greenwashing panel.",
    "- Event-study variables should be interpreted carefully because earlier trials showed non-clean pre-trends for some Digital_SCF specifications.",
    "",
    "## Side outputs",
    "",
    "- 'results/final_empirical/final_panel_year_summary.csv'",
    "- 'results/final_empirical/final_panel_missing_summary.csv'"
)
$qualityLines | Out-File -FilePath $QualityPath -Encoding UTF8

$dictLines = @(
    "# Variable Dictionary: Final Panel for main2026 v1",
    "",
    "Recommended data file: 'data/cleaned/final/final_panel_v1.csv'",
    "",
    "| Variable | Meaning | Suggested use |",
    "|---|---|---|",
    "| 'firm_id' | Listed firm security code | Panel key |",
    "| 'year' | Fiscal year | Panel key |",
    "| 'Digital_SCF' | Digital-enabled supply chain finance dummy | Recommended main treatment |",
    "| 'AI_SCF' | AI-enabled supply chain finance dummy | AI-era extension / technology split |",
    "| 'BigData_SCF' | Big-data-enabled SCF dummy | Technology split |",
    "| 'Blockchain_SCF' | Blockchain-enabled SCF dummy | Technology split |",
    "| 'CloudComputing_SCF' | Cloud-computing-enabled SCF dummy | Technology split |",
    "| 'SCF_keyword_total' | Total SCF business keyword frequency | SCF text intensity |",
    "| 'SCF_keyword_ratio' | SCF keyword frequency ratio normalized by source text length | Text-length-adjusted robustness |",
    "| 'SCF_keyword_log' | ln(1 + SCF keyword total) | Continuous SCF intensity |",
    "| 'DigitalContentRatio_total' | Digital SCF content-word ratio from digital-detail table | Continuous digital SCF intensity |",
    "| 'DigitalContentRatio_log' | ln(1 + DigitalContentRatio_total) | Continuous digital SCF intensity |",
    "| 'AI_DigitalContentRatio_log' | ln(1 + AI digital SCF content ratio) | AI intensity robustness |",
    "| 'Digital_FirstYear' | First year in which Digital_SCF equals 1 | Adoption/event design |",
    "| 'Post_Digital_SCF' | Equals 1 after first Digital_SCF adoption for ever-treated firms | DID-style design |",
    "| 'Digital_EventTime' | year - Digital_FirstYear | Event study |",
    "| 'L1_Digital_SCF' | One-year lag of Digital_SCF | Preferred baseline treatment timing |",
    "| 'L1_AI_SCF' | One-year lag of AI_SCF | Lagged AI extension |",
    "| 'Greenwashing_log_w' | Winsorized log-based greenwashing measure | Main outcome candidate |",
    "| 'Greenwashing_resid_w' | Winsorized residual greenwashing measure | Alternative outcome |",
    "| 'HighGreenwashing_q75_year' | Within-year top-quartile greenwashing dummy | Binary robustness, logit/LPM |",
    "| 'GreenTalk_log_w' | Winsorized green-talk measure | Decomposition outcome |",
    "| 'GreenAction_log_w' | Winsorized green-action measure | Decomposition outcome |",
    "| 'SA_w' | Winsorized SA financing-constraint index | Mechanism/control |",
    "| 'Transparency_proxy_w' | Winsorized negative supply-chain concentration proxy | Transparency mechanism |",
    "| 'ProvidedTradeCredit_to_assets_w' | Winsorized provided trade credit scaled by assets | Trade-credit mechanism |",
    "| 'ObtainedTradeCredit_to_assets_w' | Winsorized obtained trade credit scaled by assets | Trade-credit mechanism |",
    "| 'ln_CemissionIntensity_w' | Winsorized log carbon-emission intensity | Hard green extension outcome |",
    "| 'ln_CEmission_w' | Winsorized log carbon emissions | Hard green extension outcome |",
    "| 'GreenSupplyChainDemo' | Green supply chain demonstration enterprise indicator | Hard green extension outcome |",
    "| 'ln_FirmDigitalTotal_w' | Winsorized log corporate digital transformation score | Complementary digital outcome |",
    "",
    "## Recommended empirical ordering",
    "",
    "1. Main main baseline: 'Greenwashing_log_w' on 'L1_Digital_SCF' with firm and year fixed effects, clustered by firm.",
    "2. Decomposition: replace outcome with 'GreenTalk_log_w' and 'GreenAction_log_w'.",
    "3. Text robustness: use 'SCF_keyword_ratio', 'SCF_keyword_log', and 'DigitalContentRatio_log' instead of only dummies.",
    "4. Alternative greenwashing: use 'Greenwashing_resid_w' and 'HighGreenwashing_q75_year'.",
    "5. Event/adoption: use 'Digital_EventTime' and 'Post_Digital_SCF', but report pre-trend caveats transparently.",
    "6. Extension outcomes: carbon intensity, green supply chain demo, and corporate digital transformation."
)
$dictLines | Out-File -FilePath $DictPath -Encoding UTF8

Write-Log "Final panel exported: $OutPath"
Write-Log "Quality report exported: $QualityPath"
Write-Log "Variable dictionary exported: $DictPath"
Write-Log "Done."
