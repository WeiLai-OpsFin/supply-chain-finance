param(
    [string]$ProjectDataDir = "data",
    [long]$MaxXlsxBytes = 10000000,
    [string[]]$OnlyFolders = @()
)

$ErrorActionPreference = "Stop"

$rawDir = Join-Path $ProjectDataDir "raw_selected"
$csvDir = Join-Path $ProjectDataDir "csv_intermediate"
$tmpDir = Join-Path $ProjectDataDir "logs\xlsx_xml_tmp"
New-Item -ItemType Directory -Force -Path $csvDir, $tmpDir | Out-Null

if ($env:ONLY_FOLDERS -and $env:ONLY_FOLDERS.Trim() -ne "") {
    $OnlyFolders = $env:ONLY_FOLDERS -split ";"
}
if ($env:MAX_XLSX_BYTES -and $env:MAX_XLSX_BYTES.Trim() -ne "") {
    $MaxXlsxBytes = [long]$env:MAX_XLSX_BYTES
}

function Unescape-XmlText {
    param([string]$Text)
    if ($null -eq $Text) { return "" }
    $x = $Text -replace "&amp;", "&"
    $x = $x -replace "&lt;", "<"
    $x = $x -replace "&gt;", ">"
    $x = $x -replace "&quot;", '"'
    $x = $x -replace "&apos;", "'"
    return $x
}

function Quote-Csv {
    param([string]$Value)
    if ($null -eq $Value) { $Value = "" }
    $v = $Value -replace '"', '""'
    return '"' + $v + '"'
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

function Convert-XlsxToCsv {
    param(
        [string]$XlsxPath,
        [string]$OutputCsv
    )

    $leaf = Split-Path -Leaf $XlsxPath
    $name = $leaf -replace '\.xlsx$', ''
    $stamp = Get-Date -Format "yyyyMMddHHmmssfff"
    $work = Join-Path $tmpDir ($name + "_" + $stamp)
    New-Item -ItemType Directory -Force -Path $work | Out-Null
    tar -xf $XlsxPath -C $work

    $sheet = Join-Path $work "xl\worksheets\sheet1.xml"
    if (-not (Test-Path -LiteralPath $sheet)) {
        throw "sheet1.xml not found in $XlsxPath"
    }

    $rowNum = 0
    $rowXml = ""
    $wroteFirst = $false
    $buffer = @()
    Get-Content -LiteralPath $sheet -Encoding UTF8 | ForEach-Object {
        $line = $_
        if ($line -match '<row\b') {
            $rowXml = $line
        } elseif ($rowXml.Length -gt 0) {
            $rowXml = $rowXml + " " + $line
        }

        if ($rowXml.Length -gt 0 -and $line -match '</row>') {
            $rowNum += 1

            if ($rowNum -eq 2 -or $rowNum -eq 3) {
                $rowXml = ""
                return
            }

            $values = @()
            $parts = $rowXml -split '<c '
            for ($i = 1; $i -lt $parts.Count; $i++) {
                $cellBody = ($parts[$i] -split '</c>')[0]
                $values += (Get-CellValue ('<c ' + $cellBody + '</c>'))
            }

            $isBlank = $true
            foreach ($v in $values) {
                if ($v -ne "") { $isBlank = $false; break }
            }
            if (-not $isBlank) {
                $lineOut = ($values | ForEach-Object { Quote-Csv $_ }) -join ","
                $buffer += $lineOut
                if ($buffer.Count -ge 2000) {
                    if (-not $wroteFirst) {
                        Set-Content -LiteralPath $OutputCsv -Value $buffer -Encoding UTF8
                        $wroteFirst = $true
                    } else {
                        Add-Content -LiteralPath $OutputCsv -Value $buffer -Encoding UTF8
                    }
                    $buffer = @()
                }
            }
            $rowXml = ""
        }
    }

    if ($buffer.Count -gt 0) {
        if (-not $wroteFirst) {
            Set-Content -LiteralPath $OutputCsv -Value $buffer -Encoding UTF8
        } else {
            Add-Content -LiteralPath $OutputCsv -Value $buffer -Encoding UTF8
        }
    }
}

$xlsxFiles = Get-ChildItem -LiteralPath $rawDir -Recurse -File -Filter "*.xlsx"
foreach ($file in $xlsxFiles) {
    $parent = Split-Path -Leaf $file.DirectoryName
    if ($OnlyFolders.Count -gt 0 -and ($OnlyFolders -notcontains $parent)) {
        continue
    }
    if ($file.Length -gt $MaxXlsxBytes) {
        Write-Host "Skipping large file for PowerShell bridge: $($file.FullName)"
        continue
    }
    $out = Join-Path $csvDir ($parent + ".csv")
    Write-Host "Converting $($file.FullName) -> $out"
    Convert-XlsxToCsv -XlsxPath $file.FullName -OutputCsv $out
}

Get-ChildItem -LiteralPath $csvDir -File |
    Select-Object FullName, Length, LastWriteTime |
    Export-Csv -LiteralPath (Join-Path $ProjectDataDir "logs\csv_intermediate_manifest.csv") -NoTypeInformation -Encoding UTF8
