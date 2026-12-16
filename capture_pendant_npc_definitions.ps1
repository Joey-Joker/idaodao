param([Parameter(Mandatory=$true)][string]$Session)
$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot
& 'E:\Python315\python.exe' -B 'read_pendant_npc_definitions.py' --session $Session *> 'static\mall\fashion_resources\latest_pendant_npc_definitions_read.log'
exit $LASTEXITCODE
