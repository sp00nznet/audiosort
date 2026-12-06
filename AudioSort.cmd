@echo off
rem Starts audiosort without a console window.
where pyw >nul 2>&1 && (start "" pyw "%~dp0audiosort.py") || (start "" pythonw "%~dp0audiosort.py")
