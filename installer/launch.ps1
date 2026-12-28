$ErrorActionPreference = "Stop"
$InstallDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$PythonExe = Join-Path $InstallDir ".venv\Scripts\python.exe"
$Launcher = Join-Path $InstallDir "launcher.py"
$LogDir = Join-Path $env:LOCALAPPDATA "JamesAI\logs"
$StdoutLog = Join-Path $LogDir "desktop-agent.log"
$StderrLog = Join-Path $LogDir "desktop-agent-error.log"
$AgentUrl = "http://127.0.0.1:8765"
$HealthUrl = "$AgentUrl/api/health"

function Show-JamesAIError([string]$Message) {
    try { Add-Type -AssemblyName PresentationFramework; [System.Windows.MessageBox]::Show($Message, "JamesAI - Startup problem", "OK", "Error") | Out-Null }
    catch { Write-Host $Message -ForegroundColor Red; Read-Host "Press Enter to close" }
}

function Open-JamesAICmd([string]$Command) {
    Start-Process -FilePath $env:ComSpec -WorkingDirectory $InstallDir -ArgumentList @("/k", $Command) | Out-Null
}

try {
    if (-not (Test-Path $PythonExe)) { throw "JamesAI setup is incomplete. Python environment not found at: $PythonExe. Run the installer again and allow setup to finish." }
    if (-not (Test-Path $Launcher)) { throw "JamesAI launcher.py is missing from: $InstallDir. Reinstall JamesAI." }
    New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

    try {
        $health = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 2
        if ($health.ok -and $health.service -eq "JamesAI Desktop API") {
            Open-JamesAICmd "echo JamesAI Desktop Agent is already running at $AgentUrl"
            Start-Process $AgentUrl
            exit 0
        }
    } catch { }

    $q = [char]34
    $command = 'cd /d ' + $q + $InstallDir + $q + ' && ' + $q + $PythonExe + $q + ' ' + $q + $Launcher + $q
    Open-JamesAICmd $command

    $ready = $false
    for ($i = 0; $i -lt 40; $i++) {
        Start-Sleep -Milliseconds 750
        try {
            $health = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 2
            if ($health.ok -and $health.service -eq "JamesAI Desktop API") { $ready = $true; break }
        } catch { }
    }
    if (-not $ready) { throw "JamesAI did not become ready. Check the open CMD window for the startup error. Logs: $LogDir" }
} catch {
    Show-JamesAIError ($_.Exception.Message + " Logs: " + $LogDir)
    exit 1
}
