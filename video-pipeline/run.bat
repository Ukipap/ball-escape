@echo off
chcp 65001 > nul
:start
cls
echo ===================================================
echo   Автоматическая склейка видео и аудио (задержка 0.25с)
echo ===================================================
echo.

set /p num="Введите номер видео (или наберите 'exit' для выхода): "

if "%num%"=="exit" goto end
if "%num%"=="" goto start

title Обработка видео №%num%...
python merge.py %num%

echo Нажмите любую клавишу, чтобы обработать следующее видео...
pause > nul
goto start

:end
echo Выход из программы.
timeout /t 2 > nul