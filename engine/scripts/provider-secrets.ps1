function Unprotect-ProviderValue($Value) {
    if ($Value -is [string]) { return $Value }
    if (-not $Value -or $Value.protection -ne 'dpapi-current-user-v1' -or -not ($Value.data -is [string])) {
        throw 'Formato de credencial no compatible; vuelve a guardar el proveedor desde Configuracion'
    }
    Add-Type -AssemblyName System.Security
    try {
        $bytes = [Security.Cryptography.ProtectedData]::Unprotect(
            [Convert]::FromBase64String($Value.data), $null, [Security.Cryptography.DataProtectionScope]::CurrentUser)
        try { return [Text.Encoding]::UTF8.GetString($bytes) }
        finally { [Array]::Clear($bytes, 0, $bytes.Length) }
    } catch { throw 'No se pudo descifrar la credencial con este usuario de Windows. Vuelve a introducirla; no se ha invocado al proveedor.' }
}
