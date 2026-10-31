# Ejecuta el pipeline sin n8n: procesa tareas de la cola hasta -Max. Si hay una tarea a medias (state.json), la REANUDA donde se quedó.
# Códigos de salida: 0 = terminó; 2 = tarea PAUSADA o INTERRUMPIDA (cuota, sesión caducada o tiempo máximo): vuelve a lanzarlo cuando esté resuelto.
param([Parameter(Mandatory)][string]$Project, [int]$Max = 1)
$ErrorActionPreference = 'Stop'
$f = Join-Path $PSScriptRoot 'factory.ps1'
function St($s) { (& $f -Project $Project -Stage $s) | ConvertFrom-Json }   # en proceso: arrancar un powershell nuevo por etapa cuesta segundos

for ($i = 0; $i -lt $Max; $i++) {
    $st = St 'status'
    if ($st.none) {
        $t = St 'next'
        if ($t.empty) {
            Write-Host 'Cola vacía.'
            if ($t.waiting) { Write-Host "Esperando que se apruebe su spec en Diseño: $($t.waiting -join ', ')" }
            if ($t.sinProyecto) { Write-Host "Bóveda compartida: estas tareas no dicen de qué proyecto son y no se ejecutan; añade «proyecto: <nombre>»: $($t.sinProyecto -join ', ')" }
            if ($t.manuales) { Write-Host "Tareas manuales o de otro entorno (Mac…), las hace una persona y la factory no las toca: $($t.manuales -join ', ')" }
            if ($t.enEspera) { Write-Host "En espera (no se ejecutan hasta que se reanuden): $($t.enEspera -join ', ')" }
            foreach ($p in $t.esperaFase.PSObject.Properties) { Write-Host "Espera por fase: $($p.Name) ($($p.Value)); cierra la fase anterior o márcala como tarea rápida (prioridad: urgente / tipo: hotfix)" }
            foreach ($p in $t.esperaDepende.PSObject.Properties) { Write-Host "Espera por dependencia: $($p.Name) ($($p.Value))" }
            if ($t.ajenas) { Write-Host "$($t.ajenas) tarea(s) de otros proyectos que comparten la bóveda (no se tocan)." }
            break
        }
        Write-Host "== $($t.id) (riesgo declarado: $($t.risk))$(if ($t.spec) { ' · spec aprobada de Diseño, sin spec_writer' })"
    } else {
        Write-Host "== Reanudando $($st.id) en la etapa '$($st.nextStage)' (estado: $($st.status))"
    }
    while ($true) {
        $st = St 'status'
        $stage = $st.nextStage
        $r = St $stage
        if ($r.paused) {
            Write-Host "PAUSADA en '$stage' por $($r.reason) ($($r.status)). Resuelve el motivo y vuelve a ejecutar run.ps1 para reanudar."
            exit 2
        }
        Write-Host ("{0,-7} {1}" -f $stage, ($r | ConvertTo-Json -Compress))
        if ($stage -eq 'finish') { Write-Host "cerrada: riesgo=$($r.risk) → $($r.result)"; break }
        if ($stage -eq 'block') { Write-Host 'BLOQUEADA → ver vault/revisar/ y vault/.../tasks/blocked/'; break }
    }
}
exit 0
