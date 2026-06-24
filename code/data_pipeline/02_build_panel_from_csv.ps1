param(
    [string]$ProjectDataDir = "data",
    [bool]$UseCommercialCredit = $false
)

$ErrorActionPreference = "Stop"

$csvDir = Join-Path $ProjectDataDir "csv_intermediate"
$cleanDir = Join-Path $ProjectDataDir "cleaned"
$logDir = Join-Path $ProjectDataDir "logs"
New-Item -ItemType Directory -Force -Path $cleanDir, $logDir | Out-Null

function Get-Year {
    param($Value)
    if ($null -eq $Value) { return "" }
    $s = [string]$Value
    if ($s -match '(\d{4})') { return $Matches[1] }
    return ""
}

function To-Num {
    param($Value)
    if ($null -eq $Value) { return $null }
    $s = [string]$Value
    if ($s -notmatch "\S") { return $null }
    $s = $s -replace ",", ""
    try { return [double]$s } catch { return $null }
}

function Add-Field {
    param($Panel, [string]$Key, [string]$Name, $Value)
    if ($null -eq $Panel[$Key]) {
        $Panel[$Key] = [ordered]@{}
    }
    $Panel[$Key][$Name] = $Value
}

function First-NonEmpty {
    param($A, $B)
    if ($null -ne $A -and ([string]$A) -match "\S") { return $A }
    return $B
}

function Max-Value {
    param($A, $B)
    $x = To-Num $A
    $y = To-Num $B
    if ($null -eq $x) { $x = 0 }
    if ($null -eq $y) { $y = 0 }
    if ($x -ge $y) { return $x }
    return $y
}

$panel = @{}

# AI-enabled supply chain finance.
$scfPath = Join-Path $csvDir "scf_digital_detail.csv"
if (Test-Path -LiteralPath $scfPath) {
    Import-Csv -LiteralPath $scfPath | ForEach-Object {
        $symbol = $_.Symbol
        $year = Get-Year $_.EndDate
        if ($symbol -eq "" -or $year -eq "") { return }
        $key = "$symbol|$year"
        $dtype = [string]$_.SCFDigitalType
        $dcode = ([string]$_.SCFDigitalCode) -replace "\.0$", ""
        $content = [string]$_.SCFDigitalContent
        $codes = $dcode -split "[,;，；、\s]+"
        $isAi = if ($dtype -match "人工智能|AI" -or $content -match "人工智能|AI" -or ($codes -contains "1")) { 1 } else { 0 }
        $isBigData = if ($dtype -match "大数据" -or $content -match "大数据" -or ($codes -contains "4")) { 1 } else { 0 }
        $isBlockchain = if ($dtype -match "区块链" -or $content -match "区块链" -or ($codes -contains "2")) { 1 } else { 0 }
        $isCloud = if ($dtype -match "云计算|云技术" -or $content -match "云计算|云技术" -or ($codes -contains "3")) { 1 } else { 0 }
        $isDigital = if ($dtype -match "\S" -or $dcode -match "\S" -or $content -match "\S") { 1 } else { 0 }

        Add-Field $panel $key "firm_id" $symbol
        Add-Field $panel $key "year" $year
        Add-Field $panel $key "AI_SCF" (Max-Value (First-NonEmpty $panel[$key]["AI_SCF"] 0) $isAi)
        Add-Field $panel $key "BigData_SCF" (Max-Value (First-NonEmpty $panel[$key]["BigData_SCF"] 0) $isBigData)
        Add-Field $panel $key "Blockchain_SCF" (Max-Value (First-NonEmpty $panel[$key]["Blockchain_SCF"] 0) $isBlockchain)
        Add-Field $panel $key "CloudComputing_SCF" (Max-Value (First-NonEmpty $panel[$key]["CloudComputing_SCF"] 0) $isCloud)
        Add-Field $panel $key "Digital_SCF" (Max-Value (First-NonEmpty $panel[$key]["Digital_SCF"] 0) $isDigital)
    }
}

# SCF keyword intensity.
$scfStatPath = Join-Path $csvDir "scf_business_stat.csv"
if (Test-Path -LiteralPath $scfStatPath) {
    Import-Csv -LiteralPath $scfStatPath | ForEach-Object {
        $symbol = $_.Symbol
        $year = Get-Year $_.EndDate
        if ($symbol -eq "" -or $year -eq "") { return }
        $key = "$symbol|$year"
        Add-Field $panel $key "firm_id" $symbol
        Add-Field $panel $key "year" $year
        Add-Field $panel $key "SCF_keyword_total" (To-Num $_.SCFKeyWordTotalNum)
        Add-Field $panel $key "SCF_keyword_ratio" (To-Num $_.SCFKeyWordTotalFreqRatio)
    }
}

