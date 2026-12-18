# Construye instalador\salida\GESTOR-Instalador-<version>.exe en un solo paso (en una PC con Windows 10/11 x64).
#   Doble clic en construir.bat, o:  powershell -ExecutionPolicy Bypass -File instalador\construir.ps1
# Si faltan Python o Inno Setup los instala con winget. Descarga el instalador oficial de PostgreSQL
# (EnterpriseDB) una sola vez y lo guarda en instalador\descargas.
param(
    [string]$Version = "",   # por defecto, la de app\version.py
    [string]$PgVersion = "18"   # versión mayor; se busca la última menor publicada
)
$ErrorActionPreference = "Stop"
$Aqui = Split-Path -Parent $MyInvocation.MyCommand.Path
$Raiz = Split-Path -Parent $Aqui
Set-Location $Aqui
if (-not $Version) {
    $Version = (Select-String -Path "$Raiz\app\version.py" -Pattern 'VERSION = "([^"]+)"').Matches[0].Groups[1].Value
}
Write-Host "GESTOR versión $Version" -ForegroundColor Cyan

function Paso($t) { Write-Host "`n== $t" -ForegroundColor Cyan }

function Buscar-Python {
    # Devuelve @{Exe=...; Args=@(...)} para correr un Python 3.11 o más nuevo, o $null.
    foreach ($c in @(@{Exe = "py"; Args = @("-3.13")}, @{Exe = "py"; Args = @("-3.12")}, @{Exe = "python"; Args = @()})) {
        try {
            $v = & $c.Exe @($c.Args) -c "import sys; print(sys.version_info >= (3, 11))" 2>$null
            if ($v -eq "True") { return $c }
        } catch {}
    }
    return $null
}

Paso "Python"
$py = Buscar-Python
if (-not $py) {
    winget install --id Python.Python.3.12 -e --accept-source-agreements --accept-package-agreements
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
    $py = Buscar-Python
    if (-not $py) { throw "No se pudo instalar Python. Instálelo desde python.org y vuelva a correr esto." }
}

Paso "Inno Setup"
function Buscar-ISCC {
    $c = @("${env:ProgramFiles(x86)}\Inno Setup 7\ISCC.exe", "$env:ProgramFiles\Inno Setup 7\ISCC.exe",
           "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
           "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 7\ISCC.exe")
    return $c | Where-Object { Test-Path $_ } | Select-Object -First 1
}
$iscc = Buscar-ISCC
if (-not $iscc) {
    winget install --id JRSoftware.InnoSetup -e --accept-source-agreements --accept-package-agreements
    $iscc = Buscar-ISCC
    if (-not $iscc) { throw "No se pudo instalar Inno Setup. Instálelo desde jrsoftware.org y vuelva a correr esto." }
}

Paso "Entorno de Python (build\venv)"
$venv = Join-Path $Aqui "build\venv"
if (-not (Test-Path "$venv\Scripts\python.exe")) { & $py.Exe @($py.Args) -m venv $venv }
$vpy = "$venv\Scripts\python.exe"
& $vpy -m pip install --upgrade pip --quiet
& $vpy -m pip install -r "$Raiz\requirements.txt" "pyinstaller>=6.10" --quiet
if ($LASTEXITCODE) { throw "pip falló" }

Paso "Empaquetando el programa (PyInstaller)"
& $vpy -m PyInstaller --noconfirm --clean --distpath build\dist --workpath build\work gestor.spec
if ($LASTEXITCODE) { throw "PyInstaller falló" }

Paso "Instalador de PostgreSQL $PgVersion"
New-Item -ItemType Directory -Force -Path descargas | Out-Null
$pg = Get-ChildItem descargas -Filter "postgresql-$PgVersion.*-windows-x64.exe" | Sort-Object Name -Descending | Select-Object -First 1
if (-not $pg) {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $hallado = $null
    foreach ($menor in 9..0) {
        foreach ($rev in 2, 1) {
            $nombre = "postgresql-$PgVersion.$menor-$rev-windows-x64.exe"
            try {
                Invoke-WebRequest -Uri "https://get.enterprisedb.com/postgresql/$nombre" -Method Head -UseBasicParsing | Out-Null
                $hallado = $nombre; break
            } catch {}
        }
        if ($hallado) { break }
    }
    if (-not $hallado) {
        throw ("No se pudo descargar PostgreSQL. Bájelo a mano de https://www.enterprisedb.com/downloads/postgres-postgresql-downloads " +
               "(Windows x86-64, versión $PgVersion), déjelo en $Aqui\descargas y vuelva a correr esto.")
    }
    Write-Host "Descargando $hallado (unos 350 MB)..."
    $ProgressPreference = "SilentlyContinue"
    Invoke-WebRequest -Uri "https://get.enterprisedb.com/postgresql/$hallado" -OutFile "descargas\$hallado.parcial" -UseBasicParsing
    Move-Item -Force "descargas\$hallado.parcial" "descargas\$hallado"
    $pg = Get-Item "descargas\$hallado"
}
$firma = Get-AuthenticodeSignature $pg.FullName
if ($firma.Status -ne "Valid") { throw "El instalador de PostgreSQL no tiene una firma digital válida: $($pg.FullName)" }
Write-Host "Usando $($pg.Name) (firmado por $($firma.SignerCertificate.Subject))"

Paso "Armando el instalador (Inno Setup)"
& $iscc "/DVersion=$Version" "/DPgInstalador=$($pg.FullName)" gestor.iss
if ($LASTEXITCODE) { throw "Inno Setup falló" }

$salida = Get-ChildItem salida -Filter "GESTOR-Instalador-$Version.exe" | Select-Object -First 1
Write-Host "`nListo: $($salida.FullName)  ($([math]::Round($salida.Length / 1MB)) MB)" -ForegroundColor Green
Write-Host "Copie ese archivo a la PC del taller y ejecútelo (pide permisos de administrador)."
