param([Parameter(Mandatory=$true)][string]$Session)
$ErrorActionPreference = 'Stop'
if ($Session -notmatch '^[0-9a-f]{32}$') { throw 'Exact owned session token required' }
$worker = Join-Path $PSScriptRoot 'read_shenbing_passive_resources.py'
$log = Join-Path $PSScriptRoot ('static\shenbing\' + $Session + '_passive_capture.log')
$result = Join-Path $PSScriptRoot ('static\shenbing\' + $Session + '_passive_capture.exit')
& 'E:\Python315\python.exe' -B $worker --session $Session *> $log
$status = $LASTEXITCODE
Set-Content -LiteralPath $result -Value $status -Encoding ascii
exit $status