# Green talk.
$gscWordPath = Join-Path $csvDir "gsc_wordfreq_stat.csv"
if (Test-Path -LiteralPath $gscWordPath) {
    Import-Csv -LiteralPath $gscWordPath | ForEach-Object {
        $symbol = $_.Symbol
        $year = Get-Year $_.EndDate
        if ($symbol -eq "" -or $year -eq "") { return }
        $key = "$symbol|$year"
        Add-Field $panel $key "firm_id" $symbol
        Add-Field $panel $key "year" $year
        Add-Field $panel $key "GSC_word_freq_annual" (To-Num $_.AnnRprtTtlWrdFrqncy)
        Add-Field $panel $key "GSC_sentence_freq_annual" (To-Num $_.AnnRprtTtlSntnncFrqncy)
    }
}

$carbonWordPath = Join-Path $csvDir "carbon_wordfreq_stat.csv"
if (Test-Path -LiteralPath $carbonWordPath) {
    Import-Csv -LiteralPath $carbonWordPath | ForEach-Object {
        $symbol = $_.Symbol
        $year = Get-Year $_.EndDate
        if ($symbol -eq "" -or $year -eq "") { return }
        $key = "$symbol|$year"
        Add-Field $panel $key "firm_id" $symbol
        Add-Field $panel $key "year" $year
        Add-Field $panel $key "Carbon_word_freq_annual" (To-Num $_.ARCITtlWrdFrqncy)
        Add-Field $panel $key "Carbon_sentence_freq_annual" (To-Num $_.ARCITtlSntnncFrqncy)
    }
}

# Green action.
$gscMgmtPath = Join-Path $csvDir "gsc_management.csv"
if (Test-Path -LiteralPath $gscMgmtPath) {
    Import-Csv -LiteralPath $gscMgmtPath | ForEach-Object {
        $symbol = $_.Symbol
        $year = Get-Year $_.EndDate
        if ($symbol -eq "" -or $year -eq "") { return }
        $key = "$symbol|$year"
        $vars = @("IsGSCManStr","IsGSCManOrg","IsImpGreSupMan","IsGreenProduction","IsGreenProduct","IsGreenInfoDis","IsPublishCSRReport","IsGreenOutput")
        $score = 0
        foreach ($v in $vars) {
            $n = To-Num $_.$v
            if ($null -ne $n) { $score += $n }
        }
        Add-Field $panel $key "firm_id" $symbol
        Add-Field $panel $key "year" $year
        Add-Field $panel $key "GSC_action_score" $score
        Add-Field $panel $key "FundUtilizeRate" (To-Num $_.FundUtilizeRate)
        Add-Field $panel $key "InventoryUtilizeRate" (To-Num $_.InventoryUtilizeRate)
        Add-Field $panel $key "AssetUtilizeRate" (To-Num $_.AssetUtilizeRate)
    }
}

$envCostPath = Join-Path $csvDir "environment_cost.csv"
if (Test-Path -LiteralPath $envCostPath) {
    Import-Csv -LiteralPath $envCostPath | ForEach-Object {
        $symbol = $_.Symbol
        $year = Get-Year $_.EndDate
        if ($symbol -eq "" -or $year -eq "") { return }
        $key = "$symbol|$year"
        Add-Field $panel $key "firm_id" $symbol
        Add-Field $panel $key "year" $year
        $old = To-Num (First-NonEmpty $panel[$key]["Env_treat_expense"] 0)
        $new = To-Num $_.Amount
        if ($null -ne $new) { Add-Field $panel $key "Env_treat_expense" ($old + $new) }
    }
}

$carbonReducePath = Join-Path $csvDir "carbon_reduction.csv"
if (Test-Path -LiteralPath $carbonReducePath) {
    Import-Csv -LiteralPath $carbonReducePath | ForEach-Object {
        $symbol = $_.Symbol
        $year = Get-Year $_.EndDate
        if ($symbol -eq "" -or $year -eq "") { return }
        $key = "$symbol|$year"
        Add-Field $panel $key "firm_id" $symbol
        Add-Field $panel $key "year" $year
        Add-Field $panel $key "Carbon_reduction" (First-NonEmpty (To-Num $_.CEmissRed) (To-Num $_.CO2EmissRed))
    }
}

