@echo off
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
where python >nul 2>nul || (echo Python not found. Please install Python 3.10+ and tick "Add to PATH". & pause & exit /b 1)
python -c "import pandas,yaml,requests,yfinance,lxml,html5lib" 2>nul || python -m pip install --user -q pandas pyyaml requests yfinance lxml html5lib
python -m guru.run_all
python -m guru.standalone
pause
