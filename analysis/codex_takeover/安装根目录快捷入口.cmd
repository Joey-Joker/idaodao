@echo off
chcp 65001 >nul
setlocal
set "ROOT=%~dp0..\.."
set "OUT=%ROOT%\天刀本地控制台.cmd"
(
    echo @echo off
    echo setlocal
    echo cd /d "%%~dp0analysis\codex_takeover"
    echo if exist "E:\Python315\pythonw.exe" ^(
    echo     start "" "E:\Python315\pythonw.exe" -B "%%~dp0analysis\codex_takeover\launcher_server.py" --open
    echo     exit /b 0
    echo ^)
    echo where pythonw ^>nul 2^>nul
    echo if %%errorlevel%%==0 ^(
    echo     start "" pythonw -B "%%~dp0analysis\codex_takeover\launcher_server.py" --open
    echo     exit /b 0
    echo ^)
    echo where pyw ^>nul 2^>nul
    echo if %%errorlevel%%==0 ^(
    echo     start "" pyw -3 -B "%%~dp0analysis\codex_takeover\launcher_server.py" --open
    echo     exit /b 0
    echo ^)
    echo where python ^>nul 2^>nul
    echo if %%errorlevel%%==0 ^(
    echo     start "" /B python -B "%%~dp0analysis\codex_takeover\launcher_server.py" --open
    echo     exit /b 0
    echo ^)
    echo chcp 65001 ^>nul
    echo echo [错误] 未找到 Python 3，请先安装 Python 3.12+ 并勾选 Add to PATH
    echo pause
    echo exit /b 1
) > "%OUT%"
echo 已在游戏根目录生成入口：%OUT%
echo 双击即可打开一体化江湖总控台。
pause
