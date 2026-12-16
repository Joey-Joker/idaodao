param([Parameter(Mandatory=$true)][string]$Session,[switch]$Children)
$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot
$taskReadArgs = @('-B','read_pendant_birth_resources.py','--session',$Session)
if ($Children) { $taskReadArgs += '--children' }
& 'E:\Python315\python.exe' @taskReadArgs *> 'static\mall\fashion_resources\latest_pendant_birth_read.log'
exit $LASTEXITCODE
