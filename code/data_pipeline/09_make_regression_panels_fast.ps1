param(
    [string]$ProjectDataDir = "data"
)

$ErrorActionPreference = "Stop"

$cleanDir = Join-Path $ProjectDataDir "cleaned"
$logDir = Join-Path $ProjectDataDir "logs"
$inPath = Join-Path $cleanDir "ai_scf_greenwashing_panel_v3_loggw.csv"
$unwinsorPath = Join-Path $cleanDir "regression_panel_baseline_2016_2024_unwinsor.csv"
$baselinePath = Join-Path $cleanDir "regression_panel_baseline_2016_2024_winsor.csv"
$transPath = Join-Path $cleanDir "regression_panel_transparency_2016_2024_winsor.csv"
$logPath = Join-Path $logDir "make_regression_panels_fast_log.txt"

function Split-SimpleCsvLine {
    param([string]$Line)
    $s = $Line -replace '^"', ''
    $s = $s -replace '"$', ''
    return $s -split '","'
}

function Quote-Csv {
    param($Value)
    if ($null -eq $Value) { $Value = "" }
    $v = [string]$Value
    $v = $v -replace '"', '""'
    return '"' + $v + '"'
}

function To-Num {
    param($Value)
    if ($null -eq $Value) { return $null }
    $s = [string]$Value
    if ($s -notmatch "\S") { return $null }
    $s = $s -replace ",", ""
    try { return [double]$s } catch { return $null }
}

function Ln-Value {
    param([double]$X)
    if ($X -le 0) { return $null }
    $ln2 = 0.6931471805599453
    $scale = 0
    while ($X -gt 2) {
        $X = $X / 2
        $scale += 1
    }
    while ($X -lt 1) {
        $X = $X * 2
        $scale -= 1
    }
    $y = ($X - 1) / ($X + 1)
    $term = $y
    $sum = 0
    $denom = 1
    for ($i = 0; $i -lt 40; $i += 1) {
        $sum = $sum + ($term / $denom)
        $term = $term * $y * $y
        $denom = $denom + 2
    }
    return (2 * $sum) + ($scale * $ln2)
}

function Is-Financial {
    param([string]$Code, [string]$Name)
    if ($Code -match "^J") { return $true }
    if ($Name -match "金融|银行|保险|证券|资本市场|货币金融") { return $true }
    return $false
}

function Get-IndexMap {
    param([string[]]$Header)
    $map = @{}
    for ($i = 0; $i -lt $Header.Count; $i += 1) {
        $map[$Header[$i]] = $i
    }
    return $map
}

function Get-Field {
    param([string[]]$Parts, $Map, [string]$Name)
    $idx = $Map[$Name]
    if ($null -eq $idx) { return "" }
    if ($idx -ge $Parts.Count) { return "" }
    return $Parts[$idx]
}

$selectedCols = @(
    "firm_id","year","ShortName","IndustryCode","IndustryName",
    "AI_SCF","Digital_SCF","BigData_SCF","Blockchain_SCF","CloudComputing_SCF",
    "Greenwashing_log","GreenTalk_log","GreenAction_log",
    "SA","SupplyChainConcentration","Transparency_proxy",
    "TotalAssets","ln_TotalAssets","ROA","AssetLiabilityRatio","CurrentRatio",
    "OperatingRevenueGrowth","BankLoanRatio","OperatingNetCashFlow","CashFlowToAssets",
    "STPT","IsSuspend","BusinessYear"
)

$winsorVars = @(
    "Greenwashing_log","GreenTalk_log","GreenAction_log","SA",
    "ln_TotalAssets","ROA","AssetLiabilityRatio","CurrentRatio",
    "OperatingRevenueGrowth","BankLoanRatio","CashFlowToAssets",
    "SupplyChainConcentration","Transparency_proxy"
)

$headerLine = Get-Content -LiteralPath $inPath -Encoding UTF8 -TotalCount 1
$header = Split-SimpleCsvLine $headerLine
$map = Get-IndexMap $header

