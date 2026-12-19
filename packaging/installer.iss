#ifndef AppVersion
  #define AppVersion "2.0.0"
#endif

[Setup]
AppId={{8F6D3C5B-4B7A-4F8E-9C1B-2E5A7D3F1C90}
AppName=Auto Brightness
AppVersion={#AppVersion}
AppPublisher=Anjali Shakya & Ayush Bajpai
AppPublisherURL=https://github.com/MrAyushBajpai/auto-brightness-windows
AppSupportURL=https://github.com/MrAyushBajpai/auto-brightness-windows/issues
DefaultDirName={autopf}\AutoBrightness
DefaultGroupName=Auto Brightness
DisableProgramGroupPage=yes
LicenseFile=..\LICENSE
OutputDir=..\dist\installer
OutputBaseFilename=AutoBrightness-v{#AppVersion}-setup
SetupIconFile=..\icon.ico
UninstallDisplayIcon={app}\AutoBrightness.exe
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64compatible
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"; Flags: unchecked

[Files]
Source: "..\dist\AutoBrightness\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Auto Brightness"; Filename: "{app}\AutoBrightness.exe"
Name: "{group}\Uninstall Auto Brightness"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Auto Brightness"; Filename: "{app}\AutoBrightness.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\AutoBrightness.exe"; Description: "Launch Auto Brightness"; Flags: nowait postinstall skipifsilent
