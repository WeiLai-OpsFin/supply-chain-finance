param(
    [string]$ProjectDataDir = "data"
)

$ErrorActionPreference = "Stop"

$cleanDir = Join-Path $ProjectDataDir "cleaned"
$logDir = Join-Path $ProjectDataDir "logs"
$inPath = Join-Path $cleanDir "regression_panel_baseline_2016_2024_nonfinancial_winsor_credit.csv"
$outPath = Join-Path $cleanDir "regression_panel_transparency_2016_2024_nonfinancial_winsor_credit.csv"
$logPath = Join-Path $logDir "make_transparency_credit_panel_log.txt"

function Split-SimpleCsvLine {
    param([string]$Line)
    $s = $Line -replace '^"', ''
    $s = $s -replace '"$', ''
    return $s -split '","'
}

function Get-IndexMap {
    param([string[]]$Header)
    $map = @{}
    for ($i = 0; $i -lt $Header.Count; $i += 1) {
        $map[$Header[$i]] = $i
    }
    return $map
}

$headerLine = Get-Content -LiteralPath $inPath -Encoding UTF8 -TotalCount 1
$header = Split-SimpleCsvLine $headerLine
$map = Get-IndexMap $header
$idx = $map["SupplyChainConcentration"]

Set-Content -LiteralPath $outPath -Value $headerLine -Encoding UTF8

$rows = 0
$kept = 0
$firms = @{}
$buffer = @()

Get-Content -LiteralPath $inPath -Encoding UTF8 | Select-Object -Skip 1 | ForEach-Object {
    $rows += 1
    $p = Split-SimpleCsvLine $_
    if ($idx -lt $p.Count -and $p[$idx] -match "\S") {
        $buffer += $_
        $kept += 1
        $firms[$p[0]] = 1
        if ($buffer.Count -ge 2000) {
            Add-Content -LiteralPath $outPath -Value $buffer -Encoding UTF8
            $buffer = @()
        }
    }
}

if ($buffer.Count -gt 0) {
    Add-Content -LiteralPath $outPath -Value $buffer -Encoding UTF8
}

$summary = @(
    "Created: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')",
    "Input baseline credit panel: $inPath",
    "Output transparency credit panel: $outPath",
    "Input rows: $rows",
    "Kept rows with SupplyChainConcentration nonmissing: $kept",
    "Kept firms: $($firms.Keys.Count)",
    "Source data directory was not modified."
)
Set-Content -LiteralPath $logPath -Value $summary -Encoding UTF8

