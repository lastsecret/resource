# Enterprise Modernization v0.14.3 — OpenRewrite First & Behavior Assurance

## 1. Component contract (fixed identifiers)

| ID | Component | Responsibility / outputs |
|---|---|---|
| C01 | Orchestrator | `tools/modernize.py`: explicit staged command sequence, approvals, fresh evidence directories. |
| C02 | Baseline Manager | Clean Git root → isolated local clone with detached `baseline` / `target` worktrees; source hashes; `capture` reuses v0.13 Maven capture, `effective-java` captures effective POM. |
| C03 | Recipe Planner | Actual baseline Boot dependency + requested release → ordered official composite stages; dependency-derived supplementary candidates; pinned artifacts, exact discovery before execution. |
| C04 | Knowledge Pack | 100 version rules, 135 acceptance specifications, and `rules/gap-policy-v014.json`: possible overlap, resolution level, independent severity, verification strategy and test policy. |
| C05 | Scanner | Reuses v0.13 AST, attribution, metadata/API diff, dependency checks. Pre-scan; paired baseline against actual target; target re-scan. Candidate evidence, not proof. |
| C06 | Characterization Test Manager | Evaluate each task/acceptance pair, map applicable cases to tests, freeze identical test sources and fixtures in both worktrees; execute baseline first; append-only contract revisions; test SHA-256 protection. |
| C07 | OpenRewrite Executor | Real Maven discover / dryRun; save patch/logs/data tables; review and apply **exact approved dry-run patch** with Git, no second uncontrolled `rewrite:run`. |
| C08 | Rule Task Manager | Stable rule/module/location task IDs, append observations, keep disappearing findings, attach acceptance specifications; generate grouped `TASKS.md`, acceptance and response templates; no omissions allowed. |
| C09 | Agent Remediation | Agent uses `agent-adapter/modernization-v014/SKILL.md`, rule evidence, edits only target except additive baseline characterization tests; structured result submission. No built-in model execution. |
| C10 | Verification Engine | Real `mvn -o clean verify`; fresh Surefire/Failsafe cases; compare baseline passed IDs to target; protected test files; observed JDK and effective compiler policy. |
| C11 | Quality Gate | Verified task completeness, exact target version, human-reviewed evidence, fresh test/graph/scan snapshots, approved recipe stages. `PASS_SCOPED` is not production certification. |
| C12 | Evidence Store | Session-local revisioned JSON/logs, fingerprints, approvals. Local trusted operator; not a cryptographic authorization service. |
| C13 | Summary Report | Rule ID + each task, decision, reason, changed files, references and tests; gate and outstanding issues. Raw local artifacts can contain secrets. |

```
C01 → C02 → C03 (recipe plan) ────────────────┐
          └→ C04 + C05 → C08 → C06 (tests) ──┴→ C07
                     C05 paired + target rescan → C08 → C09
                        ↑                               ↓
                        └── rescan / repair ← C10 ←──────┘
                                              ↓
                                             C11 → C13
C12 persists evidence across all stages; no task disappears on rescan.
```

## 2. Requirements and execution policy

Maven project, clean Git repository (no submodules/symlinks), Python 3.10+, Git, JDK(s), installed Maven, pinned OpenRewrite Maven plugin and recipe artifacts available in approved Nexus/local Maven cache. The existing per-module inventory collector is supported on macOS/Linux; Windows capture is not yet automated. `-o` is intentional; populate the cache through your approved process. Maven plugins and project code execute arbitrary code: use only trusted projects and disposable worktrees. No implicit downloads, upgrades, network calls, or model invocation. `--execute-approved-build` is required for each Maven action. Distinguish the tool JDK and application JDK. For verify, select the actual original/target Java feature version; tool JDK 21 does not prove Java 17 runtime compatibility. Logs may include secrets; do not send full session directories externally.

```bash
python3 -m pip install -r requirements.txt
# From pack root (absolute path is useful for other working directories)
PACK="$PWD"
SESSION=/absolute/path/to/new-migration-session
PROJECT=/absolute/path/to/clean-git-project
CONFIG="$PACK/examples/java17-to-boot413.json"
modernize() { python3 "$PACK/tools/modernize.py" --session "$SESSION" "$@"; }
modernize init --project "$PROJECT" --config "$CONFIG"
modernize capture --side baseline --execute-approved-build
# Set these to versions actually approved and installed in your repository.
modernize plan --plugin-version "$REWRITE_PLUGIN_VERSION" \
  --recipe-artifact "org.openrewrite.recipe:rewrite-spring:$REWRITE_SPRING_VERSION"
modernize scan --phase BASELINE
```

