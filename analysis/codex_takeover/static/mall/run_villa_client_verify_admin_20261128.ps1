$ErrorActionPreference = 'Stop'
$verifyRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
Set-Location -LiteralPath $verifyRoot
& 'E:/Python315/python.exe' -B 'static/mall/run_villa_client_verify_20261128.py' --supervisor-pid $PID --auto-enter --exercise --seconds 180 *> 'villa_client_verify_20261128/native_launch.log'
exit $LASTEXITCODE
