$ErrorActionPreference = 'Continue'
$taskReader = Join-Path $PSScriptRoot '../../read_fitting_shop_achievement_resources.py'
$taskLog = Join-Path $PSScriptRoot 'shop_achievement_owned_read.log'
& 'E:\Python315\python.exe' -B $taskReader --session '2c13436414c84a9688ae7fa3bd1aa92f' *> $taskLog
