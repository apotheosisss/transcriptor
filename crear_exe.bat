@echo off
rem Genera Transcriptor\Transcriptor.exe. Conserva el modelo y el vocabulario.
rem Trabaja en la carpeta temporal porque Windows limita el largo de las rutas.
cd /d "%~dp0"
if not exist ".venv\Scripts\pyinstaller.exe" (
  echo Instalando lo necesario, solo la primera vez...
  if not exist ".venv\Scripts\python.exe" py -3.12 -m venv .venv
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto fallo
)
set "OBRA=%TEMP%\transcriptor_exe"
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --onedir --windowed --name Transcriptor ^
  --icon "%cd%\icono.ico" --add-data "%cd%\icono.ico;." ^
  --collect-data faster_whisper --collect-all ctranslate2 --collect-all tkinterdnd2 ^
  --add-data "%cd%\.venv\Lib\site-packages\nvidia;nvidia" ^
  --distpath "%OBRA%\salida" --workpath "%OBRA%\trabajo" --specpath "%OBRA%" ventana.py || goto fallo
robocopy "%OBRA%\salida\Transcriptor" Transcriptor /E /NFL /NDL /NJH /NJS >nul
if errorlevel 8 goto fallo
rmdir /s /q "%OBRA%"
echo.
echo Listo: abre Transcriptor\Transcriptor.exe
pause
exit /b 0

:fallo
echo.
echo No se pudo crear el programa. Revisa el mensaje de arriba.
pause
exit /b 1
