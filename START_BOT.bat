@echo off
title SmartBot AI Server
echo Starting SmartBot AI Server...
echo ====================================
set PYTHONIOENCODING=utf-8

:: Add common Python paths to PATH just in case
set PATH=%PATH%;C:\Users\user\AppData\Local\Programs\Python\Python312;C:\Users\user\AppData\Local\Programs\Python\Python312\Scripts

:: Run the app using the direct path
"C:\Users\user\AppData\Local\Programs\Python\Python312\python.exe" "%~dp0app.py"

if %ERRORLEVEL% neq 0 (
    echo.
    echo ❌ ERROR: Python crash ho gaya ya Python mil nahi raha!
    echo Neeche error message parh aur bata.
)
pause
