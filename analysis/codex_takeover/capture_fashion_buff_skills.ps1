param([Parameter(Mandatory=$true)][string]$Session)
$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot
& 'E:\Python315\python.exe' -B 'read_fashion_skill_resources.py' --session $Session --buff-skills --buff-source 'static/mall/fashion_resources/6adf10451d5044658fb1c2f89464780e_temporary_buffs.json' *> 'static\mall\fashion_resources\latest_buff_skills_read.log'
exit $LASTEXITCODE
