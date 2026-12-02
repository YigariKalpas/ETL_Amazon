@echo off
rem Resume product-page crawling at the measured optimum (10s/request, 120 per wave).
rem Pending-only: already-success / not_found pages are skipped by the crawler.
rem Stop: create data\crawler\STOP   or press Ctrl+C
setlocal
set "ROOT=%~dp0.."
"%ROOT%\.venv\Scripts\python.exe" -u "%ROOT%\crawler\forever_loop.py" --target-success 10000 --child-max-hours 8 --delay 10 --sample-per-wave 40 %*
exit /b %ERRORLEVEL%
