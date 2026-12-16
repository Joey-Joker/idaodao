param([Parameter(Mandatory=$true)][string]$Session)
$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot
& 'E:\Python315\python.exe' -B 'read_fashion_equipment_sources.py' --session $Session --entry-decos *> 'static\mall\fashion_resources\latest_fashion_entry_decorators_read.log'
exit $LASTEXITCODE
