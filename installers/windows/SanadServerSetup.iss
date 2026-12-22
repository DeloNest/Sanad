; Inno Setup 6 — Sanad Server (Windows Background Host + Web UI + Official Icon)
#ifndef AppVersion
  #define AppVersion "2.2.0"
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
UninstallDisplayIcon={app}\sanad.ico
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
DisableProgramGroupPage=yes

[Tasks]
Name: "autostart"; Description: "تشغيل Sanad Server تلقائياً مع بدء Windows"; GroupDescription: "خيارات التشغيل:"

[Files]
Source: "dist\SanadServer\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "sanad.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Sanad Server"; Filename: "{app}\SanadServer.exe"; IconFilename: "{app}\sanad.ico"
Name: "{group}\إلغاء تثبيت Sanad Server"; Filename: "{uninstallexe}"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "SanadServer"; ValueData: """{app}\SanadServer.exe"""; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "ie4uinit.exe"; Parameters: "-show"; Flags: runhidden nowait; Check: FileExists(ExpandConstant('{sys}\ie4uinit.exe'))
Filename: "{app}\SanadServer.exe"; Description: "تشغيل Sanad Server وفتح معالج الإعداد في المتصفح"; Flags: nowait postinstall skipifsilent
