param([string]$PythonPath = 'E:\Python315\python.exe')
$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $PythonPath)) { throw "Python not found: $PythonPath" }
& $PythonPath -B (Join-Path $PSScriptRoot 'open_dungeon_portal.py') --open
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
