$ErrorActionPreference = 'Stop'
$reader = Join-Path $PSScriptRoot 'read_mount_pose.py'
$log = Join-Path $PSScriptRoot 'mount_pose_capture_20261111.log'
& 'E:\Python315\python.exe' $reader --session 'ecf7116d434d4b1eb65593a35afe7236' *> $log
$code = $LASTEXITCODE
Set-Content -LiteralPath (Join-Path $PSScriptRoot 'mount_pose_capture_20261111.exit') -Value $code -Encoding ascii
exit $code
