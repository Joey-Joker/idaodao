param([Parameter(Mandatory=$true)][string]$Session)
$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot
& 'E:\Python315\python.exe' -B 'read_white_egret_resources.py' --session $Session *> 'static\mall\fashion_resources\latest_white_egret_resources_read.log'
exit $LASTEXITCODE
