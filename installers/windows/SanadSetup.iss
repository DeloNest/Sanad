; Inno Setup 6 — Sanad Host Windows Installer (Native EXE, Zero Scripts)
#ifndef AppVersion
  #define AppVersion "2.0.2"
#endif

[Setup]
AppId={{8E7B9C1A-4D2F-4F81-9E3A-1D8F6C2B9A01}
AppName=Sanad Host
AppVersion={#AppVersion}
AppPublisher=DeloNest
AppPublisherURL=https://github.com/DeloNest/Sanad
DefaultDirName={localappdata}\SanadHost
DefaultGroupName=Sanad
OutputDir=..\..\release-artifacts
OutputBaseFilename=SanadSetup-v{#AppVersion}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
DisableProgramGroupPage=yes

[Tasks]
Name: "autostart"; Description: "تشغيل Sanad Host تلقائياً مع بدء Windows"; GroupDescription: "خيارات التشغيل:"
Name: "desktopicon"; Description: "إنشاء اختصار على سطح المكتب"; GroupDescription: "الاختصارات:"; Flags: unchecked

[Files]
Source: "dist\SanadHost\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Sanad Host"; Filename: "{app}\SanadHost.exe"
Name: "{group}\إلغاء تثبيت Sanad Host"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Sanad Host"; Filename: "{app}\SanadHost.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "SanadHost"; ValueData: """{app}\SanadHost.exe"""; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\SanadHost.exe"; Description: "تشغيل Sanad Host وفتح معالج الإعداد الآن"; Flags: nowait postinstall skipifsilent
