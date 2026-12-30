param([switch]$Roaming)
$ErrorActionPreference = 'Stop'
$launcher = Join-Path $PSScriptRoot 'start_offline_prototype.ps1'
$candidate = Join-Path $PSScriptRoot 'player_speed_candidate.dat'
$expected = 'C41B71EDD6DFDEA24EBFB3931E9070F8C48E01C0E7B810A1D216F6EFB8A52B8B'
$candidateStream = [System.IO.File]::OpenRead($candidate)
$candidateHasher = [System.Security.Cryptography.SHA256]::Create()
try {
    $actual = [System.BitConverter]::ToString($candidateHasher.ComputeHash($candidateStream)).Replace('-', '')
} finally {
    $candidateStream.Dispose()
    $candidateHasher.Dispose()
}
if ($actual -ne $expected) {
    throw 'The verified offline candidate has changed. Refusing automatic startup.'
}
$powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$arguments = @('-NoProfile', '-ExecutionPolicy', 'RemoteSigned', '-File', ('"' + $launcher + '"'),
               '-CandidatePath', ('"' + $candidate + '"'))
if (-not $Roaming) { $arguments += '-NativeServer' }
$launchTime = Get-Date
$worker = Start-Process -FilePath $powershell -Verb RunAs -WindowStyle Hidden -ArgumentList $arguments -PassThru
if ($Roaming) { return }

# The visible window only reports progress. The hidden supervisor owns the game.
$log = Join-Path $PSScriptRoot 'last_session.log'
$timer = [Diagnostics.Stopwatch]::StartNew()
$stage = '正在检查启动环境'
Write-Host '正在启动本地离线游戏。首次加载可能需要几分钟，请勿重复双击。'
while (-not $worker.WaitForExit(1000)) {
    if ((Test-Path -LiteralPath $log) -and (Get-Item -LiteralPath $log).LastWriteTime -ge $launchTime) {
        $messages = Get-Content -LiteralPath $log -Tail 12
        $prefix = '^Launcher ' + $worker.Id + ' '
        if ($messages -match ($prefix + 'connected after ')) {
            Write-Host '已连接本地服务，正在加载角色列表。'
            return
        } elseif ($messages -match ($prefix + 'loading client')) {
            $stage = '正在加载游戏客户端，等待连接本地服务'
        } elseif ($messages -match ($prefix + 'preparing local server')) {
            $stage = '正在准备本地服务'
        } elseif ($messages -match ($prefix + 'loading game data')) {
            $stage = '正在加载游戏数据'
        }
    }
    Write-Progress -Activity '启动本地离线游戏' -Status ("$stage，已用 $([int]$timer.Elapsed.TotalSeconds) 秒")
}
if ($worker.ExitCode -ne 0) {
    Write-Host "启动失败，详细原因请查看 $PSScriptRoot\last_error.log"
    exit 1
}
