@echo off
setlocal
rem Starts Jarvis with its dashboard in your browser at http://127.0.0.1:8765 instead of its own window.
rem Close this console window (or press Ctrl+C) to stop Jarvis. Only one Jarvis can run at a time.
set HF_HUB_DISABLE_SYMLINKS_WARNING=1
cd /d "%~dp0"
set "VENV=%LOCALAPPDATA%\JarvisAssistant\venv"
rem Python from the Microsoft Store (and some other apps) keeps its files in a private copy of that folder.
if not exist "%VENV%\Scripts\pythonw.exe" for /d %%D in ("%LOCALAPPDATA%\Packages\*") do if exist "%%D\LocalCache\Local\JarvisAssistant\venv\Scripts\pythonw.exe" set "VENV=%%D\LocalCache\Local\JarvisAssistant\venv"
if not exist "%VENV%\Scripts\pythonw.exe" (
  echo Jarvis isn't installed yet. Run setup.bat first.
  pause
  exit /b 1
)
"%VENV%\Scripts\python.exe" -W ignore -m jarvis --web %*
