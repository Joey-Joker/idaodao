param([string]$RunLog = '')
$ErrorActionPreference = 'Stop'
if (-not $RunLog) {
    $RunLog = (Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'runs') -Filter '*dx12_none.jsonl' |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
}
& 'E:\Python315\python.exe' (Join-Path $PSScriptRoot 'observe_movement.py') $RunLog
if ($LASTEXITCODE -ne 0) { throw 'Movement observer failed' }
