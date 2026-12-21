; Inno Setup 6 Script — Sanad v2.0 One-Click Windows Installer (No Docker Required)
[Setup]
AppName=سند — Sanad AI Assistant
AppVersion=2.0.0
DefaultDirName={localappdata}\Sanad
DefaultGroupName=Sanad
OutputBaseFilename=SanadSetup-2.0.0
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=lowest

[Files]
Source: "..\..\server\*"; DestDir: "{app}\server"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: ".venv,__pycache__,*.pyc,data\*"
Source: "..\..\web\dist\*"; DestDir: "{app}\web\dist"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "sanad_tray.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "install.ps1"; DestDir: "{app}"; Flags: ignoreversion

[Run]
Filename: "powershell.exe"; Parameters: "-ExecutionPolicy Bypass -File ""{app}\install.ps1"""; Flags: runhidden waituntilterminated
