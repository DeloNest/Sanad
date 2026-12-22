; Inno Setup 6 — Sanad Server (Windows Background Host + Web UI)
#ifndef AppVersion
  #define AppVersion "2.1.0"
#endif

[Setup]
AppId={{8E7B9C1A-4D2F-4F81-9E3A-1D8F6C2B9A01}
AppName=Sanad Server
AppVersion={#AppVersion}
AppPublisher=DeloNest
AppPublisherURL=https://github.com/DeloNest/Sanad
DefaultDirName={localappdata}\SanadServer
DefaultGroupName=Sanad Server
OutputDir=..\..\release-artifacts
OutputBaseFilename=SanadServerSetup-v{#AppVersion}
SetupIconFile=sanad.ico
UninstallDisplayIcon={app}\SanadServer.exe
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
DisableProgramGroupPage=yes

[Tasks]
Name: "autostart"; Description: "تشغيل Sanad Server تلقائياً مع بدء Windows"; GroupDescription: "خيارات التشغيل:"

[Files]
Source: "dist\SanadServer\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Sanad Server"; Filename: "{app}\SanadServer.exe"
Name: "{group}\إلغاء تثبيت Sanad Server"; Filename: "{uninstallexe}"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "SanadServer"; ValueData: """{app}\SanadServer.exe"""; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\SanadServer.exe"; Description: "تشغيل Sanad Server وفتح معالج الإعداد في المتصفح"; Flags: nowait postinstall skipifsilent
