$ErrorActionPreference = 'Stop'
& 'E:\Python315\python.exe' -B (Join-Path $PSScriptRoot 'observe_jump.py')
if ($LASTEXITCODE -ne 0) { throw 'Jump observation did not finish.' }
