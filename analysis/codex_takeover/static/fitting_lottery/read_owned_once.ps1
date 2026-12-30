$ErrorActionPreference = 'Stop'
$taskReader = Join-Path $PSScriptRoot '../../read_fitting_lottery_resources.py'
$taskLog = Join-Path $PSScriptRoot 'owned_resource_read.log'
try {
    $ErrorActionPreference = 'Continue'
    & 'E:\Python315\python.exe' -B $taskReader --session '236576dce2314172a51f36a00cf33a63' *> $taskLog
    $ErrorActionPreference = 'Stop'
    if ($LASTEXITCODE -ne 0) { throw "Reader exit code $LASTEXITCODE" }
} catch {
    $_ | Out-String | Add-Content -LiteralPath $taskLog -Encoding UTF8
}
