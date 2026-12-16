$ErrorActionPreference='Stop'
& 'E:\Python315\python.exe' -B (Join-Path $PSScriptRoot 'observe_npc.py') *> (Join-Path $PSScriptRoot 'npc_probe.latest.log')
if($LASTEXITCODE -ne 0){throw 'NPC probe failed. See npc_probe.latest.log.'}
