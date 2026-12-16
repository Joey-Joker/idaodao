param([switch]$FailedOrigin, [switch]$RearmHeight)
$ErrorActionPreference = 'Stop'
$verifyRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
Set-Location -LiteralPath $verifyRoot
$probeArguments = @('--supervisor-pid', $PID)
if ($FailedOrigin) { $probeArguments += @('--world-origin', 228, 149, 9251) }
if ($RearmHeight) { $probeArguments += '--rearm-height-probe' }
& 'E:/Python315/python.exe' -B 'static/mall/run_villa_spawn_probe_20261203.py' @probeArguments *> 'villa_client_verify_20261128/spawn_launch.log'
exit $LASTEXITCODE
