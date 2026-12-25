@echo off
chcp 65001 >nul
cd /d "%~dp0"

where pythonw >nul 2>nul
if %ERRORLEVEL%==0 (
    start "" pythonw "%~dp0lyricfloat.pyw"
    exit /b 0
)

where pyw >nul 2>nul
if %ERRORLEVEL%==0 (
    start "" pyw -3 "%~dp0lyricfloat.pyw"
    exit /b 0
)

where python >nul 2>nul
if %ERRORLEVEL%==0 (
    start "" python "%~dp0lyricfloat.pyw"
    exit /b 0
)

echo.
echo [LyricFloat v5.3] Chua tim thay Python 3 tren may.
echo Hay cai Python 3 tu Microsoft Store (tim "Python 3.12")
echo hoac https://www.python.org/downloads/ (tich chon "Add python.exe to PATH").
echo.
pause
