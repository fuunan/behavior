#define AppVersion "1.0.0"
#define AppName "MouseTrack"
#define AppExeName "MouseTrack.exe"

[Setup]
AppId={{F0F8A4A8-6C9B-4A26-A7D7-8F5D5B0A2E31}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\MouseTrack
DefaultGroupName={#AppName}
OutputDir=..\..\dist\installer
OutputBaseFilename=MouseTrack-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
UninstallDisplayIcon={app}\{#AppExeName}
SetupIconFile=assets\mousetrack.ico
WizardStyle=modern
DisableProgramGroupPage=yes
CloseApplications=yes
CloseApplicationsFilter=MouseTrack.exe,QtWebEngineProcess.exe
RestartApplications=no

[Files]
Source: "..\..\dist\MouseTrack\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "assets\mousetrack.ico"; DestDir: "{app}"; Flags: ignoreversion

[InstallDelete]
; Remove obsolete program/DLL files during upgrades. Keep {app}\data and
; {app}\raw so upgrades do not destroy the portable user data.
Type: filesandordirs; Name: "{app}\_internal"
Type: files; Name: "{app}\MouseTrack.exe"

[Icons]
Name: "{autodesktop}\MouseTrack"; Filename: "{app}\{#AppExeName}"; IconFilename: "{app}\{#AppExeName}"; IconIndex: 0
Name: "{group}\MouseTrack"; Filename: "{app}\{#AppExeName}"; IconFilename: "{app}\{#AppExeName}"; IconIndex: 0

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Launch MouseTrack"; Flags: nowait postinstall skipifsilent runasoriginaluser

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ResultCode: Integer;
begin
  { The desktop shell intentionally hides to the tray on close, so Inno's
    normal WM_CLOSE request may leave the executable and Qt child process
    holding files during an upgrade. Stop only these app-specific processes
    immediately before files are replaced; user data is not touched. }
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /T /IM MouseTrack.exe',
    '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /T /IM QtWebEngineProcess.exe',
    '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Result := '';
end;