`--source-profiles` / `--target-profiles` can be set at init. A planned target dependency tree is optional via `scan --phase BASELINE --planned-target-tree path/to/tree.json`; it is imported/unattested. Missing target versions do not prove non-applicability. The post-rewrite scan always uses real locally captured target dependencies. `plan` supports 3.5 → 4.0 → 4.1 and the existing version router. Composite recipes are staged, not blindly combined. `supplemental_candidates` are inferred from the baseline for Springdoc/Jackson; evaluate composite overlap and intentional Jackson 2 islands, and add a vetted separate recipe with `--extra-recipe` when planning. Unsupported recipe IDs/artifacts are not assumed available. Versions are pinned, not RELEASE/LATEST. A discovered recipe can still be licensed, incomplete, or require options; inspect the actual recipe/artifact and Maven logs before approving. No full automatic coverage proof for all dependencies. If the requested 4.1 recipe is unavailable, the run is blocked, not silently downgraded. The default recipes target a release line; exact final patch version is separately checked, not guaranteed by a composite.

## 3. Characterization tests before migration

Review the latest `tasks-*/TASKS.md` and `manifest.json` using the agent adapter. Each relevant rule/location gets a separate result; compatible tasks may share tests. Add characterization tests to baseline and target `src/test/` (or `src/it/`) with identical bytes and use application-facing APIs, not old framework packages that cannot compile on both versions. Baseline production files and existing baseline tests must not be changed. Existing test coverage can be reused. Generate the acceptance-aware contract template, then fill in both task-to-test source/fixture mappings and task-to-acceptance mappings. Read [ACCEPTANCE-INTEGRATION.md](ACCEPTANCE-INTEGRATION.md) for the complete contract.

```bash
modernize acceptance-template
# Edit the emitted acceptance-template-*/contract-template.json locally.
# Example mapping only; actual task and case IDs are generated from the manifest.
```

```json
{
  "tests": [{"task_id":"T-<actual-id>","files":["src/test/java/lab/JsonCodecContractTest.java"],"cases":[".|lab.JsonCodecContractTest|explicitNullPreservesLegacyDefault"]}],
  "acceptance": [{"task_id":"T-<actual-id>","case_id":"T-JCK3-01","disposition":"TEST","reason":"Actual source mapper accepts explicit null; preserve that contract.","tests":[".|lab.JsonCodecContractTest|explicitNullPreservesLegacyDefault"]}]
}
```

Case key is `module_dir|JUnit classname|testcase name` exactly as reported by Surefire/Failsafe; `.` is root. Include golden files and assertion-bearing helpers used by the test. Confirm the test measures the relevant application behavior, not just a library fixture. Test policy `REQUIRED_IF_APPLICABLE` requires passing baseline + target cases even for `NO_CHANGE`; documented `NOT_APPLICABLE` needs reviewed evidence. A partial contract can be saved while planning, but missing or BLOCKED acceptance rows, and any mapped baseline test not passing, block Rewrite preview and application. Non-applicable scenarios require an explicit reason and final reviewed evidence. Do not waive an applicable runtime scenario as an assessment. If a test cannot run, do not invent a result. Use later baseline worktree to add tests discovered after Rewrite, then freeze again (prior mappings and bytes immutable) and recapture/rerun; if a test requires version-specific adapters or intentionally changing expected behavior, this initial strict version does not automate an exception. A new reviewed workflow is needed.

```bash
modernize freeze-tests --contract /absolute/path/contract.json
# JDK 17 for this example; set actual JDK path
modernize verify --side baseline --java-home "$JDK17_HOME" --execute-approved-build
modernize effective-java --side baseline --java-home "$JDK17_HOME" --execute-approved-build
# Recapture if additive tests changed the snapshot since capture.
modernize capture --side baseline --execute-approved-build
```

## 4. Execute OpenRewrite first

```bash
modernize dry-run --java-home "$JDK21_HOME" --execute-approved-build
# Review rewrite-0001/preview.json, rewrite.patch, logs and data tables locally.
modernize apply --approve-patch-sha256 '<actual patch_sha256 from preview>'
# Repeat dry-run/apply for each plan stage (e.g. 4.0, then 4.1).
```

