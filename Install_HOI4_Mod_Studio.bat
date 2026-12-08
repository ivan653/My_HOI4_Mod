@echo off
chcp 65001 >nul
title HOI4 Mod Studio Installer

set "REPO_URL=https://github.com/ivan653/My_HOI4_Mod.git"
set "INSTALL_DIR=%USERPROFILE%\My_HOI4_Mod"

echo ====================================================
echo    HOI4 Mod Studio - Installer
echo ====================================================
echo.
echo Install folder: %INSTALL_DIR%
echo Repository:     %REPO_URL%
echo.

:check_git
where git >nul 2>nul
if not errorlevel 1 goto git_ok
echo [1/5] Installing Git via winget...
winget install --id Git.Git -e --source winget --accept-package-agreements --accept-source-agreements
if errorlevel 1 goto git_fail
set "PATH=%PATH%;C:\Program Files\Git\cmd"
goto git_ok

:git_fail
echo [ERROR] Could not install Git automatically.
start https://git-scm.com/download/win
pause
exit /b 1

:git_ok
echo [1/5] Git OK.

:check_node
where node >nul 2>nul
if not errorlevel 1 goto node_ok
echo [2/5] Installing Node.js LTS via winget...
winget install --id OpenJS.NodeJS.LTS -e --source winget --accept-package-agreements --accept-source-agreements
if errorlevel 1 goto node_fail
set "PATH=%PATH%;C:\Program Files\nodejs"
goto node_ok

:node_fail
echo [ERROR] Could not install Node.js automatically.
start https://nodejs.org/
pause
exit /b 1

:node_ok
echo [2/5] Node.js OK.

:check_python
where python >nul 2>nul
if not errorlevel 1 goto python_ok
echo [3/5] Installing Python 3.12 via winget...
winget install --id Python.Python.3.12 -e --source winget --accept-package-agreements --accept-source-agreements
set "PATH=%PATH%;%LOCALAPPDATA%\Programs\Python\Python312;%LOCALAPPDATA%\Programs\Python\Python312\Scripts"

:python_ok
python -m pip install --quiet --upgrade pillow >nul 2>nul
echo [3/5] Python + Pillow OK.

:clone_repo
echo [4/5] Downloading repository from GitHub...
if exist "%INSTALL_DIR%\.git" goto pull_repo
git clone "%REPO_URL%" "%INSTALL_DIR%"
if errorlevel 1 goto clone_fail
goto build_app

:pull_repo
cd /d "%INSTALL_DIR%"
git pull --rebase --autostash
goto build_app

:clone_fail
echo [ERROR] Failed to clone %REPO_URL%
pause
exit /b 1

:build_app
echo [5/5] Installing editor dependencies and building...
cd /d "%INSTALL_DIR%\editor"
call npm install
if errorlevel 1 goto build_fail
call npm run build
if errorlevel 1 goto build_fail

powershell -NoProfile -Command "$ws = New-Object -ComObject WScript.Shell; $s = $ws.CreateShortcut([Environment]::GetFolderPath('Desktop') + '\HOI4 Mod Studio.lnk'); $s.TargetPath = '%INSTALL_DIR%\HOI4_Mod_Studio.bat'; $s.WorkingDirectory = '%INSTALL_DIR%'; $s.Save()" >nul 2>nul

echo.
echo ====================================================
echo    Installation complete!
echo    Desktop shortcut "HOI4 Mod Studio" created.
echo ====================================================
echo.
set /p LAUNCH="Launch HOI4 Mod Studio now? (Y/N): "
if /i "%LAUNCH%"=="Y" start "" "%INSTALL_DIR%\HOI4_Mod_Studio.bat"
exit /b 0

:build_fail
echo [ERROR] Failed during npm install / build.
pause
exit /b 1
