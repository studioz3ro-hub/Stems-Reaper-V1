@echo off
setlocal
title Z3RO Stem Splitter - Portable REAPER Installer
echo.
echo ==========================================
echo   Z3RO STEM SPLITTER - PORTABLE INSTALLER
echo ==========================================
echo.
echo This installs the engine and Lua action into the selected portable REAPER folder.
echo Close REAPER before continuing.
echo.
set /p REAPER_DIR=Paste the portable REAPER folder path (example C:\REAPER_TESTE_Z3RO): 
if "%REAPER_DIR%"=="" goto :invalid
if not exist "%REAPER_DIR%\reaper.exe" goto :notfound
if not exist "%~dp0Z3RO_Stem_Splitter.exe" goto :missing
if not exist "%~dp0Z3RO_Stem_Splitter.lua" goto :missing
mkdir "%REAPER_DIR%\Scripts\Z3RO Stem Splitter" 2>nul
copy /Y "%~dp0Z3RO_Stem_Splitter.exe" "%REAPER_DIR%\Scripts\Z3RO Stem Splitter\Z3RO_Stem_Splitter.exe" >nul
if errorlevel 1 goto :copyfail
copy /Y "%~dp0Z3RO_Stem_Splitter.lua" "%REAPER_DIR%\Scripts\Z3RO_Stem_Splitter.lua" >nul
if errorlevel 1 goto :copyfail
echo.
echo Installation files copied successfully.
echo Engine: %REAPER_DIR%\Scripts\Z3RO Stem Splitter\
echo Lua:    %REAPER_DIR%\Scripts\Z3RO_Stem_Splitter.lua
echo.
echo Next:
echo 1. Open this portable REAPER.
echo 2. Open Actions - Show action list.
echo 3. Click Load and select Z3RO_Stem_Splitter.lua from the Scripts folder.
echo 4. Run the action with one supported audio item selected.
echo.
pause
exit /b 0
:invalid
echo No folder was entered.
pause
exit /b 1
:notfound
echo Could not find reaper.exe in that folder. Enter the portable REAPER root folder.
pause
exit /b 1
:missing
echo The installer package is incomplete. Keep all files together and extract the ZIP first.
pause
exit /b 1
:copyfail
echo Copy failed. Check that REAPER is closed and that you have write permission.
pause
exit /b 1
