param(
    [string]$ProjectDataDir = "data"
)

$ErrorActionPreference = "Stop"

$cleanDir = Join-Path $ProjectDataDir "cleaned"
$logDir = Join-Path $ProjectDataDir "logs"
$inPath = Join-Path $cleanDir "ai_scf_greenwashing_panel_v3_loggw.csv"
$baselinePath = Join-Path $cleanDir "regression_panel_baseline_2016_2024_winsor.csv"
$transPath = Join-Path $cleanDir "regression_panel_transparency_2016_2024_winsor.csv"
$logPath = Join-Path $logDir "make_regression_panels_log.txt"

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

function Is-FinancialIndustry {
    param($Row)
    $code = [string]$Row.IndustryCode
    $name = [string]$Row.IndustryName
    if ($code -match "^J") { return $true }
    if ($name -match "金融|银行|保险|证券|资本市场|货币金融") { return $true }
    return $false
}

function Add-Derived-Fields {
    param($Row)
    $ta = To-Num $Row.TotalAssets
    if ($null -ne $ta -and $ta -gt 0) {
        $lnTa = Ln-Value $ta
    } else {
        $lnTa = ""
    }
    $cash = To-Num $Row.OperatingNetCashFlow
    if ($null -ne $cash -and $null -ne $ta -and $ta -ne 0) {
        $cashAsset = $cash / $ta
    } else {
        $cashAsset = ""
    }
    $row | Add-Member -NotePropertyName "ln_TotalAssets" -NotePropertyValue $lnTa -PassThru |
        Add-Member -NotePropertyName "CashFlowToAssets" -NotePropertyValue $cashAsset -PassThru
}

function Get-Cutoffs {
    param($Rows, [string[]]$Vars)
    $cuts = @{}
    foreach ($v in $Vars) {
        $vals = @()
        foreach ($r in $Rows) {
            $x = To-Num $r.$v
            if ($null -ne $x) { $vals += $x }
        }
        $sorted = $vals | Sort-Object
        $n = $sorted.Count
        if ($n -le 0) { continue }
        $loIndex = [int](($n - 1) * 0.01)
        $hiIndex = [int](($n - 1) * 0.99)
        $cuts[$v] = [ordered]@{
            p01 = $sorted[$loIndex]
            p99 = $sorted[$hiIndex]
            n = $n
        }
    }
    return $cuts
}

function Apply-Winsor {
    param($Rows, $Cuts, [string[]]$Vars)
    foreach ($r in $Rows) {
        foreach ($v in $Vars) {
            $x = To-Num $r.$v
            $newName = $v + "_w"
            if ($null -eq $x -or $null -eq $Cuts[$v]) {
                $r | Add-Member -NotePropertyName $newName -NotePropertyValue "" -Force
                continue
            }
            $lo = [double]$Cuts[$v].p01
            $hi = [double]$Cuts[$v].p99
            if ($x -lt $lo) { $x = $lo }
            if ($x -gt $hi) { $x = $hi }
            $r | Add-Member -NotePropertyName $newName -NotePropertyValue $x -Force
        }
    }
    return $Rows
}

$all = @()
$sourceRows = 0
$dropYear = 0
$dropST = 0
$dropSuspend = 0
$dropFinancial = 0
$dropAssets = 0
$dropCoreMissing = 0

Import-Csv -LiteralPath $inPath | ForEach-Object {
    $sourceRows += 1
    $yearNum = To-Num $_.year
    if ($null -eq $yearNum -or $yearNum -lt 2016 -or $yearNum -gt 2024) {
        $dropYear += 1
        return
    }
    if ($_.STPT -eq "1" -or $_.STPT -eq "1.0") {
        $dropST += 1
        return
    }
    if ($_.IsSuspend -eq "1" -or $_.IsSuspend -eq "1.0") {
        $dropSuspend += 1
        return
    }
    if (Is-FinancialIndustry $_) {
        $dropFinancial += 1
        return
    }
    $ta = To-Num $_.TotalAssets
    if ($null -eq $ta -or $ta -le 0) {
        $dropAssets += 1
        return
    }
    if ($_.Greenwashing_log -notmatch "\S" -or $_.SA -notmatch "\S") {
        $dropCoreMissing += 1
        return
    }
    $all += (Add-Derived-Fields $_)
}

$winsorVars = @(
    "Greenwashing_log",
    "GreenTalk_log",
    "GreenAction_log",
    "SA",
    "ln_TotalAssets",
    "ROA",
    "AssetLiabilityRatio",
    "CurrentRatio",
    "OperatingRevenueGrowth",
    "BankLoanRatio",
    "CashFlowToAssets",
    "SupplyChainConcentration",
    "Transparency_proxy"
)

$cuts = Get-Cutoffs $all $winsorVars
$all = Apply-Winsor $all $cuts $winsorVars
$all | Export-Csv -LiteralPath $baselinePath -NoTypeInformation -Encoding UTF8

$trans = @()
foreach ($r in $all) {
    if ($r.SupplyChainConcentration -match "\S") {
        $trans += $r
    }
}
$trans | Export-Csv -LiteralPath $transPath -NoTypeInformation -Encoding UTF8

$firmBase = @{}
foreach ($r in $all) { $firmBase[$r.firm_id] = 1 }
$firmTrans = @{}
foreach ($r in $trans) { $firmTrans[$r.firm_id] = 1 }

$summary = @(
    "Created: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')",
    "Input: $inPath",
    "Baseline output: $baselinePath",
    "Transparency output: $transPath",
    "Source rows: $sourceRows",
    "Dropped outside 2016-2024: $dropYear",
    "Dropped ST/*ST/PT: $dropST",
    "Dropped suspended listing: $dropSuspend",
    "Dropped financial industry: $dropFinancial",
    "Dropped missing/nonpositive TotalAssets: $dropAssets",
    "Dropped missing core variables Greenwashing_log or SA: $dropCoreMissing",
    "Baseline rows: $($all.Count)",
    "Baseline firms: $($firmBase.Keys.Count)",
    "Transparency rows: $($trans.Count)",
    "Transparency firms: $($firmTrans.Keys.Count)",
    "Winsorization: 1% and 99% within the cleaned 2016-2024 baseline sample.",
    "Winsorized variables: $($winsorVars -join ', ')",
    "Source data directory was not modified."
)
Set-Content -LiteralPath $logPath -Value $summary -Encoding UTF8

