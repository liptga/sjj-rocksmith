@echo off
rem Opens the window of the whole pipeline (tools\sjj_gui.py).
rem The command line version: start.cmd --cli [make_all.py arguments], e.g.: start.cmd --cli 136 12-20
setlocal
cd /d "%~dp0"

set "MIN_MAJOR=3"
set "MIN_MINOR=11"

rem the Python winget installs when none is found (the version the tests run on)
set "PY_WINGET=Python.Python.3.14"
set "PY_DIR=Python314"
set "PY_OPTIONS=/quiet InstallAllUsers=0 InstallLauncherAllUsers=0 Include_launcher=1 PrependPath=1"

rem the PowerShell commands that install winget where it is missing (e.g. Windows Sandbox), all for this user only;
rem printed to the user before they run
set "WINGET_1=Install-PackageProvider -Name NuGet -Force -Scope CurrentUser"
set "WINGET_2=Install-Module -Name Microsoft.WinGet.Client -Repository PSGallery -Scope CurrentUser -Force"
set "WINGET_3=Repair-WinGetPackageManager -Latest -Force"
rem WINGET_1 creates an empty NuGet configuration where there was none, which would leave .NET without any package
rem source; that file is removed again (.NET then makes its normal one), an existing one is left alone
set "NUGET_BEFORE=$cfg = Join-Path $env:APPDATA 'NuGet\NuGet.Config'; $had = Test-Path $cfg"
set "NUGET_AFTER=if (-not $had) { Remove-Item $cfg -ErrorAction SilentlyContinue }"

call :find_python
if defined PY goto python_ready

echo.
echo Python %MIN_MAJOR%.%MIN_MINOR% or newer was not found on this computer.
rem quiet, for this user only, the py launcher too: no window, no administrator prompt
set PY_INSTALL=install --id %PY_WINGET% --exact --source winget --scope user --accept-source-agreements --accept-package-agreements --override "%PY_OPTIONS%"
call :find_winget
if not defined WINGET goto offer_winget
echo.
echo It can be installed now with winget ^(Microsoft's package manager^). This command would run:
echo.
echo   winget %PY_INSTALL%
echo.
echo It downloads Python from python.org ^(about 30 MB^), accepts its licence and installs it for your Windows user.
echo.
choice /c YN /m "Install Python now"
if errorlevel 2 goto python_by_hand
goto install_python

:offer_winget
echo.
echo winget ^(Microsoft's package manager, which installs Python and the other requirements^) is missing too.
echo Both can be installed now. These commands would run, the first three in PowerShell:
echo.
echo   %WINGET_1%
echo   %WINGET_2%
echo   %WINGET_3%
echo   winget %PY_INSTALL%
echo.
echo The first command leaves an empty NuGet configuration behind; it is removed again unless you already had one.
echo They download winget from Microsoft ^(PowerShell Gallery and GitHub^) and Python from python.org, accept their
echo licences and install them for your Windows user.
echo.
choice /c YN /m "Install winget and Python now"
if errorlevel 2 goto python_by_hand
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'; %NUGET_BEFORE%; try { %WINGET_1% | Out-Null; %WINGET_2%; %WINGET_3% } finally { %NUGET_AFTER% }"
call :find_winget
if defined WINGET goto install_python
echo.
echo Installing winget failed, see the messages above.
goto python_by_hand

:install_python
%WINGET% %PY_INSTALL%
call :find_python
if defined PY goto python_ready
echo.
echo Python was installed, but this window cannot see it yet: close it and run start.cmd again.
pause
exit /b 1

:python_by_hand
echo.
echo Please install it yourself, from the Microsoft Store or from python.org:
echo   1. In the Microsoft Store search for "Python 3.14" ^(or any newer version^) and click "Get" / "Install",
echo      or download the installer from https://www.python.org/downloads/ and run it.
echo   2. Close this window and run start.cmd again.
echo.
pause
exit /b 1

:find_winget
rem on the PATH, else where a fresh installation puts it (the PATH of this window may not know it yet)
set "WINGET="
where winget >nul 2>nul && set "WINGET=winget"
if not defined WINGET for %%F in ("%LOCALAPPDATA%\Microsoft\WindowsApps\winget.exe") do if exist "%%~F" set "WINGET=%%~sF"
exit /b 0

:find_python
rem the py launcher first: it starts the newest installed Python 3; then the places a fresh winget install puts it
rem (the PATH of this window does not know it yet)
set "PY="
for %%C in (py python) do (
  if not defined PY (
    %%C -c "import sys; sys.exit(0 if sys.version_info >= (%MIN_MAJOR%, %MIN_MINOR%) else 1)" >nul 2>nul && set "PY=%%C"
  )
)
rem a found file goes by its short (8.3) path: no spaces, no quotes in the commands below
for %%F in ("%LOCALAPPDATA%\Programs\Python\Launcher\py.exe" "%LOCALAPPDATA%\Programs\Python\%PY_DIR%\python.exe") do (
  if not defined PY if exist "%%~F" (
    "%%~F" -c "import sys; sys.exit(0 if sys.version_info >= (%MIN_MAJOR%, %MIN_MINOR%) else 1)" >nul 2>nul && set "PY=%%~sF"
  )
)
exit /b 0

:python_ready
echo Using Python:
%PY% --version
for /f "tokens=1,2" %%V in ('%PY% -c "import sys; print(*sys.version_info[:2])"') do set "PYVER=%%V.%%W"

set "VENV=%~dp0.venv"
set "VPY=%VENV%\Scripts\python.exe"

rem The program's own Python environment: the packages never mix with the user's Python.
if not exist "%VPY%" goto make_venv
rem a venv of another Python version (e.g. after installing a newer Python) is made again
"%VPY%" -c "import sys; sys.exit(0 if '%PYVER%' == '%%d.%%d' %% sys.version_info[:2] else 1)" >nul 2>nul
if errorlevel 1 goto make_venv
goto venv_ready

:make_venv
if exist "%VENV%" rmdir /s /q "%VENV%"
echo Creating the program's own Python environment ^(.venv^) ...
%PY% -m venv "%VENV%"
if errorlevel 1 (
  echo.
  echo Creating the Python environment .venv failed, see the messages above.
  pause
  exit /b 1
)

:venv_ready
rem Install only when requirements.txt differs from the copy of the last successful install.
fc /b requirements.txt "%VENV%\requirements.installed.txt" >nul 2>nul
if not errorlevel 1 goto packages_ready
echo Installing the Python packages ^(requirements.txt^); the first time this downloads a few hundred megabytes.
echo First every package is downloaded ^("Collecting ..."^), then all of them are installed, which takes a few minutes.
"%VPY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
  echo.
  echo Installing the Python packages failed, see the messages above.
  pause
  exit /b 1
)
copy /y requirements.txt "%VENV%\requirements.installed.txt" >nul

:packages_ready

if /i "%~1"=="--cli" goto cli

"%VPY%" tools\sjj_gui.py
if errorlevel 1 (
  echo.
  echo The program ended with an error, see the messages above.
  pause
  exit /b 1
)
exit /b 0

:cli
shift
set "ARGS="
:cli_args
if "%~1"=="" goto cli_run
set ARGS=%ARGS% %1
shift
goto cli_args
:cli_run
"%VPY%" tools\make_all.py %ARGS%
set "RC=%errorlevel%"
echo.
pause
exit /b %RC%
