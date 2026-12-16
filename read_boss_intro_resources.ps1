$ErrorActionPreference = 'Stop'
$introReadLog = Join-Path $PSScriptRoot 'boss_intro_resources.latest.log'
& 'E:\Python315\python.exe' -B (Join-Path $PSScriptRoot 'static\combat\read_dungeon_npc_skills.py') --all-dungeons --request (Join-Path $PSScriptRoot 'static\combat\intro_born_skill_request.json') --max-ms 20000 2>&1 | Out-File -LiteralPath $introReadLog -Encoding utf8
if ($LASTEXITCODE -ne 0) { throw 'Original Boss introduction skill read failed.' }
