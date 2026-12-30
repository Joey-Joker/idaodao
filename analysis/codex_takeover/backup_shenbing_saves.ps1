$ErrorActionPreference = 'Stop'
$workspace = [IO.Path]::GetFullPath($PSScriptRoot)
$destination = Join-Path $workspace ('shenbing_backups\' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
if (-not [IO.Path]::GetFullPath($destination).StartsWith($workspace + [IO.Path]::DirectorySeparatorChar)) { throw 'Backup destination escaped workspace' }
New-Item -ItemType Directory -Path $destination | Out-Null
$sources = Get-ChildItem -LiteralPath $workspace -File | Where-Object {
    $_.Name -eq 'offline_roles.json' -or $_.Name -eq 'offline_skill_slots.json' -or
    $_.Name -like 'offline_inventory*.json' -or $_.Name -like 'role_inventory_*.json' -or
    $_.Name -like 'role_skill_slots_*.json'
}
$manifest = foreach ($source in $sources) {
    Copy-Item -LiteralPath $source.FullName -Destination (Join-Path $destination $source.Name)
    @{name = $source.Name; sha256 = (Get-FileHash -LiteralPath $source.FullName -Algorithm SHA256).Hash; bytes = $source.Length}
}
@{purpose = 'Before original-entry Shenbing deployment'; files = @($manifest)} |
    ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $destination 'manifest.json') -Encoding utf8
Write-Output $destination
