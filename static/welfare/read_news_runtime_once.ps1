$ErrorActionPreference = 'Continue'
& 'E:\Python315\python.exe' -B "$PSScriptRoot\..\..\read_welfare_news_runtime.py" --session 'f7d9be4e3063472f981cda1d687688c1' *> "$PSScriptRoot\news_runtime_read.log"
