#define MyAppName "OARSAIL PLATINUM 2026"
#define MyAppVersion "71.9.181"
#define MyAppPublisher "Oar & Sail"
#define MyAppExeName "OarSailPro.exe"

[Setup]
AppId={{EEA10D3C-887D-4C19-AF45-14B3D83EBDF3}
AppName={#MyAppName} - المتكاملة
AppVersion=71.9.181
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\OARSAIL PLATINUM 2026
DefaultGroupName=OARSAIL PLATINUM 2026 - المتكاملة
OutputDir=..\release\staging
OutputBaseFilename=OARSAIL_PLATINUM_2026_Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=admin
UninstallDisplayIcon={app}\{#MyAppExeName}
SetupIconFile=..\assets\OARSAIL_PLATINUM_2026_Registration.ico
DisableProgramGroupPage=yes
ShowLanguageDialog=no
; Installer wizard: Next -> install -> Finish, with an optional desktop shortcut task.
CloseApplications=yes
; User data is stored separately under %LOCALAPPDATA%\OarSailPro_CleanStart_2026 and is not part of {app}.
; Uninstall removes program files only; it must never delete the user database or backups.
RestartApplications=no

[Languages]
Name: "arabic"; MessagesFile: "compiler:Languages\Arabic.isl"

[Files]
Source: "..\assets\OARSAIL_PLATINUM_2026_Registration.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\assets\OARSAIL_PLATINUM_2026_Registration.png"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\OarSailPro\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\OARSAIL PLATINUM 2026 - المتكاملة"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\OARSAIL_PLATINUM_2026_Registration.ico"
Name: "{autodesktop}\OARSAIL PLATINUM 2026 - المتكاملة"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\OARSAIL_PLATINUM_2026_Registration.ico"


[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "تشغيل OARSAIL PLATINUM 2026"; Flags: postinstall nowait skipifsilent
