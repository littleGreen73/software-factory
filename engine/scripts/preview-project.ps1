param([Parameter(Mandatory)][string]$HomePath)
$ErrorActionPreference = 'Stop'
$cfg = Import-PowerShellDataFile -LiteralPath (Join-Path $HomePath 'factory.psd1')
$limits = @{}
foreach ($key in 'MaxCallsPerTask', 'MaxCallsPerProject', 'MaxCostUSDPerTask', 'MaxCostUSDPerProject') {
    $value = if ($cfg.ContainsKey($key)) { $cfg[$key] } else { 0 }
    if ($value -isnot [ValueType] -or [double]$value -lt 0 -or [double]::IsNaN([double]$value) -or [double]::IsInfinity([double]$value)) { throw "Limite no valido: $key" }
    $limits[$key] = $value
}
$provider = if ($cfg.Provider) { [string]$cfg.Provider } else { 'claude' }
$roles = @{}
foreach ($role in 'spec_writer', 'builder', 'reviewer', 'assistant', 'vault_prompt') {
    $selected = if ($cfg.Providers -and $cfg.Providers[$role]) { [string]$cfg.Providers[$role] } else { $provider }
    $model = if ($cfg.Models -and $cfg.Models[$role]) { [string]$cfg.Models[$role] } elseif ($cfg.Model) { [string]$cfg.Model } else { 'predeterminado del motor' }
    $roles[$role] = @{ provider = $selected; model = $model }
}
[ordered]@{
    roles = $roles
    fallback = @($cfg.ProviderFallback | Where-Object { $_ } | ForEach-Object { [string]$_ })
    limits = $limits
    autoPR = ($cfg.AutoPR -eq $true)
    autoMergeBajo = ($cfg.AutoMergeBajo -eq $true)
    prRemote = $(if ($cfg.PrRemote) { [string]$cfg.PrRemote } else { 'origin' })
    testCommand = [string]$cfg.TestCmd
    maxRounds = $cfg.MaxRounds
} | ConvertTo-Json -Depth 5 -Compress
