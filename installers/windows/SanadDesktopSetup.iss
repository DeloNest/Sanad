; Inno Setup 6 — Sanad Desktop Application (Native Window, No Browser Needed)
#ifndef AppVersion
  #define AppVersion "2.1.0"
#endif

[Setup]
AppId={{4C1D9A2F-7E31-4B89-8A12-9F5E0C7D3B22}
AppName=Sanad Desktop
AppVersion={#AppVersion}
AppPublisher=DeloNest
AppPublisherURL=https://github.com/DeloNest/Sanad
DefaultDirName={localappdata}\SanadDesktop
DefaultGroupName=Sanad
OutputDir=..\..\release-artifacts
OutputBaseFilename=SanadDesktopSetup-v{#AppVersion}
SetupIconFile=sanad.ico
UninstallDisplayIcon={app}\SanadDesktop.exe
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
DisableProgramGroupPage=yes

[Tasks]
Name: "desktopicon"; Description: "إنشاء اختصار Sanad على سطح المكتب"; GroupDescription: "الاختصارات:"

[Files]
Source: "dist\SanadDesktop\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Sanad"; Filename: "{app}\SanadDesktop.exe"
Name: "{group}\إلغاء تثبيت Sanad"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Sanad"; Filename: "{app}\SanadDesktop.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\SanadDesktop.exe"; Description: "تشغيل تطبيق Sanad الآن"; Flags: nowait postinstall skipifsilent
