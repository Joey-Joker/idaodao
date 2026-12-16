param([Parameter(Mandatory=$true)][string]$Session,[ValidateSet('Skills','Buffs','Recast','RecastLate','Names','Peacock')][string]$Mode='Skills')
$ErrorActionPreference = 'Stop'
if ($Session -notmatch '^[0-9a-f]{32}$') { throw 'Exact owned session token required' }
$worker = Join-Path $PSScriptRoot 'read_dabei_resources.py'
$log = Join-Path $PSScriptRoot ($Session + '_dabei_' + $Mode + '.log')
$result = Join-Path $PSScriptRoot ($Session + '_dabei_' + $Mode + '.exit')
$extra = @()
if ($Mode -eq 'Buffs') { $extra = @('--buffs') }
if ($Mode -eq 'Recast') { $extra = @('--recast') }
if ($Mode -eq 'RecastLate') { $extra = @('--recast-late') }
if ($Mode -eq 'Names') { $extra = @('--names') }
if ($Mode -eq 'Peacock') { $extra = @('--peacock') }
& 'E:\Python315\python.exe' -B $worker $Session @extra *> $log
$status = $LASTEXITCODE
Set-Content -LiteralPath $result -Value $status -Encoding ascii
exit $status
