$ErrorActionPreference = 'Stop'
& 'E:\Python315\python.exe' -B (Join-Path $PSScriptRoot 'observe_cultivation.py') *> (Join-Path $PSScriptRoot 'cultivation_probe.latest.log')
if ($LASTEXITCODE -ne 0) { throw 'Cultivation resource probe did not finish.' }
