param(
    [string]$ProjectDataDir = "data"
)

$ErrorActionPreference = "Stop"

$cleanDir = Join-Path $ProjectDataDir "cleaned"
$inPath = Join-Path $cleanDir "ai_scf_greenwashing_panel_v2_controls.csv"
$outPath = Join-Path $cleanDir "ai_scf_greenwashing_panel_v3_loggw.csv"
$logPath = Join-Path $ProjectDataDir "logs\build_log_greenwashing_log.txt"

function To-Num {
    param($Value)
    if ($null -eq $Value) { return $null }
    $s = [string]$Value
    if ($s -notmatch "\S") { return $null }
    $s = $s -replace ",", ""
    try { return [double]$s } catch { return $null }
}

function Sqrt-Value {
    param([double]$Value)
    if ($Value -le 0) { return 0 }
    $x = $Value
    if ($x -lt 1) { $x = 1 }
    for ($i = 0; $i -lt 30; $i += 1) {
        $x = 0.5 * ($x + ($Value / $x))
    }
    return $x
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

function Get-LogMeasures {
    param($Row)
    $gscTalk = To-Num $Row.GSC_word_freq_annual
    $carbonTalk = To-Num $Row.Carbon_word_freq_annual
    $actionScore = To-Num $Row.GSC_action_score
    $envExpense = To-Num $Row.Env_treat_expense
    $carbonReduction = To-Num $Row.Carbon_reduction

    if ($null -eq $gscTalk) { $gscTalk = 0 }
    if ($null -eq $carbonTalk) { $carbonTalk = 0 }
    if ($null -eq $actionScore) { $actionScore = 0 }
    if ($null -eq $envExpense) { $envExpense = 0 }
    if ($null -eq $carbonReduction) { $carbonReduction = 0 }

    if ($gscTalk -lt 0) { $gscTalk = 0 }
    if ($carbonTalk -lt 0) { $carbonTalk = 0 }
    if ($actionScore -lt 0) { $actionScore = 0 }
    if ($envExpense -lt 0) { $envExpense = 0 }
    if ($carbonReduction -lt 0) { $carbonReduction = 0 }

    $talkLog = Ln-Value (1 + $gscTalk + $carbonTalk)
    $actionLog = $actionScore + (Ln-Value (1 + $envExpense)) + (Ln-Value (1 + $carbonReduction))

    return @($talkLog, $actionLog)
}

$count = @{}
$sumTalk = @{}
$sumTalkSq = @{}
$sumAction = @{}
$sumActionSq = @{}

Import-Csv -LiteralPath $inPath | ForEach-Object {
    $year = [string]$_.year
    if ($year -notmatch "^\d{4}$") { return }
    $m = Get-LogMeasures $_
    $talk = [double]$m[0]
    $action = [double]$m[1]

    if ($null -eq $count[$year]) {
        $count[$year] = 0
        $sumTalk[$year] = 0
        $sumTalkSq[$year] = 0
        $sumAction[$year] = 0
        $sumActionSq[$year] = 0
    }
    $count[$year] = $count[$year] + 1
    $sumTalk[$year] = $sumTalk[$year] + $talk
    $sumTalkSq[$year] = $sumTalkSq[$year] + ($talk * $talk)
    $sumAction[$year] = $sumAction[$year] + $action
    $sumActionSq[$year] = $sumActionSq[$year] + ($action * $action)
}

$meanTalk = @{}
$sdTalk = @{}
$meanAction = @{}
$sdAction = @{}

foreach ($year in $count.Keys) {
    $n = [double]$count[$year]
    if ($n -le 0) { continue }
    $mt = [double]$sumTalk[$year] / $n
    $ma = [double]$sumAction[$year] / $n
    $vt = ([double]$sumTalkSq[$year] / $n) - ($mt * $mt)
    $va = ([double]$sumActionSq[$year] / $n) - ($ma * $ma)
    if ($vt -lt 0) { $vt = 0 }
    if ($va -lt 0) { $va = 0 }
    $meanTalk[$year] = $mt
    $meanAction[$year] = $ma
    $sdTalk[$year] = Sqrt-Value $vt
    $sdAction[$year] = Sqrt-Value $va
}

Import-Csv -LiteralPath $inPath | ForEach-Object {
    $year = [string]$_.year
    $m = Get-LogMeasures $_
    $talkLog = [double]$m[0]
    $actionLog = [double]$m[1]
    $talkZ = 0
    $actionZ = 0
    if ($null -ne $sdTalk[$year] -and $sdTalk[$year] -ne 0) {
        $talkZ = ($talkLog - $meanTalk[$year]) / $sdTalk[$year]
    }
    if ($null -ne $sdAction[$year] -and $sdAction[$year] -ne 0) {
        $actionZ = ($actionLog - $meanAction[$year]) / $sdAction[$year]
    }

    $_ | Add-Member -NotePropertyName "GreenTalk_log" -NotePropertyValue $talkLog -PassThru |
        Add-Member -NotePropertyName "GreenAction_log" -NotePropertyValue $actionLog -PassThru |
        Add-Member -NotePropertyName "GreenTalk_log_z" -NotePropertyValue $talkZ -PassThru |
        Add-Member -NotePropertyName "GreenAction_log_z" -NotePropertyValue $actionZ -PassThru |
        Add-Member -NotePropertyName "Greenwashing_log" -NotePropertyValue ($talkZ - $actionZ) -PassThru
} | Export-Csv -LiteralPath $outPath -NoTypeInformation -Encoding UTF8

$rows = 0
$nonMissing = 0
Import-Csv -LiteralPath $outPath | ForEach-Object {
    $rows += 1
    if ($_.Greenwashing_log -match "\S") { $nonMissing += 1 }
}

$summary = @(
    "Created: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')",
    "Input: $inPath",
    "Output: $outPath",
    "Rows: $rows",
    "Greenwashing_log nonmissing rows: $nonMissing",
    "Construction: Greenwashing_log = yearly_z(GreenTalk_log) - yearly_z(GreenAction_log).",
    "GreenTalk_log = ln(1 + GSC_word_freq_annual + Carbon_word_freq_annual).",
    "GreenAction_log = GSC_action_score + ln(1 + Env_treat_expense) + ln(1 + Carbon_reduction).",
    "Source data directory was not modified."
)
Set-Content -LiteralPath $logPath -Value $summary -Encoding UTF8

