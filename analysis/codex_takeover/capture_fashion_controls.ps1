param([Parameter(Mandatory=$true)][string]$Session)
$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot
& 'E:\Python315\python.exe' -B 'read_fashion_control_resources.py' --session $Session *> 'static\mall\fashion_resources\latest_fashion_controls_read.log'
exit $LASTEXITCODE
