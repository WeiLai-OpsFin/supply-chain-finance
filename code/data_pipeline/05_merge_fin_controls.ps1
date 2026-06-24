param(
    [string]$ProjectDataDir = "data"
)

$ErrorActionPreference = "Stop"

$cleanDir = Join-Path $ProjectDataDir "cleaned"
$csvDir = Join-Path $ProjectDataDir "csv_intermediate"
$inPanel = Join-Path $cleanDir "ai_scf_greenwashing_panel_v1.csv"
$finPath = Join-Path $csvDir "fin_index.csv"
$outPanel = Join-Path $cleanDir "ai_scf_greenwashing_panel_v2_controls.csv"
$logPath = Join-Path $ProjectDataDir "logs\merge_fin_controls_log.txt"

function Get-Year {
    param($Value)
    if ($null -eq $Value) { return "" }
    $s = [string]$Value
    if ($s -match '(\d{4})') { return $Matches[1] }
    return ""
}

$rows = @(Import-Csv -LiteralPath $inPanel)
$panel = @{}
foreach ($row in $rows) {
    $key = "$($row.firm_id)|$($row.year)"
    $panel[$key] = $row
}

$matched = 0
$finRows = 0

Import-Csv -LiteralPath $finPath | ForEach-Object {
    $finRows += 1
    if ($_.StateType -ne "" -and $_.StateType -ne "A") { return }
    $symbol = [string]$_.Symbol
    $year = Get-Year $_.EndDate
    if ($symbol -eq "" -or $year -eq "") { return }
    $key = "$symbol|$year"
    $row = $panel[$key]
    if ($null -eq $row) { return }

    $row.ShortName = $_.ShortName
    $row.IndustryCode = $_.IndustryCode
    $row.IndustryName = $_.IndustryName
    $row.TotalAssets = $_.TotalAssets
    $row.TotalLiabilities = $_.TotalLiabilities
    $row.OperatingRevenue = $_.OperatingRevenue
    $row.OperatingNetCashFlow = $_.OperatingNetCashFlow
    $row.ROA = $_.ROA
    $row.AssetLiabilityRatio = $_.AssetLiabilityRatio
    $row.TangibleAssetRatio = $_.TangibleAssetRatio
    $row.CurrentRatio = $_.CurrentRatio
    $row.OperatingRevenueGrowth = $_.OperatingRevenueGrowth
    $row.BankLoanRatio = $_.BankLoanRatio
    $matched += 1
}

$rows | Export-Csv -LiteralPath $outPanel -NoTypeInformation -Encoding UTF8

$nonMissingAssets = 0
$nonMissingROA = 0
foreach ($row in $rows) {
    if ($row.TotalAssets -match "\S") { $nonMissingAssets += 1 }
    if ($row.ROA -match "\S") { $nonMissingROA += 1 }
}

$summary = @(
    "Created: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')",
    "Input panel: $inPanel",
    "Finance source: $finPath",
    "Output panel: $outPanel",
    "Panel rows: $($rows.Count)",
    "Finance rows scanned: $finRows",
    "Matched finance rows: $matched",
    "TotalAssets nonmissing rows: $nonMissingAssets",
    "ROA nonmissing rows: $nonMissingROA",
    "Note: Only annual consolidated rows with StateType=A are used when StateType is present."
)
Set-Content -LiteralPath $logPath -Value $summary -Encoding UTF8

