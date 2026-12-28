@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
py -3 -I -S -c "import sys;sys.exit(sys.version_info<(3,10))" >nul 2>&1
if not errorlevel 1 (
    py -3 -E -s -S -X utf8 -m margin_sentinel.cli workbench %*
    goto finish
)
python -I -S -c "import sys;sys.exit(sys.version_info<(3,10))" >nul 2>&1
if not errorlevel 1 (
    python -E -s -S -X utf8 -m margin_sentinel.cli workbench %*
    goto finish
)
echo MarginSentinel requires Python 3.10 or newer. See README.md.
popd
pause
exit /b 1
:finish
set "ms_exit=%errorlevel%"
popd
if not "%ms_exit%"=="0" pause
exit /b %ms_exit%
