$ErrorActionPreference = 'Stop'
$verifyRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
Set-Location -LiteralPath $verifyRoot
& 'E:/Python315/python.exe' -B 'static/mall/run_villa_ground_probe_20261202.py' --supervisor-pid $PID --merge-batch-probe *> 'villa_client_verify_20261128/cache_batch_launch.log'
exit $LASTEXITCODE
