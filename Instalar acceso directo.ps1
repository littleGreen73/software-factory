$ErrorActionPreference = 'Stop'
$launcher = Join-Path $PSScriptRoot 'engine\scripts\open-dashboard.ps1'
if (-not (Get-Command node -ErrorAction SilentlyContinue)) { throw 'Instala Node.js 24 o posterior antes de crear el acceso directo.' }
$folder = [Environment]::GetFolderPath('Programs')
$file = Join-Path $folder 'Software Factory local.lnk'
if (Test-Path $file) { throw "Ya existe $file. No se sobrescribe; elimina ese acceso directo si quieres sustituirlo." }
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($file)
$shortcut.TargetPath = Join-Path $PSHOME 'powershell.exe'
$shortcut.Arguments = "-NoProfile -File `"$launcher`""
$shortcut.WorkingDirectory = $PSScriptRoot
$shortcut.Description = 'Software Factory local (requiere Node.js 24+)'
$shortcut.Save()
Write-Host "Acceso directo creado: $file"
Write-Host 'No se ha instalado IA, cambiado Git ni movido proyectos. No muevas esta carpeta sin volver a crear el acceso directo.'
Write-Host 'Para desinstalar el acceso, borralo del menu Inicio. Los proyectos permanecen intactos.'
