# Enterprise Modernization v0.14 — Engineering Audit

## Scope and results

- Reopened and extracted v0.13 pack/lab. Nine original rule YAMLs remain byte-identical; original catalog contains 100 rules. New gap-policy file classifies 15 possible Recipe overlaps and 71 rules requiring behavior tests when applicable. The 15 are not removed or claimed covered; actual pinned recipe coverage is unproven. 18 rules have unspecified severity in this policy (no fabricated severity).
- 193 inherited Scanner/Router tests passed; 29 new workflow unit tests passed; 7 inherited report tests passed: **229 tests**. The inherited scanner-only report schema remains 0.13 by design. The new staged CLI is 0.14.
- Separate synthetic CLI integration smoke passed all expected exit codes: real Git initialization/worktrees, source graph ingestion, ordered plan, pre-scan, contract freeze, two approved patch stages, target capture/re-scan, submission, rejected incomplete approval, BLOCKED report, revised complete response, reviewed synthetic PASS_SCOPED. 108 synthetic task entries. Maven, JDK output, test XML and Agent responses were simulated by test doubles; **not evidence of actual migration or runtime behavior**. First smoke exposed evidence directory prefix collision; fixed by matching numeric directory names; rerun passed. All logs local, no actual source migration asserted.
- A runnable single-module Jackson fixture with four JUnit assertions was created; Git fixture initialization was actually run. Real `mvn clean verify`, real OpenRewrite recipe discovery/dry-run, Spring Boot 4.1 target behavior, official Claude Code plugin integration are NOT_RUN because Maven and pinned artifacts are unavailable in this environment. Real baseline/target expected JSON must be tested in user environment.

## Deliberate design decisions / remaining limitations

1. C01–C13 are retained as responsibilities, implemented in a staged CLI plus reusable modules rather than 13 independently deployed services. C07 applies exact approved OpenRewrite dry-run patch using Git after `git apply --check`, not a second `rewrite:run`; unsupported patch formats fail closed. Stage review must inspect actual recipe logs/edition/licensing. Java-preserve lexical guard may reject harmless changes; no silent bypass. Actual recipe version is explicitly pinned by operator. Composite route is inferred; supplemental candidate coverage is not fully automatic and may require vetted extra recipe. Exact target patch version separately verified. Unsupported or unavailable recipes remain blockers.
2. C04 original rules preserved until local execution confirms complete Recipe coverage; existing v0.13 scanner remains as read-only subsystem. No new MyBatis scalar/XML mismatch rule was introduced.
3. C06/C10 protect identical bytes for mapped test sources and fixtures, and use fresh Surefire/Failsafe XML. This is a strict first implementation: version-specific test adapters/approved expected behavior changes, automatic semantic proof of test relevance, HTTP A/B and load-test gate integration are not implemented. Evidence references and test mapping require human review. Maven build logs and XML may contain sensitive data; local only. Scoped gate is not production certification. External runtime, effective Spring profiles, CI/Docker deployment compatibility and performance are not independently proved.
4. C08 keeps all observed tasks including disappearing hits, scope negatives and unknowns. Some scopes/line shifts may create redundant tasks rather than silently omitting work; no complete call graph/DI analyzer added. C09 adapter is standalone and does not directly launch an Agent; real model judgment and official plugin lifecycle remain untested. C12 is local trusted evidence store, not tamper-proof authorization service. Only latest approved ledger and current graph/scan/test snapshots count. Agent responses alone cannot declare success.
5. Mac/Linux Maven capture only; requires approved Maven cache/Nexus, Git clean root, real JDK17 for verification if preserving Java17. Non-recursive per-POM capture may require prepared reactor artifacts. Gradle/Windows automated workflows and remote build environments not implemented. No real user feedback from v0.14 yet.

## Reproduce

From pack: `python3 -m unittest discover -s tests -v`. From lab root: `python3 -m unittest test_summary_report -v`. Synthetic CLI smoke: `python3 scanner/enterprise-modernization-knowledge-v0.14/tests/fixtures/smoke_cli.py --lab-root "$PWD" --output /new/synthetic-output` (test doubles only). For real Maven execution, follow `migration-lab/README.md` and `V014-WORKFLOW.md`.

## Sources checked for executor design

- https://docs.openrewrite.org/reference/rewrite-maven-plugin — `discover`, `dryRun`, `recipeArtifactCoordinates`, top-level patch or per-module with runPerSubmodule.
- https://docs.openrewrite.org/running-recipes/running-rewrite-on-a-maven-project-without-modifying-the-build — pinned Maven plugin invocation.
- https://docs.openrewrite.org/recipes/java/spring/boot4/upgradespringboot_4_0-community-edition/ — ordered composite; no local availability proof.
- https://docs.openrewrite.org/recipes/java/spring/boot4/ — edition-specific coverage and JDK-changing recipe risk.
