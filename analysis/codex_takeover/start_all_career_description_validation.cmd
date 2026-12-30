@echo off
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0start_all_career_description_validation.ps1"
if errorlevel 1 pause
