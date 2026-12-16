$ErrorActionPreference = 'Stop'
& 'E:\Python315\python.exe' (Join-Path $PSScriptRoot 'read_passive_text.py') --session 'ecf7116d434d4b1eb65593a35afe7236' *> (Join-Path $PSScriptRoot 'passive_text_capture_20261111.log')
Set-Content -LiteralPath (Join-Path $PSScriptRoot 'passive_text_capture_20261111.exit') -Value $LASTEXITCODE -Encoding ascii
exit $LASTEXITCODE
