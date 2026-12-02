@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if not exist "%~dp0.venv\Scripts\python.exe" (
    echo Chua co moi truong Python. Xem HUONG_DAN.md de cai dat.
    pause
    exit /b 1
)
"%~dp0.venv\Scripts\python.exe" "%~dp0kiem_tra_he_thong.py"
if errorlevel 1 (
    echo.
    echo Kiem tra chua dat. Hay xu ly cac muc FAIL ben tren.
    pause
    exit /b 1
)
if exist "%~dp0.venv\Scripts\pythonw.exe" (
    start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0ung_dung.py"
) else (
    "%~dp0.venv\Scripts\python.exe" "%~dp0ung_dung.py"
)
endlocal
