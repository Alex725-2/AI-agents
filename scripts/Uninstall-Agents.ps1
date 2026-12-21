#Requires -Version 5.1
[CmdletBinding(SupportsShouldProcess)]
param()

. (Join-Path $PSScriptRoot 'Invoke-AgentsInstaller.ps1')
if ($PSCmdlet.ShouldProcess((Get-AgentsTarget), 'Uninstall AI-agents')) {
    Invoke-AgentsInstaller 'uninstall'
} elseif ($WhatIfPreference) {
    Invoke-AgentsInstaller 'uninstall' -Preview
}
