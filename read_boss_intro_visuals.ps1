$ErrorActionPreference = 'Stop'
$introVisualLog = Join-Path $PSScriptRoot 'boss_intro_visuals.latest.log'
& 'E:\Python315\python.exe' -B (Join-Path $PSScriptRoot 'read_boss_intro_visuals.py') --buffs 2>&1 | Out-File -LiteralPath $introVisualLog -Encoding utf8
if ($LASTEXITCODE -ne 0) { throw 'Read-only Boss introduction visual capture failed.' }
