; Installateur Windows de CRASKINE (Inno Setup 6).
;
;   iscc /DVersion=2.0.0 packaging\craskine.iss
;
; À lancer après PyInstaller : l'installateur emballe le dossier dist\CRASKINE,
; crée les raccourcis et associe les fichiers .craskine à l'application.

#ifndef Version
  #define Version "2.0.0"
#endif

[Setup]
AppId={{6F1D2C0E-7A54-4B6F-9E0B-51CA5A1F2D10}
AppName=CRASKINE
AppVersion={#Version}
AppPublisher=CRASKINE
DefaultDirName={autopf}\CRASKINE
DefaultGroupName=CRASKINE
DisableProgramGroupPage=yes
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=CRASKINE-{#Version}-setup
SetupIconFile=..\resources\icons\craskine.ico
UninstallDisplayIcon={app}\CRASKINE.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
ChangesAssociations=yes

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\CRASKINE\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\CRASKINE"; Filename: "{app}\CRASKINE.exe"
Name: "{autodesktop}\CRASKINE"; Filename: "{app}\CRASKINE.exe"; Tasks: desktopicon

[Registry]
Root: HKA; Subkey: "Software\Classes\.craskine"; ValueType: string; ValueData: "CRASKINE.Projet"; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\CRASKINE.Projet"; ValueType: string; ValueData: "Projet CRASKINE"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\CRASKINE.Projet\DefaultIcon"; ValueType: string; ValueData: "{app}\CRASKINE.exe,0"
Root: HKA; Subkey: "Software\Classes\CRASKINE.Projet\shell\open\command"; ValueType: string; ValueData: """{app}\CRASKINE.exe"" ""%1"""

[Run]
Filename: "{app}\CRASKINE.exe"; Description: "{cm:LaunchProgram,CRASKINE}"; Flags: nowait postinstall skipifsilent
