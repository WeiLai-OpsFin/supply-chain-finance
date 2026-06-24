param(
    [string]$ProjectDataDir = "data"
)

$ErrorActionPreference = "Stop"

$cleanDir = Join-Path $ProjectDataDir "cleaned"
$inPath = Join-Path $cleanDir "ai_scf_greenwashing_panel_raw.csv"
$outPath = Join-Path $cleanDir "ai_scf_greenwashing_panel_v0.csv"
$logPath = Join-Path $ProjectDataDir "logs\finalize_core_panel_log.txt"

$flagCols = @("AI_SCF","Digital_SCF","BigData_SCF","Blockchain_SCF","CloudComputing_SCF")

Import-Csv -LiteralPath $inPath | ForEach-Object {
    foreach ($c in $flagCols) {
        if ($null -eq $_.$c -or ([string]$_.$c) -notmatch "\S") {
            $_.$c = "0"
        }
    }
    $_
} | Export-Csv -LiteralPath $outPath -NoTypeInformation -Encoding UTF8

$rows = 0
$ai = 0
$digital = 0
$greenTalkNonMissing = 0
$saNonMissing = 0
$transNonMissing = 0

Import-Csv -LiteralPath $outPath | ForEach-Object {
    $rows += 1
    if ($_.AI_SCF -eq "1") { $ai += 1 }
    if ($_.Digital_SCF -eq "1") { $digital += 1 }
    if ($_.GreenTalk_raw -match "\S") { $greenTalkNonMissing += 1 }
    if ($_.SA -match "\S") { $saNonMissing += 1 }
    if ($_.SupplyChainConcentration -match "\S") { $transNonMissing += 1 }
}

$summary = @(
    "Created: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')",
    "Input: $inPath",
    "Output: $outPath",
    "Rows: $rows",
    "AI_SCF rows: $ai",
    "Digital_SCF rows: $digital",
    "GreenTalk_raw nonmissing rows: $greenTalkNonMissing",
    "SA nonmissing rows: $saNonMissing",
    "SupplyChainConcentration nonmissing rows: $transNonMissing",
    "Note: AI/Digital technology flags are filled to 0 where no SCF digital record is present.",
    "Note: Greenwashing_raw is provisional. Final standardized Greenwashing requires Python/R or another unrestricted runtime."
)
Set-Content -LiteralPath $logPath -Value $summary -Encoding UTF8

