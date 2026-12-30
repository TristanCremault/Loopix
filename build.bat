@echo off
REM Construit l'installeur Windows de Loopix : release\Loopix-Setup.exe
REM La fenetre reste ouverte a la fin (pause) pour pouvoir lire les messages.
setlocal
cd /d "%~dp0"
echo Dossier : %CD%
echo.

echo [1/4] Dependances Python...
python -m pip install -r python\requirements.txt pyinstaller
if errorlevel 1 goto :error

echo.
echo [2/4] Dependances Node...
call npm install
if errorlevel 1 goto :error

echo.
echo [3/4] Backend Python (PyInstaller)...
call npm run build:backend
if errorlevel 1 goto :error

echo.
echo [4/4] Installeur (electron-builder)...
call npm run build:app
if errorlevel 1 goto :error

echo.
echo ==== Termine : ton installeur est dans le dossier "release" ====
start "" explorer release
pause
exit /b 0

:error
echo.
echo ==== ERREUR pendant le build. Lis le message juste au-dessus. ====
pause
exit /b 1
