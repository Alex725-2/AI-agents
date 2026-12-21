function Get-AgentsTarget {
    if ($env:CODEX_HOME) { return $env:CODEX_HOME }
    return (Join-Path $HOME '.codex')
}

function Invoke-AgentsInstaller {
    param([string]$Operation, [switch]$Preview)

    $python = Get-Command python.exe -CommandType Application -ErrorAction Stop
    $arguments = @('-I', '-B', '-X', 'utf8', (Join-Path $PSScriptRoot 'agents_installer.py'),
        $Operation, (Get-AgentsTarget))
    if ($Preview) { $arguments += '--dry-run' }
    & $python.Source @arguments
    if ($LASTEXITCODE -ne 0) { throw "AI-agents operation failed (exit $LASTEXITCODE)." }
}
