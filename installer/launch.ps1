$ErrorActionPreference = "Stop"
$InstallDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$PythonExe = Join-Path $InstallDir ".venv\Scripts\python.exe"
$Launcher = Join-Path $InstallDir "launcher.py"

if (-not (Test-Path $PythonExe)) {
    Add-Type -AssemblyName PresentationFramework
    [System.Windows.MessageBox]::Show("JamesAI setup is incomplete. Run Setup again.", "JamesAI") | Out-Null
    exit 1
}

Start-Process -FilePath $PythonExe -ArgumentList @($Launcher) -WorkingDirectory $InstallDir -WindowStyle Hidden
