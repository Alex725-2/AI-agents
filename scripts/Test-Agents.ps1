#Requires -Version 5.1
[CmdletBinding()]
param()

. (Join-Path $PSScriptRoot 'Invoke-AgentsInstaller.ps1')
Invoke-AgentsInstaller 'test'