`dry-run` and `apply` both enforce the acceptance preflight; the preview is bound to manifest, contract and baseline result hashes. `dry-run` executes the pinned Maven `rewrite:discover` and `rewrite:dryRun` goals. It refuses stale output and source changes. `apply` runs `git apply --check` and applies exactly those reviewed bytes. Under Java preserve mode, a lexical Java-version change is rejected; protected tests may not be touched. Security / dependency / ordinary test edits require review. An aggregate top-level patch is expected; multiple module patches, binary/rename/unsupported diff formats fail closed. Inspect diagnostics: empty patch ≠ successful migration, discovery ≠ licensing or compatibility proof. If the recipe produces an unacceptable patch, adjust the recipe in a new reviewed session (automatic repair or re-planning is not implemented). The tool does not invoke `rewrite:run` again; exact dry-run patch application avoids changing the approved diff due to a second execution. If your project has a plugin-specific patch format that does not apply cleanly, stop and report the error.

## 5. Scan, remediate, and require each response

```bash
modernize capture --side target --execute-approved-build
modernize scan --phase POST_REWRITE
modernize acceptance-template
# Complete newly discovered acceptance mappings; freeze again and rerun baseline as needed.
modernize response-template
```

The post scan also scans baseline against the actual target dependency graph; old findings remain in the append-only manifests. `SYSTEM-TARGET-VERSION` flags a composite's patch version mismatch; `SYSTEM-KNOWLEDGE-COVERAGE-GAP` flags uncovered version ranges. The agent may repair target code and approved POM pinning; keep Java target. Use L1 exact, L2 conditional, L3 reasoning, L4 validation-first (no speculative patch). A validation-only rule with reproduced incompatibility needs a separate reviewed repair decision. If changes alter line numbers, newly discovered locations may become additional tasks; review them instead of dropping previous tasks. New test needs return to original baseline. Repeat target capture/scan after edits, freeze any new tests, rerun baseline if changed, and verify target. Use a fresh response template for the final manifest; complete all tasks or explicitly mark blocked. Submission accepts a partial response for tracking but approval rejects missing tasks or acceptance rows. Revised full responses get new immutable ledger directories; latest reviewed ledger only.

```bash
modernize verify --side target --java-home "$JDK17_HOME" --execute-approved-build
modernize effective-java --side target --java-home "$JDK17_HOME" --execute-approved-build
modernize response-template
# Agent fills the template with one response per task_id. No fake tests.
modernize submit --responses /absolute/path/agent-response.json
# Operator checks all claims and test-case mapping; only then approve returned ledger hash.
modernize review --approve-ledger-sha256 '<actual sha256>'
modernize report
```

Example response row (actual IDs and paths required):

```json
{"task_id":"T-<actual-id>","rule_id":"JCK3-NULL-PRIMITIVES-001","decision":"CHANGE_NEEDED","reason":"Baseline actual mapper accepts explicit null; preserve this behavior locally.","changes":["src/main/java/lab/JsonCodec.java"],"evidence":[{"side":"baseline","path":"src/main/java/lab/JsonCodec.java","line":9},{"side":"target","path":"src/main/java/lab/JsonCodec.java"},{"side":"evidence","path":"test-baseline-0001/test-result.json"}],"tests":[".|lab.JsonCodecContractTest|explicitNullPreservesLegacyDefault"],"acceptance":[{"case_id":"T-JCK3-01","disposition":"TEST","reason":"Application call path and baseline/target evidence reviewed.","evidence":[{"side":"evidence","path":"test-baseline-0001/test-result.json"},{"side":"evidence","path":"test-target-0001/test-result.json"}]}]}
```

Allowed decision values `CHANGE_NEEDED`, `NO_CHANGE`, `NOT_APPLICABLE`, `BLOCKED`, `VALIDATION_REQUIRED`. `CHANGE_NEEDED` means a change was actually observed between baseline/target and must name files. `NO_CHANGE`/`NOT_APPLICABLE` need evidence and rationale. Evidence side `baseline` / `target` references source files (relative paths); `evidence` references allowlisted session JSON. Agent does not set `COMPLETED`; operator review + verification computes closure. A missing/duplicate/wrong task or acceptance ID cannot pass. Each acceptance row requires case-specific evidence and rationale matching its frozen disposition. Evidence is hashed and tied to current target/baseline; semantic correctness remains operator-reviewed. Shared changes/test evidence can support multiple tasks but each response is required.

