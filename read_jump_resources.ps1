$ErrorActionPreference = 'Stop'
& 'E:\Python315\python.exe' -B (Join-Path $PSScriptRoot 'observe_jump.py') --resources
if ($LASTEXITCODE -ne 0) { throw 'Jump resources did not finish.' }
