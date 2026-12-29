@echo off
cd /d "%~dp0"
py -m pip install -r requirements-build.txt
py build.py
