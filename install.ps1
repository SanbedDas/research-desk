# Research Desk installer for Windows 10/11. Safe to run again: it updates the app and keeps your data in
# %USERPROFILE%\.research-desk.
# Run from the repository folder:  powershell -ExecutionPolicy Bypass -File install.ps1
# Options: -ResetKey  store a new Anthropic API key     -CI  no prompts and no window (automated tests)
param([switch]$ResetKey, [switch]$CI)
$ErrorActionPreference = 'Stop'
$Src = Split-Path -Parent $MyInvocation.MyCommand.Path
$HomeDir = Join-Path $env:USERPROFILE '.research-desk'
$App = Join-Path $HomeDir 'app'
$Venv = Join-Path $HomeDir 'venv'
$VPy = Join-Path $Venv 'Scripts\python.exe'
$VPyw = Join-Path $Venv 'Scripts\pythonw.exe'
$Desk = Join-Path $App 'desk.py'

# ---------------------------------------------------------------- Python 3.9+
$Python = $null
foreach ($cand in @(@{exe = 'py'; args = @('-3')}, @{exe = 'python'; args = @()}, @{exe = 'python3'; args = @()})) {
  try {
    $v = & $cand.exe @($cand.args + @('-c', 'import sys; print(sys.version_info[0]*100 + sys.version_info[1])')) 2>$null
    if ($LASTEXITCODE -eq 0 -and [int]$v -ge 309) { $Python = $cand; break }
  } catch {}
}
if (-not $Python) {
  Write-Host 'Python 3.9 or newer is needed. Install it from https://www.python.org/downloads/ (tick "Add python.exe to PATH"), then run this again.'
  exit 1
}

$Feynman = $null
$cmd = Get-Command feynman -ErrorAction SilentlyContinue
if ($cmd) { $Feynman = $cmd.Source }
elseif (Test-Path (Join-Path $env:LOCALAPPDATA 'Programs\feynman\bin\feynman.cmd')) { $Feynman = Join-Path $env:LOCALAPPDATA 'Programs\feynman\bin\feynman.cmd' }
if (-not $Feynman) {
  Write-Host 'Note: Feynman (the research agent the chat, reports and lessons run on) is not installed.'
  Write-Host '      Install it with:  irm https://feynman.is/install.ps1 | iex   then run:  feynman setup'
  Write-Host '      Without it the desk needs an Anthropic API key and the chat page will not work.'
  Write-Host ''
}

