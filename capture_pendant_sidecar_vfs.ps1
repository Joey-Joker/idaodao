$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot
& 'E:\Python315\python.exe' -B 'read_pendant_sidecar_vfs.py' *> 'static\mall\fashion_resources\latest_pendant_sidecar_vfs_read.log'
exit $LASTEXITCODE
