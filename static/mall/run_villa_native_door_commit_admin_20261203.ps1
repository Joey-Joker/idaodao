param([switch]$Visual)
$ErrorActionPreference = 'Stop'
$verifyRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
Set-Location -LiteralPath $verifyRoot
if (@(Get-Process -Name 'WuXia_Client_dx12' -ErrorAction SilentlyContinue).Count -ne 0) {
    throw 'Existing game process: do not start concurrent isolated verification.'
}
$probeLog = Join-Path $verifyRoot ('villa_client_verify_20261128/native_door_commit.' + $PID + '.log')
$probeArgs = @('-B', 'static/mall/run_villa_native_door_commit_20261203.py', '--supervisor-pid', "$PID")
if ($Visual) { $probeArgs += '--visual' }
& 'E:/Python315/python.exe' @probeArgs *> $probeLog
exit $LASTEXITCODE
