param()
$ErrorActionPreference = 'Stop'
$verifyRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
Set-Location -LiteralPath $verifyRoot
if (@(Get-Process -Name 'WuXia_Client_dx12' -ErrorAction SilentlyContinue).Count -ne 0) {
    throw 'Existing game process: do not start concurrent isolated verification.'
}
$probeLog = Join-Path $verifyRoot ('villa_client_verify_20261128/native_root_cache.' + $PID + '.log')
Write-Output ('probe_log=' + $probeLog)
& 'E:/Python315/python.exe' -B 'static/mall/run_villa_native_root_cache_probe_20261203.py' --supervisor-pid $PID *> $probeLog
exit $LASTEXITCODE
