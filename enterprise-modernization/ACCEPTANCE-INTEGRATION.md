# Knowledge Acceptance Integration — v0.14.5

## Purpose

Every rule task must account for the acceptance specifications attached to its rule. The source catalog `acceptance-cases.yaml` is unchanged: 135 specifications, all global `actual_result: NOT_RUN`. There are 120 rule-specific cases for 92 rules and 15 session-level Java/policy cases. Eight rules have no case specification; their existing rule verification requirements still apply, and the report identifies them. A session result is not a global knowledge acceptance result.

## Contract and lifecycle

1. `modernize scan --phase BASELINE` attaches full acceptance specifications to each task and adds two global policy tasks. Every `(task_id, case_id)` is independent. Cases are attached even to negative/unresolved tasks; applicability is not inferred from a negative search. `TASKS.md` indexes the case IDs; `manifest.json` includes scenarios and expected observations.
2. `modernize acceptance-template` generates `acceptance-template-NNNN/contract-template.json`. The `tests` array maps task IDs to test files and exact Maven JUnit IDs. The `acceptance` array maps each task/case pair to one disposition, a substantive reason, and a list of exact test IDs (when disposition is TEST). Existing frozen mappings are carried forward. New rows default to BLOCKED with empty reason; the operator must resolve them before Rewrite.
3. Add or reuse meaningful application tests based on the specified given/expected observations. Verify source and target version, effective configuration, actual call path, module and profile. Share a test across multiple case IDs only when its assertions actually cover each scenario. A reviewer must verify this; the tool cannot prove semantic relevance. Do not invent test outputs. The existing test-file contract and SHA-256 protection remain in force.
4. `modernize freeze-tests --contract <edited template>` validates the mappings, freezes test sources and records the task/case contract. It permits a partial draft, but prevents removing earlier mapped TEST dispositions or test IDs. `modernize verify --side baseline ...` runs the protected tests. `dry-run` requires all known acceptance rows planned, none BLOCKED, and every mapped test passing on baseline. `apply` also checks the same acceptance preflight, bound to the exact manifest, contract and baseline result used for preview.
5. After Rewrite, rescan and regenerate the template. Prior tasks and mappings remain; assess new pairs. If tests are added, freeze the identical new test sources in both worktrees and rerun baseline/target verification, recapturing dependencies as needed. Never change baseline production files or existing frozen test expectations.
6. `response-template` emits a separate acceptance response row for every task/case pair. Each row must have `case_id`, `disposition`, `reason`, and nonempty case-specific `evidence` references. Disposition must match the frozen plan or be BLOCKED. `submit` reports missing pairs. `review` rejects incomplete responses; the operator verifies applicability, real evidence and test assertions before approving the ledger hash.
7. `report` rechecks acceptance evidence file hashes, protected sources, original gate requirements and paired test outcomes. Missing, blocked, unreviewed, skipped or failed required cases prevent PASS_SCOPED. Case statuses and test IDs appear in JSON and Markdown summaries.

## Dispositions

| Disposition | Use | Closure requirement |
|---|---|---|
| TEST | Applicable behavior scenario, or assessment scenario verified using tests | Exact frozen task test IDs, passed on baseline and target, and reviewed case-specific rationale/evidence |
| ASSESSMENT | Only specifications explicitly classified ASSESSMENT_ALLOWED in `tools/acceptance_gate.py` (policy, version, configuration or static decision) | Reviewed concrete evidence; never counts as runtime test execution |
| NOT_APPLICABLE | Given scenario demonstrably outside actual project/module/profile scope | Reviewed concrete exclusion evidence; absence of scanner hit alone is not proof |
| BLOCKED | Unknown, missing environment/evidence, or unverified required scenario | Never closed; fix blocker and re-evaluate |

Default verification mode is PAIRED_TEST_REQUIRED. The mode is a conservative workflow policy, not a modification to the knowledge claim. An ASSESSMENT_ALLOWED case may still need tests or other evidence under the original rule's verification policy. A policy scenario that is actually violated must remain BLOCKED, not be marked ASSESSMENT merely because the policy violation was detected. For cases requiring external HTTP/load/database checks, implement meaningful tests with assertions executed by Maven, if possible; otherwise keep BLOCKED. The current gate does not automatically attest separate external runtime/benchmark reports. Do not treat JUnit wrappers around fake probes or H2 as real Oracle evidence.

## Example contract (one row shown)

```json
{
  "tests": [{"task_id":"T-actual-task-id","files":["src/test/java/lab/JsonCodecContractTest.java"],"cases":[".|lab.JsonCodecContractTest|explicitNullPreservesLegacyDefault"]}],
  "acceptance": [{"task_id":"T-actual-task-id","case_id":"T-JCK3-01","disposition":"TEST","reason":"Actual application mapper accepts explicit null on baseline; assert its original behavior.","tests":[".|lab.JsonCodecContractTest|explicitNullPreservesLegacyDefault"]}]
}
```

The real template includes all pairs; this example is not a complete contract. A session may contain more pairs than 135 because one rule can have multiple module work packages or system policy tasks (not one task per location). Scope negatives and global policies also require explicit assessment. The eight rules without specifications still retain original rule tasks/test policy. The closure percentage is not code coverage or knowledge accuracy: it includes reviewed assessments and N/A cases separately from paired tests. Inspect `acceptance.counts`, `distinct_case_ids`, `total_task_case_pairs`, `rules_without_cases` and `cases` in the report.

## Operational boundary

Use a fresh session for new migrations; legacy location-based task sessions cannot be resumed. See [TASK-AGGREGATION.md](TASK-AGGREGATION.md) for the additional finding_groups and finding_reviews contract. Every applicable context must be covered by the task-level acceptance mappings; no omission by aggregation. Legacy scanner-only tools do not run this acceptance gate; use `tools/modernize.py`. Local evidence is trusted operator-controlled, not an authenticated or tamper-proof audit service. Existing Java, Maven, OpenRewrite, Jackson, baseline protection and approval checks remain mandatory. The operator must independently assess semantics; the program only checks mappings, status and evidence integrity within its scope. No auto-generation of Java tests or autonomous Agent launch is implemented.
