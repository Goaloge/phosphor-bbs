@echo off
rem Doppelklick (Windows): oeffnet die Steuer-Oberflaeche als eigenes Fenster (Browser, falls pywebview fehlt).
cd /d "%~dp0"
where py >nul 2>nul && (py -m phosphor app --dir instance & goto :eof)
where python >nul 2>nul && (python -m phosphor app --dir instance & goto :eof)
echo Python wurde nicht gefunden. Bitte Python 3.9 oder neuer installieren.
pause
