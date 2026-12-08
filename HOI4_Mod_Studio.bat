@echo off
chcp 65001 >nul
title HOI4 Mod Studio
cd /d "%~dp0"

echo ============================================
echo    HOI4 Mod Studio - Запуск редактора
echo ============================================
echo.

where node >nul 2>nul
if errorlevel 1 (
    echo [ПОМИЛКА] Node.js не встановлено на цьому комп'ютері!
    echo Відкриваю сторінку завантаження Node.js...
    start https://nodejs.org/
    pause
    exit /b 1
)

where git >nul 2>nul
if not errorlevel 1 (
    if exist ".git" (
        echo [Git] Перевірка оновлень з репозиторію...
        git remote get-url origin >nul 2>nul
        if not errorlevel 1 (
            git pull --rebase --autostash
        )
    )
)

cd /d "%~dp0editor"

if not exist "node_modules" (
    echo [Перший запуск] Встановлення залежностей...
    call npm install
    if errorlevel 1 (
        echo [ПОМИЛКА] Не вдалося встановити пакети.
        pause
        exit /b 1
    )
)

if not exist "dist" (
    echo [Перший запуск] Збірка інтерфейсу...
    call npm run build
    if errorlevel 1 (
        echo [ПОМИЛКА] Не вдалося зібрати інтерфейс.
        pause
        exit /b 1
    )
)

echo.
echo Відкриваю браузер на http://localhost:3001 ...
echo (Не закривайте це вікно, поки працюєте в редакторі!)
echo.

start "" cmd /c "timeout /t 2 >nul & start http://localhost:3001"
node server/index.js
pause
