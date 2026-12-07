@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
if errorlevel 1 goto :fail

title OARSAIL PLATINUM 2026 - Build
echo ============================================
echo OARSAIL PLATINUM 2026 - Windows build
if not exist "VERSION.txt" (
  echo ERROR: VERSION.txt is missing.
  goto :fail
)
set /p APP_VERSION=<VERSION.txt
echo Version %APP_VERSION% - Stage 406
echo ============================================
echo.
python -c "from pathlib import Path; v=Path('VERSION.txt').read_text(encoding='utf-8').strip(); iss=Path('installer/OarSailPro.iss').read_text(encoding='utf-8-sig'); app=Path('src/app.py').read_text(encoding='utf-8'); assert f'#define MyAppVersion \"{v}\"' in iss, 'Installer version mismatch'; assert 'current_app_version()' in app and 'VERSION.txt' in app, 'Application version is not file-driven'; assert 'APP_STAGE = 406' in app, 'Application stage mismatch'; assert 'Stage 406' in Path('build_windows.bat').read_text(encoding='utf-8-sig'), 'Build stage mismatch'; assert 'Stage406' in Path('RUN_FINAL_WINDOWS_RELEASE.bat').read_text(encoding='utf-8-sig'), 'Release launcher stage mismatch'; assert f'Stage406 / {v}' in Path('WINDOWS_RELEASE_HANDOFF_AR.md').read_text(encoding='utf-8'), 'Release handoff identity mismatch'"
if errorlevel 1 (
  echo ERROR: Application, installer, and VERSION.txt are not aligned.
  goto :fail
)

if not exist "release\" md "release"
rem Keep the last published installer untouched until the new candidate passes verification.
if exist "release\staging" rmdir /s /q "release\staging"
md "release\staging"
if not exist "release\" (
  echo ERROR: Could not create release folder.
  goto :fail
)

rem Validate critical build inputs before running tools or touching published artifacts.
for %%F in ("src\app.py" "seed\OarSailPro.sqlite" "assets\OARSAIL_PLATINUM_2026_Registration.ico" "installer\OarSailPro.iss" "verify_windows_release.py") do (
  if not exist "%%~F" (
    echo ERROR: Required build input is missing: %%~F
    goto :fail
  )
)
python -c "import sqlite3; c=sqlite3.connect('file:seed/OarSailPro.sqlite?mode=ro',uri=True); assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'; expected={'customers':274,'captains':19,'boats':18,'accounts':36,'subscription_plans':4}; actual={t:c.execute('SELECT COUNT(*) FROM '+t).fetchone()[0] for t in expected}; assert actual==expected, (expected,actual); print('Seed database integrity and row counts: OK')"
if errorlevel 1 goto :fail

where py >nul 2>nul
if errorlevel 1 (
  echo ERROR: Python Launcher was not found.
  echo Install Python 3.11 x64 with the Python Launcher.
  goto :fail
)

py -3.11 --version
if errorlevel 1 (
  echo ERROR: Python 3.11 was not found.
  goto :fail
)

if not exist ".venv\Scripts\python.exe" (
  echo Creating build environment...
  py -3.11 -m venv .venv
  if errorlevel 1 goto :fail
)

call ".venv\Scripts\activate.bat"
if errorlevel 1 goto :fail

set "PYTHONUTF8=1"
python -c "import struct,sys; print('Python:',sys.version); print('Architecture:',struct.calcsize('P')*8,'bit'); sys.exit(0 if sys.version_info[:2]==(3,11) and struct.calcsize('P')*8==64 else 1)"
if errorlevel 1 (
  echo ERROR: This release requires 64-bit Python 3.11.
  goto :fail
)

echo.
echo Installing build requirements...
python -m pip install --upgrade pip
if errorlevel 1 goto :fail
python -m pip install -r requirements-build.txt
if errorlevel 1 goto :fail

echo.
echo Checking Python source files...
python -m compileall -q src tests > "build_compileall.log" 2>&1
if errorlevel 1 (
  echo ERROR: Python source compilation failed. Details: build_compileall.log
  type "build_compileall.log"
  goto :fail
)

echo.
echo Running the complete test suite. This may take several minutes...
python run_tests_sharded.py > "build_windows_tests.log" 2>&1
if errorlevel 1 (
  echo.
  echo ERROR: Tests failed. The installer will NOT be built.
  echo Full test output follows:
  type "build_windows_tests.log"
  goto :fail
)
type "build_windows_tests.log"

