@echo off
setlocal
cd /d "%~dp0"
if errorlevel 1 exit /b 1

where py >nul 2>nul
if errorlevel 1 (
  echo ERROR: Python Launcher was not found.
  exit /b 1
)

py -3.11 --version
if errorlevel 1 (
  echo ERROR: Python 3.11 was not found.
  exit /b 1
)

py -3.11 -m pytest --version >nul 2>nul
if errorlevel 1 (
  echo ERROR: pytest is not installed for Python 3.11.
  echo Run: py -3.11 -m pip install -r requirements-build.txt
  exit /b 1
)

py -3.11 run_tests_sharded.py
exit /b %errorlevel%
