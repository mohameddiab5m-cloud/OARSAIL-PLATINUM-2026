@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
if errorlevel 1 exit /b 1

if not exist "release" md "release"
set "LOG=%~dp0release\WINDOWS_BUILD_LOG.txt"
set /p APP_VERSION=<VERSION.txt
if not defined APP_VERSION (
  echo ERROR: VERSION.txt is missing or empty.
  exit /b 1
)
echo OARSAIL PLATINUM 2026 - Stage406 / %APP_VERSION% Windows release build > "%LOG%"
echo Started: %DATE% %TIME%>> "%LOG%"
echo.>> "%LOG%"

powershell -NoProfile -ExecutionPolicy Bypass -Command "$os=Get-CimInstance Win32_OperatingSystem; $gh=$env:GITHUB_ACTIONS -eq 'true'; if ([int]$os.BuildNumber -lt 19041 -or ([int]$os.ProductType -ne 1 -and -not $gh)) { Write-Error 'Unsupported Windows build environment.'; exit 20 }; Write-Output ('OS: ' + $os.Caption + ' / build ' + $os.BuildNumber); Write-Output ('GitHub Actions: ' + $gh)" >> "%LOG%" 2>&1
if errorlevel 1 goto :failed

call build_windows.bat >> "%LOG%" 2>&1
if errorlevel 1 goto :failed

if not exist "release\OARSAIL_PLATINUM_2026_Setup.exe" (
  echo ERROR: Setup file is missing.>> "%LOG%"
  goto :failed
)
if not exist "release\SHA256SUMS.txt" (
  echo ERROR: SHA256 manifest is missing.>> "%LOG%"
  goto :failed
)

echo.>> "%LOG%"
echo BUILD AND ARTIFACT VERIFICATION SUCCEEDED.>> "%LOG%"
echo Setup: %~dp0release\OARSAIL_PLATINUM_2026_Setup.exe>> "%LOG%"
echo Hashes: %~dp0release\SHA256SUMS.txt>> "%LOG%"
echo.>> "%LOG%"
type "%LOG%"
echo.
echo Installer created. Complete the Windows acceptance checklist before using live data.
echo.
if /i not "%GITHUB_ACTIONS%"=="true" pause
exit /b 0

:failed
echo.>> "%LOG%"
echo BUILD FAILED - DO NOT INSTALL OR USE THIS PACKAGE.>> "%LOG%"
type "%LOG%"
echo.
echo Build failed. Review release\WINDOWS_BUILD_LOG.txt.
echo.
if /i not "%GITHUB_ACTIONS%"=="true" pause
exit /b 1
