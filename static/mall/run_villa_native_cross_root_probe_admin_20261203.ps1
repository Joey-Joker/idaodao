param([switch]$InstalledPatch)
$ErrorActionPreference = 'Stop'
$verifyRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
Set-Location -LiteralPath $verifyRoot
if (@(Get-Process -Name 'WuXia_Client_dx12' -ErrorAction SilentlyContinue).Count -ne 0) {
    throw 'Existing game process: do not start concurrent isolated verification.'
}
$probeName = if ($InstalledPatch) { 'native_cross_root_installed.' } else { 'native_cross_root.' }
$probeLog = Join-Path $verifyRoot ('villa_client_verify_20261128/' + $probeName + $PID + '.log')
Write-Output ('probe_log=' + $probeLog)
$probeArgs = @('-B', 'static/mall/run_villa_native_cross_root_probe_20261203.py', '--supervisor-pid', "$PID")
if ($InstalledPatch) { $probeArgs += '--installed-patch' }
& 'E:/Python315/python.exe' @probeArgs *> $probeLog
exit $LASTEXITCODE
