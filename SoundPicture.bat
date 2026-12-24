@echo off
rem SoundPicture inditasa. Elso inditaskor telepiti a szukseges Python-csomagokat.
cd /d "%~dp0"
set PY=py -3
%PY% -c "import sys" 2>nul || set PY=python
%PY% -c "import PySide6, numpy, sounddevice" 2>nul
if errorlevel 1 (
  echo Elso inditas: a szukseges csomagok telepitese ^(PySide6, numpy, sounddevice^)...
  %PY% -m pip install --user PySide6 numpy sounddevice
  if errorlevel 1 ( echo Telepitesi hiba. & pause & exit /b 1 )
)
%PY% -c "import pedalboard" 2>nul
if errorlevel 1 (
  echo A pluginokhoz, az idonyujtashoz es az MP3 exporthoz szukseges pedalboard csomag telepitese...
  %PY% -m pip install --user pedalboard
  if errorlevel 1 echo A pedalboard nem telepult: pluginok, idonyujtas es MP3 nelkul indul.
)
%PY% -c "import faster_whisper" 2>nul
if errorlevel 1 if not exist "beszedfelismeres_kihagyva.txt" (
  echo.
  echo A beszedfelismereshez ^(szovegosszevetes^) a faster-whisper csomag kell ^(kb. 200 MB^).
  choice /C IN /M "Telepitsem most? (I = igen, N = nem, tobbet nem kerdezem)"
  if errorlevel 2 (
    echo kihagyva> "beszedfelismeres_kihagyva.txt"
  ) else (
    %PY% -m pip install --user faster-whisper
    if errorlevel 1 echo A faster-whisper nem telepult: beszedfelismeres nelkul indul.
  )
)
%PY% soundpicture.py %*
if errorlevel 1 pause
