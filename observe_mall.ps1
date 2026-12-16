param([switch]$Trace)
$ErrorActionPreference='Stop'
$probeArgs=@('-B',(Join-Path $PSScriptRoot 'observe_mall.py'))
if($Trace){$probeArgs+='--trace'}
& 'E:\Python315\python.exe' @probeArgs *> (Join-Path $PSScriptRoot 'mall_probe.latest.log')
if($LASTEXITCODE -ne 0){throw 'Mall probe failed. Check mall_probe.latest.log.'}
