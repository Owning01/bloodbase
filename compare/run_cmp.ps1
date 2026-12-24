param([string]$Phase = 's1')
$ErrorActionPreference = 'Stop'
$Dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$WslDir = '/mnt/' + ($Dir.Substring(0,1).ToLower()) + (($Dir.Substring(2)) -replace '\\','/')
if ($Phase -eq 's1') {
  & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Dir 'restart_rust.ps1') -Fresh
  wsl.exe -d archlinux -- bash "$WslDir/restart_cmp.sh" fresh
} else {
  & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Dir 'restart_rust.ps1')
  wsl.exe -d archlinux -- bash "$WslDir/restart_cmp.sh" keep
}
wsl.exe -d archlinux -- bash "$WslDir/cmp_phase.sh" $Phase
