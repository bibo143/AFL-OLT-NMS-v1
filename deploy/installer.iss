; Inno Setup script for OLT NMS
; Build with ISCC.exe deploy/installer.iss
; Produces OLT-NMS-Setup-1.0.0.exe

[Setup]
AppName=OLT NMS
AppVersion=1.0.0
AppPublisher=Your Company
AppPublisherURL=https://github.com/your-org/olt-nms
DefaultDirName={autopf}\OLT-NMS
DefaultGroupName=OLT NMS
OutputBaseFilename=OLT-NMS-Setup-1.0.0
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=admin
UninstallDisplayIcon={app}\olt-nms.exe

[Files]
Source: "..\backend\dist\olt-nms.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\OLT NMS"; Filename: "{app}\olt-nms.exe"
Name: "{group}\OLT NMS (Dashboard)"; Filename: "http://localhost:8000"
Name: "{commondesktop}\OLT NMS"; Filename: "{app}\olt-nms.exe"

[Run]
; Auto-launch after install completes
Filename: "{app}\olt-nms.exe"; Description: "Launch OLT NMS"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; Stop the service if it's running
Filename: "taskkill"; Parameters: "/F /IM olt-nms.exe"

[FirewallRules]
; Open inbound port 8000
Name: "OLT NMS Web UI"; Port: 8000; Protocol: TCP; Direction: in; Action: allow
