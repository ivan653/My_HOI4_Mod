@echo off
chcp 65001 >nul
title HOI4 Mod Studio
cd /d "%~dp0"

echo ============================================
echo    HOI4 Mod Studio - Starting Editor
echo ============================================
echo.

where node >nul 2>nul
if errorlevel 1 goto no_node

where git >nul 2>nul
if errorlevel 1 goto skip_git
if not exist ".git" goto skip_git
echo [Git] Checking repository updates...
git remote get-url origin >nul 2>nul
if errorlevel 1 goto skip_git
git pull --rebase --autostash

:skip_git
cd /d "%~dp0editor"

if exist "node_modules" goto build_ui
echo [First run] Installing dependencies...
call npm install
if errorlevel 1 goto install_fail

:build_ui
echo Updating UI build...
call npm run build
if errorlevel 1 goto build_fail

echo.
echo Opening browser at http://localhost:3001 ...
echo (Keep this window open while using the editor.)
echo.

start "" cmd /c "timeout /t 2 >nul & start http://localhost:3001"
node server/index.js
pause
exit /b 0

:no_node
echo [ERROR] Node.js is not installed on this computer!
echo Opening Node.js download page...
start https://nodejs.org/
pause
exit /b 1

:install_fail
echo [ERROR] npm install failed.
pause
exit /b 1

:build_fail
echo [ERROR] npm run build failed.
pause
exit /b 1
