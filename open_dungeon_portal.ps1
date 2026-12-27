param([string]$PythonPath = '')
$ErrorActionPreference = 'Stop'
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
& $PythonPath -B (Join-Path $PSScriptRoot 'open_dungeon_portal.py') --open
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
