# Start everything for local use, each in its own window:
#   FastAPI backend   http://127.0.0.1:8000/docs
#   Streamlit app     http://localhost:8501
#   Story site        http://localhost:5173/story/  (3D scroll story)
#
# Run from the project folder:
#   powershell -ExecutionPolicy Bypass -File .\scripts\run_all.ps1

$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$py = Join-Path $root ".venv\Scripts\python.exe"

if (-not (Test-Path $py)) {
    Write-Host "No virtual environment found at .venv. Create it first:" -ForegroundColor Yellow
    Write-Host "  python -m venv .venv"
    Write-Host "  .\.venv\Scripts\python.exe -m pip install -e "".[dev]"""
    exit 1
}

if (-not (Test-Path (Join-Path $root "web\assets\demo_tracks.json"))) {
    Write-Host "Landing-page assets missing - building them from the bundled sample (about 1 minute)..." -ForegroundColor Cyan
    & $py (Join-Path $root "scripts\build_landing_assets.py")
}

# NumPy's OpenBLAS can fail to allocate its per-thread buffers on some laptops ("Memory allocation still
# failed"), which kills the API at import; one thread is plenty here. The windows below inherit this.
$env:OPENBLAS_NUM_THREADS = "1"

function Start-Service-Window($title, $command) {
    Start-Process powershell -WorkingDirectory $root -ArgumentList @(
        "-NoExit", "-Command", "`$Host.UI.RawUI.WindowTitle = '$title'; $command"
    )
}

function Wait-Url($url, $seconds) {
    $deadline = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $deadline) {
        try {
            if ((Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200) { return $true }
        } catch {}
        Start-Sleep -Milliseconds 500
    }
    return $false
}

Start-Service-Window "Trinetra API :8000"  "& '$py' -m uvicorn trinetra.api.main:app --reload --port 8000 --app-dir src"
Start-Service-Window "Trinetra App :8501"  "& '$py' -m streamlit run streamlit_app.py --server.port 8501 --server.headless true"
Start-Service-Window "Trinetra Web :5173"  "& '$py' -m http.server 5173 --bind 127.0.0.1 --directory web"

# Open the landing page only once it and the app behind its buttons answer, so the first click works.
Write-Host "Starting... waiting for the site and the app." -ForegroundColor Green
$web = Wait-Url "http://localhost:5173/story/" 60
$app = Wait-Url "http://localhost:8501" 90
if (-not ($web -and $app)) {
    Write-Host "Not ready yet (site: $web, app: $app) - check the three windows for errors." -ForegroundColor Yellow
}
Start-Process "http://localhost:5173/story/"
Write-Host "Ready. Close the three windows to stop." -ForegroundColor Green
