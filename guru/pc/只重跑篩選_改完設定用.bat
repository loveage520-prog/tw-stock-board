@echo off
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
python -m guru.run_all
python -m guru.standalone
pause