# Financing constraints.
$saPath = Join-Path $csvDir "finconst_sa.csv"
if (Test-Path -LiteralPath $saPath) {
    Import-Csv -LiteralPath $saPath | ForEach-Object {
        $symbol = $_.Symbol
        $year = Get-Year $_.Enddate
        if ($year -eq "") { $year = Get-Year $_.EndDate }
        if ($symbol -eq "" -or $year -eq "") { return }
        $key = "$symbol|$year"
        Add-Field $panel $key "firm_id" $symbol
        Add-Field $panel $key "year" $year
        Add-Field $panel $key "SA" (To-Num $_.SA)
        Add-Field $panel $key "STPT" (To-Num $_.STPT)
        Add-Field $panel $key "IsSuspend" (To-Num $_.IsSuspend)
        Add-Field $panel $key "BusinessYear" (To-Num $_.BusinessYear)
    }
}

# Supply-chain transparency proxy and trade credit.
$concPath = Join-Path $csvDir "sc_concentration.csv"
if (Test-Path -LiteralPath $concPath) {
    Import-Csv -LiteralPath $concPath | ForEach-Object {
        $symbol = $_.Symbol
        $year = Get-Year $_.EndDate
        if ($symbol -eq "" -or $year -eq "") { return }
        $key = "$symbol|$year"
        $scc = To-Num $_.SupplyChainConcentration
        Add-Field $panel $key "firm_id" $symbol
        Add-Field $panel $key "year" $year
        Add-Field $panel $key "SupplyChainConcentration" $scc
        if ($null -ne $scc) { Add-Field $panel $key "Transparency_proxy" (-1 * $scc) }
        Add-Field $panel $key "CustomerConcentration" (To-Num $_.CustomerConcentration)
        Add-Field $panel $key "PurchaseConcentration" (To-Num $_.PurchaseConcentration)
    }
}

$creditPath = Join-Path $csvDir "commercial_credit.csv"
if ($UseCommercialCredit -and (Test-Path -LiteralPath $creditPath)) {
    Import-Csv -LiteralPath $creditPath | ForEach-Object {
        $symbol = $_.Symbol
        $year = Get-Year $_.EndDate
        if ($symbol -eq "" -or $year -eq "") { return }
        $key = "$symbol|$year"
        Add-Field $panel $key "firm_id" $symbol
        Add-Field $panel $key "year" $year
        Add-Field $panel $key "ProvidedTradeCredit" (To-Num $_.ProvidedTradeCredit)
        Add-Field $panel $key "ObtainedTradeCredit" (To-Num $_.ObtainedTradeCredit)
        Add-Field $panel $key "OverallBargainingPower" (To-Num $_.OverallBargainingPower)
        Add-Field $panel $key "IndustryCompetition1" (To-Num $_.IndustryCompetition1)
        Add-Field $panel $key "IndustryCompetition2" (To-Num $_.IndustryCompetition2)
    }
}

# Controls.
$finPath = Join-Path $csvDir "fin_index.csv"
if (Test-Path -LiteralPath $finPath) {
    Import-Csv -LiteralPath $finPath | ForEach-Object {
        $symbol = $_.Symbol
        $year = Get-Year $_.EndDate
        if ($symbol -eq "" -or $year -eq "") { return }
        if ($_.StateType -ne "" -and $_.StateType -ne "A") { return }
        $key = "$symbol|$year"
        Add-Field $panel $key "firm_id" $symbol
        Add-Field $panel $key "year" $year
        Add-Field $panel $key "ShortName" $_.ShortName
        Add-Field $panel $key "IndustryCode" $_.IndustryCode
        Add-Field $panel $key "IndustryName" $_.IndustryName
        Add-Field $panel $key "TotalAssets" (To-Num $_.TotalAssets)
        Add-Field $panel $key "TotalLiabilities" (To-Num $_.TotalLiabilities)
        Add-Field $panel $key "OperatingRevenue" (To-Num $_.OperatingRevenue)
        Add-Field $panel $key "OperatingNetCashFlow" (To-Num $_.OperatingNetCashFlow)
        Add-Field $panel $key "ROA" (To-Num $_.ROA)
        Add-Field $panel $key "AssetLiabilityRatio" (To-Num $_.AssetLiabilityRatio)
        Add-Field $panel $key "TangibleAssetRatio" (To-Num $_.TangibleAssetRatio)
        Add-Field $panel $key "CurrentRatio" (To-Num $_.CurrentRatio)
        Add-Field $panel $key "OperatingRevenueGrowth" (To-Num $_.OperatingRevenueGrowth)
        Add-Field $panel $key "BankLoanRatio" (To-Num $_.BankLoanRatio)
    }
}

