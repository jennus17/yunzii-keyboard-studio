param([switch]$SkipTests)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

if (-not $SkipTests) {
    & python -m unittest discover -s tests -t .
    if ($LASTEXITCODE -ne 0) {
        throw "Tests failed; the executable was not built."
    }
}

& python -m PyInstaller --noconfirm --clean --workpath build\pyinstaller YunziiKeyboardStudio.spec
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed."
}

$Exe = Join-Path $ProjectRoot "dist\YunziiKeyboardStudio.exe"
if (-not (Test-Path $Exe)) {
    throw "Build finished without producing $Exe"
}

$SizeMB = [math]::Round((Get-Item $Exe).Length / 1MB, 1)
Write-Host "Built $Exe ($SizeMB MB)"
