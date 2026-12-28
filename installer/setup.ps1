param([switch]$InstallOllama)
$ErrorActionPreference = "Stop"
$InstallDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$VenvDir = Join-Path $InstallDir ".venv"

function Find-Python311 {
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Python\Python311\python.exe"),
        (Join-Path $env:ProgramFiles "Python311\python.exe")
    )
    foreach ($candidate in $candidates) {
        if (Test-Path $candidate) { return $candidate }
    }
    $py = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($py) {
        $found = & $py.Source -3.11 -c "import sys; print(sys.executable)" 2>$null
        if ($LASTEXITCODE -eq 0 -and (Test-Path $found)) { return $found.Trim() }
    }
    return $null
}

try {
    Write-Host "Checking Python 3.11..." -ForegroundColor Cyan
    $PythonExe = Find-Python311
    if (-not $PythonExe) {
        $winget = Get-Command winget.exe -ErrorAction SilentlyContinue
        if (-not $winget) { throw "Python 3.11 is missing and winget is unavailable. Install Python 3.11 from python.org, then rerun setup." }
        Write-Host "Installing Python 3.11..." -ForegroundColor Cyan
        & $winget.Source install --id Python.Python.3.11 --exact --scope user --silent --accept-package-agreements --accept-source-agreements
        if ($LASTEXITCODE -ne 0) { throw "Python installation failed. Install Python 3.11 manually and rerun setup." }
        $PythonExe = Find-Python311
        if (-not $PythonExe) { throw "Python was installed but could not be located. Restart Windows and rerun setup." }
    }

    Write-Host "Creating JamesAI environment..." -ForegroundColor Cyan
    if (-not (Test-Path $VenvDir)) {
        & $PythonExe -m venv $VenvDir
        if ($LASTEXITCODE -ne 0) { throw "Could not create Python virtual environment." }
    }
    $VenvPython = Join-Path $VenvDir "Scripts\python.exe"

    Write-Host "Updating pip..." -ForegroundColor Cyan
    & $VenvPython -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) { throw "Could not update pip." }

    Write-Host "Installing JamesAI Python dependencies..." -ForegroundColor Cyan
    $Requirements = Join-Path $InstallDir "sandbox\requirements.txt"
    if (-not (Test-Path $Requirements)) { throw "Dependency file is missing: $Requirements" }
    & $VenvPython -m pip install --disable-pip-version-check -r $Requirements
    if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed. Check your internet connection and rerun setup." }

    if ($InstallOllama) {
        Write-Host "Checking Ollama..." -ForegroundColor Cyan
        if (-not (Get-Command ollama.exe -ErrorAction SilentlyContinue)) {
            $winget = Get-Command winget.exe -ErrorAction SilentlyContinue
            if (-not $winget) { throw "Ollama was selected but winget is unavailable. Install Ollama manually from ollama.com." }
            & $winget.Source install --id Ollama.Ollama --exact --silent --accept-package-agreements --accept-source-agreements
            if ($LASTEXITCODE -ne 0) { throw "Ollama installation failed. It can be installed later from ollama.com." }
        }
    }

    Write-Host "JamesAI setup completed successfully." -ForegroundColor Green
    exit 0
}
catch {
    Write-Host "SETUP FAILED: $($_.Exception.Message)" -ForegroundColor Red
    Read-Host "Press Enter to close"
    exit 1
}
