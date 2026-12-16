$ErrorActionPreference = 'Stop'
& 'E:\Python315\python.exe' -B (Join-Path $PSScriptRoot 'observe_jump.py') --detail
if ($LASTEXITCODE -ne 0) { throw 'Jump detail observation did not finish.' }