echo.
echo Building the application with PyInstaller...
if exist "dist\OarSailPro" rmdir /s /q "dist\OarSailPro"
if exist "build\OarSailPro" rmdir /s /q "build\OarSailPro"
python -m PyInstaller --noconfirm --clean --windowed --name OarSailPro --onedir --icon "assets\OARSAIL_PLATINUM_2026_Registration.ico" --paths src --add-data "assets;assets" --add-data "docs;docs" --add-data "seed;seed" --add-data "data;data" --add-data "VERSION.txt;." --collect-all PIL --collect-all openpyxl --collect-all pyodbc --hidden-import pyodbc src\app.py > "build_pyinstaller.log" 2>&1
if errorlevel 1 (
  echo ERROR: PyInstaller failed. Details: build_pyinstaller.log
  type "build_pyinstaller.log"
  goto :fail
)

if not exist "dist\OarSailPro\OarSailPro.exe" (
  echo ERROR: PyInstaller did not create dist\OarSailPro\OarSailPro.exe.
  goto :fail
)

if not exist "dist\OarSailPro\OarSailPro.exe" (
  echo ERROR: Required application EXE is missing after build.
  goto :fail
)

rem Package the complete onedir application. The EXE depends on sibling runtime files.
echo Packaging complete Windows application folder...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Compress-Archive -Path 'dist\OarSailPro\*' -DestinationPath 'release\staging\OarSailPro_Windows_x64.zip' -Force"
if errorlevel 1 (
  echo ERROR: Could not package the complete application folder.
  goto :fail
)
if not exist "release\staging\OarSailPro_Windows_x64.zip" (
  echo ERROR: Complete application ZIP is missing.
  goto :fail
)

echo.
echo Application build completed.
echo Locating Inno Setup compiler...

set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC if defined ProgramFiles if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not defined ISCC (
  for /f "delims=" %%I in ('where ISCC.exe 2^>nul') do if not defined ISCC set "ISCC=%%I"
)

if not defined ISCC (
  echo ERROR: ISCC.exe was not found.
  echo Install Inno Setup 6, or add its installation folder to PATH.
  echo Add its folder to PATH, then run this file again.
  goto :fail
)

echo Using: "%ISCC%"
"%ISCC%" "%~dp0installer\OarSailPro.iss" > "build_inno_setup.log" 2>&1
if errorlevel 1 (
  echo ERROR: Inno Setup failed. Details: build_inno_setup.log
  type "build_inno_setup.log"
  goto :fail
)

if not exist "release\staging\OARSAIL_PLATINUM_2026_Setup.exe" (
  echo ERROR: Setup.exe candidate was not created in release\staging.
  goto :fail
)

echo.
echo Verifying installer...
if not exist "verify_windows_release.py" (
  echo ERROR: Release verifier is missing.
  goto :fail
)
python verify_windows_release.py --setup-path "release\staging\OARSAIL_PLATINUM_2026_Setup.exe" --app-zip-path "release\staging\OarSailPro_Windows_x64.zip"
if errorlevel 1 (
  echo ERROR: Release verification failed. Existing published Setup.exe was preserved.
  goto :fail
)
copy /y "release\staging\OarSailPro_Windows_x64.zip" "release\OarSailPro_Windows_x64.new.zip" >nul
if errorlevel 1 goto :fail
copy /y "release\staging\OARSAIL_PLATINUM_2026_Setup.exe" "release\OARSAIL_PLATINUM_2026_Setup.new.exe" >nul
if errorlevel 1 goto :fail
move /y "release\OarSailPro_Windows_x64.new.zip" "release\OarSailPro_Windows_x64.zip" >nul
if errorlevel 1 goto :fail
move /y "release\OARSAIL_PLATINUM_2026_Setup.new.exe" "release\OARSAIL_PLATINUM_2026_Setup.exe" >nul
if errorlevel 1 goto :fail

rem Publish SHA-256 checksums for the portable app and verified installer.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$files=@('release\OarSailPro_Windows_x64.zip','release\OARSAIL_PLATINUM_2026_Setup.exe'); $lines=foreach($f in $files){ if(-not (Test-Path $f)){ throw ('Missing release artifact: '+$f) }; $h=Get-FileHash -Algorithm SHA256 $f; ($h.Hash + '  ' + [IO.Path]::GetFileName($f)) }; $lines | Set-Content -Encoding ASCII 'release\SHA256SUMS.txt'"
if errorlevel 1 (
  echo ERROR: Could not create release SHA256 manifest.
  goto :fail
)
if not exist "release\SHA256SUMS.txt" goto :fail

echo.
echo ============================================
echo SUCCESS
echo Application: dist\OarSailPro\OarSailPro.exe
echo Portable app folder: release\OarSailPro_Windows_x64.zip
echo Installer: release\OARSAIL_PLATINUM_2026_Setup.exe
echo ============================================
echo Install and smoke-test on Windows 11 before using it with live data.
echo.
exit /b 0

:fail
echo.
echo BUILD FAILED. No final installer should be used.
echo Check build_compileall.log, build_windows_tests.log, build_pyinstaller.log, or build_inno_setup.log.
echo Your Documents\OarSailPro data folder was not targeted by this build script.
echo Test log, if created: build_windows_tests.log
echo.
exit /b 1
