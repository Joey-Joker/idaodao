param([Parameter(Mandatory=$true)][string]$Session, [ValidateSet('normal','weekly')][string]$Scope = 'normal')
$ErrorActionPreference = 'Stop'
if ($Session -notmatch '^[a-f0-9]{32}$') { throw 'Invalid owned session' }
$taskReader = Join-Path $PSScriptRoot 'read_langwen_exchange_policies.py'
$taskLog = Join-Path $PSScriptRoot "static\mall\langwen_${Scope}_item_policies_20261111.log"
$ErrorActionPreference = 'Continue'
& 'E:\Python315\python.exe' -B $taskReader --session $Session --scope $Scope *> $taskLog
exit $LASTEXITCODE
