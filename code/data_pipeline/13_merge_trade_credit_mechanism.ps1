param(
    [string]$ProjectDataDir = "data"
)

$ErrorActionPreference = "Stop"

$cleanDir = Join-Path $ProjectDataDir "cleaned"
$csvDir = Join-Path $ProjectDataDir "csv_intermediate"
$logDir = Join-Path $ProjectDataDir "logs"

$creditPath = Join-Path $csvDir "commercial_credit_mechanism_annual.csv"
$baselineIn = Join-Path $cleanDir "regression_panel_baseline_2016_2024_nonfinancial_winsor.csv"
$transIn = Join-Path $cleanDir "regression_panel_transparency_2016_2024_nonfinancial_winsor.csv"
$baselineOut = Join-Path $cleanDir "regression_panel_baseline_2016_2024_nonfinancial_winsor_credit.csv"
$transOut = Join-Path $cleanDir "regression_panel_transparency_2016_2024_nonfinancial_winsor_credit.csv"
$logPath = Join-Path $logDir "merge_trade_credit_mechanism_log.txt"

function To-Num {
    param($Value)
    if ($null -eq $Value) { return $null }
    $s = [string]$Value
    if ($s -notmatch "\S") { return $null }
    $s = $s -replace ",", ""
    try { return [double]$s } catch { return $null }
}

function Cutoffs {
    param($Values)
    $sorted = $Values | Sort-Object
    $n = $sorted.Count
    if ($n -le 0) { return $null }
    $loIndex = [int](($n - 1) * 0.01)
    $hiIndex = [int](($n - 1) * 0.99)
    return [ordered]@{ p01 = $sorted[$loIndex]; p99 = $sorted[$hiIndex]; n = $n }
}

function Winsor {
    param($Value, $Cut)
    $x = To-Num $Value
    if ($null -eq $x -or $null -eq $Cut) { return "" }
    $lo = [double]$Cut.p01
    $hi = [double]$Cut.p99
    if ($x -lt $lo) { $x = $lo }
    if ($x -gt $hi) { $x = $hi }
    return $x
}

$credit = @{}
Import-Csv -LiteralPath $creditPath | ForEach-Object {
    $key = "$($_.firm_id)|$($_.year)"
    $credit[$key] = $_
}

