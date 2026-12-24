; SoundPicture – Inno Setup script (Windows installer)
; Built by Keszits_exe.bat after the portable build, or by hand:
;   ISCC.exe /DAppVersion=0.26.1 installer\SoundPicture.iss
; Needs Inno Setup 6 (free): https://jrsoftware.org/isinfo.php

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "SoundPicture"
#define AppExe "SoundPicture.exe"
#define SrcDir "..\Portable\SoundPicture"

[Setup]
AppId={{82470BD1-07D5-406A-A273-EF3FA0822E58}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=The SoundPicture authors
AppComments=HD recorder and editor with the Soundscape workflow. Not affiliated with SSL.
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
LicenseFile=..\LICENSE.txt
OutputDir=..\Kiadas
OutputBaseFilename=SoundPicture-{#AppVersion}-Setup
SetupIconFile=..\soundpicture.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequiredOverridesAllowed=dialog
ChangesAssociations=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "hungarian"; MessagesFile: "compiler:Languages\Hungarian.isl"

[CustomMessages]
english.AssocHkp=Open SoundPicture projects (.hkp) with SoundPicture
hungarian.AssocHkp=A SoundPicture-projektek (.hkp) megnyitása a SoundPicture-rel
english.AssocArr=Open Soundscape arrangements (.arr) with SoundPicture
hungarian.AssocArr=A Soundscape-arrangementek (.arr) megnyitása a SoundPicture-rel
english.Assoc=File types:
hungarian.Assoc=Fájltípusok:

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "assochkp"; Description: "{cm:AssocHkp}"; GroupDescription: "{cm:Assoc}"
Name: "assocarr"; Description: "{cm:AssocArr}"; GroupDescription: "{cm:Assoc}"; Flags: unchecked

[Files]
Source: "{#SrcDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "installed.marker"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autoprograms}\{#AppName} – OLVASSEL (magyar)"; Filename: "{app}\OLVASSEL.txt"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
Root: HKA; Subkey: "Software\Classes\.hkp"; ValueType: string; ValueName: ""; ValueData: "SoundPicture.Project"; Flags: uninsdeletevalue; Tasks: assochkp
Root: HKA; Subkey: "Software\Classes\.hkp\OpenWithProgids"; ValueType: string; ValueName: "SoundPicture.Project"; ValueData: ""; Flags: uninsdeletevalue; Tasks: assochkp
Root: HKA; Subkey: "Software\Classes\SoundPicture.Project"; ValueType: string; ValueName: ""; ValueData: "SoundPicture project"; Flags: uninsdeletekey; Tasks: assochkp
Root: HKA; Subkey: "Software\Classes\SoundPicture.Project\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#AppExe},0"; Tasks: assochkp
Root: HKA; Subkey: "Software\Classes\SoundPicture.Project\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: assochkp
Root: HKA; Subkey: "Software\Classes\.arr\OpenWithProgids"; ValueType: string; ValueName: "SoundPicture.Arrangement"; ValueData: ""; Flags: uninsdeletevalue; Tasks: assocarr
Root: HKA; Subkey: "Software\Classes\SoundPicture.Arrangement"; ValueType: string; ValueName: ""; ValueData: "Soundscape arrangement"; Flags: uninsdeletekey; Tasks: assocarr
Root: HKA; Subkey: "Software\Classes\SoundPicture.Arrangement\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#AppExe},0"; Tasks: assocarr
Root: HKA; Subkey: "Software\Classes\SoundPicture.Arrangement\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: assocarr

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
