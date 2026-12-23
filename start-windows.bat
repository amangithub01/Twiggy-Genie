@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe py -3.12 -m venv .venv
if errorlevel 1 goto error
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto error
if not exist web\dist\index.html (
  pushd web
  call npm ci && call npm run build
  popd
)
if not exist web\dist\index.html goto error
echo Open http://127.0.0.1:8000 once startup completes
.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
exit /b
:error
echo Check Python 3.12 and dependencies above.
pause
