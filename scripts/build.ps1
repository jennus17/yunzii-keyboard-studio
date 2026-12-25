param([switch]$SkipTests)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

# PyInstaller resolves hidden imports without executing the app. A legacy
# package named ``hid`` can shadow hidapi's working ``hid.pyd`` module and be
# bundled instead, producing an executable that cannot talk to any keyboard.
# Fail early unless the actual backend imports here.
& python -c "import hid; assert callable(getattr(hid, 'enumerate', None)) and callable(getattr(hid, 'device', None)), 'hidapi backend missing'"
if ($LASTEXITCODE -ne 0) {
    throw "The HID backend failed to import. Install requirements.txt in a clean Python environment, then rebuild."
}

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
