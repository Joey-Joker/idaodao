$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot
& 'E:\Python315\python.exe' -B 'read_pendant_archive_backends.py' *> 'static\mall\fashion_resources\latest_pendant_archive_backends_read.log'
exit $LASTEXITCODE
