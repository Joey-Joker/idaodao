param([Parameter(Mandatory=$true)][string]$Session)
$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot
& 'E:\Python315\python.exe' -B 'read_starlight_birth_buff.py' --session $Session *> 'static\mall\fashion_resources\latest_starlight_birth_buff_read.log'
exit $LASTEXITCODE
