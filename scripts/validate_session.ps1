param(
  [switch]$Strict
)

$ErrorActionPreference = "Stop"
$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$errors = New-Object System.Collections.Generic.List[string]
$warnings = New-Object System.Collections.Generic.List[string]
$knownViolationMap = @{}

function Add-Error([string]$msg) { $script:errors.Add($msg) }
function Add-Warn([string]$msg) { $script:warnings.Add($msg) }

function Initialize-KnownViolationMap {
  $knownPath = Join-Path $repoRoot "scripts/policy/known_policy_violations.json"
  if (-not (Test-Path $knownPath)) { return }
  try {
    $items = Get-Content -Raw $knownPath | ConvertFrom-Json
    foreach ($item in $items) {
      $key = "$($item.rule_id)|$($item.file)|$($item.line)"
      $script:knownViolationMap[$key] = $true
    }
  } catch {
    Add-Warn "Unable to parse known policy baseline file: scripts/policy/known_policy_violations.json"
  }
}

function Is-KnownViolation([string]$ruleId, [string]$rel, [int]$lineNumber) {
  $key = "$ruleId|$rel|$lineNumber"
  return $script:knownViolationMap.ContainsKey($key)
}

function Read-Text([string]$path) {
  if (-not (Test-Path $path)) { return $null }
  return Get-Content -Raw -Path $path
}

