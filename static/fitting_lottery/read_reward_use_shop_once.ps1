$ErrorActionPreference = 'Continue'
$taskReader = Join-Path $PSScriptRoot '../../read_fitting_reward_use_bindings.py'
$taskLog = Join-Path $PSScriptRoot 'reward_use_shop_owned_read.log'
& 'E:\Python315\python.exe' -B $taskReader --session '2ef26ec4c9154dd096a6ec0fe470f8f9' --scope shop *> $taskLog