function Build-Credit-Panel {
    param(
        [string]$InputPath,
        [string]$OutputPath,
        $Credit,
        [string]$Label
    )

    $providedRatio = @()
    $obtainedRatio = @()
    $netRatio = @()
    $matched = 0
    $rows = 0

    Import-Csv -LiteralPath $InputPath | ForEach-Object {
        $rows += 1
        $key = "$($_.firm_id)|$($_.year)"
        $c = $Credit[$key]
        if ($null -eq $c) { return }
        $ta = To-Num $_.TotalAssets
        $provided = To-Num $c.ProvidedTradeCredit
        $obtained = To-Num $c.ObtainedTradeCredit
        if ($null -eq $ta -or $ta -eq 0) { return }
        if ($null -ne $provided) { $providedRatio += ($provided / $ta) }
        if ($null -ne $obtained) { $obtainedRatio += ($obtained / $ta) }
        if ($null -ne $provided -and $null -ne $obtained) { $netRatio += (($obtained - $provided) / $ta) }
        $matched += 1
    }

    $cutsProvided = Cutoffs $providedRatio
    $cutsObtained = Cutoffs $obtainedRatio
    $cutsNet = Cutoffs $netRatio

    $matched2 = 0
    Import-Csv -LiteralPath $InputPath | ForEach-Object {
        $key = "$($_.firm_id)|$($_.year)"
        $c = $Credit[$key]
        $ta = To-Num $_.TotalAssets

        $provided = ""
        $obtained = ""
        $overall = ""
        $supplier2 = ""
        $customer2 = ""
        $indComp1 = ""
        $indComp2 = ""
        $providedToAssets = ""
        $obtainedToAssets = ""
        $netToAssets = ""

        if ($null -ne $c) {
            $matched2 += 1
            $provided = $c.ProvidedTradeCredit
            $obtained = $c.ObtainedTradeCredit
            $overall = $c.OverallBargainingPower
            $supplier2 = $c.SupplierPower2
            $customer2 = $c.CustomerPower2
            $indComp1 = $c.IndustryCompetition1
            $indComp2 = $c.IndustryCompetition2

            $p = To-Num $provided
            $o = To-Num $obtained
            if ($null -ne $ta -and $ta -ne 0) {
                if ($null -ne $p) { $providedToAssets = $p / $ta }
                if ($null -ne $o) { $obtainedToAssets = $o / $ta }
                if ($null -ne $p -and $null -ne $o) { $netToAssets = ($o - $p) / $ta }
            }
        }

        $_ | Add-Member -NotePropertyName "ProvidedTradeCredit" -NotePropertyValue $provided -PassThru |
            Add-Member -NotePropertyName "ObtainedTradeCredit" -NotePropertyValue $obtained -PassThru |
            Add-Member -NotePropertyName "OverallBargainingPower" -NotePropertyValue $overall -PassThru |
            Add-Member -NotePropertyName "SupplierPower2" -NotePropertyValue $supplier2 -PassThru |
            Add-Member -NotePropertyName "CustomerPower2" -NotePropertyValue $customer2 -PassThru |
            Add-Member -NotePropertyName "IndustryCompetition1" -NotePropertyValue $indComp1 -PassThru |
            Add-Member -NotePropertyName "IndustryCompetition2" -NotePropertyValue $indComp2 -PassThru |
            Add-Member -NotePropertyName "ProvidedTradeCredit_to_assets" -NotePropertyValue $providedToAssets -PassThru |
            Add-Member -NotePropertyName "ObtainedTradeCredit_to_assets" -NotePropertyValue $obtainedToAssets -PassThru |
            Add-Member -NotePropertyName "NetTradeCredit_to_assets" -NotePropertyValue $netToAssets -PassThru |
            Add-Member -NotePropertyName "ProvidedTradeCredit_to_assets_w" -NotePropertyValue (Winsor $providedToAssets $cutsProvided) -PassThru |
            Add-Member -NotePropertyName "ObtainedTradeCredit_to_assets_w" -NotePropertyValue (Winsor $obtainedToAssets $cutsObtained) -PassThru |
            Add-Member -NotePropertyName "NetTradeCredit_to_assets_w" -NotePropertyValue (Winsor $netToAssets $cutsNet) -PassThru
    } | Export-Csv -LiteralPath $OutputPath -NoTypeInformation -Encoding UTF8

    return @(
        "$Label input rows: $rows",
        "$Label matched first pass rows: $matched",
        "$Label matched output rows: $matched2",
        "$Label output: $OutputPath",
        "$Label ProvidedTradeCredit_to_assets p01=$($cutsProvided.p01) p99=$($cutsProvided.p99) n=$($cutsProvided.n)",
        "$Label ObtainedTradeCredit_to_assets p01=$($cutsObtained.p01) p99=$($cutsObtained.p99) n=$($cutsObtained.n)",
        "$Label NetTradeCredit_to_assets p01=$($cutsNet.p01) p99=$($cutsNet.p99) n=$($cutsNet.n)"
    )
}

$baselineSummary = Build-Credit-Panel $baselineIn $baselineOut $credit "Baseline"
$transSummary = Build-Credit-Panel $transIn $transOut $credit "Transparency"

$summary = @(
    "Created: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')",
    "Commercial credit source: $creditPath",
    "Commercial credit firm-year rows loaded: $($credit.Keys.Count)",
    "",
    $baselineSummary,
    "",
    $transSummary,
    "",
    "Source data directory was not modified."
)
Set-Content -LiteralPath $logPath -Value $summary -Encoding UTF8

