param([ValidateRange(1,900)][int]$Seconds = 180, [switch]$ReplayLooseFile, [switch]$WatchSpeed,
      [string]$CandidatePath = '')
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$original = Join-Path $root 'log\SavedPacket.dat'
$candidate = Join-Path $PSScriptRoot 'empty_login_candidate.dat'
if ($CandidatePath) {
    $candidate = (Resolve-Path -LiteralPath $CandidatePath).Path
    $allowedRoot = $PSScriptRoot.TrimEnd('\') + '\'
    if (-not $candidate.StartsWith($allowedRoot, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Experimental candidate must be inside codex_takeover.'
    }
}
$backupRoot = Join-Path $PSScriptRoot 'backups'
New-Item -ItemType Directory -Path $backupRoot -Force | Out-Null
if ((Get-Item -LiteralPath $original).Length -ne 0) {
    throw 'This experiment only applies to the verified empty replay file; refusing overwrite.'
}
if (Get-Process -Name 'WuXia_Client_dx12','WuXia_Client_x64' -ErrorAction SilentlyContinue) {
    throw 'Game already running; refusing to swap replay data.'
}
if (-not $CandidatePath) {
    & 'E:\Python315\python.exe' (Join-Path $PSScriptRoot 'build_empty_login_probe.py')
    if ($LASTEXITCODE -ne 0) { throw 'Candidate generation failed' }
}
$tag = [guid]::NewGuid().ToString('N')
$backup = Join-Path $backupRoot ("SavedPacket-$tag.dat")
$candidateSnapshot = Join-Path $backupRoot ("candidate-$tag.dat")
$record = Join-Path $PSScriptRoot ("runs\replay-swap-$tag.json")
$originalHash = (Get-FileHash -LiteralPath $original).Hash
$candidateHash = (Get-FileHash -LiteralPath $candidate).Hash
Copy-Item -LiteralPath $original -Destination $backup -ErrorAction Stop
Copy-Item -LiteralPath $candidate -Destination $candidateSnapshot -ErrorAction Stop
try {
    Copy-Item -LiteralPath $candidate -Destination $original -Force -ErrorAction Stop
    if ((Get-FileHash -LiteralPath $original).Hash -ne $candidateHash) {
        throw 'Candidate installation verification failed'
    }
    @{ state='installed'; backup=$backup; candidate_path=$candidate; candidate_snapshot=$candidateSnapshot; original_sha256=$originalHash;
       candidate_sha256=$candidateHash } | ConvertTo-Json |
        Set-Content -LiteralPath $record -Encoding UTF8
    & (Join-Path $PSScriptRoot 'run_isolated.ps1') -Client dx12 -Gate none `
        -Seconds $Seconds -ListenServer -Trace -ReplayLooseFile:$ReplayLooseFile -WatchSpeed:$WatchSpeed
} finally {
    if ((Get-FileHash -LiteralPath $original).Hash -eq $candidateHash) {
        Copy-Item -LiteralPath $backup -Destination $original -Force -ErrorAction Stop
        $restored = (Get-FileHash -LiteralPath $original).Hash -eq $originalHash
        @{ state=$(if ($restored) {'restored'} else {'restore_failed'});
           backup=$backup; candidate_snapshot=$candidateSnapshot; original_sha256=$originalHash; candidate_sha256=$candidateHash } |
            ConvertTo-Json | Set-Content -LiteralPath $record -Encoding UTF8
        if (-not $restored) { throw 'Replay restoration verification failed' }
    } else {
        @{ state='external_change_preserved'; backup=$backup; candidate_snapshot=$candidateSnapshot;
           original_sha256=$originalHash; candidate_sha256=$candidateHash } |
            ConvertTo-Json | Set-Content -LiteralPath $record -Encoding UTF8
        Write-Warning 'Replay file changed externally; preserved it. Original remains in the recorded backup.'
    }
}
