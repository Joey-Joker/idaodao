$ErrorActionPreference = 'Stop'
$verifyRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
Set-Location -LiteralPath $verifyRoot
if (@(Get-Process -Name 'WuXia_Client_dx12' -ErrorAction SilentlyContinue).Count -ne 0) {
    throw 'Existing game process: do not start concurrent isolated verification.'
}
$probeLog = Join-Path $verifyRoot ('villa_client_verify_20261128/dirty_acceptance.' + $PID + '.log')
& 'E:/Python315/python.exe' -B static/mall/run_villa_dirty_acceptance_20261204.py --supervisor-pid "$PID" *> $probeLog
exit $LASTEXITCODE
