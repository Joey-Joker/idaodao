param([Parameter(Mandatory=$true)][string]$Session)
$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot
$fashionFamilySource = "static/mall/fashion_resources/${Session}_yishang_family.json"
& 'E:\Python315\python.exe' -B 'read_fashion_buff_resources.py' --session $Session --temporary --skill-source $fashionFamilySource *> 'static\mall\fashion_resources\latest_yishang_buffs_read.log'
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& 'E:\Python315\python.exe' -B 'read_fashion_buff_resources.py' --session $Session --temporary --skill-source $fashionFamilySource --extra *> 'static\mall\fashion_resources\latest_yishang_categories_read.log'
exit $LASTEXITCODE
