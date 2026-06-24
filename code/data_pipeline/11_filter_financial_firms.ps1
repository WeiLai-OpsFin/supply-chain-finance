param(
    [string]$ProjectDataDir = "data"
)

$ErrorActionPreference = "Stop"

$cleanDir = Join-Path $ProjectDataDir "cleaned"
$logDir = Join-Path $ProjectDataDir "logs"
$sourcePanel = Join-Path $cleanDir "ai_scf_greenwashing_panel_v3_loggw.csv"
$inPath = Join-Path $cleanDir "regression_panel_baseline_2016_2024_unwinsor.csv"
$outPath = Join-Path $cleanDir "regression_panel_baseline_2016_2024_unwinsor_nonfinancial.csv"
$logPath = Join-Path $logDir "filter_financial_firms_log.txt"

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

$sourceHeader = Split-SimpleCsvLine (Get-Content -LiteralPath $sourcePanel -Encoding UTF8 -TotalCount 1)
$sourceMap = Get-IndexMap $sourceHeader
$financialFirms = @{}

Get-Content -LiteralPath $sourcePanel -Encoding UTF8 | Select-Object -Skip 1 | ForEach-Object {
    $p = Split-SimpleCsvLine $_
    $fid = Get-Field $p $sourceMap "firm_id"
    $code = Get-Field $p $sourceMap "IndustryCode"
    $name = Get-Field $p $sourceMap "IndustryName"
    $shortName = Get-Field $p $sourceMap "ShortName"
    if ($fid -eq "") { return }
    if ($code -match "^J" -or $name -match "金融|银行|保险|证券|资本市场|货币金融" -or $shortName -match "银行|证券|保险|金融|信托|期货") {
        $financialFirms[$fid] = 1
    }
}

$headerLine = Get-Content -LiteralPath $inPath -Encoding UTF8 -TotalCount 1
$header = Split-SimpleCsvLine $headerLine
$map = Get-IndexMap $header
Set-Content -LiteralPath $outPath -Value (($header | ForEach-Object { Quote-Csv $_ }) -join ",") -Encoding UTF8

$sourceRows = 0
$keptRows = 0
$droppedRows = 0
$keptFirms = @{}
$buffer = @()

Get-Content -LiteralPath $inPath -Encoding UTF8 | Select-Object -Skip 1 | ForEach-Object {
    $sourceRows += 1
    $p = Split-SimpleCsvLine $_
    $fid = Get-Field $p $map "firm_id"
    if ($null -ne $financialFirms[$fid]) {
        $droppedRows += 1
        return
    }
    $buffer += $_
    $keptRows += 1
    $keptFirms[$fid] = 1
    if ($buffer.Count -ge 2000) {
        Add-Content -LiteralPath $outPath -Value $buffer -Encoding UTF8
        $buffer = @()
    }
}

if ($buffer.Count -gt 0) {
    Add-Content -LiteralPath $outPath -Value $buffer -Encoding UTF8
}

$summary = @(
    "Created: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')",
    "Source panel for firm-level financial identification: $sourcePanel",
    "Input unwinsor panel: $inPath",
    "Output nonfinancial unwinsor panel: $outPath",
    "Financial firms identified: $($financialFirms.Keys.Count)",
    "Input rows: $sourceRows",
    "Dropped financial-firm rows: $droppedRows",
    "Kept rows: $keptRows",
    "Kept firms: $($keptFirms.Keys.Count)",
    "Rule: drop a firm if any row has IndustryCode starting with J, financial industry name, or financial short name.",
    "Source data directory was not modified."
)
Set-Content -LiteralPath $logPath -Value $summary -Encoding UTF8