$sourceRows = 0
$dropYear = 0
$dropST = 0
$dropSuspend = 0
$dropFinancial = 0
$dropAssets = 0
$dropCoreMissing = 0
$kept = 0
$buffer = @()

Set-Content -LiteralPath $unwinsorPath -Value (($selectedCols | ForEach-Object { Quote-Csv $_ }) -join ",") -Encoding UTF8

Get-Content -LiteralPath $inPath -Encoding UTF8 | Select-Object -Skip 1 | ForEach-Object {
    $sourceRows += 1
    $parts = Split-SimpleCsvLine $_
    $year = Get-Field $parts $map "year"
    $yearNum = To-Num $year
    if ($null -eq $yearNum -or $yearNum -lt 2016 -or $yearNum -gt 2024) {
        $dropYear += 1
        return
    }

    $stpt = Get-Field $parts $map "STPT"
    if ($stpt -eq "1" -or $stpt -eq "1.0") {
        $dropST += 1
        return
    }

    $suspend = Get-Field $parts $map "IsSuspend"
    if ($suspend -eq "1" -or $suspend -eq "1.0") {
        $dropSuspend += 1
        return
    }

    $industryCode = Get-Field $parts $map "IndustryCode"
    $industryName = Get-Field $parts $map "IndustryName"
    if (Is-Financial $industryCode $industryName) {
        $dropFinancial += 1
        return
    }

    $ta = To-Num (Get-Field $parts $map "TotalAssets")
    if ($null -eq $ta -or $ta -le 0) {
        $dropAssets += 1
        return
    }

    $gw = Get-Field $parts $map "Greenwashing_log"
    $sa = Get-Field $parts $map "SA"
    if ($gw -notmatch "\S" -or $sa -notmatch "\S") {
        $dropCoreMissing += 1
        return
    }

    $lnTa = Ln-Value $ta
    $cash = To-Num (Get-Field $parts $map "OperatingNetCashFlow")
    if ($null -ne $cash -and $ta -ne 0) {
        $cashAsset = $cash / $ta
    } else {
        $cashAsset = ""
    }

    $values = @()
    foreach ($c in $selectedCols) {
        if ($c -eq "ln_TotalAssets") {
            $values += (Quote-Csv $lnTa)
        } elseif ($c -eq "CashFlowToAssets") {
            $values += (Quote-Csv $cashAsset)
        } else {
            $values += (Quote-Csv (Get-Field $parts $map $c))
        }
    }
    $buffer += ($values -join ",")
    $kept += 1
    if ($buffer.Count -ge 2000) {
        Add-Content -LiteralPath $unwinsorPath -Value $buffer -Encoding UTF8
        $buffer = @()
    }
}

if ($buffer.Count -gt 0) {
    Add-Content -LiteralPath $unwinsorPath -Value $buffer -Encoding UTF8
}

$unHeader = Split-SimpleCsvLine (Get-Content -LiteralPath $unwinsorPath -Encoding UTF8 -TotalCount 1)
$unMap = Get-IndexMap $unHeader
$cuts = @{}

foreach ($v in $winsorVars) {
    $vals = @()
    $idx = $unMap[$v]
    Get-Content -LiteralPath $unwinsorPath -Encoding UTF8 | Select-Object -Skip 1 | ForEach-Object {
        $parts = Split-SimpleCsvLine $_
        if ($idx -lt $parts.Count) {
            $x = To-Num $parts[$idx]
            if ($null -ne $x) { $vals += $x }
        }
    }
    $sorted = $vals | Sort-Object
    $n = $sorted.Count
    if ($n -gt 0) {
        $loIndex = [int](($n - 1) * 0.01)
        $hiIndex = [int](($n - 1) * 0.99)
        $cuts[$v] = [ordered]@{ p01 = $sorted[$loIndex]; p99 = $sorted[$hiIndex]; n = $n }
    }
}

