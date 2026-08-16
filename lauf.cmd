@echo off
rem Taeglicher Lauf der PanoramaCard-Automatisierung.
rem Wird vom Windows-Aufgabenplaner aufgerufen; Ausgabe landet im Protokoll.
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
if not exist daten mkdir daten
echo. >> daten\lauf.log
echo ===== %DATE% %TIME% >> daten\lauf.log
".venv\Scripts\python.exe" tools\lauf.py >> daten\lauf.log 2>&1
