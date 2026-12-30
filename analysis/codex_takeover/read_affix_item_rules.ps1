param([Parameter(Mandatory=$true)][string]$Session, [ValidateSet('mall','upgrades','refine','wash')][string]$Scope = 'mall')
$ErrorActionPreference = 'Stop'
if ($Session -notmatch '^[a-f0-9]{32}$') { throw 'Invalid owned session' }
$taskReader = Join-Path $PSScriptRoot 'read_affix_item_rules.py'
$taskLog = Join-Path $PSScriptRoot "static\affix\${Session}_${Scope}_item_rules.log"
$ErrorActionPreference = 'Continue'
& 'E:\Python315\python.exe' -B $taskReader --session $Session --scope $Scope *> $taskLog
exit $LASTEXITCODE
