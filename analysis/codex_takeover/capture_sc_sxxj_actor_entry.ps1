$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot
& 'E:\Python315\python.exe' -B 'read_sc_sxxj_actor_entry.py' *> 'static\mall\fashion_resources\latest_sc_sxxj_actor_entry_read.log'
exit $LASTEXITCODE
