param(
    [string]$ProjectDataDir = "data"
)

$ErrorActionPreference = "Stop"

$cleanDir = Join-Path $ProjectDataDir "cleaned"
$logDir = Join-Path $ProjectDataDir "logs"
$unwinsorPath = Join-Path $cleanDir "regression_panel_baseline_2016_2024_unwinsor.csv"
$baselinePath = Join-Path $cleanDir "regression_panel_baseline_2016_2024_winsor.csv"
$transPath = Join-Path $cleanDir "regression_panel_transparency_2016_2024_winsor.csv"
$logPath = Join-Path $logDir "winsorize_regression_panels_fast_log.txt"

if ($env:UNWINSOR_INPUT_PATH -and $env:UNWINSOR_INPUT_PATH -match "\S") {
    $unwinsorPath = $env:UNWINSOR_INPUT_PATH
}
if ($env:BASELINE_WINSOR_OUTPUT_PATH -and $env:BASELINE_WINSOR_OUTPUT_PATH -match "\S") {
    $baselinePath = $env:BASELINE_WINSOR_OUTPUT_PATH
}
if ($env:TRANSPARENCY_WINSOR_OUTPUT_PATH -and $env:TRANSPARENCY_WINSOR_OUTPUT_PATH -match "\S") {
    $transPath = $env:TRANSPARENCY_WINSOR_OUTPUT_PATH
}
if ($env:WINSOR_LOG_PATH -and $env:WINSOR_LOG_PATH -match "\S") {
    $logPath = $env:WINSOR_LOG_PATH
}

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

$winsorVars = @(
    "Greenwashing_log","GreenTalk_log","GreenAction_log","SA",
    "ln_TotalAssets","ROA","AssetLiabilityRatio","CurrentRatio",
    "OperatingRevenueGrowth","BankLoanRatio","CashFlowToAssets",
    "SupplyChainConcentration","Transparency_proxy"
)

$headerLine = Get-Content -LiteralPath $unwinsorPath -Encoding UTF8 -TotalCount 1
$header = Split-SimpleCsvLine $headerLine
$map = Get-IndexMap $header
$cuts = @{}

foreach ($v in $winsorVars) {
    $idx = $map[$v]
    if ($null -eq $idx) { continue }

    $n = 0
    Get-Content -LiteralPath $unwinsorPath -Encoding UTF8 | Select-Object -Skip 1 | ForEach-Object {
        $parts = Split-SimpleCsvLine $_
        if ($idx -lt $parts.Count) {
            $x = To-Num $parts[$idx]
            if ($null -ne $x) { $n += 1 }
        }
    }
    if ($n -le 0) { continue }

    $arr = New-Object 'double[]' $n
    $pos = 0
    Get-Content -LiteralPath $unwinsorPath -Encoding UTF8 | Select-Object -Skip 1 | ForEach-Object {
        $parts = Split-SimpleCsvLine $_
        if ($idx -lt $parts.Count) {
            $x = To-Num $parts[$idx]
            if ($null -ne $x) {
                $arr[$pos] = $x
                $pos += 1
            }
        }
    }
    $sorted = $arr | Sort-Object
    $loIndex = [int](($n - 1) * 0.01)
    $hiIndex = [int](($n - 1) * 0.99)
    $cuts[$v] = [ordered]@{ p01 = $sorted[$loIndex]; p99 = $sorted[$hiIndex]; n = $n }
}

$wCols = @()
foreach ($v in $winsorVars) { $wCols += ($v + "_w") }
$finalHeader = $header + $wCols
Set-Content -LiteralPath $baselinePath -Value (($finalHeader | ForEach-Object { Quote-Csv $_ }) -join ",") -Encoding UTF8
Set-Content -LiteralPath $transPath -Value (($finalHeader | ForEach-Object { Quote-Csv $_ }) -join ",") -Encoding UTF8

$baseRows = 0
$transRows = 0
$baseFirms = @{}
$transFirms = @{}
$baseBuffer = @()
$transBuffer = @()

Get-Content -LiteralPath $unwinsorPath -Encoding UTF8 | Select-Object -Skip 1 | ForEach-Object {
    $parts = Split-SimpleCsvLine $_
    $values = @()
    foreach ($c in $header) {
        $values += (Quote-Csv (Get-Field $parts $map $c))
    }
    foreach ($v in $winsorVars) {
        $idx = $map[$v]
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
    $fid = Get-Field $parts $map "firm_id"
    $baseFirms[$fid] = 1

    $scc = Get-Field $parts $map "SupplyChainConcentration"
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
    "Input unwinsor panel: $unwinsorPath",
    "Baseline winsor output: $baselinePath",
    "Transparency winsor output: $transPath",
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
