; Desktop Pets: the Windows installer (Inno Setup 6.3+).
;
; Packs the PyInstaller folder dist\DesktopPets\ into dist\DesktopPets-Setup.exe.
; Per-user: no admin prompt, installs to %LOCALAPPDATA%\Programs\DesktopPets.
;
;   iscc /DAppVersion=0.1.0 installer\DesktopPets.iss
;
; The release workflow (.github/workflows/release.yml) and build_exe.bat pass AppVersion from src\version.py.
; The in-app updater runs "DesktopPets-Setup.exe /SILENT /SUPPRESSMSGBOXES /NORESTART" after the app quits
; and relies on this installer relaunching the app at the end, silent or not (see [Run]).

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "Desktop Pets"
#define AppExe "DesktopPets.exe"
#define Root AddBackslash(SourcePath) + ".."

[Setup]
; Never change AppId: it is how Windows (and an update) recognises an existing install.
AppId={{095D0448-649F-47BD-BF48-627086823A2E}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=AugustinMORVAL
AppPublisherURL=https://github.com/AugustinMORVAL/Desktop-Pets
AppSupportURL=https://github.com/AugustinMORVAL/Desktop-Pets/issues
AppUpdatesURL=https://github.com/AugustinMORVAL/Desktop-Pets/releases/latest
VersionInfoVersion={#AppVersion}
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\DesktopPets
DisableDirPage=yes
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableReadyPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Close a running copy before replacing its files; the [Run] entry starts the new one, so no restart here.
CloseApplications=yes
RestartApplications=no
ChangesAssociations=yes
SetupIconFile={#Root}\assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
OutputDir={#Root}\dist
OutputBaseFilename=DesktopPets-Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; PyInstaller's support folder: wipe it so files dropped by a newer version don't linger. User data lives elsewhere.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#Root}\dist\DesktopPets\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; double-clicking a .deskpet (pet file) opens it in the app; per-user like the rest, and written by updates too
Root: HKA; Subkey: "Software\Classes\.deskpet"; ValueType: string; ValueName: ""; ValueData: "DesktopPets.PetFile"; Flags: uninsdeletevalue uninsdeletekeyifempty
Root: HKA; Subkey: "Software\Classes\.deskpet\OpenWithProgids"; ValueType: string; ValueName: "DesktopPets.PetFile"; ValueData: ""; Flags: uninsdeletevalue uninsdeletekeyifempty
Root: HKA; Subkey: "Software\Classes\DesktopPets.PetFile"; ValueType: string; ValueName: ""; ValueData: "Desktop Pets pet file"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\DesktopPets.PetFile\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#AppExe},0"
Root: HKA; Subkey: "Software\Classes\DesktopPets.PetFile\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""

[Run]
; postinstall without skipifsilent: a checkbox on the last page, and run anyway under /SILENT and /VERYSILENT.
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  { the app's own "start with Windows" switch writes this value; don't leave it pointing at a deleted .exe }
  if CurUninstallStep = usUninstall then
    RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', 'DesktopPets');
end;
