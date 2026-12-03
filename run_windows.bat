@echo off
setlocal EnableExtensions
cd /d "%~dp0"
echo ============================================
echo AcademyOSL - First run / runtime setup
echo ============================================
where py >nul 2>nul
if errorlevel 1 (
  echo ERROR: Python Launcher was not found. Install Python 3.11 x64 first.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" py -3.11 -m venv .venv
if errorlevel 1 (
  echo ERROR: Could not create the virtual environment.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip install -r requirements-runtime.txt
if errorlevel 1 (
  echo ERROR: Could not install runtime packages. Check internet access and Python 3.11 x64.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -c "import struct,sys; print('Python architecture:',struct.calcsize('P')*8,'bit'); sys.exit(0 if struct.calcsize('P')*8==64 else 1)"
if errorlevel 1 (
  echo ERROR: AcademyOSL requires 64-bit Python.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\pythonw.exe" (
  echo ERROR: pythonw.exe was not found in the virtual environment.
  pause
  exit /b 1
)
echo Starting AcademyOSL in a separate windowless process...
start "" /D "%~dp0" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0src\app.py"
echo AcademyOSL has been launched. This setup window can now close.
exit /b 0
