$ErrorActionPreference = 'Stop'
$OutputEncoding = [System.Text.UTF8Encoding]::new()
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
$verifyRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
Set-Location -LiteralPath $verifyRoot
$runName = 'native_client_' + (Get-Date -Format 'yyyyMMdd_HHmmss_fff')
$verifyOutput = Join-Path 'static/yulingong' $runName
$verifyLog = $verifyOutput + '.log'
Write-Output ('Native verification output: ' + (Join-Path $verifyRoot $verifyOutput))
& 'E:/Python315/python.exe' -B -E -X utf8 'static/yulingong/run_native_yulingong_verify_20261128.py' --output $verifyOutput --supervisor-pid $PID --seconds 180 *> $verifyLog
$verifyExit = $LASTEXITCODE
Get-Content -LiteralPath $verifyLog -Tail 35
exit $verifyExit
