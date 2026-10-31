function Get-RecentChatMessages([string]$Path, [int]$Limit = 13) {
    if ($Limit -lt 1 -or $Limit -gt 100) { throw 'Limite de mensajes no valido' }
    $messages = New-Object 'System.Collections.Generic.List[object]'
    $utf8 = New-Object System.Text.UTF8Encoding($false, $true)
    $maxLine = 4 * 1024 * 1024
    $parse = {
        param([byte[]]$Buffer, [int]$Start, [int]$Length)
        if ($Length -gt $maxLine) { throw 'Una linea del historial supera 4 MiB' }
        try {
            $text = $utf8.GetString($Buffer, $Start, $Length).TrimStart([char]0xFEFF).Trim()
            if (-not $text) { return }
            $record = $text | ConvertFrom-Json
            if (-not $record -or $record -is [array] -or $record -isnot [pscustomobject]) { throw 'Registro no valido' }
        } catch { throw 'Historial incompleto o danado en el contexto reciente; recupera su fuente antes de continuar' }
        if ($record.rol -in 'usuario', 'asistente') { return $record }
    }
    $stream = [IO.File]::Open($Path, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::ReadWrite)
    try {
        $position = $stream.Length
        $pending = [byte[]]@()
        while ($position -gt 0 -and $messages.Count -lt $Limit) {
            $take = [int][Math]::Min(65536, $position)
            $position -= $take
            $bytes = New-Object byte[] ($take + $pending.Length)
            $null = $stream.Seek($position, [IO.SeekOrigin]::Begin)
            $read = 0
            while ($read -lt $take) {
                $n = $stream.Read($bytes, $read, $take - $read)
                if (-not $n) { throw 'El historial cambio mientras se leia el contexto' }
                $read += $n
            }
            [Array]::Copy($pending, 0, $bytes, $take, $pending.Length)
            $end = $bytes.Length
            while ($end -gt 0 -and $messages.Count -lt $Limit) {
                $newline = [Array]::LastIndexOf($bytes, [byte]10, $end - 1, $end)
                if ($newline -lt 0) { break }
                $record = & $parse $bytes ($newline + 1) ($end - $newline - 1)
                if ($record) { $messages.Add($record) }
                $end = $newline
            }
            if ($end -gt $maxLine) { throw 'Una linea pendiente del historial supera 4 MiB' }
            $pending = New-Object byte[] $end
            [Array]::Copy($bytes, 0, $pending, 0, $end)
        }
        if ($position -eq 0 -and $pending.Length -and $messages.Count -lt $Limit) {
            $record = & $parse $pending 0 $pending.Length
            if ($record) { $messages.Add($record) }
        }
        $items = $messages.ToArray()
        [Array]::Reverse($items)
        return $items
    } finally { $stream.Dispose() }
}