## 6. Completion and limitations

`PASS_SCOPED` requires all recipe stages approved, actual source/target graph scoped and exact Boot version, effective compiler Java policy, baseline/target executed tests, every baseline passed case present and passed in target, identical protected test bytes, every task response reviewed, every applicable required test mapping executed, and every task/acceptance pair closed. `BLOCKED` or CLI exit 3 means not complete. Raw Maven log/JUnit XML retained locally. `report` emits blocked evidence summary when prerequisites missing. `PASS_SCOPED` does not establish complete production runtime compatibility, deployment settings, external profiles, coverage or performance. Maven capture is per discovered POM and requested profile, not full reactor attestation. API/metadata comparisons are supplemental candidates. The gate currently covers Maven/JUnit behavior tests; existing v0.13 runtime observation importer and benchmark remain separate, not integrated as automatic final-gate A/B HTTP or performance evidence. No official Claude Code plugin lifecycle hook tested; agent adapter is a standalone skill and CLI. No complete automatic audit of every installed Recipe. 15 potential coverage overlaps are labeled, all 100 original rules retained pending pinned recipe evidence. The held MyBatis parameter-mismatch anecdote is not added. Legacy scanner-only `resolve_evidence.py` and its `0.13` report schema remain supported; use `modernize.py` for actual migration.

## 7. Verification status

The release verification environment had Git, Python and Java 21 but no Maven; no real OpenRewrite, Spring Boot application, or Claude Code run was performed for this release. Run the tool on a trusted Maven project in your real Maven environment. The separate Migration Lab is not included in this archive. Unit tests and mocked execution are engineering evidence only. Recipe docs: https://docs.openrewrite.org/reference/rewrite-maven-plugin ; https://docs.openrewrite.org/running-recipes/running-rewrite-on-a-maven-project-without-modifying-the-build ; https://docs.openrewrite.org/recipes/java/spring/boot4/ .

## Jackson precision and exception policy

`JCK3-NULL-PRIMITIVES-001` now contains exact single-feature remediation, including Boot property, local builder and ObjectReader, plus the reverse strict-source case. Only after resolving the actual mapper and testing the old behavior. Compare non-target feature values immediately before/after the isolated fix (record the evidence in the task response); independently approved changes to other features must have their own rule/test. Reuse frozen baseline tests for explicit null, missing properties, wrappers, creator/record (if used), and unrelated-feature canaries. See `JACKSON-EFFECTIVE-CONFIG.md`.

The C07 dry-run preview includes `jackson_compatibility`. It reconstructs the candidate patch in a temporary local Git work directory, so nested YAML changes are reviewed with surrounding context. The normal `apply --approve-patch-sha256` cannot approve a broad compatibility candidate. If there is a genuine, separately reviewed multi-feature exception, a local operator may run:

```sh
modernize apply --approve-patch-sha256 "$PATCH_SHA" \
  --approve-jackson-patch-sha256 "$PATCH_SHA" \
  --jackson-exception-reason 'Reviewed justification and affected feature scope'
```

The ordinary path should instead use the precise fix. Do not hand-edit an approved patch. If a composite recipe is blocked, preserve the preview and start a fresh reviewed plan with appropriate recipes; the workflow does not include a recipe-plan revision mechanism.

For C11, use `modernize jackson-policy` to inspect current baseline/target differences. `report` rechecks the actual target, including Agent changes. An exception at the Recipe stage does not automatically carry over to the final project. If separately approved by the operator after reviewing the final current target and all affected behaviors:

```sh
modernize report --approve-jackson-target-sha256 "$TARGET_SNAPSHOT_SHA" \
  --jackson-exception-reason 'Reviewed justification and affected feature scope'
```

These options are deliberately separate from normal approvals and require the exact current fingerprint and nonblank reason. They never bypass any other gate. Store approval details locally; never expose sensitive content. The guard detects conservative candidates in changed/new local production files, including common Java, properties, nested YAML and deployment env names. Byte-identical inherited candidates are listed separately. Changed files containing existing broad settings also require review; comments or lookalike symbols can be false positives. External/runtime-only settings, ignored files, generated configuration, reflection and aliases are not comprehensively resolved. This is a preventive policy, not proof of effective configuration or non-target feature equivalence. Those remain Agent + baseline/target test responsibilities. The standalone historical scanner does not perform the final migration gate.
