@echo off
setlocal
rem One-time setup. The Python environment lives in a short path because Windows can't load
rem some DLLs from very long folder paths.
set "HOME=%LOCALAPPDATA%\JarvisAssistant"
set "VENV=%HOME%\venv"
if not exist "%HOME%" mkdir "%HOME%"

rem Python 3.11 from python.org has the "py" launcher; the Microsoft Store version doesn't.
set "PY="
for %%P in ("py -3.11" "python3.11" "python" "python3") do if not defined PY (
  %%~P -c "import sys; sys.exit(sys.version_info[:2] != (3, 11))" >nul 2>&1 && set "PY=%%~P"
)
if not defined PY (
  echo Python 3.11 is required, and it wasn't found. Install Python 3.11 from python.org or the Microsoft Store
  echo ^(other versions, like 3.12 or 3.13, don't work^), then run setup.bat again.
  pause
  exit /b 1
)
echo Using %PY%
if not exist "%VENV%\Scripts\python.exe" call :find
if not exist "%VENV%\Scripts\python.exe" %PY% -m venv "%VENV%"
if not exist "%VENV%\Scripts\python.exe" call :find
if not exist "%VENV%\Scripts\python.exe" (
  echo The Python environment couldn't be made in %VENV%.
  pause
  exit /b 1
)
"%VENV%\Scripts\python.exe" -m pip install --upgrade pip
"%VENV%\Scripts\python.exe" -m pip install -r "%~dp0requirements.txt" || (echo Some parts couldn't be installed. Check your internet, then run setup.bat again. & pause & exit /b 1)
rem scikit-learn comes in with openWakeWord but is only used for training, and Smart App Control blocks it.
"%VENV%\Scripts\python.exe" -m pip uninstall -y scikit-learn >nul 2>&1

echo Downloading wake-word and speech models (about 160 MB, one time)...
set HF_HUB_DISABLE_SYMLINKS_WARNING=1
pushd "%~dp0"
"%VENV%\Scripts\python.exe" -W ignore -c "from jarvis import speech; speech.WakeWord(); speech.STT().warm(); print('Models ready.')" || (echo The voice models couldn't be downloaded. Check your internet, then run setup.bat again. & popd & pause & exit /b 1)
popd

set /p SC="Create a desktop shortcut? (y/n) "
if /i "%SC%"=="y" powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Jarvis.lnk'); $s.TargetPath='%~dp0Jarvis.bat'; $s.WorkingDirectory='%~dp0'; $s.WindowStyle=7; $s.Save()"
echo Setup complete. Start Jarvis with Jarvis.bat
pause
exit /b 0

:find
rem Python from the Microsoft Store puts the environment in a private copy of the AppData folder.
for /d %%D in ("%LOCALAPPDATA%\Packages\PythonSoftwareFoundation.Python.3.11_*") do if exist "%%D\LocalCache\Local\JarvisAssistant\venv\Scripts\python.exe" set "VENV=%%D\LocalCache\Local\JarvisAssistant\venv"
exit /b 0
