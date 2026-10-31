param([string]$TempRoot = $env:TEMP)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'helpers.ps1')
. (Join-Path (Split-Path $PSScriptRoot) 'scripts\budget.ps1')
$dir = Join-Path $TempRoot ("factory-budget-test-" + [guid]::NewGuid().ToString('N'))
try {
    $cfg = @{ MaxCallsPerTask = 2; MaxCallsPerProject = 3 }
    $id = Reserve-AgentBudget $dir $cfg 'T-1'
    Complete-AgentBudget $dir $id 0.1
    $id = Reserve-AgentBudget $dir $cfg 'T-1'
    Complete-AgentBudget $dir $id $null
    $err = $null; try { Reserve-AgentBudget $dir $cfg 'T-1' | Out-Null } catch { $err = $_.Exception.Message }
    Check 'reintentos cuentan y el limite persiste' ($err -match 'limite de llamadas')
    $id = Reserve-AgentBudget $dir $cfg ''
    Complete-AgentBudget $dir $id $null
    $err = $null; try { Reserve-AgentBudget $dir $cfg 'T-2' | Out-Null } catch { $err = $_.Exception.Message }
    Check 'chat y prompts cuentan contra el limite de proyecto' ($err -match 'limite de llamadas')
    $err = $null; try { Reserve-AgentBudget $dir @{MaxCostUSDPerProject = 10} '' | Out-Null } catch { $err = $_.Exception.Message }
    Check 'coste desconocido no se trata como cero' ($err -match 'desconocido')
    $state = Read-Budget $dir
    Check 'reserva y medicion acumuladas' ($state.total.calls -eq 3 -and $state.total.costUSD -eq 0.1 -and $state.total.unknown -eq 2)
    $err = $null; try { Reserve-AgentBudget $dir @{MaxCallsPerTask = -1} 'T-2' | Out-Null } catch { $err = $_.Exception.Message }
    Check 'configuracion invalida se rechaza' ($err -match 'no valido')
    $pendingDir = Join-Path $dir 'pending'
    Reserve-AgentBudget $pendingDir @{MaxCostUSDPerProject = 5} 'T-3' | Out-Null
    $err = $null; try { Reserve-AgentBudget $pendingDir @{MaxCostUSDPerProject = 5} 'T-3' | Out-Null } catch { $err = $_.Exception.Message }
    Check 'una reserva interrumpida conserva coste desconocido al reiniciar' ($err -match 'desconocido' -and (Read-Budget $pendingDir).pending.Count -eq 1)
    $concurrentDir = Join-Path $dir 'concurrent'
    $budgetScript = Join-Path (Split-Path $PSScriptRoot) 'scripts\budget.ps1'
    $jobs = @(1..2 | ForEach-Object {
        Start-Job -ScriptBlock {
            param($scriptFile, $ledger, $task)
            . $scriptFile
            try { Reserve-AgentBudget $ledger @{MaxCallsPerProject = 1} $task | Out-Null; 'allowed' }
            catch { if ($_.Exception.Message -match 'limite de llamadas') { 'denied' } else { throw } }
        } -ArgumentList $budgetScript, $concurrentDir, "T-$_"
    })
    $answers = @($jobs | Receive-Job -Wait -AutoRemoveJob)
    Check 'dos procesos concurrentes no superan una llamada autorizada' (@($answers | Where-Object { $_ -eq 'allowed' }).Count -eq 1 -and @($answers | Where-Object { $_ -eq 'denied' }).Count -eq 1 -and (Read-Budget $concurrentDir).total.calls -eq 1)
    Set-Content (Join-Path $dir 'budget.json') '{bad' -Encoding UTF8
    $err = $null; try { Reserve-AgentBudget $dir @{} '' | Out-Null } catch { $err = $_.Exception.Message }
    Check 'contador corrupto no reinicia el presupuesto' ([bool]$err)
} finally {
    Remove-Item -LiteralPath $dir -Recurse -Force
}
if ($fail) { exit 1 } else { Write-Host 'Todo OK' }
