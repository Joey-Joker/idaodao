param([Parameter(Mandatory=$true)][string]$Session)
$ErrorActionPreference = 'Stop'
if ($Session -notmatch '^[a-f0-9]{32}$') { throw 'Invalid owned session' }
$taskReader = Join-Path $PSScriptRoot 'read_affix_refine_policies.py'
$ErrorActionPreference = 'Continue'
foreach ($taskBatch in 0..3) {
    $taskLog = Join-Path $PSScriptRoot "static\affix\${Session}_refine_policies_batch${taskBatch}.log"
    & 'E:\Python315\python.exe' -B $taskReader --session $Session --batch $taskBatch *> $taskLog
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
exit 0
