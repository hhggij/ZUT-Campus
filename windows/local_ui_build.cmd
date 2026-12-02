@echo off
setlocal
set "ZUT_SOURCE=%~dp0"
set "ZUT_DEV=%LOCALAPPDATA%\ZUTCampusDev"
set "ZUT_PY=%LOCALAPPDATA%\ZUTCampusDev\Python312\python.exe"
set "ZUT_OUT=%~dp0local-test"
if not exist "%ZUT_OUT%" mkdir "%ZUT_OUT%"
call :build > "%ZUT_OUT%\build.log" 2>&1
if errorlevel 1 (
  echo Local appearance build failed. See local-test\build.log
  type "%ZUT_OUT%\build.log"
  pause
  exit /b 1
)
echo Local appearance checks passed. Nothing was uploaded.
echo The preview uses isolated sample data and does not authenticate.
start "" "%ZUT_DEV%\source\dist\ZUT-Campus\ZUT-Campus.exe" --preview
exit /b 0

:build
echo Preparing a local Windows appearance build. No GitHub uploads.
if not exist "%ZUT_DEV%" mkdir "%ZUT_DEV%"
if not exist "%ZUT_PY%" (
  powershell.exe -NoProfile -Command "Invoke-WebRequest 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe' -OutFile '%ZUT_DEV%\python-setup.exe'"
  if errorlevel 1 exit /b 1
  start /wait "" "%ZUT_DEV%\python-setup.exe" /quiet InstallAllUsers=0 TargetDir="%ZUT_DEV%\Python312" Include_launcher=0 Include_test=0 Include_pip=1 PrependPath=0 Shortcuts=0 AssociateFiles=0
  if not exist "%ZUT_PY%" exit /b 1
)
"%ZUT_PY%" -m pip install -r "%ZUT_SOURCE%requirements.txt"
if errorlevel 1 exit /b 1
if not exist "%ZUT_DEV%\source" mkdir "%ZUT_DEV%\source"
robocopy "%ZUT_SOURCE%." "%ZUT_DEV%\source" *.py *.txt /XD local-test tests /NFL /NDL /NJH /NJS
if errorlevel 8 exit /b 1
copy /y "%ZUT_SOURCE%..\LICENSE" "%ZUT_DEV%\source\LICENSE"
copy /y "%ZUT_SOURCE%..\macos\Icon.png" "%ZUT_DEV%\source\Icon.png"
cd /d "%ZUT_DEV%\source"
set "ZUT_DATA_DIR=%ZUT_DEV%\preview-data"
for %%S in (1 1.25 1.5 2) do (
  set "QT_SCALE_FACTOR=%%S"
  call :check %%S
  if errorlevel 1 exit /b 1
)
set "QT_SCALE_FACTOR="
"%ZUT_PY%" -c "from PIL import Image; Image.open('Icon.png').save('Campus.ico',sizes=[(16,16),(32,32),(48,48),(64,64),(128,128),(256,256)])"
if errorlevel 1 exit /b 1
"%ZUT_PY%" -m PyInstaller --noconfirm --clean --windowed --onedir --name ZUT-Campus --icon Campus.ico --add-data "notice.txt;." --add-data "LICENSE;." --add-data "THIRD_PARTY_NOTICES.txt;." --exclude-module tkinter --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick app.py
if errorlevel 1 exit /b 1
set "ZUT_SMOKE_REPORT=%ZUT_DEV%\source\frozen-report.json"
set "ZUT_SMOKE_OUTPUT=%ZUT_OUT%\Frozen-Settings.png"
start /wait "" "%ZUT_DEV%\source\dist\ZUT-Campus\ZUT-Campus.exe" --preview --smoke-test
if not exist "%ZUT_SMOKE_REPORT%" exit /b 1
copy /y "%ZUT_SMOKE_REPORT%" "%ZUT_OUT%\frozen-report.json"
powershell.exe -NoProfile -Command "Compress-Archive -Path '%ZUT_DEV%\source\dist\ZUT-Campus' -DestinationPath '%ZUT_OUT%\ZUT-Campus-Windows-2.0.5-local.zip' -Force"
if errorlevel 1 exit /b 1
echo SUCCESS
exit /b 0

:check
set "ZUT_UI_TEST_OUTPUT=%ZUT_OUT%\scale-%1"
"%ZUT_PY%" ui_layout_check.py
exit /b %ERRORLEVEL%
