$ErrorActionPreference = 'Stop'
$env:PATH = "$env:USERPROFILE\.cargo\bin;$env:PATH"
$env:PYO3_PYTHON = "E:\Python315\python.exe"
$env:PYO3_USE_ABI3_FORWARD_COMPATIBILITY = "1"
Push-Location $PSScriptRoot
try {
    cargo build --release
    $dll = Join-Path $PSScriptRoot "target\release\td_native_rs.dll"
    $pyd = Join-Path (Split-Path $PSScriptRoot -Parent) "td_native_rs.pyd"
    Copy-Item -Force $dll $pyd
    Write-Host "Built and installed: $pyd ($((Get-Item $pyd).Length) bytes)"
} finally {
    Pop-Location
}