function Resolve-SessionPath {
  $projectState = Join-Path $repoRoot "notes/context/project_state.md"
  $text = Read-Text $projectState
  if ($null -ne $text -and $text -match "ACTIVE_SESSION:\s*(.+)") {
    return $Matches[1].Trim()
  }

  $sessionsRoot = Join-Path $repoRoot "notes/sessions"
  if (-not (Test-Path $sessionsRoot)) { return $null }
  $candidate = Get-ChildItem -Path $sessionsRoot -Directory -Recurse |
    Where-Object { Test-Path (Join-Path $_.FullName "meta.yaml") } |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 1
  if ($null -eq $candidate) { return $null }

  $full = (Resolve-Path $candidate.FullName).Path
  $prefix = (Resolve-Path $sessionsRoot).Path
  return ("notes/sessions/" + $full.Substring($prefix.Length + 1).Replace("\", "/"))
}

function Get-ChangedFiles {
  if (-not (Test-Path (Join-Path $repoRoot ".git"))) {
    return @()
  }
  $changed = @()
  try {
    $status = git -c core.quotepath=false -C $repoRoot status --porcelain 2>$null
  } catch {
    return @()
  }
  foreach ($line in $status) {
    if ($line.Length -lt 4) { continue }
    $path = $line.Substring(3).Trim().Trim('"')
    if ($path -match " -> ") {
      $path = ($path -split " -> ")[-1].Trim('"')
    }
    $abs = Join-Path $repoRoot $path
    if (Test-Path -LiteralPath $abs -PathType Leaf) {
      $changed += (Resolve-Path -LiteralPath $abs).Path
    }
  }
  return ($changed | Sort-Object -Unique)
}

function Get-ScopeFiles([string[]]$scopes, [string[]]$changedFiles) {
  if ($changedFiles.Count -gt 0) {
    $scopePrefixes = @()
    foreach ($s in $scopes) {
      $p = Join-Path $repoRoot $s
      if (Test-Path $p) { $scopePrefixes += ((Resolve-Path $p).Path.ToLower()) }
    }
    $picked = @()
    foreach ($f in $changedFiles) {
      $low = $f.ToLower()
      foreach ($prefix in $scopePrefixes) {
        if ($low.StartsWith($prefix)) { $picked += $f; break }
      }
    }
    return ($picked | Sort-Object -Unique)
  }

  $files = @()
  foreach ($scope in $scopes) {
    $p = Join-Path $repoRoot $scope
    if (Test-Path $p) {
      $files += Get-ChildItem -Path $p -Recurse -File -Include *.py,*.sh,*.md | ForEach-Object { $_.FullName }
    }
  }
  return ($files | Sort-Object -Unique)
}

function Scan-Policy([string[]]$changedFiles) {
  $policyPath = Join-Path $repoRoot "scripts/policy/layer_boundary_rules.json"
  if (-not (Test-Path $policyPath)) {
    Add-Error "Missing policy file: scripts/policy/layer_boundary_rules.json"
    return
  }

  $rules = Get-Content -Raw $policyPath | ConvertFrom-Json
  foreach ($rule in $rules) {
    $scopeFiles = Get-ScopeFiles -scopes $rule.scope -changedFiles $changedFiles
    if ($scopeFiles.Count -eq 0) { continue }

    foreach ($file in $scopeFiles) {
      $content = Read-Text $file
      if ($null -eq $content) { continue }
      $lines = $content -split "`r?`n"

      foreach ($pattern in $rule.forbidden) {
        $matches = [regex]::Matches($content, $pattern, [Text.RegularExpressions.RegexOptions]::Multiline)
        foreach ($m in $matches) {
          $lineNumber = (($content.Substring(0, $m.Index) -split "`n").Count)
          $lineText = ""
          if ($lineNumber -ge 1 -and $lineNumber -le $lines.Count) { $lineText = $lines[$lineNumber - 1] }

          $allowed = $false
          foreach ($allowPattern in $rule.allowed_exception) {
            if ($lineText -match $allowPattern) { $allowed = $true; break }
          }
          if ($allowed) { continue }

          $rel = $file.Substring($repoRoot.Path.Length + 1).Replace("\", "/")
          if (Is-KnownViolation -ruleId $rule.rule_id -rel $rel -lineNumber $lineNumber) {
            Add-Warn "Suppressed known violation [$($rule.rule_id)] ${rel}:$lineNumber"
          } else {
            Add-Error "[$($rule.rule_id)] ${rel}:$lineNumber violates forbidden pattern '$pattern'"
          }
        }
      }
    }
  }
}

$requiredContext = @(
  "notes/context/project_state.md",
  "notes/context/open_tasks.md",
  "notes/context/handoff.md"
)
foreach ($f in $requiredContext) {
  if (-not (Test-Path (Join-Path $repoRoot $f))) {
    Add-Error "Missing context file: $f"
  }
}

$sessionRel = Resolve-SessionPath
if ([string]::IsNullOrWhiteSpace($sessionRel)) {
  Add-Error "Unable to resolve active session path from notes/context/project_state.md"
} else {
  $requiredSession = @(
    "$sessionRel/project_state.md",
    "$sessionRel/open_tasks.md",
    "$sessionRel/handoff.md",
    "$sessionRel/meta.yaml"
  )
  foreach ($f in $requiredSession) {
    if (-not (Test-Path (Join-Path $repoRoot $f))) {
      Add-Error "Missing session file: $f"
    }
  }

  $handoffPath = Join-Path $repoRoot "$sessionRel/handoff.md"
  $handoff = Read-Text $handoffPath
  if ($null -ne $handoff) {
    if ($handoff -notmatch "VALIDATION-COMMAND:\s*powershell\s+-ExecutionPolicy\s+Bypass\s+-File\s+scripts/validate_session\.ps1\s+-Strict") {
      Add-Error "handoff.md missing VALIDATION-COMMAND strict marker"
    }
    if ($handoff -notmatch "VALIDATION-RESULT:\s*") {
      Add-Error "handoff.md missing VALIDATION-RESULT marker"
    }

    $debtNewOk = $handoff -match "DEBT-NEW:\s*(-?\d+)"
    $debtNew = if ($debtNewOk) { [int]$Matches[1] } else { 0 }
    $debtClosedOk = $handoff -match "DEBT-CLOSED:\s*(-?\d+)"
    $debtClosed = if ($debtClosedOk) { [int]$Matches[1] } else { 0 }
    $debtDeltaOk = $handoff -match "DEBT-DELTA:\s*(-?\d+)"
    $debtDelta = if ($debtDeltaOk) { [int]$Matches[1] } else { 0 }

    if (-not $debtNewOk -or -not $debtClosedOk -or -not $debtDeltaOk) {
      Add-Error "handoff.md missing DEBT metrics (DEBT-NEW/CLOSED/DELTA)"
    } elseif (($debtNew - $debtClosed) -ne $debtDelta) {
      Add-Error "DEBT-DELTA mismatch: expected $($debtNew - $debtClosed), got $debtDelta"
    }

    if ($debtDelta -gt 0 -and $handoff -notmatch "DEBT-JUSTIFICATION:\s*.+") {
      Add-Error "DEBT-DELTA > 0 requires DEBT-JUSTIFICATION"
    }
  }
}

$changedFiles = Get-ChangedFiles
$changedRel = @()
foreach ($f in $changedFiles) {
  $changedRel += $f.Substring($repoRoot.Path.Length + 1).Replace("\", "/")
}

$runtimeChanged = $changedRel | Where-Object { $_ -match "^(app/|config/|static/)" }
$sopChanged = $changedRel | Where-Object { $_ -match "^docs/SOP/" }

if ($runtimeChanged.Count -gt 0) {
  $sessionPath = if ($sessionRel) { Join-Path $repoRoot "$sessionRel/handoff.md" } else { $null }
  $handoffText = if ($sessionPath -and (Test-Path $sessionPath)) { Read-Text $sessionPath } else { "" }
  if ($sopChanged.Count -eq 0 -and $handoffText -notmatch "SOP-EXEMPT:\s*.+") {
    Add-Error "Runtime behavior changed without SOP update and without SOP-EXEMPT marker"
  }
}

Initialize-KnownViolationMap
Scan-Policy -changedFiles $changedFiles

Write-Host "[INFO] Validation scope root: $repoRoot"
Write-Host "[INFO] Changed files considered: $($changedFiles.Count)"

if ($warnings.Count -gt 0) {
  Write-Host "[WARN] Warnings:"
  foreach ($w in $warnings) { Write-Host "  - $w" }
}

if ($errors.Count -gt 0) {
  Write-Host "[ERROR] Validation failed with $($errors.Count) issue(s):"
  foreach ($e in $errors) { Write-Host "  - $e" }
  if ($Strict) { exit 1 }
  exit 0
}

Write-Host "[OK] Validation passed (strict=$Strict)."
exit 0
