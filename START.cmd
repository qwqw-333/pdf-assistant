@echo off
cd /d "%~dp0"
py -3 -m venv .venv || exit /b 1
call .venv\Scripts\activate.bat || exit /b 1
python -m pip install -r engine\requirements.txt || exit /b 1
call npm ci || exit /b 1
call npm run tauri dev
