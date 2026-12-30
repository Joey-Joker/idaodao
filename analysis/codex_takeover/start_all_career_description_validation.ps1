$ErrorActionPreference = 'Stop'
$taskPrincipal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $taskPrincipal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Please right-click the validation CMD file and choose Run as administrator.'
}
$taskManifest = Join-Path $PSScriptRoot 'static\learning\skills_release_freeze.json'
$taskExpected = '66786dfad735a0112fdddc1aa0ba0ce733fb5b664458dbed2dc1fa08d19fa111'
if ((Get-FileHash -LiteralPath $taskManifest -Algorithm SHA256).Hash.ToLowerInvariant() -ne $taskExpected) {
    throw 'The reviewed skill validation manifest changed. No game was started.'
}
$taskRelease = Get-Content -LiteralPath $taskManifest -Raw -Encoding UTF8 | ConvertFrom-Json
$taskRoot = [System.IO.Path]::GetFullPath($PSScriptRoot).TrimEnd('\') + '\'
foreach ($taskSource in $taskRelease.sources.PSObject.Properties) {
    $taskPath = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot $taskSource.Name))
    if (-not $taskPath.StartsWith($taskRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw 'A release source resolves outside this workspace.'
    }
    if ((Get-FileHash -LiteralPath $taskPath -Algorithm SHA256).Hash.ToLowerInvariant() -ne $taskSource.Value) {
        throw ('A frozen source changed. No game was started: ' + $taskSource.Name)
    }
}
$taskReplay = Join-Path $PSScriptRoot 'player_speed_candidate.dat'
$taskReplayExpected = 'c41b71edd6dfdea24ebfb3931e9070f8c48e01c0e7b810a1d216f6efb8a52b8b'
if ((Get-FileHash -LiteralPath $taskReplay -Algorithm SHA256).Hash.ToLowerInvariant() -ne $taskReplayExpected) {
    throw 'The verified native replay data changed. No game was started.'
}
# The release manifest verifies code; CandidatePath requires native replay bytes.
# Exercise the same role-less handler construction before creating the client.
$taskPreflight = @'
from pathlib import Path
import sys
root = Path(sys.argv[1])
sys.path.insert(0, str(root))
from build_create_role_probe import records_from_file, grouping
from career_session import create_career_handlers
replay = root / 'player_speed_candidate.dat'
records = records_from_file(replay)
assert grouping(records)[0x320][0], 'Missing native scene replay data'
handlers = create_career_handlers(replay, lambda *a, **k: None)
assert len(handlers) == 1 and handlers[0].role is None, 'Unexpected role activation'
print('Reviewed sources and native replay preflight OK; manual role selection.')
'@
$taskPreflight | & 'E:\Python315\python.exe' - $PSScriptRoot
if ($LASTEXITCODE -ne 0) {
    throw 'Native replay preflight failed. No game was started.'
}
& (Join-Path $PSScriptRoot 'start_offline_prototype.ps1') -CandidatePath $taskReplay -NativeServer -PythonPath 'E:\Python315\python.exe'
