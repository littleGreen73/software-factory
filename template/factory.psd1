@{
    TestCmd    = 'npm test'   # comando de tests en target/
    MaxRounds  = 3            # vueltas máximas builder <-> reviewer
    BaseBranch = 'main'
    ProtectedPaths = @('.github/*', '.env*', 'package-lock.json', 'factory.psd1')   # tocarlas fuerza riesgo alto (PR humano)
}
