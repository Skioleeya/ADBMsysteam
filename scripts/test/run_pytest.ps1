param(
  [ValidateSet("v2", "all")]
  [string]$Target = "all"
)

$ErrorActionPreference = "Stop"
$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$cacheDir = Join-Path $repoRoot "tmp/pytest_cache"
$pythonExe = Join-Path $repoRoot ".venv/Scripts/python.exe"
if (-not (Test-Path $pythonExe)) {
  $pythonExe = "python"
}
New-Item -ItemType Directory -Path $cacheDir -Force | Out-Null

Write-Host "[INFO] Running v2 pytest suite (target=$Target)"
& $pythonExe -m pytest (Join-Path $repoRoot "tests") -v -o "cache_dir=$cacheDir"
if ($LASTEXITCODE -ne 0) {
  throw "pytest failed with exit code $LASTEXITCODE"
}

Write-Host "[OK] test flow completed for target=$Target"
