$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$rows = @(Get-CimInstance Win32_Process -Filter "Name='GameFileSystem_x64.exe'" | ForEach-Object {
    [pscustomobject]@{ pid = $_.ProcessId; parent_pid = $_.ParentProcessId; exe = $_.ExecutablePath; created = $_.CreationDate.ToFileTimeUtc(); command_line = $_.CommandLine }
})
ConvertTo-Json -InputObject $rows -Depth 4 | Set-Content -LiteralPath 'static\mall\fashion_resources\pendant_sidecar_identity_20261112.json' -Encoding UTF8