function Set-GreenwashingMeasures {
    param($Panel)

    foreach ($key in $Panel.Keys) {
        $row = $Panel[$key]
        $gscTalk = To-Num (First-NonEmpty $row["GSC_word_freq_annual"] 0)
        $carbonTalk = To-Num (First-NonEmpty $row["Carbon_word_freq_annual"] 0)
        $actionScore = To-Num (First-NonEmpty $row["GSC_action_score"] 0)
        $envExpense = To-Num (First-NonEmpty $row["Env_treat_expense"] 0)
        $carbonReduction = To-Num (First-NonEmpty $row["Carbon_reduction"] 0)

        if ($null -eq $gscTalk) { $gscTalk = 0 }
        if ($null -eq $carbonTalk) { $carbonTalk = 0 }
        if ($null -eq $actionScore) { $actionScore = 0 }
        if ($null -eq $envExpense) { $envExpense = 0 }
        if ($null -eq $carbonReduction) { $carbonReduction = 0 }

        if ($gscTalk -lt 0) { $gscTalk = 0 }
        if ($carbonTalk -lt 0) { $carbonTalk = 0 }
        if ($envExpense -lt 0) { $envExpense = 0 }
        if ($carbonReduction -lt 0) { $carbonReduction = 0 }

        $greenTalk = $gscTalk + $carbonTalk
        $greenAction = $actionScore + ($envExpense / 1000000) + ($carbonReduction / 1000)

        Add-Field $Panel $key "GreenTalk_raw" $greenTalk
        Add-Field $Panel $key "GreenAction_raw" $greenAction
        Add-Field $Panel $key "Greenwashing_raw" ($greenTalk - $greenAction)
    }
}

Set-GreenwashingMeasures $panel

function Write-PanelCsv {
    param($Panel, [string]$Path)
    $cols = @(
        "firm_id","year","ShortName","IndustryCode","IndustryName",
        "AI_SCF","Digital_SCF","BigData_SCF","Blockchain_SCF","CloudComputing_SCF",
        "SCF_keyword_total","SCF_keyword_ratio",
        "GSC_word_freq_annual","GSC_sentence_freq_annual","Carbon_word_freq_annual","Carbon_sentence_freq_annual",
        "GreenTalk_raw","GSC_action_score","Env_treat_expense","Carbon_reduction","GreenAction_raw","Greenwashing_raw",
        "SA","Transparency_proxy","SupplyChainConcentration","CustomerConcentration","PurchaseConcentration",
        "ProvidedTradeCredit","ObtainedTradeCredit","OverallBargainingPower",
        "TotalAssets","TotalLiabilities","OperatingRevenue","OperatingNetCashFlow","ROA","AssetLiabilityRatio",
        "TangibleAssetRatio","CurrentRatio","OperatingRevenueGrowth","BankLoanRatio",
        "STPT","IsSuspend","BusinessYear","IndustryCompetition1","IndustryCompetition2"
    )
    $header = $cols -join ","
    Set-Content -LiteralPath $Path -Value $header -Encoding UTF8
    $buffer = @()
    foreach ($key in ($Panel.Keys | Sort-Object)) {
        $row = $Panel[$key]
        $values = @()
        foreach ($c in $cols) {
            $v = ""
            if ($null -ne $row[$c]) { $v = [string]$row[$c] }
            $v = $v -replace '"', '""'
            $values += ('"' + $v + '"')
        }
        $buffer += ($values -join ",")
        if ($buffer.Count -ge 2000) {
            Add-Content -LiteralPath $Path -Value $buffer -Encoding UTF8
            $buffer = @()
        }
    }
    if ($buffer.Count -gt 0) {
        Add-Content -LiteralPath $Path -Value $buffer -Encoding UTF8
    }
}

$panelPath = Join-Path $cleanDir "ai_scf_greenwashing_panel_raw.csv"
Write-PanelCsv $panel $panelPath

$summary = @(
    "Created: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')",
    "Panel rows: $($panel.Count)",
    "Output: $panelPath",
    "Note: Greenwashing_raw is provisional. The final standardized Greenwashing variable is built by Python/R when that runtime is available."
)
Set-Content -LiteralPath (Join-Path $logDir "build_panel_from_csv_log.txt") -Value $summary -Encoding UTF8
