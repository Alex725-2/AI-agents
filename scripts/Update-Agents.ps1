#Requires -Version 5.1
[CmdletBinding(SupportsShouldProcess)]
param()

. (Join-Path $PSScriptRoot 'Invoke-AgentsInstaller.ps1')
if ($PSCmdlet.ShouldProcess((Get-AgentsTarget), 'Update AI-agents')) {
    Invoke-AgentsInstaller 'update'
} elseif ($WhatIfPreference) {
    Invoke-AgentsInstaller 'update' -Preview
}
