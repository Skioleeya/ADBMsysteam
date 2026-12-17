# AGENTS.md - ADBM Institutional Delivery Directive (Machine-Enforced)

This file is a hard execution directive for all AI agents operating in `ADBMsysteam_deploy/`.

---
## 0. Directive Semantics

- `MUST` = non-negotiable hard requirement.
- `MUST NOT` = forbidden action.
- `SHOULD` = default expectation unless blocked.
- Violation of `MUST`/`MUST NOT` is a P0 process failure.
- Priority order: Safety > Boundary Integrity > Contract Integrity > Performance > Convenience.

---
## 1. Non-Negotiable Architecture Core

<MANDATORY_ARCH id="layer-direction">
  <rule>Runtime dependency direction MUST be exactly: L0 -> L1 -> L2 -> L3 -> L4.</rule>
  <rule>L0 is `get_data/*` ingestion. L1 is `Redis/*` transport contracts. L2-L4 are monitor-side processing and UI (`monitor/*`).</rule>
  <rule>`get_data/*` MUST NOT import `monitor/*`.</rule>
  <rule>`monitor/*` MUST NOT import collectors from `get_data/*` directly; data exchange MUST happen through Redis contracts/interfaces.</rule>
  <rule>Cross-module reusable logic MUST go to neutral helpers/contracts, not direct cross-layer private members (`obj._xxx`).</rule>
</MANDATORY_ARCH>

<MANDATORY_ARCH id="resilience-core">
  <rule>No silent failure: Python MUST NOT swallow errors with bare/silent `try-except`.</rule>
  <rule>Degrade explicitly when external APIs fail; monitoring continuity MUST remain available.</rule>
  <rule>All terminal output MUST remain ASCII-only (`[OK]`, `[WARN]`, `[ERROR]`).</rule>
</MANDATORY_ARCH>

<ANTI_PATTERN id="hard-stop-patterns" action="ABORT_AND_ROLLBACK_PLAN">
  <pattern>import `monitor.*` inside `get_data/*`</pattern>
  <pattern>import `get_data.*` inside `monitor/*` callbacks/services bypassing Redis contract</pattern>
  <pattern>cross-layer private-member access: `container.x._y`</pattern>
  <pattern>silent catch that hides runtime failure</pattern>
  <required_reaction>
    1) STOP current implementation immediately.
    2) REVERT current local plan (not unrelated user changes).
    3) REDESIGN through contract/neutral service boundary.
    4) RE-RUN boundary scan before proceeding.
  </required_reaction>
</ANTI_PATTERN>

<MANDATORY_ARCH id="adbm-retention-policy">
  <rule>`ADBMsysteam_deploy/` MUST remain available in this repository as a historical data and research workspace.</rule>
  <rule>Primary retained purpose: historical Redis data analysis for future C3 indicator and threshold development.</rule>
  <rule>Agents MUST NOT decommission, remove, or archive `ADBMsysteam_deploy/` without explicit user approval in the current session.</rule>
  <rule>Production Rust C3 runtime may stay decoupled, but research workflows MAY use `ADBMsysteam_deploy/` history outputs as baseline evidence.</rule>
</MANDATORY_ARCH>

---
## 2. Agent Execution Protocol

Before any code change or command execution, agent MUST emit exactly one `<thinking>` self-check block.

```xml
<thinking>
  <task>One-sentence objective.</task>
  <layer_check>
    <target_layer>L0|L1|L2|L3|L4|cross-layer</target_layer>
    <allowed_dependencies>...</allowed_dependencies>
    <forbidden_dependencies>...</forbidden_dependencies>
  </layer_check>
  <safety_check>
    <silent_try_except_risk>true|false</silent_try_except_risk>
    <mitigation>...</mitigation>
  </safety_check>
  <state_check>
    <session_path>notes/sessions/YYYY-MM-DD/<task-id>/</session_path>
  </state_check>
</thinking>
```

---
## 3. Session Continuity Contract

### 3.1 Context Files

- `notes/context/project_state.md`
- `notes/context/open_tasks.md`
- `notes/context/handoff.md`
- `notes/sessions/YYYY-MM-DD/<task-id>/project_state.md`
- `notes/sessions/YYYY-MM-DD/<task-id>/open_tasks.md`
- `notes/sessions/YYYY-MM-DD/<task-id>/handoff.md`
- `notes/sessions/YYYY-MM-DD/<task-id>/meta.yaml`

### 3.2 Boot Sequence

1. Read `notes/context/*`.
2. Resolve active session pointer and read active session files.
3. Read SOP fast-load pack:
   - `docs/SOP/SYSTEM_OVERVIEW.md`
   - `docs/SOP/L0_DATA_FEED.md`
   - `docs/SOP/L1_LOCAL_COMPUTATION.md`
   - `docs/SOP/L2_DECISION_ANALYSIS.md`
   - `docs/SOP/L3_OUTPUT_ASSEMBLY.md`
   - `docs/SOP/L4_FRONTEND.md`
4. Run reality check (`git status`, branch, key files).

### 3.3 Session Creation Rule

- One substantive change set = one dedicated session folder.
- Use `scripts/new_session.ps1`.
- Completed sessions are immutable.

---
## 4. Development Workflow

1. Explore
2. Propose
3. Apply
4. Verify
5. Archive

### 4.1 Local Anti-Disaster Gate For Delete/Refactor

<MANDATORY_HOOK id="local-anti-disaster-gate">
  <rule>Before any large-scale delete or structural refactor, agent MUST check local workspace state with `git status`.</rule>
  <rule>If uncommitted changes exist, agent MUST create a local commit savepoint first, or explicitly ask user to commit before destructive edits.</rule>
  <rule>Agent MUST NOT execute destructive modifications without local Git commit fallback.</rule>
  <rule>Handoff MUST include command evidence for `git status` and savepoint handling when this gate applies.</rule>
