@echo off
cd /d "%~dp0"
for %%f in (guru_data\*.html) do start "" "%%f"
