# v0.15.2 Managed Workflow and Agent Harness

## Start / resume

The root skill is `enterprise-modernization`. New sessions use `start`, not `init`. The installed skill folder remains independent from project data. Example (replace every path and approved version):

```sh
python3 tools/modernize.py start --project /work/service --config /work/config.json \
  --plugin-version 6.46.1 --recipe-artifact org.openrewrite.recipe:rewrite-spring:6.37.1 \
  --baseline-java /jdk17 --target-java /jdk17 --rewrite-java /jdk21 --policy balanced
```

Versions above are syntax examples, not repository availability claims. `--maven-mode online` is default; Maven uses configured repositories, mirrors, credentials and cache. `--maven-mode offline` is explicit cache-only. Start does not run Maven. `--execute-approved-build` records operator authorization for Maven commands within this session; otherwise the first `next` returns a BUILD approval. An approved dirty snapshot includes tracked and nonignored working-tree files (not the staged index or ignored files), with exclusions from the original snapshot policy. Use `--approve-working-tree-snapshot` only after reviewing the scope; strict requires a clean tree. The snapshot commit is made in the isolated clone, not in the original project. Unsupported layouts, submodules and linked source paths still block.

Use the returned session path:

```sh
python3 tools/modernize.py --session "$SESSION" next
python3 tools/modernize.py --session "$SESSION" status
python3 tools/modernize.py --session "$SESSION" submit --action "$ACTION_ID" --file /work/response.json
python3 tools/modernize.py --session "$SESSION" approve --action "$ACTION_ID" --decision approve --reason 'Reviewed by operator'
python3 tools/modernize.py --session "$SESSION" resume
python3 tools/modernize.py --session "$SESSION" report
```

`next` and `resume` execute deterministic stages until a handoff or terminal state. `--one` is useful for diagnosis. Approval action IDs are issued by the engine. `approve` is an operator attestation, not cryptographic identity verification. `submit` is the Agent's contract or response (depending on handoff). A pending action after submission means not accepted or incomplete. Read `last_event`, `last_detail` and the pending action. JSON status exits 0 when successfully returned, including waiting; it is not a migration success code. Legacy commands are blocked for managed sessions. Old manual sessions can still use the legacy CLI; use a fresh managed session for v0.15.

## Stages

CAPTURE_BASELINE → PLAN → REPOSITORY_PREFLIGHT → BASELINE_SCAN → CHARACTERIZATION (Agent) → BASELINE_VERIFY/JAVA/REFRESH → REWRITE (one exact patch approval per planned stage) → TARGET_CAPTURE/SCAN → REMEDIATION (Agent) → final baseline verify/Java/capture → final target capture/scan/verify/Java → RESPONSE (Agent) → REVIEW (operator) → GATE → COMPLETE. Repair may return to REMEDIATION and re-run the downstream evidence steps. All observed rule tasks remain in the manifest. The final response uses the newest manifest and contract. The final scan can add tasks; request a repair if needed to extend the frozen contract.

## Hybrid Recipe execution (v0.15.2)

The plan retains the complete ordered Boot route and the exact requested final version. On successful discovery, if the last Boot 4.1 composite is absent while preceding stages are available, the engine records it as `AGENT_RULES` (`RECIPE_NOT_DISCOVERED`), keeps every available preceding stage, and proceeds without a global deferral. A direct 4.0-to-4.1 route can use the same fallback. The first 4.0 stage must still pass the normal dry-run, patch guard and exact approval. Missing first-stage or operator-selected extra recipes, or nonzero discovery exit, do not trigger this specific fallback; use existing retry/replacement/deferral decisions. The legacy manual CLI does not automatically select this route; start a fresh managed session.

After Rewrite, capture/scan the actual intermediate target and then hand off to Agent remediation. `SYSTEM-AGENT-RECIPE-STAGE` is a mandatory workflow task; read the 4.1 delta and component rules and update the target POM/dependency management as appropriate. The engine does not require a 4.0 runtime deployment or certify it independently; inspect the observed intermediate dependencies. Baseline and final target use the original acceptance/test contracts. The gate validates the approved Rewrite prefix, the recorded discovery evidence, the Agent stage response (`CHANGE_NEEDED` or evidence-backed `NO_CHANGE`), actual exact final dependency version and all pre-existing checks. An unresolved Agent stage or a target still at 4.0 cannot pass. Summary JSON exposes `recipe_execution_plan`, `recipe_stages` (actual applied Rewrite stages) and `agent_recipe_stages` separately. The migration route never silently lowers the final target version.

