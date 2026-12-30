$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot
& 'E:\Python315\python.exe' -B 'read_sc_sxxj_actor_cache.py' *> 'static\mall\fashion_resources\latest_sc_sxxj_actor_cache_read.log'
exit $LASTEXITCODE
