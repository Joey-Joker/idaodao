$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
& 'E:\Python315\python.exe' -B 'read_fashion_dye_resources.py' *> 'static\mall\dye_resources\live_capture.log'
exit $LASTEXITCODE
