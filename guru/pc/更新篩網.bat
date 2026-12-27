@echo off
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
where python >nul 2>nul || (echo Python not found. Please install Python 3.10+ and tick "Add to PATH". & pause & exit /b 1)
python -c "import pandas,yaml,requests,yfinance,lxml,html5lib" 2>nul || python -m pip install --user -q pandas pyyaml requests yfinance lxml html5lib
echo [1/5] Taiwan data
python -m guru.data.tw_fetch
echo [2/5] Taiwan screen
python -m guru.run_all TW
python -m guru.data.tw_enrich
echo [3/5] US data (first run downloads about 1.3 GB from SEC, 30-60 min)
python -m guru.data.us_fetch || python -m guru.data.us_yahoo
echo [4/5] All screens
python -m guru.run_all
echo [5/5] Web page and health check
python -m guru.standalone
python -m guru.health
echo.
echo Done. Open the result with the other .bat file.
pause
