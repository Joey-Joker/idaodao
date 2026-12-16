@echo off
setlocal
for %%I in ("%~dp0....") do set "YLG_ROOT=%%~fI"
set "JAVA_HOME=C:Program FilesEclipse Adoptiumjdk-25.0.4.101-hotspot"
set JAVA_TOOL_OPTIONS=-Duser.home="%YLG_ROOT%/tmp/ghidra_home" -Djava.io.tmpdir="%YLG_ROOT%/tmp/ghidra_tmp"
call "%YLG_ROOT%	mpghidra_12.1.4_PUBLICsupportanalyzeHeadless.bat" "%YLG_ROOT%	mp" YLG-runtime -process ylg_runtime_image.bin -readOnly -noanalysis -scriptPath "%YLG_ROOT%staticyulingong" -postScript ExportYlgCamp.java -log "%YLG_ROOT%staticyulingongcamp_headless_20261126.log" -scriptlog "%YLG_ROOT%staticyulingongcamp_wire_20261126.txt"