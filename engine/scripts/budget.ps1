# Persistent reservations count every provider invocation, including retries and fallback.
function ConvertTo-BudgetMap($Value) {
    if ($Value -is [System.Management.Automation.PSCustomObject]) {
        $map = @{}
        foreach ($prop in $Value.PSObject.Properties) { $map[$prop.Name] = ConvertTo-BudgetMap $prop.Value }
        return $map
    }
    return $Value
}
function Invoke-BudgetLock($Dir, [scriptblock]$Action) {
    New-Item -ItemType Directory -Force $Dir | Out-Null
    $lock = $null; $until = (Get-Date).AddSeconds(5)
    while (-not $lock) {
        try { $lock = [IO.File]::Open((Join-Path $Dir 'budget.lock'), 'OpenOrCreate', 'ReadWrite', 'None') }
        catch [IO.IOException] {
            if ((Get-Date) -ge $until) { throw 'No se pudo bloquear el presupuesto; no se iniciara una llamada de IA.' }
            Start-Sleep -Milliseconds 50
        }
    }
    try { & $Action } finally { $lock.Dispose() }
}
function Read-Budget($Dir) {
    $file = Join-Path $Dir 'budget.json'
    if (-not (Test-Path $file)) { return @{ version = 1; total = @{ calls = 0; costUSD = 0.0; unknown = 0 }; tasks = @{}; pending = @{} } }
    $value = ConvertTo-BudgetMap (Get-Content $file -Raw -Encoding UTF8 | ConvertFrom-Json)
    if ($value.version -ne 1 -or $value.total -isnot [hashtable] -or $value.tasks -isnot [hashtable] -or $value.pending -isnot [hashtable]) { throw 'Estado del presupuesto no valido. Recupera su copia antes de ejecutar IA.' }
    foreach ($counter in @($value.total) + @($value.tasks.Values)) {
        if ($null -eq $counter.calls -or $counter.calls -lt 0 -or $null -eq $counter.costUSD -or $counter.costUSD -lt 0 -or $null -eq $counter.unknown -or $counter.unknown -lt 0) { throw 'Contadores del presupuesto no validos.' }
    }
    return $value
}
function Write-Budget($Dir, $Value) {
    $file = Join-Path $Dir 'budget.json'; $tmp = "$file.tmp"
    [IO.File]::WriteAllText($tmp, ($Value | ConvertTo-Json -Depth 8 -Compress), [Text.UTF8Encoding]::new($false))
    if (Test-Path $file) { [IO.File]::Replace($tmp, $file, "$file.previous") }
    else { [IO.File]::Move($tmp, $file) }
}
function Get-BudgetLimit($Config, $Name) {
    if (-not $Config.ContainsKey($Name)) { return 0.0 }
    $n = 0.0
    if (-not [double]::TryParse([string]$Config[$Name], [Globalization.NumberStyles]::Float, [Globalization.CultureInfo]::InvariantCulture, [ref]$n) -or [double]::IsNaN($n) -or [double]::IsInfinity($n) -or $n -lt 0) { throw "Limite no valido: $Name" }
    if ($Name -like '*Calls*' -and [math]::Floor($n) -ne $n) { throw "El limite $Name debe ser entero." }
    return $n
}
function Reserve-AgentBudget($Dir, $Config, [string]$Task) {
    $projectCalls = Get-BudgetLimit $Config 'MaxCallsPerProject'
    $taskCalls = Get-BudgetLimit $Config 'MaxCallsPerTask'
    $projectCost = Get-BudgetLimit $Config 'MaxCostUSDPerProject'
    $taskCost = Get-BudgetLimit $Config 'MaxCostUSDPerTask'
    Invoke-BudgetLock $Dir {
        $value = Read-Budget $Dir
        if ($Task -and -not $value.tasks.ContainsKey($Task)) { $value.tasks[$Task] = @{ calls = 0; costUSD = 0.0; unknown = 0 } }
        $checks = @(@{ counter = $value.total; calls = $projectCalls; cost = $projectCost })
        if ($Task) { $checks += @{ counter = $value.tasks[$Task]; calls = $taskCalls; cost = $taskCost } }
        foreach ($check in $checks) {
            if ($check.calls -gt 0 -and $check.counter.calls -ge $check.calls) { throw 'Presupuesto: limite de llamadas alcanzado; no se inicia otra llamada.' }
            if ($check.cost -gt 0 -and ($check.counter.unknown -gt 0 -or $check.counter.costUSD -ge $check.cost)) { throw 'Presupuesto: coste alcanzado o desconocido; no se inicia otra llamada.' }
        }
        $id = [guid]::NewGuid().ToString('N')
        $value.pending[$id] = $Task
        $value.total.calls++; $value.total.unknown++
        if ($Task) { $value.tasks[$Task].calls++; $value.tasks[$Task].unknown++ }
        Write-Budget $Dir $value
        return $id
    }
}
function Complete-AgentBudget($Dir, [string]$Reservation, $Cost) {
    Invoke-BudgetLock $Dir {
        $value = Read-Budget $Dir
        if (-not $value.pending.ContainsKey($Reservation)) { throw 'Reserva de presupuesto inexistente o ya completada.' }
        $task = $value.pending[$Reservation]
        if ($null -ne $Cost) {
            $amount = [double]$Cost
            if ($amount -lt 0 -or [double]::IsNaN($amount) -or [double]::IsInfinity($amount)) { throw 'Coste de proveedor no valido.' }
            $value.total.costUSD += $amount; $value.total.unknown--
            if ($task) { $value.tasks[$task].costUSD += $amount; $value.tasks[$task].unknown-- }
        }
        $value.pending.Remove($Reservation)
        Write-Budget $Dir $value
    }
}
