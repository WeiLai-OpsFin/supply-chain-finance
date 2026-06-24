param(
    [string]$SourceRoot = "external_data_source",
    [string]$ProjectDataDir = "data"
)

$ErrorActionPreference = "Stop"

$rawDir = Join-Path $ProjectDataDir "raw_selected"
New-Item -ItemType Directory -Force -Path $rawDir | Out-Null

$items = @(
    @{ Name = "scf_digital_detail"; Zip = Join-Path $SourceRoot "供应链金融\供应链金融数字化情况明细表173439582(仅供北师香港浸会大学使用).zip" },
    @{ Name = "scf_business_stat"; Zip = Join-Path $SourceRoot "供应链金融\供应链金融业务统计表121435451(仅供北师香港浸会大学使用).zip" },
    @{ Name = "commercial_credit"; Zip = Join-Path $SourceRoot "供应链金融\商业信用及话语权表121722233(仅供北师香港浸会大学使用).zip" },
    @{ Name = "sc_concentration"; Zip = Join-Path $SourceRoot "供应链\供应链集中度指标表111339418(仅供北师香港浸会大学使用).zip" },
    @{ Name = "gsc_wordfreq_stat"; Zip = Join-Path $SourceRoot "绿色供应链\上市公司绿色供应链词频统计表091020326(仅供北师香港浸会大学使用).zip" },
    @{ Name = "carbon_wordfreq_stat"; Zip = Join-Path $SourceRoot "绿色供应链\上市公司碳信息词频统计表100002303(仅供北师香港浸会大学使用).zip" },
    @{ Name = "gsc_management"; Zip = Join-Path $SourceRoot "绿色供应链\上市公司绿色供应链管理指标表101839030(仅供北师香港浸会大学使用).zip" },
    @{ Name = "finconst_sa"; Zip = Join-Path $SourceRoot "经营困境\融资约束—SA指数110018397(仅供北师香港浸会大学使用).zip" },
    @{ Name = "environment_cost"; Zip = Join-Path $SourceRoot "碳中和\上市公司环境治理费用(年)105349362(仅供北师香港浸会大学使用).zip" },
    @{ Name = "carbon_reduction"; Zip = Join-Path $SourceRoot "碳中和\上市公司碳减排情况(年)213224456(仅供北师香港浸会大学使用).zip" },
    @{ Name = "fin_index"; Zip = Join-Path $SourceRoot "经营困境\财务指标212423654(仅供北师香港浸会大学使用).zip" },
    @{ Name = "company_info"; Zip = Join-Path $SourceRoot "公司基本信息\公司基本信息表170126286(仅供北师香港浸会大学使用).zip" }
)

foreach ($item in $items) {
    if (-not (Test-Path -LiteralPath $item.Zip)) {
        Write-Warning "Missing source zip: $($item.Zip)"
        continue
    }
    $target = Join-Path $rawDir $item.Name
    New-Item -ItemType Directory -Force -Path $target | Out-Null
    tar -xf $item.Zip -C $target
}

Get-ChildItem -LiteralPath $rawDir -Recurse -File |
    Select-Object FullName, Length, LastWriteTime |
    Export-Csv -LiteralPath (Join-Path $ProjectDataDir "logs\raw_selected_file_manifest.csv") -NoTypeInformation -Encoding UTF8

