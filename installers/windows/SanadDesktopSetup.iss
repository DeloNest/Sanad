; Inno Setup 6 — Sanad Desktop Application (Frameless Native Window + Official Icon)
#ifndef AppVersion
  #define AppVersion "2.2.0"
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
UninstallDisplayIcon={app}\sanad.ico
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
DisableProgramGroupPage=yes

[Tasks]
Name: "desktopicon"; Description: "إنشاء اختصار Sanad على سطح المكتب"; GroupDescription: "الاختصارات:"

[Files]
Source: "dist\SanadDesktop\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "sanad.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Sanad"; Filename: "{app}\SanadDesktop.exe"; IconFilename: "{app}\sanad.ico"
Name: "{group}\إلغاء تثبيت Sanad"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Sanad"; Filename: "{app}\SanadDesktop.exe"; IconFilename: "{app}\sanad.ico"; Tasks: desktopicon

[Run]
Filename: "ie4uinit.exe"; Parameters: "-show"; Flags: runhidden nowait; Check: FileExists(ExpandConstant('{sys}\ie4uinit.exe'))
Filename: "{app}\SanadDesktop.exe"; Description: "تشغيل تطبيق Sanad الآن"; Flags: nowait postinstall skipifsilent
