$ErrorActionPreference = 'Stop'
$name = 'HybridWorker-HW34-OneShot'
if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) { throw 'Task already exists' }
$action = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\wsl.exe" -Argument '--distribution Ubuntu --exec /bin/bash -lc "cd $HOME/hybrid-worker-local/engine && timeout 120s python3 hw33_synthetic_cli.py > $HOME/hw34-scheduler.log 2>&1"'
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2)
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 3) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Description 'One-time synthetic sandbox smoke test; no API calls' 
Get-ScheduledTaskInfo -TaskName $name
