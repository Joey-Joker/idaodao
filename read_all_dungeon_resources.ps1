$ErrorActionPreference = 'Stop'
$dungeonReadLog = Join-Path $PSScriptRoot 'all_dungeon_resources.latest.log'
& 'E:\Python315\python.exe' -B (Join-Path $PSScriptRoot 'observe_cached_npc_drop.py') --all-ui-drops --request (Join-Path $PSScriptRoot 'static\dungeons\drop_rules\drop_resume_request.json') --max-ms 20000 2>&1 | Out-File -LiteralPath $dungeonReadLog -Encoding utf8
if ($LASTEXITCODE -ne 0) { throw 'Dungeon drop capture failed.' }
& 'E:\Python315\python.exe' -B (Join-Path $PSScriptRoot 'static\combat\build_all_skill_requests.py') 2>&1 | Out-File -LiteralPath $dungeonReadLog -Append -Encoding utf8
if ($LASTEXITCODE -ne 0) { throw 'Dungeon skill request validation failed.' }
& 'E:\Python315\python.exe' -B (Join-Path $PSScriptRoot 'static\combat\read_dungeon_npc_skills.py') --all-dungeons --max-ms 20000 2>&1 | Out-File -LiteralPath $dungeonReadLog -Append -Encoding utf8
if ($LASTEXITCODE -ne 0) { throw 'Dungeon skill capture failed.' }
