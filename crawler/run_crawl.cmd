@echo off
rem Default crawler entry: middleware (crawl_middleware.py, single-thread, fixed pacing).
rem Usage: crawler\run_crawl.cmd [ --limit N ] [ --delay SEC ] [ --source FILE ]
rem Classic engine: crawler\run_crawl_classic.cmd
setlocal
"%~dp0..\.venv\Scripts\python.exe" "%~dp0crawl_middleware.py" %*
exit /b %ERRORLEVEL%