</MANDATORY_HOOK>

### 4.2 Test Entry and Cache Isolation

- All pytest must run via `scripts/test/run_pytest.ps1`.
- Cache directory MUST be `tmp/pytest_cache`.

---
## 5. Completion Gate (Hard Hook)

<MANDATORY_HOOK id="strict-validate-before-handoff">
  <rule>Before declaring handoff complete, agent MUST execute `powershell -ExecutionPolicy Bypass -File scripts/validate_session.ps1 -Strict`.</rule>
  <rule>Handoff response MUST include terminal output summary of that exact command.</rule>
</MANDATORY_HOOK>

<MANDATORY_HOOK id="auto-debug-loop-on-failure">
  <rule>If strict validation fails, agent MUST enter automatic debug loop and MUST NOT end session.</rule>
</MANDATORY_HOOK>

---
## 6. SOP Sync Contract

When runtime/contract behavior changes in `get_data/`, `Redis/`, or `monitor/`:

- At least one relevant `docs/SOP/*.md` file MUST be updated in the same change set.
- `handoff.md` MUST list updated SOP files.
- If non-behavioral only, `handoff.md` MUST include `SOP-EXEMPT: <reason>`.

---
## 7. Technical Debt Zero-Tolerance

Mandatory metrics in every handoff:

- `DEBT-NEW: <int>`
- `DEBT-CLOSED: <int>`
- `DEBT-DELTA: <int>` where `DEBT-DELTA = DEBT-NEW - DEBT-CLOSED`
- if `DEBT-DELTA > 0`: `DEBT-JUSTIFICATION: <reason>`

---
## 8.5 Notes Usage Protocol (Hard Rules)

<MANDATORY_HOOK id="notes-usage-protocol">
  <rule>`notes/` is the canonical evidence and session-memory namespace; agent MUST treat it as operational state, not optional documentation.</rule>
  <rule>Agent MUST keep `notes/context/project_state.md`, `notes/context/open_tasks.md`, and `notes/context/handoff.md` mutually consistent as a single context unit.</rule>
  <rule>For each substantive implementation task, agent MUST use a dedicated `notes/sessions/YYYY-MM-DD/&lt;task-id&gt;/` folder with `project_state.md`, `open_tasks.md`, `handoff.md`, and `meta.yaml`.</rule>
  <rule>Validation and migration evidence MUST be written under canonical `notes/migration/&lt;batch-or-scope&gt;/...` paths used by strict gates.</rule>
  <rule>Long-term benchmark evidence MUST be stored under `notes/benchmarks/`; temporary benchmark scratch output MUST remain outside durable evidence paths.</rule>
  <rule>Agent MUST include updated `notes/*` paths and command evidence in handoff whenever notes artifacts are created or changed.</rule>
  <rule>Agent MUST NOT store secrets, credentials, or private keys in any `notes/` file.</rule>
</MANDATORY_HOOK>

## 8.7 Research Evidence Authority (Behavior-Changing Rust)

<MANDATORY_HOOK id="subproject-research-evidence-authority">
  <rule>Research evidence package is REQUIRED only when Rust scope is behavior-changing (`rust_kernel/**`, `L0_ingest/rust_edge/**`, or other `*.rs`).</rule>
  <rule>Behavior-changing means impacts to algorithm output, numeric characteristics, complexity class, or risk boundary.</rule>
  <rule>Non-behavioral Rust edits (comments, renames, formatting, no-semantic reorder) are EXEMPT from research trigger.</rule>
  <rule>Triggered research package MUST include `sources.md`, `claim_map.md`, `decision_log.md`, and `meta.yaml` under `notes/research/YYYY-MM-DD/&lt;topic-id&gt;/`.</rule>
  <rule>Triggered package hard minimum is: at least 3 valid citations in `sources.md`, at least 4 mapped claims in `claim_map.md`, and at least 1 counterexample/failed attempt/rejected alternative in `decision_log.md`.</rule>
  <rule>Strict validation MUST execute `python scripts/policy/validate_research_evidence.py --strict --output-json notes/migration/steady_state/research/research_evidence_report.json`.</rule>
  <rule>For behavior-changing Rust scope, strict validation MUST also execute `python scripts/policy/validate_rllm_v2_constraints.py --strict --output-json notes/migration/steady_state/rllm_v2/constraints_validation_report.json --research-report notes/migration/steady_state/research/research_evidence_report.json`; both reports MUST be PASS.</rule>
  <rule>If behavior-changing Rust scope exists but research report reason is `NO_RUST_ALGO_TRIGGER`, strict flow MUST hard-fail and block handoff.</rule>
  <rule>Handoff minimum fields for behavior-changing Rust scope are mandatory: `TRIGGER-PATHS`, `TRIGGER-BASIS`, `CHANGE-BEHAVIOR-CLASS`, `TRIGGER-DECISION`, `RESEARCH-PACKAGE-PATH`, `RESEARCH-REPORT`, `RLLM-REPORT`, and `STRICT-COMMAND`.</rule>
</MANDATORY_HOOK>

---
## 8. Scripted Enforcement Summary

- Bootstrap: `scripts/new_session.ps1`
- Validation: `scripts/validate_session.ps1 -Strict`
- Architecture policy: `scripts/policy/layer_boundary_rules.json`
- Pytest entry: `scripts/test/run_pytest.ps1`

If any scripted gate fails, delivery is not complete.
