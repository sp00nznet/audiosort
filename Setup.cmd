@echo off
rem audiosort Quick start: checks Python and the two packages, asks before installing, then
rem leaves AudioSort.cmd as the thing to double-click. Runs the same commands as README "Step by step".
setlocal
cd /d "%~dp0"
set LOG=%~dp0setup.log
echo audiosort setup > "%LOG%"

set PY=
where py >nul 2>&1 && set PY=py
if not defined PY where python >nul 2>&1 && python -c "import sys" >nul 2>&1 && set PY=python
if not defined PY (
  echo Python 3.10 or newer is not installed.
  choice /m "Install Python 3.13 with winget (about 30 MB)"
  if errorlevel 2 goto :nopython
  winget install -e --id Python.Python.3.13 >> "%LOG%" 2>&1 || goto :fail
  echo Python installed. Close this window and run Setup.cmd again so the new PATH is picked up.
  pause & exit /b 0
)
%PY% -c "import sys; assert sys.version_info >= (3, 10)" >> "%LOG%" 2>&1 || (
  echo Your Python is older than 3.10. Install a newer one from python.org, then rerun.
  goto :fail
)

%PY% -c "import numpy, pyaudiowpatch" >nul 2>&1 && goto :done
echo audiosort needs numpy and PyAudioWPatch (about 20 MB, from PyPI).
choice /m "Install them now"
if errorlevel 2 goto :fail
%PY% -m pip install -r requirements.txt >> "%LOG%" 2>&1 || goto :fail

:done
%PY% test_split.py >> "%LOG%" 2>&1 || goto :fail
echo.
echo Ready. Double-click AudioSort.cmd to start.
pause & exit /b 0

:nopython
echo Setup needs Python. Install it from python.org, then rerun Setup.cmd.
:fail
echo Setup stopped. Details are in %LOG%
pause & exit /b 1
