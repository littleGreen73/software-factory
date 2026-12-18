@{
    TestCmd    = 'npm test'   # comando de tests en target/
    MaxRounds  = 3            # vueltas máximas builder <-> reviewer
    VerifyFindings = $false   # $true: un agente verificador intenta refutar cada blocker del reviewer (1 llamada más por revisión con blockers)
    OptionalAgents = @()      # opt-in: triaje, documentation, release_manager, knowledge_curator; solo -Stage assist, nunca automaticos
    DiffMatchesClaims = $true # el builder declara `FICHEROS:` y el motor lo compara con el diff real; si no coincide, vuelve al builder
    # Huecos ASDD (apagados por defecto; recomendado en proyectos nuevos: SpecLint 'bloquear', BaselineCheck $true, EaCoverage 'bloquear')
    SpecLint        = 'no'    # 'no' | 'avisar' | 'bloquear': lint determinista de la spec que escribe la factory (FR/EA, plantilla sin rellenar, [NECESITA ACLARACIÓN])
    SpecLintRetries = 1       # con 'bloquear': veces que la spec vuelve al spec_writer con los hallazgos antes de bloquear la tarea (0-3)
    BaselineCheck   = $false  # $true: antes del primer builder ejecuta TestCmd sobre la rama base; en rojo, la tarea queda en pausa (deuda-previa) sin gastar cuota
    EaCoverage      = 'no'    # 'no' | 'avisar' | 'bloquear': cada EA del alcance de la tarea debe aparecer en un test (diff o árbol) antes del reviewer
    # 0 = sin limite. Contadores persistentes por proyecto/tarea; cada reintento o respaldo cuenta.
    # Los limites USD paran ANTES de nuevas llamadas: una llamada puede superar el saldo.
    # Un coste no medido (incluidos proveedores sin USD) impide nuevas llamadas si hay limite USD.
    MaxCallsPerTask = 0
    MaxCallsPerProject = 0
    MaxCostUSDPerTask = 0
    MaxCostUSDPerProject = 0
    BaseBranch = 'main'
    ProtectedPaths = @('.github/*', '.env*', 'package-lock.json', 'factory.psd1')   # tocarlas fuerza riesgo alto (PR humano)
    Models          = @{ spec_writer = 'claude-sonnet-5-5'; builder = 'claude-sonnet-5-5'; reviewer = 'claude-sonnet-5-5' }   # modelo fijado por agente
    MaxContextChars = 12000   # tope del paquete de contexto (convenciones, principios, glosario, DEC)
    AgentTimeoutSec = 900     # tiempo máximo por agente; al pasarse se mata y la tarea queda interrumpida
    GateTimeoutSec  = 300     # tiempo máximo del comando de tests
    AutoPR          = $false   # true: en riesgo alto empuja la rama y abre un PR en BORRADOR (necesita remoto y gh); nunca fusiona
    PrDraft         = $true    # abrir el PR en borrador
    AutoMergeBajo   = $false   # true: en riesgo bajo publish.ps1 abre el PR listo y activa el auto-merge de GitHub (exige tests como check obligatorio de la rama base)
    PrRemote        = 'origin' # remoto al que se empuja
    ProjectName     = ''       # nombre del proyecto (lo escribe new-project.ps1): las tareas con «proyecto: <nombre>» son suyas
    SharedVault     = $false   # $true: la bóveda la comparten varios proyectos; una tarea sin «proyecto:» no se ejecuta en ninguno
}
