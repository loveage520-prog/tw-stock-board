@echo off
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
python -c "import pandas,yaml,requests,yfinance,lxml,html5lib" 2>nul || python -m pip install --user -q pandas pyyaml requests yfinance lxml html5lib
python -m guru.data.tw_fetch
python -m guru.run_all TW
python -m guru.data.tw_enrich
python -m guru.data.us_fetch
python -m guru.run_all
python -m guru.standalone
echo.
echo Done.
pause
