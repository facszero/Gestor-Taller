; Inno Setup 6/7: instalador de GESTOR para CLS Motores.
; Lo compila construir.ps1 (que le pasa /DVersion=... y /DPgInstalador=...).
#ifndef Version
  #define Version "1.0.2"
#endif
#ifndef PgInstalador
  #error Falta /DPgInstalador=ruta\postgresql-18.x-windows-x64.exe
#endif

[Setup]
AppId={{6E1F2B7C-4C1D-4B57-9E2A-6C1A0D5B3F21}
AppName=GESTOR CLS Motores
AppVersion={#Version}
AppPublisher=CLS Motores - Alta Performance
DefaultDirName={autopf}\GESTOR
DefaultGroupName=GESTOR
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=salida
OutputBaseFilename=GESTOR-Instalador-{#Version}
SetupIconFile=..\app\recursos\gestor.ico
UninstallDisplayIcon={app}\GESTOR.exe
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
CloseApplications=yes

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "escritorio"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"

[Files]
Source: "build\dist\GESTOR\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "datos\catalogos.dump"; DestDir: "{app}\datos"; Flags: ignoreversion
Source: "{#PgInstalador}"; DestDir: "{tmp}"; DestName: "postgresql-windows-x64.exe"; Flags: deleteafterinstall
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Dirs]
; config.ini, pgpass.conf y las copias quedan aquí (no se borran al desinstalar)
Name: "{commonappdata}\GESTOR"; Flags: uninsneveruninstall

[Icons]
Name: "{group}\GESTOR"; Filename: "{app}\GESTOR.exe"
Name: "{group}\Configurar GESTOR"; Filename: "{app}\Configurar.exe"
Name: "{group}\Copia de seguridad ahora"; Filename: "{app}\CopiaSeguridad.exe"; Parameters: "--carpeta ""{commonappdata}\GESTOR\copias"""
Name: "{group}\Desinstalar GESTOR"; Filename: "{uninstallexe}"
Name: "{autodesktop}\GESTOR"; Filename: "{app}\GESTOR.exe"; Tasks: escritorio

[Run]
; El configurador instala PostgreSQL si falta (servidor), crea la base y pide la clave de SUPERVISOR.
; Al actualizar (ya hay config.ini) no se vuelve a configurar: la base y la conexión quedan como estaban.
; Para reconfigurar igual: menú Inicio > GESTOR > Configurar GESTOR.
Filename: "{app}\Configurar.exe"; Parameters: "--instalador-pg ""{tmp}\postgresql-windows-x64.exe"""; StatusMsg: "Configurando GESTOR..."; Flags: waituntilterminated; Check: FaltaConfigurar
Filename: "{app}\GESTOR.exe"; Description: "Abrir GESTOR"; Flags: postinstall nowait skipifsilent runasoriginaluser

[UninstallRun]
Filename: "schtasks"; Parameters: "/Delete /TN ""GESTOR copia de seguridad"" /F"; Flags: runhidden; RunOnceId: "BorrarTareaCopia"

[Code]
function FaltaConfigurar: Boolean;
begin
  Result := not FileExists(ExpandConstant('{commonappdata}\GESTOR\config.ini'));
end;

[Messages]
es.FinishedLabel=GESTOR quedó instalado. La base de datos (PostgreSQL) y las copias de seguridad no se borran al desinstalar.
