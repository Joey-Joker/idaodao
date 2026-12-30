$ErrorActionPreference = 'Stop'
$reader = Join-Path $PSScriptRoot 'read_mount_flight_resources.py'
$log = Join-Path $PSScriptRoot 'mount_flight_capture_20261111.log'
& 'E:\Python315\python.exe' $reader --session '4ef8838c5ac04bf8b94594476be930b3' *> $log
$code = $LASTEXITCODE
Set-Content -LiteralPath (Join-Path $PSScriptRoot 'mount_flight_capture_20261111.exit') -Value $code -Encoding ascii
exit $code
