#ifndef MyAppVersion
  #define MyAppVersion "2.0.0"
#endif
[Setup]
AppId={{5074DAF7-3659-4CEC-B91F-97EF0AC15BC7}
AppName=ZUT Campus
AppVersion={#MyAppVersion}
AppPublisher=hhggij
AppPublisherURL=https://github.com/hhggij/ZUT-Campus
DefaultDirName={localappdata}\Programs\ZUT Campus
DefaultGroupName=ZUT Campus
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=release
OutputBaseFilename=ZUT-Campus-Windows-{#MyAppVersion}-Setup
SetupIconFile=Campus.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
UninstallDisplayIcon={app}\ZUT-Campus.exe
MinVersion=10.0.17763
AppMutex=ZUTCampusInstaller

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "dist\ZUT-Campus\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\ZUT Campus"; Filename: "{app}\ZUT-Campus.exe"
Name: "{autodesktop}\ZUT Campus"; Filename: "{app}\ZUT-Campus.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Run]
Filename: "{app}\ZUT-Campus.exe"; Description: "Open ZUT Campus"; Flags: nowait postinstall skipifsilent

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueName: "ZUTCampus"; Flags: uninsdeletevalue
