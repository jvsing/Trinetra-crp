# Start everything for local use, each in its own window:
#   FastAPI backend   http://127.0.0.1:8000/docs
#   Streamlit app     http://localhost:8501
#   Websites          http://localhost:5173/advanced_frontend/  (3D scroll story)
#                     http://localhost:5173/                    (classic dashboard)
#
# Run from the project folder:
#   powershell -ExecutionPolicy Bypass -File .\run_all.ps1

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = Join-Path $root ".venv\Scripts\python.exe"

if (-not (Test-Path $py)) {
    Write-Host "No virtual environment found at .venv. Create it first:" -ForegroundColor Yellow
    Write-Host "  python -m venv .venv"
    Write-Host "  .\.venv\Scripts\python.exe -m pip install -e "".[dev]"""
    exit 1
}

if (-not (Test-Path (Join-Path $root "frontend\advanced_frontend\frames\manifest.json"))) {
    Write-Host "Story frames missing - extracting them from the shot clips (about 2 minutes)..." -ForegroundColor Cyan
    & $py (Join-Path $root "scripts\build_story_frames.py")
}

function Start-Service-Window($title, $command) {
    Start-Process powershell -WorkingDirectory $root -ArgumentList @(
        "-NoExit", "-Command", "`$Host.UI.RawUI.WindowTitle = '$title'; $command"
    )
}

Start-Service-Window "Trinetra API :8000"  "& '$py' -m uvicorn app.main:app --reload --port 8000 --app-dir backend"
Start-Service-Window "Trinetra App :8501"  "& '$py' -m streamlit run streamlit_app.py --server.port 8501 --server.headless true"
Start-Service-Window "Trinetra Web :5173"  "& '$py' -m http.server 5173 --bind 127.0.0.1 --directory frontend"

Write-Host "Starting... the browser opens in a few seconds. Close the three windows to stop." -ForegroundColor Green
Start-Sleep -Seconds 4
Start-Process "http://localhost:5173/advanced_frontend/"
