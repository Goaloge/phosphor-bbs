@echo off
rem Doppelklick (Windows): oeffnet die Steuer-Oberflaeche einer BBS auf einem anderen Rechner (z. B. Raspberry Pi) per SSH.
cd /d "%~dp0"
where py >nul 2>nul && (py -m phosphor remote & goto :ende)
where python >nul 2>nul && (python -m phosphor remote & goto :ende)
echo Python wurde nicht gefunden.
:ende
pause
