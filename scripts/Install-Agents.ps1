#Requires -Version 5.1
[CmdletBinding(SupportsShouldProcess)]
param()

. (Join-Path $PSScriptRoot 'Invoke-AgentsInstaller.ps1')
if ($PSCmdlet.ShouldProcess((Get-AgentsTarget), 'Install AI-agents')) {
    Invoke-AgentsInstaller 'install'
} elseif ($WhatIfPreference) {
    Invoke-AgentsInstaller 'install' -Preview
}
