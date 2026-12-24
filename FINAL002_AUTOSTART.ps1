param([switch]$Apply,[string]$Distro='Ubuntu')
$ErrorActionPreference='Stop'
if ($Distro -notmatch '^[A-Za-z0-9._-]+$') { throw 'Invalid distro' }
$Name='HybridWorker-WSL-Keeper'
$Exe=Join-Path $env:SystemRoot 'System32\wsl.exe'
$Args="-d $Distro --exec /bin/sleep infinity"
$Action=New-ScheduledTaskAction -Execute $Exe -Argument $Args
$User=[System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$Trigger=New-ScheduledTaskTrigger -AtLogOn -User $User
$Settings=New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
if (-not $Apply) { Write-Output 'Preview only: logon keeper, current user, no elevation'; return }
if (Get-ScheduledTask -TaskName $Name -ErrorAction SilentlyContinue) { throw 'Task already exists; inspect before replacing' }
Register-ScheduledTask -TaskName $Name -Action $Action -Trigger $Trigger -Settings $Settings -User $User -RunLevel Limited | Out-Null
Start-ScheduledTask -TaskName $Name
Get-ScheduledTask -TaskName $Name | Select-Object TaskName,State
