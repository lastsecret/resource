@echo off
cd /d "%~dp0"
python -m PyInstaller --clean --onefile --name Logscope --add-data "static;static" --collect-submodules uvicorn main.py
