param([Parameter(Mandatory=$true)][string]$Session)
$ErrorActionPreference = 'Stop'
if ($Session -notmatch '^[a-f0-9]{32}$') { throw 'Invalid owned session' }
$taskReader = Join-Path $PSScriptRoot 'read_timed_equipment_use_texts.py'
$taskLog = Join-Path $PSScriptRoot "static\items\${Session}_timed_equipment_use_texts.log"
$ErrorActionPreference = 'Continue'
& 'E:\Python315\python.exe' -B $taskReader --session $Session *> $taskLog
exit $LASTEXITCODE
