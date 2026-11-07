@echo off
rem Launch the ETL scheduler in a persistent console window.
rem Keep this file ASCII-only (cmd.exe parses .cmd with the OEM code page).
setlocal
for %%I in ("%~dp0..") do set "PROJECT_ROOT=%%~fI"
cd /d "%PROJECT_ROOT%"
echo [scheduler] interval=4h  project=%PROJECT_ROOT%
"%PROJECT_ROOT%\.venv\Scripts\python.exe" -u crawler\pipeline_scheduler.py --interval-hours 4
