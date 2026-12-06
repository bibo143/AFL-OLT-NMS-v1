; Inno Setup script for OLT NMS
; Build with ISCC.exe installer.iss
; Produces OLT-NMS-Setup-1.0.0.exe
; Run from the deploy/ directory; the spec expects ../backend/dist/olt-nms.exe

#define MyAppName "OLT NMS"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Your Company"
#define MyAppURL "https://github.com/your-org/olt-nms"
#define MyAppExeName "olt-nms.exe"

[Setup]
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
OutputBaseFilename=OLT-NMS-Setup-{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=admin
UninstallDisplayIcon={app}\{#MyAppExeName}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Files]
; Resolve source path relative to this ISS file's location so it works
; in both developer machines and CI.
Source: "..\backend\dist\olt-nms.exe"; DestDir: "{app}"; Flags: ignoreversion
; NOTE: If the exe isn't there at build time, ISCC fails. CI runs pyinstaller first.

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{#MyAppName} (Dashboard)"; Filename: "http://localhost:8000"
Name: "{commondesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "taskkill"; Parameters: "/F /IM {#MyAppExeName}"

[FirewallRules]
Name: "{#MyAppName} Web UI"; Port: 8000; Protocol: TCP; Direction: in; Action: allow
