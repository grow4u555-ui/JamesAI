; JamesAI Windows installer (Inno Setup 6)
#define AppName "JamesAI"
#define AppVersion "0.1.0"
#define AppPublisher "JamesAI Project"

[Setup]
AppId={{9E3A8F61-2D6A-4A11-9B20-6D6A1F2A8C31}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\Programs\JamesAI
DefaultGroupName=JamesAI
OutputDir=..\dist
OutputBaseFilename=JamesAI-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64
UninstallDisplayIcon={app}\ui\index.html
SetupLogging=yes

[Tasks]
Name: "installollama"; Description: "Install Ollama local AI engine (model downloads are separate)"; GroupDescription: "Optional components:"; Flags: checkedonce
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "..\ui\*"; DestDir: "{app}\ui"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\sandbox\*"; DestDir: "{app}\sandbox"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\launcher.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "setup.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "launch.ps1"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\JamesAI"; Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\launch.ps1"""; WorkingDir: "{app}"
Name: "{autodesktop}\JamesAI"; Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\launch.ps1"""; WorkingDir: "{app}"; Tasks: desktopicon

[Registry]
; Register a per-user protocol so the Pages dashboard can securely hand off to the installed Windows app.
Root: HKCU; Subkey: "Software\Classes\jamesai"; ValueType: string; ValueName: ""; ValueData: "URL:JamesAI Protocol"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\jamesai"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\jamesai\shell\open\command"; ValueType: string; ValueName: ""; ValueData: "powershell.exe -NoProfile -ExecutionPolicy Bypass -File ""{app}\launch.ps1"" ""%1"""

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\setup.ps1"" {code:GetOllamaSwitch}"; StatusMsg: "Installing Python and JamesAI dependencies..."; Flags: waituntilterminated runascurrentuser

[Code]
function GetOllamaSwitch(Param: String): String;
begin
  if WizardIsTaskSelected('installollama') then
    Result := '-InstallOllama'
  else
    Result := '';
end;
