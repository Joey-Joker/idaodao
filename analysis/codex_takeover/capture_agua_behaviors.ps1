param([Parameter(Mandatory=$true)][string]$Session)
$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot
& 'E:\Python315\python.exe' -B 'read_agua_behaviors.py' --session $Session *> 'static\mall\fashion_resources\latest_agua_behavior_read.log'
exit $LASTEXITCODE
