param([Parameter(Mandatory=$true)][string]$Session)
$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot
& 'E:\Python315\python.exe' -B 'read_yishang_wear_sources.py' --session $Session *> 'static\mall\fashion_resources\latest_yishang_wear_sources_read.log'
exit $LASTEXITCODE
