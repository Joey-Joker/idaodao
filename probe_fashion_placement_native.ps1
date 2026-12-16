param([Parameter(Mandatory=$true)][string]$Session)
$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot
& 'E:\Python315\python.exe' -B 'probe_fashion_placement_native.py' --session $Session *> 'static\mall\fashion_resources\latest_placement_native_probe.log'
exit $LASTEXITCODE
