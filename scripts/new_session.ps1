param(
  [Parameter(Mandatory = $true)]
  [string]$TaskId,
  [string]$Owner = "unknown"
)

$ErrorActionPreference = "Stop"
$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$date = Get-Date -Format "yyyy-MM-dd"
$sessionRel = "notes/sessions/$date/$TaskId"
$sessionPath = Join-Path $repoRoot $sessionRel

$contextDir = Join-Path $repoRoot "notes/context"
New-Item -ItemType Directory -Path $contextDir -Force | Out-Null
New-Item -ItemType Directory -Path $sessionPath -Force | Out-Null

$contextProjectState = Join-Path $contextDir "project_state.md"
$contextOpenTasks = Join-Path $contextDir "open_tasks.md"
$contextHandoff = Join-Path $contextDir "handoff.md"

if (-not (Test-Path $contextProjectState)) {
  Set-Content -Path $contextProjectState -Encoding UTF8 -Value "# Project State`nACTIVE_SESSION: $sessionRel`nLAST_UPDATED: $(Get-Date -Format o)`n"
}
if (-not (Test-Path $contextOpenTasks)) {
  Set-Content -Path $contextOpenTasks -Encoding UTF8 -Value "# Open Tasks`n- [ ] Fill active tasks for this session.`n"
}
if (-not (Test-Path $contextHandoff)) {
  Set-Content -Path $contextHandoff -Encoding UTF8 -Value "# Handoff Index`n- Latest session: $sessionRel`n"
}

$projectState = Join-Path $sessionPath "project_state.md"
$openTasks = Join-Path $sessionPath "open_tasks.md"
$handoff = Join-Path $sessionPath "handoff.md"
$meta = Join-Path $sessionPath "meta.yaml"

Set-Content -Path $projectState -Encoding UTF8 -Value @"
# Session Project State
SESSION_PATH: $sessionRel
OWNER: $Owner
CREATED_AT: $(Get-Date -Format o)
SUMMARY:
- session initialized
"@

Set-Content -Path $openTasks -Encoding UTF8 -Value @"
# Session Open Tasks
- [ ] Define objective and acceptance checks.
- [ ] Record constraints and boundary assumptions.
"@

Set-Content -Path $handoff -Encoding UTF8 -Value @"
# Session Handoff
VALIDATION-COMMAND: powershell -ExecutionPolicy Bypass -File scripts/validate_session.ps1 -Strict
VALIDATION-RESULT: pending
SOP-EXEMPT: pending
DEBT-NEW: 0
DEBT-CLOSED: 0
DEBT-DELTA: 0
"@

Set-Content -Path $meta -Encoding UTF8 -Value @"
date: $date
task_id: $TaskId
owner: $Owner
status: active
"@

$state = Get-Content -Raw $contextProjectState
if ($state -match "ACTIVE_SESSION:\s+.*") {
  $state = [regex]::Replace($state, "ACTIVE_SESSION:\s+.*", "ACTIVE_SESSION: $sessionRel")
} else {
  $state += "`nACTIVE_SESSION: $sessionRel`n"
}
$state = [regex]::Replace($state, "LAST_UPDATED:\s+.*", "LAST_UPDATED: $(Get-Date -Format o)")
Set-Content -Path $contextProjectState -Encoding UTF8 -Value $state

$handoffIndex = Get-Content -Raw $contextHandoff
if ($handoffIndex -match "Latest session:\s+.*") {
  $handoffIndex = [regex]::Replace($handoffIndex, "Latest session:\s+.*", "Latest session: $sessionRel")
} else {
  $handoffIndex += "`n- Latest session: $sessionRel`n"
}
Set-Content -Path $contextHandoff -Encoding UTF8 -Value $handoffIndex

Write-Host "[OK] Session initialized: $sessionRel"
