# Task aggregation — v0.14.5

## Contract

The full workflow uses `rule-module-v1`. A normal Task ID is derived from rule ID and module coordinate, not a line number. Ambiguous/unresolved coordinates are kept separate by declared module directory when known; unknown directory remains an unresolved scope. System tasks keep their existing specific policy/coverage-gap keys. A Task is an analysis/remediation work package, not proof of a single fix or shared runtime context. Scanner-only routing is unchanged.

`manifest.json` retains every observation returned by the scanner, including original location, detector metadata, phase, status and applicability. Exact duplicate observations are coalesced; distinct observations, including historical baseline and target, remain. `finding_id` identifies a location-bearing observation (including phase and evidence, not a persistent semantic identity of a Java symbol). `locations` lists distinct paths/line references for each work package. `TASKS.md` is a compact index; `manifest.json` is the detailed source. `work_kind=REVIEW_ONLY` separates work packages without a DETECTED observation; these still require review, not automatic exclusion. `task_stats` / manifest `stats` distinguish tasks, distinct locations per rule/module, location observations, multi-observation tasks and candidate/review-only tasks. Counts across phases are historical, not current defect counts.

The full `modernize scan` requests an uncapped declarative candidate list (previously 200 per rule); standalone scanner keeps the prior cap. Other scanner bounds and coverage limitations are unchanged. Aggregation cannot recover findings that the scanner never discovers. Do not claim full recall, full semantic analysis, or proof of compatibility from this feature.

## Before Rewrite

`acceptance-template` now emits a `finding_groups` array, in addition to the original `tests` and `acceptance` arrays. A work package with more than one location-bearing observation requires a partition of **all** of its finding IDs. The template supplies one unresolved group for new observations. Inspect the underlying locations and runtime context; split into distinct mapper, datasource, persistence unit, profile, security chain, API or other semantic contexts as needed. Reuse one group only where evidence supports shared behavior and verification. Do not use blanket N/A for unknown scope. Single-observation tasks use the original task/case requirements.

Example group row (illustrative IDs, use generated IDs):

```json
{
  "task_id": "T-actual",
  "observation_ids": ["F-one", "F-two"],
  "disposition": "TEST",
  "reason": "Both endpoints use the same verified mapper and the mapped assertion covers both paths and applicable acceptance scenarios.",
  "tests": [".|app.MapperTest|nullInput"]
}
```

Each group has a nonempty reason and one of TEST, ASSESSMENT, NOT_APPLICABLE or BLOCKED. TEST requires exact IDs from the task's frozen test mapping. ASSESSMENT cannot replace a REQUIRED_IF_APPLICABLE task's paired tests. The task's original acceptance case requirements independently remain in force. For each group, explain the relevant acceptance scenarios and any exclusions, and map all needed tests; use additional tests for differing contexts. A task/case pair can refer to multiple test IDs. A group-level rationale is not an automatic proof of the semantic adequacy of its test assertions. The operator must review each context's applicability and coverage. Never downgrade a necessary acceptance test to an assessment by grouping.

`freeze-tests` allows partial drafts but rejects duplicate/foreign IDs or removing prior group test coverage. `dry-run` and `apply` require full, non-BLOCKED group coverage and passing frozen baseline tests. After rescan, the existing task IDs and prior observations remain. New finding IDs require extending the groups even if there is no new task or case ID. Re-run `acceptance-template` and `freeze-tests`; merge or split groups only if previous TEST mappings stay protected for every previously covered observation. A new line number is a new observation, not a new work package. If a new observation needs new behavior tests, create the same tests in both worktrees and verify baseline first.

## Final response and gate

`response-template` emits `finding_reviews` per task, with the exact frozen observation groups, disposition, reason and evidence. Supply concrete references for each context; review baseline and target code and relevant tests. Every observation must be accounted for; a single shared fix can cover many locations, but independent contexts may need distinct repairs/tests. A group can be BLOCKED but may not be closed as such. `submit` reports missing group reviews. `review` refuses incomplete group plans or reviews. `report` validates the plan and reviews, rechecks referenced evidence and both-side test outcomes, and reports group issues in addition to all original gates. The JSON summary includes original observations, finding IDs, frozen group plan and response evidence. Scope groups are local operator-reviewed contracts, not autonomous proof of semantic equivalence. The per-case mapping remains at task level, with per-context relevance verified by operator review; no automated case-by-context proof or independent Agent execution is added.

## Upgrade and operational limits

Start a **fresh session**. Older task IDs/ledgers/contracts cannot be converted automatically; previous sessions are explicitly rejected. Copy the updated Agent Skill as well. Maven/online-offline policies, symlink restrictions, original 100 rules, 135 acceptance specifications and Jackson guards are otherwise unchanged. No automatic resolution of disappeared findings, automatic split/merge by call graph, task pruning based on a negative search, or automatic repair loop is implemented. For large manifests, Agent should process rule/module packages sequentially or in batches rather than re-read the entire manifest on every task. Source files/logs remain local. Grouping can lower repeated analysis, not guarantee a specific reduction in runtime/Token consumption.