function Test-Port([int]$Port) {
  $c = New-Object System.Net.Sockets.TcpClient
  try { $c.Connect('127.0.0.1', $Port); return $true } catch { return $false } finally { $c.Close() }
}
function Stop-DeskServer {
  Get-CimInstance Win32_Process -Filter "Name = 'pythonw.exe' OR Name = 'python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -and $_.CommandLine -like '*desk.py*serve*' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}

# ---------------------------------------------------------------- 1. files
Write-Host "1/6  Copying app to $App"
foreach ($d in @($App, (Join-Path $App 'static'), (Join-Path $App 'examples'), (Join-Path $App 'assets'))) {
  New-Item -ItemType Directory -Force -Path $d | Out-Null
}
Get-ChildItem -Path $Src -Filter '*.py' -File | ForEach-Object { Copy-Item -Force $_.FullName $App }
foreach ($f in @('config.default.json', 'seed.json', 'talks.json', 'fields.json', 'VERSION', 'LICENSE', '*.md', 'requirements*.txt')) {
  Copy-Item -Force (Join-Path $Src $f) $App
}
Copy-Item -Force (Join-Path $Src 'static\*') (Join-Path $App 'static')
Remove-Item -Force -ErrorAction SilentlyContinue (Join-Path $App 'mentor.py'), (Join-Path $App 'static\mentor.html'), (Join-Path $App 'posters.py'), (Join-Path $App 'static\poster.html'), (Join-Path $App 'providers.py')  # removed in 0.6 / 0.9 / 0.11
Remove-Item -Force -ErrorAction SilentlyContinue (Join-Path $App 'agentflows.py'), (Join-Path $App 'paperdraft.py'), (Join-Path $App 'crate.py'), (Join-Path $App 'runtime.py'), (Join-Path $App 'tools.py'), (Join-Path $App 'studio.py'), (Join-Path $App 'memory.py'), (Join-Path $App 'runlog.py'), (Join-Path $App 'evidence.py'), (Join-Path $App 'compare.py'), (Join-Path $App 'gaps.py'), (Join-Path $App 'static\agent.html')  # removed in 0.56
Copy-Item -Force (Join-Path $Src 'examples\*.json') (Join-Path $App 'examples')
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue (Join-Path $App 'skills')
Copy-Item -Recurse -Force (Join-Path $Src 'skills') (Join-Path $App 'skills')
Copy-Item -Force (Join-Path $Src 'assets\*') (Join-Path $App 'assets')
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue (Join-Path $App 'templates')
Copy-Item -Recurse -Force (Join-Path $Src 'templates') (Join-Path $App 'templates')
if (Test-Path (Join-Path $App 'relay')) { Remove-Item -Recurse -Force (Join-Path $App 'relay') }
Copy-Item -Recurse -Force (Join-Path $Src 'relay') (Join-Path $App 'relay')
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue (Join-Path $App 'mac')
Copy-Item -Recurse -Force (Join-Path $Src 'mac') (Join-Path $App 'mac')
$cfgPath = Join-Path $HomeDir 'config.json'
if (-not (Test-Path $cfgPath)) { [IO.File]::WriteAllText($cfgPath, '{}') }

# ---------------------------------------------------------------- 2. Python environment
Write-Host '2/6  Setting up Python environment'
if (-not (Test-Path $VPy)) { & $Python.exe @($Python.args + @('-m', 'venv', $Venv)) }
& $VPy -m pip install --quiet --upgrade pip
& $VPy -m pip install --quiet -r (Join-Path $Src 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'pip could not install the packages Research Desk needs.' }
# sharing projects with a code (COLLABORATION.md); optional: the rest works without it
& $VPy -m pip install --quiet -r (Join-Path $Src 'requirements-sharing.txt')
if ($LASTEXITCODE -ne 0) { Write-Host '  (Sharing with a code was not installed; everything else works. Run install.ps1 again later to add it.)' }

# ---------------------------------------------------------------- 3. optional API key (Windows Credential Manager)
Write-Host '3/6  Anthropic API key (optional)'
& $VPy -c "import keyring,sys; sys.exit(0 if keyring.get_password('research-desk-anthropic','default') else 1)" 2>$null
$haveKey = ($LASTEXITCODE -eq 0)
if ($CI) {
  Write-Host '     Skipped (-CI).'
} elseif ($haveKey -and -not $ResetKey) {
  Write-Host '     Key already stored (run install.ps1 -ResetKey to replace it).'
} elseif ($Feynman -and -not $ResetKey) {
  Write-Host "     No key stored. Model calls go through Feynman's configured provider ($Feynman)."
  Write-Host '     Use API keys there (see THIRD_PARTY_NOTICES.md). To store a key for the desk itself: install.ps1 -ResetKey'
} else {
  $secure = Read-Host '     Paste your Anthropic API key (input hidden, Enter to skip)' -AsSecureString
  $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
  try { $key = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
  if ($key) {
    # the key goes through stdin, never the command line
    $key | & $VPy -c "import sys,keyring; keyring.set_password('research-desk-anthropic','default',sys.stdin.read().strip())"
    Write-Host '     Stored in Windows Credential Manager.'
  }
  Remove-Variable key -ErrorAction SilentlyContinue
}

# ---------------------------------------------------------------- 4. database
Write-Host '4/6  Creating the database'
& $VPy $Desk init
$Port = [int](& $VPy -c "import sys; sys.path.insert(0, r'$App'); import desk; print(desk.load_config()['port'])")
$Times = (& $VPy -c "import sys; sys.path.insert(0, r'$App'); import desk; print(' '.join(desk.load_config()['refresh_times']))").Trim().Split(' ')

# ---------------------------------------------------------------- 5. Task Scheduler
Write-Host '5/6  Scheduling refreshes and the local server'
foreach ($t in @('Research Desk Server', 'Research Desk Refresh')) {
  Stop-ScheduledTask -TaskName $t -ErrorAction SilentlyContinue
  Unregister-ScheduledTask -TaskName $t -Confirm:$false -ErrorAction SilentlyContinue
}
Stop-DeskServer
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$always = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
  -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
$server = New-ScheduledTaskAction -Execute $VPyw -Argument "`"$Desk`" serve" -WorkingDirectory $App
Register-ScheduledTask -TaskName 'Research Desk Server' -Action $server -Trigger (New-ScheduledTaskTrigger -AtLogOn -User $user) `
  -Principal $principal -Settings $always -Description 'Research Desk local server (127.0.0.1)' | Out-Null
$daily = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
  -ExecutionTimeLimit (New-TimeSpan -Hours 2) -MultipleInstances IgnoreNew
$refresh = New-ScheduledTaskAction -Execute $VPyw -Argument "`"$Desk`" refresh scheduled" -WorkingDirectory $App
$triggers = @($Times | ForEach-Object { New-ScheduledTaskTrigger -Daily -At $_ })
Register-ScheduledTask -TaskName 'Research Desk Refresh' -Action $refresh -Trigger $triggers -Principal $principal `
  -Settings $daily -Description 'Research Desk literature refresh' | Out-Null
Start-ScheduledTask -TaskName 'Research Desk Server' -ErrorAction SilentlyContinue
for ($i = 0; $i -lt 20 -and -not (Test-Port $Port); $i++) { Start-Sleep -Milliseconds 500 }
if (-not (Test-Port $Port)) {
  # Task Scheduler may not start an interactive task from this session; start the server directly this time.
  Start-Process -FilePath $VPyw -ArgumentList "`"$Desk`"", 'serve' -WorkingDirectory $App -WindowStyle Hidden
  for ($i = 0; $i -lt 20 -and -not (Test-Port $Port); $i++) { Start-Sleep -Milliseconds 500 }
}
if (Test-Port $Port) { Write-Host "     Server running on http://127.0.0.1:$Port" } else { Write-Host "     The server did not start; see $HomeDir\server.err" }

# ---------------------------------------------------------------- 6. shortcuts
Write-Host '6/6  Adding Start menu and desktop shortcuts'
$shell = New-Object -ComObject WScript.Shell
foreach ($dir in @([Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Desktop'))) {
  if (-not $dir) { continue }
  $lnk = $shell.CreateShortcut((Join-Path $dir 'Research Desk.lnk'))
  $lnk.TargetPath = $VPyw
  $lnk.Arguments = "`"$Desk`" open"
  $lnk.WorkingDirectory = $App
  $lnk.IconLocation = (Join-Path $App 'assets\icon.ico')
  $lnk.Description = 'Research Desk, for the researchers: papers, library, chat, notes and LaTeX writing'
  $lnk.Save()
}
if (-not $CI) {
  Start-Process -FilePath $VPyw -ArgumentList "`"$Desk`"", 'open' -WorkingDirectory $App
  & $VPy -c "import sys; sys.path.insert(0, r'$App'); import platforms; platforms.notify('Research Desk', 'Installed. Notifications will look like this.')"
}

Write-Host ''
Write-Host 'Done. Open Research Desk from the Start menu or the desktop shortcut.'
Write-Host ''
Write-Host 'About the AI: Research Desk has no AI of its own. Chats, ranking and writing help use Feynman, on the model'
Write-Host 'you set up in Feynman (Claude, ChatGPT models, Gemini... with YOUR OWN API key), or a free local model (Ollama).'
Write-Host 'Set it up once with:  feynman setup   (use an API key: Claude Pro / ChatGPT Plus logins are for the companies'' own apps).'
Write-Host "Settings: $HomeDir\config.json   Log: $HomeDir\desk.log"
