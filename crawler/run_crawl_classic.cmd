@echo off
rem Classic crawler (crawl_product_pages.py): rate limit + bounded concurrency + budget window.
rem Usage: crawler\run_crawl_classic.cmd [ --limit N ] [ --delay SEC ] [ --dry-run ]
setlocal
"%~dp0..\.venv\Scripts\python.exe" "%~dp0crawl_product_pages.py" %*
exit /b %ERRORLEVEL%
