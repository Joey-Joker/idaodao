param([Parameter(Mandatory=$true)][string]$Session)
$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot
& 'E:\Python315\python.exe' -B 'read_pendant_archive_index.py' --session $Session *> 'static\mall\fashion_resources\latest_pendant_archive_index_read.log'
exit $LASTEXITCODE
