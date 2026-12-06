@echo off
setlocal
cd /d "%~dp0Code"
if not exist ".venv\Scripts\python.exe" (
    echo Creating the local Python environment...
    py -3 -m venv .venv
    if errorlevel 1 goto failed
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -c "import flask, webview, google.genai, imageio_ffmpeg, storage, docx" >nul 2>&1
if errorlevel 1 (
    echo Installing or updating required packages...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -c "import latex2mathml, mathml2omml" >nul 2>&1
if errorlevel 1 (
    echo Installing formula support ^(optional^)...
    ".venv\Scripts\python.exe" -m pip install -r requirements-math.txt
    if errorlevel 1 echo Formula support was not installed; formulas will export as plain text.
)
if /I "%~1"=="--setup-only" exit /b 0
start "" ".venv\Scripts\pythonw.exe" desktop.py
exit /b 0
:failed
powershell -NoProfile -Command "Add-Type -AssemblyName PresentationFramework; [System.Windows.MessageBox]::Show('OM Class Recs to Notes could not start. Check Python 3.10+ and Microsoft Edge WebView2 Runtime.','OM Class Recs to Notes','OK','Error') | Out-Null"
exit /b 1
