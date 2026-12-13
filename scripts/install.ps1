$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '..')
try {
  py -3 -m venv .venv
  if ($LASTEXITCODE -ne 0) { throw 'No se pudo crear el entorno virtual' }
  $python = '.\.venv\Scripts\python.exe'
  & $python -m pip install .
  if ($LASTEXITCODE -ne 0) { throw 'Fallo instalando dependencias' }
  New-Item -ItemType Directory -Force 'workspace/inbox' | Out-Null
  Get-ChildItem -File 'examples' | ForEach-Object {
    $target = Join-Path 'workspace/inbox' $_.Name
    if (-not (Test-Path -LiteralPath $target)) { Copy-Item -LiteralPath $_.FullName -Destination $target }
  }
  & $python scripts/smoke.py
  if ($LASTEXITCODE -ne 0) { throw 'Falló la prueba STDIO' }
} finally { Pop-Location }
