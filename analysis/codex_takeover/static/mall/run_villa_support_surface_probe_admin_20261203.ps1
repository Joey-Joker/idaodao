param([switch]$Attachment)
$ErrorActionPreference = 'Stop'
$verifyRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
Set-Location -LiteralPath $verifyRoot
if (@(Get-Process -Name 'WuXia_Client_dx12' -ErrorAction SilentlyContinue).Count -ne 0) {
    throw 'Existing game process: do not start concurrent isolated verification.'
}
$probeName = if ($Attachment) { 'support_attachment.' } else { 'support_surface.' }
$probeLog = Join-Path $verifyRoot ('villa_client_verify_20261128/' + $probeName + $PID + '.log')
$probeArgs = @('-B','static/mall/run_villa_support_surface_probe_20261203.py','--supervisor-pid',"$PID")
if ($Attachment) { $probeArgs += '--attachment' }
& 'E:/Python315/python.exe' @probeArgs *> $probeLog
exit $LASTEXITCODE
