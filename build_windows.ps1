param(
    [switch]$Clean,
    [string]$DistPath = "dist"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

function Invoke-Checked {
    param([scriptblock]$Command)
    & $Command
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
}

if ($Clean) {
    if (Test-Path ".\build") { Remove-Item -LiteralPath ".\build" -Recurse -Force }
    if (Test-Path ".\$DistPath") { Remove-Item -LiteralPath ".\$DistPath" -Recurse -Force }
}

if (-not (Test-Path ".\.venv\Scripts\python.exe")) {
    py -3.11 -m venv .venv
}

Invoke-Checked { .\.venv\Scripts\python.exe -m pip install -r requirements.txt }
Invoke-Checked { .\.venv\Scripts\python.exe -m pytest }

$PortableDir = Join-Path (Join-Path $Root $DistPath) "GoH Faction Builder"
$PreserveDir = Join-Path ([System.IO.Path]::GetTempPath()) ("gohfb-preserve-" + [System.Guid]::NewGuid().ToString("N"))
if (Test-Path $PortableDir) {
    $ProjectFiles = Get-ChildItem -LiteralPath $PortableDir -File -Filter "*.gohfaction.json" -ErrorAction SilentlyContinue
    if ($ProjectFiles) {
        New-Item -ItemType Directory -Force -Path $PreserveDir | Out-Null
        foreach ($ProjectFile in $ProjectFiles) {
            Copy-Item -LiteralPath $ProjectFile.FullName -Destination (Join-Path $PreserveDir $ProjectFile.Name) -Force
        }
    }
}

Invoke-Checked { .\.venv\Scripts\python.exe -m PyInstaller -y --clean --noconsole --distpath $DistPath --name "GoH Faction Builder" --paths . --hidden-import goh_faction_builder.gui.main_window goh_faction_builder\__main__.py }

if (Test-Path $PreserveDir) {
    New-Item -ItemType Directory -Force -Path $PortableDir | Out-Null
    Get-ChildItem -LiteralPath $PreserveDir -File -Filter "*.gohfaction.json" | ForEach-Object {
        Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $PortableDir $_.Name) -Force
    }
    Remove-Item -LiteralPath $PreserveDir -Recurse -Force
}

Write-Host "Version portable creee dans: $Root\$DistPath\GoH Faction Builder"
