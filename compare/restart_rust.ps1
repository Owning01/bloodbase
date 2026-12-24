param([switch]$Fresh, [string]$RustExe = 'G:\Proyectos\00-backend\target\debug\rustbase.exe')
$Dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$State = Join-Path $Dir '.state'
$Data = Join-Path $State 'rustdata'
Get-Process rustbase -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 500
if ($Fresh) {
  if (Test-Path $Data) { Remove-Item -Recurse -Force $Data }
}
New-Item -ItemType Directory -Force -Path $Data | Out-Null
$env:PG_ADMIN_URL='postgres://postgres:postgres@127.0.0.1:5432/postgres'
$env:RUSTBASE_ADMIN_TOKEN='e2e-admin-token-0123456789abcdef0123456789'
$env:RUSTBASE_DATA_DIR=$Data
$env:RUSTBASE_BIND='127.0.0.1:8081'
$env:RUSTBASE_PUBLIC_URL='http://127.0.0.1:8081'
Start-Process -FilePath $RustExe -ArgumentList 'serve' -RedirectStandardOutput (Join-Path $State 'ref.out.log') -RedirectStandardError (Join-Path $State 'ref.err.log') -WindowStyle Hidden | Out-Null
$ok = $false
for ($i=0; $i -lt 20; $i++) {
  Start-Sleep -Milliseconds 500
  try { $r = (Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8081/healthz' -TimeoutSec 2).Content; if ($r -match 'ok') { $ok = $true; break } } catch {}
}
if ($ok) { 'rust-up' } else { 'rust-DOWN'; Get-Content (Join-Path $State 'ref.err.log') -Tail 8 -ErrorAction SilentlyContinue; Get-Content (Join-Path $State 'ref.out.log') -Tail 8 -ErrorAction SilentlyContinue }
