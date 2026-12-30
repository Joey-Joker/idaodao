param([Parameter(Mandatory=$true)][string]$Session)
$ErrorActionPreference = 'Stop'
if ($Session -notmatch '^[a-f0-9]{32}$') { throw 'Invalid owned session' }
$taskReader = Join-Path $PSScriptRoot 'read_qingmei_market_policies.py'
$taskLog = Join-Path $PSScriptRoot "static\mall\${Session}_qingmei_market_item_policies.log"
$ErrorActionPreference = 'Continue'
& 'E:\Python315\python.exe' -B $taskReader --session $Session *> $taskLog
exit $LASTEXITCODE
