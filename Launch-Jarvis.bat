@echo off
rem Launches Jarvis (starts the background core if needed, then opens the dashboard window).
cd /d "%~dp0"
call "%~dp0Jarvis.bat" %*
