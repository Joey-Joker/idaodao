param(
    [string]$CandidatePath = '',
    [switch]$Stop,
    [switch]$Recover,
    [switch]$NativeServer,
    [string]$PythonPath = '',
    [string]$GameRoot = ''
)
$ErrorActionPreference = 'Stop'
$taskSessionLog = $null
$taskErrorLog = Join-Path $PSScriptRoot 'last_error.log'
try {
    if (($Stop -and $Recover) -or (($Stop -or $Recover) -and $CandidatePath)) {
        throw 'Choose exactly one: -CandidatePath, -Stop, or -Recover.'
    }
    if (-not $Stop -and -not $Recover -and -not $CandidatePath) {
        throw 'Explicit -CandidatePath is required. No old experimental candidate is selected automatically.'
    }
    if (-not $PythonPath -or -not (Test-Path -LiteralPath $PythonPath)) {
        $bundledPy = Join-Path $PSScriptRoot '..\..\runtime\python\python.exe'
        if (Test-Path -LiteralPath $bundledPy) {
            $PythonPath = $bundledPy
        } elseif (Test-Path -LiteralPath 'E:\Python315\python.exe') {
            $PythonPath = 'E:\Python315\python.exe'
        } else {
            $cmd = Get-Command python -ErrorAction SilentlyContinue
            if ($cmd) { $PythonPath = $cmd.Source }
            else {
                $pyCmd = Get-Command py -ErrorAction SilentlyContinue
                if ($pyCmd) { $PythonPath = (& $pyCmd.Source -3 -c "import sys; print(sys.executable)").Trim() }
            }
        }
    }
    if (-not $PythonPath -or -not (Test-Path -LiteralPath $PythonPath)) {
        throw 'Python 3 executable not found. Install Python 3 or pass -PythonPath.'
    }
    $PythonPath = (Resolve-Path -LiteralPath $PythonPath).Path
    $worker = Join-Path $PSScriptRoot 'offline_prototype.py'
    $workerArgs = @('-B', $worker)
    if ($Stop) {
        $workerArgs += '--stop'
        $taskSessionLog = Join-Path $PSScriptRoot 'last_stop.log'
    } elseif ($Recover) {
        $workerArgs += '--recover'
        $taskSessionLog = Join-Path $PSScriptRoot 'last_recovery.log'
    } else {
        $workerArgs += @('--candidate', (Resolve-Path -LiteralPath $CandidatePath).Path, '--supervisor-pid', "$PID")
        $taskSessionLog = Join-Path $PSScriptRoot 'last_session.log'
    }
    if ($NativeServer) {
        if ($Stop -or $Recover) { throw '-NativeServer is only valid for startup.' }
        $workerArgs += '--native-server'
    }
    if ($GameRoot) {
        if ($Stop -or $Recover) { throw '-GameRoot is only valid for startup.' }
        $workerArgs += @('--game-root', $GameRoot)
    }
    # Native stderr is retained as ordinary text, even when this window is hidden.
    # Continue here only prevents PowerShell 5 from terminating on a redirected
    # NativeCommandError record before Python finishes its own cleanup.
    $taskOldPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        & $PythonPath @workerArgs 2>&1 | Tee-Object -FilePath $taskSessionLog
        $taskExitCode = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $taskOldPreference
    }
    if ($taskExitCode -ne 0) {
        throw "Offline prototype exited with code $taskExitCode. Details: $taskSessionLog"
    }
} catch {
    $taskFailure = $_ | Out-String
    $taskDetails = ''
    if ($taskSessionLog -and (Test-Path -LiteralPath $taskSessionLog)) {
        $taskDetails = (Get-Content -LiteralPath $taskSessionLog -Tail 100 | Out-String)
    }
    @(
        ('Time: ' + [DateTimeOffset]::Now.ToString('o'))
        ('Action: ' + $(if ($Stop) {'stop'} elseif ($Recover) {'recover'} else {'start'}))
        ('Candidate: ' + $CandidatePath)
        'Offline prototype failed. The detailed reason follows.'
        $taskFailure
        $taskDetails
    ) | Set-Content -LiteralPath $taskErrorLog -Encoding UTF8
    Write-Host "Offline prototype failed. Open: $taskErrorLog"
    throw
}
