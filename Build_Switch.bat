@echo off
title Build Kamen Rider: Super Climax Heroes - Switch Edition (NRO + NSP)
set "MSYS_BASH=C:\devkitPro\msys2\usr\bin\bash.exe"
if not exist "%MSYS_BASH%" (
    echo ERROR: Cannot find devkitPro MSYS2 bash at %MSYS_BASH%
    echo Please install devkitPro (devkitA64 + switch-dev + switch-portlibs).
    pause
    exit /b 1
)
cd /d "%~dp0scripts"
set "CHERE_INVOKING=1"
"%MSYS_BASH%" -lc "bash ./build_switch.sh"
echo.
pause
