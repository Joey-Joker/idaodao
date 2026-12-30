param([Parameter(Mandatory=$true)][string]$Session,[Parameter(Mandatory=$true)][string]$SourceSession)
$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot
& 'E:\Python315\python.exe' -B 'read_fashion_buff_resources.py' --session $Session --source-session $SourceSession --temporary *> 'static\mall\fashion_resources\latest_temporary_buffs_read.log'
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& 'E:\Python315\python.exe' -B 'read_fashion_buff_resources.py' --session $Session --source-session $SourceSession --temporary --extra *> 'static\mall\fashion_resources\latest_temporary_categories_read.log'
exit $LASTEXITCODE
