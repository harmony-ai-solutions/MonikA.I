@echo off
title MonikA.I - Harmony Link Bridge
echo ================================================
echo   MonikA.I - Harmony Link Bridge
echo ================================================
echo.
echo Make sure Harmony Link is running before starting!
echo.
"libs/python.exe" -m harmony_bridge %*
if not exist "libs\python.exe" (
    python -m harmony_bridge %*
)
pause
