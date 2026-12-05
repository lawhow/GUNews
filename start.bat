@echo off
setlocal
set "PYTHON_EXE=C:\Users\lawho\AppData\Local\Programs\Python\Python310\python.exe"
if not exist "%PYTHON_EXE%" set "PYTHON_EXE=python"

echo Starting The Hilltop Dispatch (Georgetown University News)...
start "" "http://127.0.0.1:8765"
"%PYTHON_EXE%" "%~dp0server.py" --port 8765
