param([string]$PythonPath = '')
$ErrorActionPreference = 'Stop'
$worker = Join-Path $PSScriptRoot 'gm_server.py'
if (-not $PythonPath -or -not (Test-Path -LiteralPath $PythonPath)) {
    $bundledPy = Join-Path $PSScriptRoot '..\..\runtime\python\python.exe'
    if (Test-Path -LiteralPath $bundledPy) { $PythonPath = (Resolve-Path -LiteralPath $bundledPy).Path }
    elseif (Test-Path -LiteralPath 'E:\Python315\python.exe') { $PythonPath = 'E:\Python315\python.exe' }
    else {
        $cmd = Get-Command python -ErrorAction SilentlyContinue
        if ($cmd) { $PythonPath = $cmd.Source }
    }
}
if (-not $PythonPath -or -not (Test-Path -LiteralPath $PythonPath)) { throw "Python not found: $PythonPath" }
Start-Process -FilePath $PythonPath -WindowStyle Hidden -WorkingDirectory $PSScriptRoot -ArgumentList @('-B', ('"' + $worker + '"'), '--open') -RedirectStandardOutput (Join-Path $PSScriptRoot 'gm_service.log') -RedirectStandardError (Join-Path $PSScriptRoot 'gm_service_error.log') | Out-Null