$wCols = @()
foreach ($v in $winsorVars) { $wCols += ($v + "_w") }
$finalHeader = $selectedCols + $wCols
Set-Content -LiteralPath $baselinePath -Value (($finalHeader | ForEach-Object { Quote-Csv $_ }) -join ",") -Encoding UTF8
Set-Content -LiteralPath $transPath -Value (($finalHeader | ForEach-Object { Quote-Csv $_ }) -join ",") -Encoding UTF8

$baseBuffer = @()
$transBuffer = @()
$baseRows = 0
$transRows = 0
$baseFirms = @{}
$transFirms = @{}

Get-Content -LiteralPath $unwinsorPath -Encoding UTF8 | Select-Object -Skip 1 | ForEach-Object {
    $parts = Split-SimpleCsvLine $_
    $values = @()
    foreach ($c in $selectedCols) {
        $values += (Quote-Csv (Get-Field $parts $unMap $c))
    }
    foreach ($v in $winsorVars) {
        $idx = $unMap[$v]
        $x = $null
        if ($idx -lt $parts.Count) { $x = To-Num $parts[$idx] }
        if ($null -eq $x -or $null -eq $cuts[$v]) {
            $values += (Quote-Csv "")
        } else {
            $lo = [double]$cuts[$v].p01
            $hi = [double]$cuts[$v].p99
            if ($x -lt $lo) { $x = $lo }
            if ($x -gt $hi) { $x = $hi }
            $values += (Quote-Csv $x)
        }
    }
    $line = $values -join ","
    $baseBuffer += $line
    $baseRows += 1
    $fid = Get-Field $parts $unMap "firm_id"
    $baseFirms[$fid] = 1

    $scc = Get-Field $parts $unMap "SupplyChainConcentration"
    if ($scc -match "\S") {
        $transBuffer += $line
        $transRows += 1
        $transFirms[$fid] = 1
    }

    if ($baseBuffer.Count -ge 2000) {
        Add-Content -LiteralPath $baselinePath -Value $baseBuffer -Encoding UTF8
        $baseBuffer = @()
    }
    if ($transBuffer.Count -ge 2000) {
        Add-Content -LiteralPath $transPath -Value $transBuffer -Encoding UTF8
        $transBuffer = @()
    }
}

if ($baseBuffer.Count -gt 0) { Add-Content -LiteralPath $baselinePath -Value $baseBuffer -Encoding UTF8 }
if ($transBuffer.Count -gt 0) { Add-Content -LiteralPath $transPath -Value $transBuffer -Encoding UTF8 }

$cutLines = @()
foreach ($v in $winsorVars) {
    if ($null -ne $cuts[$v]) {
        $cutLines += "$v p01=$($cuts[$v].p01) p99=$($cuts[$v].p99) n=$($cuts[$v].n)"
    }
}

$summary = @(
    "Created: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')",
    "Input: $inPath",
    "Unwinsor output: $unwinsorPath",
    "Baseline winsor output: $baselinePath",
    "Transparency winsor output: $transPath",
    "Source rows: $sourceRows",
    "Dropped outside 2016-2024: $dropYear",
    "Dropped ST/*ST/PT: $dropST",
    "Dropped suspended listing: $dropSuspend",
    "Dropped financial industry: $dropFinancial",
    "Dropped missing/nonpositive TotalAssets: $dropAssets",
    "Dropped missing core variables Greenwashing_log or SA: $dropCoreMissing",
    "Baseline rows: $baseRows",
    "Baseline firms: $($baseFirms.Keys.Count)",
    "Transparency rows: $transRows",
    "Transparency firms: $($transFirms.Keys.Count)",
    "Winsorization: 1% and 99% within the cleaned 2016-2024 baseline sample.",
    "Winsorized variables: $($winsorVars -join ', ')",
    "",
    "Cutoffs:",
    $cutLines,
    "",
    "Source data directory was not modified."
)
Set-Content -LiteralPath $logPath -Value $summary -Encoding UTF8

