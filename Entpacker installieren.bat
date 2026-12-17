@echo off
rem Installiert 7-Zip, damit Phosphor BBS auch 7z, ARJ, LHA, RAR und CAB oeffnen kann.
echo Phosphor BBS - Entpacker (7-Zip)
echo.
if exist "%ProgramFiles%\7-Zip\7z.exe" goto da
where 7z >nul 2>nul && goto da
where winget >nul 2>nul || goto keinwinget
choice /c JN /m "7-Zip jetzt mit winget installieren"
if errorlevel 2 goto ende
winget install -e --id 7zip.7zip
if errorlevel 1 (echo Das hat nicht geklappt, Meldung siehe oben.) else (echo Fertig. Bitte die BBS neu starten.)
goto ende
:da
echo 7-Zip ist schon installiert.
goto ende
:keinwinget
echo winget wurde nicht gefunden. Lade 7-Zip von https://www.7-zip.org und installiere es.
:ende
echo.
pause
