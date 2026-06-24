param(
    [string]$ProjectDataDir = "data"
)

$ErrorActionPreference = "Stop"

$cleanDir = Join-Path $ProjectDataDir "cleaned"
$inPath = Join-Path $cleanDir "ai_scf_greenwashing_panel_v0.csv"
$outPath = Join-Path $cleanDir "ai_scf_greenwashing_panel_v1.csv"
$logPath = Join-Path $ProjectDataDir "logs\standardize_greenwashing_log.txt"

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

$count = @{}
$sumTalk = @{}
$sumTalkSq = @{}
$sumAction = @{}
$sumActionSq = @{}

Import-Csv -LiteralPath $inPath | ForEach-Object {
    $year = [string]$_.year
    if ($year -notmatch "^\d{4}$") { return }
    $talk = To-Num $_.GreenTalk_raw
    $action = To-Num $_.GreenAction_raw
    if ($null -eq $talk) { $talk = 0 }
    if ($null -eq $action) { $action = 0 }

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
    $talk = To-Num $_.GreenTalk_raw
    $action = To-Num $_.GreenAction_raw
    if ($null -eq $talk) { $talk = 0 }
    if ($null -eq $action) { $action = 0 }

    $tz = 0
    $az = 0
    if ($null -ne $sdTalk[$year] -and $sdTalk[$year] -ne 0) {
        $tz = ($talk - $meanTalk[$year]) / $sdTalk[$year]
    }
    if ($null -ne $sdAction[$year] -and $sdAction[$year] -ne 0) {
        $az = ($action - $meanAction[$year]) / $sdAction[$year]
    }

    $_ | Add-Member -NotePropertyName "GreenTalk_z" -NotePropertyValue $tz -PassThru |
        Add-Member -NotePropertyName "GreenAction_z" -NotePropertyValue $az -PassThru |
        Add-Member -NotePropertyName "Greenwashing" -NotePropertyValue ($tz - $az) -PassThru
} | Export-Csv -LiteralPath $outPath -NoTypeInformation -Encoding UTF8

$rows = 0
$gwNonMissing = 0
Import-Csv -LiteralPath $outPath | ForEach-Object {
    $rows += 1
    if ($_.Greenwashing -match "\S") { $gwNonMissing += 1 }
}

$summary = @(
    "Created: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')",
    "Input: $inPath",
    "Output: $outPath",
    "Rows: $rows",
    "Greenwashing nonmissing rows: $gwNonMissing",
    "Construction: Greenwashing = yearly_z(GreenTalk_raw) - yearly_z(GreenAction_raw).",
    "GreenTalk_raw = GSC_word_freq_annual + Carbon_word_freq_annual.",
    "GreenAction_raw = GSC_action_score + Env_treat_expense/1,000,000 + Carbon_reduction/1,000.",
    "Note: This is the PowerShell v1 standardized panel. Python/R scripts remain the preferred main pipeline once runtimes are allowed."
)
Set-Content -LiteralPath $logPath -Value $summary -Encoding UTF8

