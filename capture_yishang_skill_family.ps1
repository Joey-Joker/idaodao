param([Parameter(Mandatory=$true)][string]$Session)
$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot
& 'E:\Python315\python.exe' -B 'read_yishang_skill_family.py' --session $Session *> 'static\mall\fashion_resources\latest_yishang_family_read.log'
exit $LASTEXITCODE
