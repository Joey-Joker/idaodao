@echo off
setlocal
cd /d "%~dp0analysis\codex_takeover"
if exist "%~dp0runtime\python\pythonw.exe" (
    start "" "%~dp0runtime\python\pythonw.exe" -B "%~dp0analysis\codex_takeover\launcher_server.py" --open
    exit /b 0
)
if exist "%~dp0runtime\python\python.exe" (
    start "" /B "%~dp0runtime\python\python.exe" -B "%~dp0analysis\codex_takeover\launcher_server.py" --open
    exit /b 0
)
if exist "E:\Python315\pythonw.exe" (
    start "" "E:\Python315\pythonw.exe" -B "%~dp0analysis\codex_takeover\launcher_server.py" --open
    exit /b 0
)
where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw -B "%~dp0analysis\codex_takeover\launcher_server.py" --open
    exit /b 0
)
where pyw >nul 2>nul
if %errorlevel%==0 (
    start "" pyw -3 -B "%~dp0analysis\codex_takeover\launcher_server.py" --open
    exit /b 0
)
where python >nul 2>nul
if %errorlevel%==0 (
    start "" /B python -B "%~dp0analysis\codex_takeover\launcher_server.py" --open
    exit /b 0
)
chcp 65001 >nul
echo [错误] 未找到 Python 3，请先安装 Python 3.12+ 并勾选 Add to PATH，然后运行 pip install -r requirements.txt
pause
exit /b 1
