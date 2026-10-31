$ErrorActionPreference = 'Stop'
$encoding = New-Object Text.UTF8Encoding($false)
[Console]::InputEncoding = $encoding
[Console]::OutputEncoding = $encoding
Add-Type -AssemblyName System.Security
try {
    $values = ConvertFrom-Json -InputObject ([Console]::In.ReadToEnd())
    $protected = @()
    foreach ($value in $values) {
        if ($value -isnot [string] -or -not $value) { throw 'Valor no valido' }
        $bytes = $encoding.GetBytes($value)
        try {
            $encrypted = [Security.Cryptography.ProtectedData]::Protect($bytes, $null, [Security.Cryptography.DataProtectionScope]::CurrentUser)
            $protected += [Convert]::ToBase64String($encrypted)
        } finally { [Array]::Clear($bytes, 0, $bytes.Length) }
    }
    ConvertTo-Json -InputObject $protected -Compress
} catch {
    [Console]::Error.WriteLine('No se pudieron proteger las credenciales con Windows DPAPI. No se han guardado cambios.')
    exit 1
}
