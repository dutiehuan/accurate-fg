# Windows PowerShell 5.1 / PowerShell 7 compatibility entry point.
param([Parameter(Mandatory=$true)][string]$Name, [string]$Scope="taskbar",
      [switch]$Exact, [switch]$Hits)
$utf8 = New-Object System.Text.UTF8Encoding($false)
[Console]::OutputEncoding = $utf8
$OutputEncoding = $utf8
$arguments = @((Join-Path $PSScriptRoot 'accurate_fg.py'), 'uia-find', $Name, $Scope)
if ($Exact) { $arguments += 'exact' }
if ($Hits) { $arguments += '--hits' }
& python @arguments
exit $LASTEXITCODE
