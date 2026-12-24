@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title SoundPicture – Windows-változat készítése

echo ============================================================
echo  SoundPicture – hordozható (portable) és telepíthető
echo  Windows-változat készítése
echo ============================================================
echo.

rem Python: a 3.13 / 3.12 / 3.11 az ajánlott (a beszédfelismerés ezeken megy)
set "PY="
for %%V in (3.13 3.12 3.11) do (
    if not defined PY ( py -%%V -c "import sys" >nul 2>nul && set "PY=py -%%V" )
)
if not defined PY ( where py >nul 2>nul && set "PY=py -3" )
if not defined PY ( where python >nul 2>nul && set "PY=python" )
if not defined PY (
    echo Nem találom a Pythont. Telepítsd ^(3.12 vagy 3.13^): https://www.python.org/downloads/
    pause & exit /b 1
)
echo Python: %PY%

rem Külön build-környezet, hogy a gépen lévő Python ne változzon
if not exist "_build_env\Scripts\python.exe" (
    echo [1/5] Build-környezet létrehozása...
    %PY% -m venv _build_env || (echo Hiba a környezet létrehozásakor. & pause & exit /b 1)
)
set "BPY=_build_env\Scripts\python.exe"

echo [2/5] Csomagok telepítése / frissítése (első alkalommal pár perc)...
"%BPY%" -m pip install --upgrade pip >nul
"%BPY%" -m pip install --upgrade pyinstaller PySide6 numpy sounddevice || (echo Hiba a csomagok telepítésekor. & pause & exit /b 1)
"%BPY%" -m pip install --upgrade pedalboard || echo Figyelem: a pedalboard nem települt – pluginok, időnyújtás és MP3 nélkül készül.
"%BPY%" -m pip install --upgrade faster-whisper || echo Figyelem: a faster-whisper nem települt – beszédfelismerés nélkül készül.

"%BPY%" -c "import re;print(re.search(r'VERSION = .([0-9.]+).', open('ui.py', encoding='utf-8').read()).group(1))" > "_ver.txt" 2>nul
set /p VER=<"_ver.txt"
del "_ver.txt" 2>nul
if not defined VER set "VER=0.0.0"
echo Változat: %VER%

echo [3/5] SoundPicture.exe összeállítása...
if exist "Portable\SoundPicture" rd /s /q "Portable\SoundPicture"
"%BPY%" -m PyInstaller --noconfirm --clean --distpath "Portable" --workpath "_build_tmp" SoundPicture.spec || (echo Hiba az összeállításkor. & pause & exit /b 1)
copy /y "OLVASSEL.txt" "Portable\SoundPicture\OLVASSEL.txt" >nul
copy /y "README.md" "Portable\SoundPicture\README.md" >nul
copy /y "LICENSE.txt" "Portable\SoundPicture\LICENSE.txt" >nul
copy /y "THIRD_PARTY.txt" "Portable\SoundPicture\THIRD_PARTY.txt" >nul
rd /s /q "_build_tmp" 2>nul

echo [4/5] Hordozható zip készítése...
if not exist "Kiadas" mkdir "Kiadas"
if exist "Kiadas\SoundPicture-%VER%-portable.zip" del "Kiadas\SoundPicture-%VER%-portable.zip"
powershell -NoProfile -Command "Compress-Archive -Path 'Portable\SoundPicture' -DestinationPath 'Kiadas\SoundPicture-%VER%-portable.zip'" || echo Figyelem: a zip nem készült el.

echo [5/5] Telepítő készítése (Inno Setup)...
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if defined ISCC (
    "%ISCC%" /Q /DAppVersion=%VER% "installer\SoundPicture.iss" || echo Figyelem: a telepítő nem készült el.
) else (
    echo Az Inno Setup 6 nincs telepítve, ezért telepítő most nem készül – a hordozható változat kész.
    echo Telepítő is kell? Telepítsd az ingyenes Inno Setup 6-ot ^(https://jrsoftware.org/isdl.php,
    echo vagy: winget install JRSoftware.InnoSetup^), és futtasd újra ezt a fájlt.
)

echo.
echo ============================================================
echo  Kész. A Kiadas mappában:
echo    SoundPicture-%VER%-portable.zip  – kicsomagolva bárhonnan fut
echo    SoundPicture-%VER%-Setup.exe     – telepítő (ha van Inno Setup)
echo  Ezeket töltsd fel; Python egyiknél sem kell a felhasználónak.
echo ============================================================
explorer "Kiadas"
pause
