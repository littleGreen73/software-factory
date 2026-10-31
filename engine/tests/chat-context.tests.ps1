param([string]$TempRoot = $env:TEMP)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'helpers.ps1')
. (Join-Path (Split-Path $PSScriptRoot) 'scripts\chat-context.ps1')
$dir = Join-Path $TempRoot ("factory-chat-context-" + [guid]::NewGuid().ToString('N'))
$null = New-Item -ItemType Directory -Path $dir
$file = Join-Path $dir 'history.jsonl'
$utf8 = New-Object System.Text.UTF8Encoding($true)
try {
    $lines = @()
    for ($i = 0; $i -lt 1000; $i++) {
        $lines += (@{ rol = $(if ($i % 2) { 'asistente' } else { 'usuario' }); texto = "mensaje-$i" } | ConvertTo-Json -Compress)
        $lines += '{"rol":"aplicado","msg":0,"i":0}'
    }
    [IO.File]::WriteAllText($file, ($lines -join "`r`n") + "`r`n", $utf8)
    $r = @(Get-RecentChatMessages $file)
    Check 'solo los ultimos 13 mensajes y en orden original' ($r.Count -eq 13 -and $r[0].texto -eq 'mensaje-987' -and $r[-1].texto -eq 'mensaje-999')
    [IO.File]::WriteAllText($file, '{"rol":"usuario","texto":"primero"}', $utf8)
    $r = @(Get-RecentChatMessages $file)
    Check 'BOM y registro final completo sin salto de linea' ($r.Count -eq 1 -and $r[0].texto -eq 'primero')
    [IO.File]::WriteAllText($file, '{"rol":"usuario","texto":"', $utf8)
    $bad = $false
    try { Get-RecentChatMessages $file | Out-Null } catch { $bad = $_.Exception.Message -match 'incompleto|danado' }
    Check 'registro parcial produce error, no se descarta' $bad
    [IO.File]::WriteAllText($file, ('{"rol":"asistente","texto":"' + ('x' * 70000) + '"}' + "`n" + '{"rol":"usuario","texto":"ultimo"}'), $utf8)
    $r = @(Get-RecentChatMessages $file)
    Check 'linea entre bloques de 64 KiB preserva texto completo' ($r.Count -eq 2 -and $r[0].texto.Length -eq 70000 -and $r[1].texto -eq 'ultimo')
} finally { Remove-Item -LiteralPath $dir -Recurse -Force }
if ($fail) { exit 1 } else { Write-Host 'Todo OK' }