## Execution policy vs verification policy

| Condition | Strict | Balanced (default) | Flexible |
|---|---|---|---|
| Approved dirty snapshot | blocked | allowed | allowed |
| Known baseline build/test readiness failure | stop | operator defer/retry | recorded auto-defer for selected baseline steps |
| Missing graph | stop | operator defer/retry, static-only fallback | same |
| Missing Recipe / plugin | stop or replace during planning | operator defer/replace/retry | same |
| Incomplete acceptance readiness | stop | explicit defer/retry | explicit defer/retry |
| Target verification failure | repair/retry | repair/retry/defer | repair/retry/defer |
| Integrity/safety violation | stop | stop | stop |

Deferral is recorded in state history; it never changes the existing Quality Gate requirements. Static fallback is explicitly unattested and cannot satisfy captured graph gates. An unapproved skipped Rewrite stage cannot count as completed. A documented `AGENT_RULES` stage is a different planned execution method, not a skipped stage. A failed baseline remains a failed baseline even if target is successful. The final legacy gate is intentionally conservative; no automatic approval for expected baseline failures. The engine can produce a useful partial/unverified report rather than preventing all work. `MIGRATED_UNVERIFIED` requires the observed exact target version and resolved task response decisions in the legacy report; otherwise incomplete final work is `PARTIALLY_MIGRATED`. `PASS_SCOPED` requires the original gate and fresh state/evidence. `BLOCKED` is an outstanding blocker; `IN_PROGRESS` is a pending non-blocking handoff. No production certification.

For a `SOFT_BLOCK` follow emitted choices. `approve --decision defer --action ID --reason ...` continues without claiming verification. `--decision retry` retries the current stage after environment resolution; if source/target edits are needed use the remediation handoff rather than out-of-band changes. `--decision replace-recipe --plugin-version VERSION --recipe-artifact GROUP:ARTIFACT:VERSION` is supported during PLAN or REPOSITORY_PREFLIGHT before any patch preview or application, preserving old plan evidence. `--decision repair` is operator-driven bounded rework (`--max-repairs`, default 3); `--decision finish` is available for a final failed gate with remaining repair budget. No autonomous Agent launch, no automatic rollback, no guaranteed convergence. Recipe replacement after preview/application still requires a new session. Separate broad Jackson approval uses `--jackson-sha256` and `--jackson-reason` on the appropriate patch/ledger action. Exact patch approval remains required.

## Evidence and repository scope

`workflow-state.json` records revisions, pending ID, warnings, approvals, repair counts and action history; state replacement is atomic and managed commands use an exclusive lock. The engine binds approvals to snapshots and evidence, checks protected source/test content, and disallows worktree changes outside a permitted Agent handoff. `engine-actions/` records actual staged command outputs. `repository-preflight/` stores early Maven `rewrite:discover` logs and per-planned-recipe availability; this checks the pinned Rewrite plugin and recipe loading, NOT a complete pre-download or Nexus catalog scan of all target dependencies. Missing artifacts may surface during subsequent capture, compile, or dry run. No repository URL or credentials requested separately. Capture uses the Maven environment; test and Rewrite commands use configured Java homes where supplied.

Normal pauses resume from state. A crash with an in-flight action or stale lock stops safely; inspect the affected artifacts and create a new session if recovery cannot be proven. No automated crash reconciliation or adversarial filesystem security guarantee. Agent permissions/Hooks are still needed to prevent arbitrary external Shell writes or state manipulation. `status` does not select a session automatically. Evidence is local, may include confidential material. See [V014-WORKFLOW.md](V014-WORKFLOW.md) for underlying contract structures, [ACCEPTANCE-INTEGRATION.md](ACCEPTANCE-INTEGRATION.md) and [TASK-AGGREGATION.md](TASK-AGGREGATION.md) for tests and findings. Do not run the old stage commands for a managed session.

## MariaDB JDBC security policy

Follow [MARIADB-JDBC-SECURITY.md](MARIADB-JDBC-SECURITY.md). Resolved MariaDB JDBC versions below 3.5.10 or exactly 3.5.10 (CONJ-1345) require target remediation, even when managed by the Spring Boot BOM. Recommend 3.5.11 or an approved newer compatible stable version. Do not add an unused driver. The baseline finding does not block migration start; the final gate independently checks the actual target dependency graph. Use existing Maven/Nexus resolution, not mandatory offline mode.
