$ErrorActionPreference = 'Continue'
$taskReader = Join-Path $PSScriptRoot '../../read_fitting_lottery_clock.py'
$taskLog = Join-Path $PSScriptRoot 'owned_clock_read.log'
& 'E:\Python315\python.exe' -B $taskReader --session '4ccfdfea1a3b4f7aa62378f90d0da419' *> $taskLog
