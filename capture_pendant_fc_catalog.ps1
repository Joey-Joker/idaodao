$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot
& 'E:\Python315\python.exe' -B 'read_pendant_fc_catalog.py' *> 'static\mall\fashion_resources\latest_pendant_fc_catalog_read.log'
exit $LASTEXITCODE
