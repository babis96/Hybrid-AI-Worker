param(
 [Parameter(Mandatory=$true)][string]$LinuxUser,
 [string]$Distro="Ubuntu",
 [switch]$Enable,
 [switch]$ConfirmFreeTier
)
$ErrorActionPreference="Stop"
if ($LinuxUser -notmatch '^[a-z_][a-z0-9_-]*$' -or $Distro -notmatch '^[A-Za-z0-9._-]+$') { throw "Invalid WSL identity" }
$wsl="$env:SystemRoot\System32\wsl.exe"
$root="/home/$LinuxUser/hybrid-worker-local/engine/engine-parallel"
$python="/usr/bin/python3"
& $wsl -d $Distro -u $LinuxUser --cd $root -- $python -m unittest -v test_orchestrator test_parallel_backlog test_parallel_consumer test_orchestrator_integration
if ($LASTEXITCODE -ne 0) { throw "Preflight tests failed" }
if ($ConfirmFreeTier) {
 & $wsl -d $Distro -u $LinuxUser --cd $root -- $python service_setup.py --confirm-free-tier
 if ($LASTEXITCODE -ne 0) { throw "Private configuration failed" }
}
if (-not $Enable) { Write-Output "Preflight only; no scheduled task installed"; exit 0 }
& $wsl -d $Distro -u $LinuxUser -- test -f "/home/$LinuxUser/.config/hybrid-worker/service-config.json"
if ($LASTEXITCODE -ne 0) { throw "Missing private service configuration" }
$action=New-ScheduledTaskAction -Execute $wsl -Argument "-d $Distro -u $LinuxUser --cd $root -- $python orchestrator_service.py"
$trigger=New-ScheduledTaskTrigger -AtLogOn -User ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name)
$settings=New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 2)
Register-ScheduledTask -TaskName "HybridWorkerOrchestrator" -Action $action -Trigger $trigger -Settings $settings -Description "Private free-only Hybrid Worker" -Force | Out-Null
Write-Output "Installed for next Windows logon; not started now."
