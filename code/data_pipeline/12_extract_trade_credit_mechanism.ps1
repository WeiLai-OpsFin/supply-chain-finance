param(
    [string]$ProjectDataDir = "data"
)

$ErrorActionPreference = "Stop"

$rawXlsx = Join-Path $ProjectDataDir "raw_selected\commercial_credit\SCF_TradeCreditPower.xlsx"
$tmpRoot = Join-Path $ProjectDataDir "logs\xlsx_xml_tmp"
$outPath = Join-Path $ProjectDataDir "csv_intermediate\commercial_credit_mechanism_annual.csv"
$logPath = Join-Path $ProjectDataDir "logs\extract_trade_credit_mechanism_log.txt"

function Unescape-XmlText {
    param([string]$Text)
    if ($null -eq $Text) { return "" }
    $x = $Text -replace "&amp;", "&"
    $x = $x -replace "&lt;", "<"
    $x = $x -replace "&gt;", ">"
    $x = $x -replace "&quot;", '"'
    $x = $x -replace "&apos;", "'"
    $x = $x -replace "&#xa;", " "
    return $x
}

function Get-CellValue {
    param([string]$CellXml)
    if ($CellXml -match '<t[^>]*>(.*?)</t>') {
        return Unescape-XmlText $Matches[1]
    }
    if ($CellXml -match '<v>(.*?)</v>') {
        return Unescape-XmlText $Matches[1]
    }
    return ""
}

function Quote-Csv {
    param($Value)
    if ($null -eq $Value) { $Value = "" }
    $v = [string]$Value
    $v = $v -replace '"', '""'
    return '"' + $v + '"'
}

function Get-Year {
    param([string]$Value)
    if ($Value -match '(\d{4})') { return $Matches[1] }
    return ""
}

$sheet = ""
$existing = Get-ChildItem -LiteralPath $tmpRoot -Directory -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -match "SCF_TradeCreditPower" } |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 1

if ($null -ne $existing) {
    $candidate = Join-Path $existing.FullName "xl\worksheets\sheet1.xml"
    if (Test-Path -LiteralPath $candidate) {
        $sheet = $candidate
    }
}

if ($sheet -eq "") {
    $stamp = Get-Date -Format "yyyyMMddHHmmssfff"
    $work = Join-Path $tmpRoot ("SCF_TradeCreditPower_mechanism_" + $stamp)
    New-Item -ItemType Directory -Force -Path $work | Out-Null
    tar -xf $rawXlsx -C $work
    $sheet = Join-Path $work "xl\worksheets\sheet1.xml"
}

$header = @(
    "firm_id","year","ShortName","IndustryCode","IndustryName",
    "IndustryCompetition1","IndustryCompetition2",
    "ProvidedTradeCredit","ObtainedTradeCredit","OverallBargainingPower",
    "SupplierPower2","CustomerPower2"
)
Set-Content -LiteralPath $outPath -Value (($header | ForEach-Object { Quote-Csv $_ }) -join ",") -Encoding UTF8

$rowNum = 0
$kept = 0
$buffer = @()
$rowXml = ""

Get-Content -LiteralPath $sheet -Encoding UTF8 | ForEach-Object {
    $line = $_
    if ($line -match '<row\b') {
        $rowXml = $line
    } elseif ($rowXml -ne "") {
        $rowXml = $rowXml + " " + $line
    }

    if ($rowXml -ne "" -and $line -match '</row>') {
        $rowNum += 1
        if ($rowNum -le 3) {
            $rowXml = ""
            return
        }

        $parts = $rowXml -split '<c '
        if ($parts.Count -lt 26) {
            $rowXml = ""
            return
        }

        $symbol = Get-CellValue ('<c ' + (($parts[2] -split '</c>')[0]) + '</c>')
        $shortName = Get-CellValue ('<c ' + (($parts[3] -split '</c>')[0]) + '</c>')
        $endDate = Get-CellValue ('<c ' + (($parts[4] -split '</c>')[0]) + '</c>')
        $stateType = Get-CellValue ('<c ' + (($parts[5] -split '</c>')[0]) + '</c>')
        $industryCode = Get-CellValue ('<c ' + (($parts[6] -split '</c>')[0]) + '</c>')
        $industryName = Get-CellValue ('<c ' + (($parts[7] -split '</c>')[0]) + '</c>')

        if ($symbol -eq "" -or $endDate -notmatch "-12-31" -or ($stateType -ne "1" -and $stateType -ne "1.0")) {
            $rowXml = ""
            return
        }

        $year = Get-Year $endDate
        $industryCompetition1 = Get-CellValue ('<c ' + (($parts[15] -split '</c>')[0]) + '</c>')
        $industryCompetition2 = Get-CellValue ('<c ' + (($parts[16] -split '</c>')[0]) + '</c>')
        $provided = Get-CellValue ('<c ' + (($parts[18] -split '</c>')[0]) + '</c>')
        $obtained = Get-CellValue ('<c ' + (($parts[19] -split '</c>')[0]) + '</c>')
        $overallPower = Get-CellValue ('<c ' + (($parts[23] -split '</c>')[0]) + '</c>')
        $supplierPower2 = Get-CellValue ('<c ' + (($parts[24] -split '</c>')[0]) + '</c>')
        $customerPower2 = Get-CellValue ('<c ' + (($parts[25] -split '</c>')[0]) + '</c>')

        $values = @(
            $symbol,$year,$shortName,$industryCode,$industryName,
            $industryCompetition1,$industryCompetition2,
            $provided,$obtained,$overallPower,$supplierPower2,$customerPower2
        )
        $buffer += (($values | ForEach-Object { Quote-Csv $_ }) -join ",")
        $kept += 1

        if ($buffer.Count -ge 2000) {
            Add-Content -LiteralPath $outPath -Value $buffer -Encoding UTF8
            $buffer = @()
        }
        $rowXml = ""
    }
}

if ($buffer.Count -gt 0) {
    Add-Content -LiteralPath $outPath -Value $buffer -Encoding UTF8
}

$summary = @(
    "Created: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')",
    "Input xlsx: $rawXlsx",
    "Worksheet xml: $sheet",
    "Output: $outPath",
    "Rows scanned including header/unit rows: $rowNum",
    "Annual consolidated rows kept: $kept",
    "Fields kept: $($header -join ', ')",
    "Source data directory was not modified."
)
Set-Content -LiteralPath $logPath -Value $summary -Encoding UTF8

