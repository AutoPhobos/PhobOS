@echo off
rem SPDX-License-Identifier: GPL-3.0-or-later
rem
rem Makes a PhobOS (TM) USB stick on Windows 10 or 11. Double-click this file.
rem
rem It downloads the PhobOS image and Rufus, compares both with the checksums
rem below, and opens Rufus with the image already chosen. Everything lands in
rem the folder "PhobOS" next to this file. It does not write to any disk or
rem stick itself: that is up to Rufus, after you have chosen the stick there.

setlocal EnableExtensions DisableDelayedExpansion
title PhobOS (TM) USB stick

set "ISO=phobos-os-0.1.0-amd64.iso"
set "ISO_URL=https://github.com/AutoPhobos/PhobOS/releases/download/v0.1.0/phobos-os-0.1.0-amd64.iso"
set "ISO_SIZE=1986740224"
set "ISO_SUM=720fafcec36d0b6b2c319e09c1cdef6849c7d4bdc621e5446cd003dce3087da9"
set "RUFUS=rufus-4.16p.exe"
set "RUFUS_URL=https://github.com/pbatard/rufus/releases/download/v4.16/rufus-4.16p.exe"
set "RUFUS_SIZE=1985016"
set "RUFUS_SUM=8351a56c134aa6dd26a930d702cc3fd57f11ef90b17e55a8de960d5a73d46cfc"

rem Full paths, so that no other program from the download folder is started.
set "CURL=%SystemRoot%\System32\curl.exe"
set "CERTUTIL=%SystemRoot%\System32\certutil.exe"
set "FINDSTR=%SystemRoot%\System32\findstr.exe"

set "HERE=%~dp0"
set "FOLDER=%~dp0PhobOS"

echo.
echo   PhobOS (TM) USB stick
echo   =====================
echo.
echo   This gets everything you need and then opens Rufus, a free program
echo   that writes the USB stick. It needs about 2 GB of free disk space.
echo.

if not exist "%CURL%" goto old_windows
if not exist "%FOLDER%\" mkdir "%FOLDER%"
if not exist "%FOLDER%\" goto no_folder

echo   [1/3] PhobOS
rem An image that is already there is used, next to this file or in the folder.
set "IMAGE=%HERE%%ISO%"
set "FILE=%IMAGE%"
set "SUM=%ISO_SUM%"
if exist "%FILE%" echo         Checking the image you already have. This takes a moment.
call :check
if not errorlevel 1 goto image_ready
set "IMAGE=%FOLDER%\%ISO%"
if exist "%HERE%phobos.part6" if not exist "%IMAGE%" call :join
set "FILE=%IMAGE%"
set "URL=%ISO_URL%"
set "SIZE=%ISO_SIZE%"
call :get
if errorlevel 1 goto failed
:image_ready
echo         Complete and unchanged.
echo.

echo   [2/3] Rufus
set "FILE=%FOLDER%\%RUFUS%"
set "URL=%RUFUS_URL%"
set "SIZE=%RUFUS_SIZE%"
set "SUM=%RUFUS_SUM%"
call :get
if errorlevel 1 goto failed
echo         Complete and unchanged.
echo.

echo   [3/3] Your USB stick
echo.
echo   Plug in a stick with at least 4 GB. EVERYTHING ON IT WILL BE DELETED.
echo   Rufus opens next. Windows asks for permission first: choose Yes.
echo.
echo     1. At the top, under "Device", check that YOUR STICK is chosen.
echo     2. Leave everything else as it is and click START.
echo     3. Rufus asks a few questions. Accept what it suggests:
echo        "ISO Image mode", then Yes to a small download, then OK.
echo     4. Wait until the bar says READY, then close Rufus.
echo.
echo   Press any key when the stick is plugged in.
pause >nul
start "" "%FOLDER%\%RUFUS%" -i "%IMAGE%"
if errorlevel 1 goto no_rufus

echo.
echo   When Rufus is done, start PhobOS from the stick:
echo.
echo     On this computer:  hold Shift, click Restart in the Start menu, then
echo                        choose "Use a device" and your stick.
echo     On another one:    plug in the stick, switch the computer on and press
echo                        its boot menu key, often F12, F9, F11 or Esc.
echo.
echo   Then choose "PhobOS (TM) Live". It does not change the computer.
echo   To install it for good, open "Install PhobOS" on its desktop.
echo.
echo   You can close this window. The folder "PhobOS" is no longer needed
echo   after the stick is written.
echo.
pause
exit /b 0


rem ---- Is FILE there, with the checksum SUM? ------------------------------
:check
if not exist "%FILE%" exit /b 1
"%CERTUTIL%" -hashfile "%FILE%" SHA256 | "%FINDSTR%" /i /b /l /c:"%SUM%" >nul
exit /b %errorlevel%

rem ---- Make sure FILE is there: download it from URL if it is not ---------
:get
if exist "%FILE%" echo         Checking the file you already have. This takes a moment.
call :check
if not errorlevel 1 exit /b 0
if exist "%FILE%" del "%FILE%"
rem A download that was cut off continues where it stopped.
set "PARTIAL=%FILE%.download"
for %%F in ("%PARTIAL%") do if "%%~zF"=="%SIZE%" del "%PARTIAL%"
echo         Downloading. You can close this window and continue later.
"%CURL%" --location --fail --retry 5 --retry-delay 3 --continue-at - --output "%PARTIAL%" "%URL%"
if errorlevel 1 goto get_failed
move /y "%PARTIAL%" "%FILE%" >nul
echo         Checking the download.
call :check
if not errorlevel 1 exit /b 0
del "%FILE%"
echo.
echo   The downloaded file is damaged, so it was deleted.
exit /b 1
:get_failed
echo.
echo   The download did not work:
echo   "%URL%"
exit /b 1

rem ---- Put an image together that was sent in six parts -------------------
:join
echo         Joining the six parts.
copy /b "%HERE%phobos.part1"+"%HERE%phobos.part2"+"%HERE%phobos.part3"+"%HERE%phobos.part4"+"%HERE%phobos.part5"+"%HERE%phobos.part6" "%IMAGE%" >nul
exit /b 0


:failed
echo   Check your internet connection and that 2 GB of disk space are free,
echo   then open this file again. Nothing on your computer was changed.
goto stop
:old_windows
echo   This needs Windows 10 or 11.
goto stop
:no_folder
echo   This folder cannot be written to. Move this file to your Downloads
echo   folder and open it there.
goto stop
:no_rufus
echo.
echo   Rufus was not opened. Open this file again and choose Yes when Windows
echo   asks for permission.
:stop
echo.
pause
exit /b 1
