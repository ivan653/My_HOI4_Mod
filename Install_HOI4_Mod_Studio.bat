@echo off
chcp 65001 >nul
title Інсталятор HOI4 Mod Studio

set "REPO_URL=https://github.com/ivan653/My_HOI4_Mod.git"
set "INSTALL_DIR=%USERPROFILE%\My_HOI4_Mod"

echo ====================================================
echo    HOI4 Mod Studio - Автоматичний інсталятор
echo ====================================================
echo.
echo Папка встановлення: %INSTALL_DIR%
echo Репозиторій: %REPO_URL%
echo.

REM 1. Перевірка Git
where git >nul 2>nul
if errorlevel 1 (
    echo [1/5] Git не знайдено. Спроба встановлення через winget...
    winget install --id Git.Git -e --source winget --accept-package-agreements --accept-source-agreements
    if errorlevel 1 (
        echo [ПОМИЛКА] Не вдалося автоматично встановити Git.
        echo Відкриваю сторінку завантаження Git...
        start https://git-scm.com/download/win
        pause
        exit /b 1
    )
    set "PATH=%PATH%;C:\Program Files\Git\cmd"
) else (
    echo [1/5] Git знайдено.
)

REM 2. Перевірка Node.js
where node >nul 2>nul
if errorlevel 1 (
    echo [2/5] Node.js не знайдено. Спроба встановлення через winget...
    winget install --id OpenJS.NodeJS.LTS -e --source winget --accept-package-agreements --accept-source-agreements
    if errorlevel 1 (
        echo [ПОМИЛКА] Не вдалося автоматично встановити Node.js.
        echo Відкриваю сторінку завантаження Node.js...
        start https://nodejs.org/
        pause
        exit /b 1
    )
    set "PATH=%PATH%;C:\Program Files\nodejs"
) else (
    echo [2/5] Node.js знайдено.
)

REM 3. Перевірка Python + Pillow
where python >nul 2>nul
if errorlevel 1 (
    echo [3/5] Python не знайдено. Спроба встановлення через winget...
    winget install --id Python.Python.3.12 -e --source winget --accept-package-agreements --accept-source-agreements
    if errorlevel 1 (
        echo [УВАГА] Python не встановлено. Конвертація прапорів/портретів може не працювати.
    )
) else (
    echo [3/5] Python знайдено. Встановлення Pillow...
    python -m pip install --quiet --upgrade pillow
)

REM 4. Клонування або оновлення репозиторію
echo [4/5] Завантаження проєкту з GitHub...
if exist "%INSTALL_DIR%\.git" (
    cd /d "%INSTALL_DIR%"
    git pull --rebase --autostash
) else (
    git clone "%REPO_URL%" "%INSTALL_DIR%"
    if errorlevel 1 (
        echo [ПОМИЛКА] Не вдалося завантажити репозиторій!
        echo Перевірте інтернет або доступ до %REPO_URL%
        pause
        exit /b 1
    )
)

REM 5. Встановлення залежностей та збірка редактора
echo [5/5] Налаштування HOI4 Mod Studio...
cd /d "%INSTALL_DIR%\editor"
call npm install
if errorlevel 1 (
    echo [ПОМИЛКА] Помилка npm install.
    pause
    exit /b 1
)
call npm run build
if errorlevel 1 (
    echo [ПОМИЛКА] Помилка npm run build.
    pause
    exit /b 1
)

REM Створення ярлика на Робочому столі
powershell -NoProfile -Command "$ws = New-Object -ComObject WScript.Shell; $s = $ws.CreateShortcut([Environment]::GetFolderPath('Desktop') + '\HOI4 Mod Studio.lnk'); $s.TargetPath = '%INSTALL_DIR%\HOI4_Mod_Studio.bat'; $s.WorkingDirectory = '%INSTALL_DIR%'; $s.Save()" >nul 2>nul

echo.
echo ====================================================
echo    Встановлення успішно завершено!
echo    Ярлик "HOI4 Mod Studio" створено на Робочому столі.
echo ====================================================
echo.
set /p LAUNCH="Запустити редактор зараз? (Y/N): "
if /i "%LAUNCH%"=="Y" (
    start "" "%INSTALL_DIR%\HOI4_Mod_Studio.bat"
)
