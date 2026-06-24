param(
    [string]$ProjectDataDir = "data"
)

$ErrorActionPreference = "Stop"

$panelPath = Join-Path $ProjectDataDir "cleaned\ai_scf_greenwashing_panel_v2_controls.csv"
$outPath = Join-Path $ProjectDataDir "logs\quality_summary_by_year.csv"

$stats = @{}

Import-Csv -LiteralPath $panelPath | ForEach-Object {
    $year = [string]$_.year
    if ($year -notmatch "^\d{4}$") { return }
    if ($null -eq $stats[$year]) {
        $stats[$year] = [ordered]@{
            year = $year
            rows = 0
            ai_scf_rows = 0
            digital_scf_rows = 0
            greenwashing_rows = 0
            sa_rows = 0
            total_assets_rows = 0
            transparency_rows = 0
            main_sample_rows = 0
        }
    }
    $s = $stats[$year]
    $s.rows += 1
    if ($_.AI_SCF -eq "1") { $s.ai_scf_rows += 1 }
    if ($_.Digital_SCF -eq "1") { $s.digital_scf_rows += 1 }
    if ($_.Greenwashing -match "\S") { $s.greenwashing_rows += 1 }
    if ($_.SA -match "\S") { $s.sa_rows += 1 }
    if ($_.TotalAssets -match "\S") { $s.total_assets_rows += 1 }
    if ($_.SupplyChainConcentration -match "\S") { $s.transparency_rows += 1 }
    if ($_.Greenwashing -match "\S" -and $_.SA -match "\S" -and $_.TotalAssets -match "\S") {
        $s.main_sample_rows += 1
    }
}

$out = foreach ($year in ($stats.Keys | Sort-Object)) {
    New-Object PSObject -Property $stats[$year]
}

$out | Select-Object year,rows,ai_scf_rows,digital_scf_rows,greenwashing_rows,sa_rows,total_assets_rows,transparency_rows,main_sample_rows |
    Export-Csv -LiteralPath $outPath -NoTypeInformation -Encoding UTF8

