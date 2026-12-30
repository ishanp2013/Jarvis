@echo off
setlocal
rem Opens Jarvis in its own window (no browser). Starts Jarvis's background core first if it isn't running.
rem Add --debug for dev tools.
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
start "" "%VENV%\Scripts\pythonw.exe" -W ignore -m jarvis %*
