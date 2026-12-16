param(
    [ValidateSet('dx12','x64')][string]$Client = 'dx12',
    [ValidateSet('none','bytes')][string]$Gate = 'none',
    [ValidateRange(1,900)][int]$Seconds = 60,
    [switch]$ListenServer,
    [switch]$Trace,
    [switch]$ReplayLooseFile,
    [switch]$WatchSpeed
)
$ErrorActionPreference = 'Stop'
$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Windows administrator token required for temporary firewall rules. No game was launched.'
}
$gameRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$runRoot = Join-Path $PSScriptRoot 'runs'
New-Item -ItemType Directory -Force -Path $runRoot | Out-Null
Start-Transcript -Path (Join-Path $runRoot ('isolation_' + [guid]::NewGuid().ToString('N') + '.log')) | Out-Null
$profiles = @(Get-NetFirewallProfile)
if (@($profiles | Where-Object { -not $_.Enabled }).Count -ne 0) {
    throw 'Firewall must already be enabled. No system profile is changed by this script.'
}
if (Get-Process -Name 'WuXia_Client_dx12','WuXia_Client_x64' -ErrorAction SilentlyContinue) {
    throw 'An existing game process is running; refusing to affect its connectivity.'
}
# Bound to game executables and their shipped helpers, never a machine-wide rule.
$programs = @(Get-ChildItem -LiteralPath $gameRoot -File -Recurse -Filter '*.exe' |
    Where-Object { $_.FullName -notlike "$gameRoot\analysis\*" -and
                   $_.FullName -notlike "$gameRoot\_pkg_stage\*" -and
                   $_.FullName -notlike "$gameRoot\DELIVERY\*" -and
                   $_.FullName -notlike "$gameRoot\_rev_tmp\*" } |
    Select-Object -ExpandProperty FullName)
$group = 'Codex-Tianya-Probe-' + [guid]::NewGuid().ToString('N')
$rules = @()
$recordPath = Join-Path $runRoot ($group + '.json')
try {
    $idx = 0
    foreach ($program in $programs) {
        $name = "$group-$idx"
        $added = New-NetFirewallRule -Name $name -DisplayName $name -Group $group -ErrorAction Stop `
            -Program $program -Direction Outbound -Action Block -Profile Any `
            -RemoteAddress '0.0.0.0-126.255.255.255','128.0.0.0-255.255.255.255','::2-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff'
        if (-not $added) { throw "No rule created for $program" }
        $rules += $name
        $idx++
    }
    foreach ($clientName in @('WuXia_Client_x64.exe','XVersion\WuXia_Client_dx12.exe')) {
        $name = "$group-in-$idx"
        $added = New-NetFirewallRule -Name $name -DisplayName $name -Group $group -ErrorAction Stop `
            -Program (Join-Path $gameRoot $clientName) -Direction Inbound -Action Block -Profile Any `
            -RemoteAddress '0.0.0.0-126.255.255.255','128.0.0.0-255.255.255.255','::2-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff'
        if (-not $added) { throw 'Inbound isolation failed' }
        $rules += $name
        $idx++
    }
    $active = @(Get-NetFirewallRule -PolicyStore ActiveStore -Group $group)
    if ($active.Count -ne $rules.Count -or
        @($active | Where-Object { $_.Enabled -ne 'True' -or $_.Action -ne 'Block' }).Count -gt 0) {
        throw 'Isolation rules did not become active; refusing to launch.'
    }
    @{ programs=$programs; group=$group; rules=$rules;
       created=[DateTimeOffset]::Now.ToString('o'); cleanup='pending' } |
        ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $recordPath -Encoding utf8
    $probeArgs = @((Join-Path $PSScriptRoot 'launch_probe.py'), '--client', $Client,
        '--gate', $Gate, '--seconds', $Seconds, '--isolation-record', $recordPath)
    if ($ListenServer) { $probeArgs += '--listen-server' }
    if ($Trace) { $probeArgs += '--trace' }
    if ($WatchSpeed) { $probeArgs += '--watch-speed' }
    if ($ReplayLooseFile) { $probeArgs += '--replay-loose-file' }
    & 'E:\Python315\python.exe' @probeArgs
    if ($LASTEXITCODE -ne 0) { throw "Probe exited with $LASTEXITCODE" }
} finally {
    foreach ($name in $rules) { Remove-NetFirewallRule -Name $name -ErrorAction Continue }
    $remaining = @(Get-NetFirewallRule -Group $group -ErrorAction SilentlyContinue)
    @{ programs=$programs; group=$group; rules=$rules;
       finished=[DateTimeOffset]::Now.ToString('o'); remaining_rules=$remaining.Count;
       cleanup= $(if ($remaining.Count -eq 0) {'complete'} else {'FAILED'}) } |
        ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $recordPath -Encoding utf8
    Write-Output "Isolation cleanup: $($remaining.Count) remaining rules in $group"
    Stop-Transcript | Out-Null
}
