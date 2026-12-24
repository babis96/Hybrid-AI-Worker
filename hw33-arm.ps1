$ErrorActionPreference = 'Stop'
$name = 'HybridWorker-HW33-OneShot'
if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) { throw 'Existing task; inspect before rearming' }
$wsl = Join-Path $env:SystemRoot 'System32\wsl.exe'
$command = 'cd "$HOME/hybrid-worker-local/engine" && timeout 420s "$HOME/.config/hybrid-worker/venv/bin/python" hw33_docs_batch.py "$(wslpath "$1")"'
$downloads = Join-Path $env:USERPROFILE 'Downloads'
if ($downloads.Contains('"')) { throw 'Unsupported path' }
$arguments = '-- bash -lc "' + $command.Replace('"','\"') + '" -- "' + $downloads + '"'
$action = New-ScheduledTaskAction -Execute $wsl -Argument $arguments
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1)
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 8) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Description 'One-shot approved synthetic HW33 consumer' | Out-Null
Write-Output 'ARMED: one local run in one minute; no recurrence.'
