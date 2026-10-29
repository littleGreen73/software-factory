@{
    TestCmd    = 'npm test'   # comando de tests en target/
    MaxRounds  = 3            # vueltas máximas builder <-> reviewer
    BaseBranch = 'main'
    ProtectedPaths = @('.github/*', '.env*', 'package-lock.json', 'factory.psd1')   # tocarlas fuerza riesgo alto (PR humano)
    Models          = @{ spec_writer = 'claude-sonnet-5-5'; builder = 'claude-sonnet-5-5'; reviewer = 'claude-sonnet-5-5' }   # modelo fijado por agente
    MaxContextChars = 12000   # tope del paquete de contexto (convenciones, principios, glosario, DEC)
}
