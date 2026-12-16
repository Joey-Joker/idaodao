param([string]$PythonPath = 'E:\Python315\python.exe')
$ErrorActionPreference = 'Stop'
$worker = Join-Path $PSScriptRoot 'gm_server.py'
if (-not (Test-Path -LiteralPath $PythonPath)) { throw "Python not found: $PythonPath" }
Start-Process -FilePath $PythonPath -WindowStyle Hidden -WorkingDirectory $PSScriptRoot -ArgumentList @('-B', ('"' + $worker + '"'), '--open') -RedirectStandardOutput (Join-Path $PSScriptRoot 'gm_service.log') -RedirectStandardError (Join-Path $PSScriptRoot 'gm_service_error.log') | Out-Null
