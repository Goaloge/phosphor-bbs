@echo off
rem Doppelklick (Windows): richtet Phosphor BBS ein (BBS anlegen, Zusatzpakete, Verknuepfung auf dem Desktop).
cd /d "%~dp0"
where py >nul 2>nul && (py -m phosphor setup & goto :ende)
where python >nul 2>nul && (python -m phosphor setup & goto :ende)
echo Python wurde nicht gefunden.
where winget >nul 2>nul && (
  choice /c JN /m "Python jetzt mit winget installieren"
  if not errorlevel 2 (winget install -e --id Python.Python.3.12 & echo Bitte dieses Fenster schliessen und die Datei danach noch einmal starten.)
) || echo Bitte Python 3.9 oder neuer von https://www.python.org installieren.
:ende
echo.
pause
