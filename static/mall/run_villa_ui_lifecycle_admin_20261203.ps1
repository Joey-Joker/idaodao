param([switch]$DeferredUi, [switch]$PreviewEntry, [switch]$NativeInput, [switch]$PhysicalInput)
$ErrorActionPreference = 'Stop'
$verifyRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
Set-Location -LiteralPath $verifyRoot
$probeArguments = @('--supervisor-pid', $PID)
if ($DeferredUi) { $probeArguments += '--deferred-ui' }
if ($PreviewEntry) { $probeArguments += '--preview-entry' }
if ($NativeInput) { $probeArguments += '--native-input' }
if ($PhysicalInput) { $probeArguments += '--physical-input' }
$probeLog = Join-Path $verifyRoot ('villa_client_verify_20261128/ui_lifecycle_launch.' + $PID + '.log')
Write-Output ('probe_log=' + $probeLog)
& 'E:/Python315/python.exe' -B 'static/mall/run_villa_ui_lifecycle_20261203.py' @probeArguments *> $probeLog
exit $LASTEXITCODE
