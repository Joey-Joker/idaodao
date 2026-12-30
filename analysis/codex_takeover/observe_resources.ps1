$ErrorActionPreference = 'Stop'
& 'E:\Python315\python.exe' -B (Join-Path $PSScriptRoot 'observe_resources.py')
if ($LASTEXITCODE -ne 0) { throw 'Resource snapshot did not finish.' }
