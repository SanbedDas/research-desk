# Removes Research Desk's scheduled tasks and shortcuts on Windows. Keeps your data unless you pass -Purge.
# Run:  powershell -ExecutionPolicy Bypass -File uninstall.ps1 [-Purge]
param([switch]$Purge)
$HomeDir = Join-Path $env:USERPROFILE '.research-desk'
foreach ($t in @('Research Desk Server', 'Research Desk Refresh')) {
  Stop-ScheduledTask -TaskName $t -ErrorAction SilentlyContinue
  Unregister-ScheduledTask -TaskName $t -Confirm:$false -ErrorAction SilentlyContinue
}
Get-CimInstance Win32_Process -Filter "Name = 'pythonw.exe' OR Name = 'python.exe'" -ErrorAction SilentlyContinue |
  Where-Object { $_.CommandLine -and $_.CommandLine -like '*desk.py*' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
foreach ($dir in @([Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Desktop'))) {
  if ($dir) { Remove-Item -Force -ErrorAction SilentlyContinue (Join-Path $dir 'Research Desk.lnk') }
}
if ($Purge) {
  $vpy = Join-Path $HomeDir 'venv\Scripts\python.exe'
  if (Test-Path $vpy) { & $vpy -c "import keyring; keyring.delete_password('research-desk-anthropic','default')" 2>$null }
  Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $HomeDir
  Write-Host 'Removed the app, its data and any stored key.'
} else {
  Write-Host "Removed the app and its schedules. Your library is still in $HomeDir (run with -Purge to delete it)."
}
