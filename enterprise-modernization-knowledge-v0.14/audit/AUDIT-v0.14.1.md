# Enterprise Modernization v0.14.1 — Jackson precision fix / audit

## Scope

Based on the delivered v0.14 ZIP. C01–C13 architecture, catalog of 100 rules, existing 135 NOT_RUN knowledge acceptance cases and scanner logic unchanged. Comparison against original ZIP verified all other YAML rule objects equal; main scanner, detectors, router, catalog and policy JSON byte-identical. Legacy scanner fixtures unchanged. Only the Jackson null rule was edited; historical pack/session identifiers remain v0.14 for compatibility. No new MyBatis rule.

## Implemented

- Self-contained feature-specific remediation for `JCK3-NULL-PRIMITIVES-001`: Boot property, local Jackson 3 builder, per-reader, reverse strict behavior and no-change cases. Separate approval for broad `use-jackson2-defaults` / `configureForJackson2()`; preserve unrelated features. Agent guidance reads the precise solution and normative documents.
- Guard reconstructs actual candidate dry-run patch in a temporary Git directory and checks changed/new production files. Normal patch approval does not authorize broad mode. Final gate rechecks the actual target against baseline, including Agent edits. Exception requires exact patch or final snapshot SHA-256 plus separate reason; does not bypass other gates. Unchanged inherited broad candidates are reported. Changed files with broad candidates require review even for unrelated edits; conservative candidates are not runtime proof.
- Migration Lab: 4 → 11 JUnit cases, with boolean, boxed Integer, creator/record explicit null and missing values, and unknown-property policy canary; original exact serialization order and strict/lenient tests retained. Baseline fixture now explicitly ignores unknown properties independently of null behavior. Null task mapping includes non-target behavior canaries. No target repair pre-written.

## Executed verification

| Verification | Result |
|---|---|
| Existing tool suite + 17 new policy tests | 239/239 PASS |
| Existing report tests | 7/7 PASS |
| Total Python automated tests | 246/246 PASS |
| Knowledge policy validator | PASS: 100 rules, 135 design-time cases, 100 execution plans |
| Actual Git patch preview/apply with separate exception | PASS (new automated test) |
| Actual fresh Lab worktree initialization | PASS |
| Actual `modernize jackson-policy` on unchanged fixture then target-only nested YAML | PASS (no risk, then review required; baseline untouched) |
| Actual Maven/OpenRewrite/Jackson runtime and 11 JUnit cases | NOT_RUN — Maven unavailable in this environment |
| Official Claude Code Agent | NOT_RUN |

No claims of successful Spring Boot upgrade or behavior equivalence until baseline/target Maven verification. Test expected values are fixture assertions, not measured results. Tool tests are local Python/Git and existing AST suite; no independent external model audit.

## Residual limits

Guard is a local lexical/structured candidate policy, not effective runtime config analysis. It may over-report lookalikes or changed files with existing broad settings and does not guarantee detection of reflection, aliases, ignored/generated/external config, runtime overrides, or arbitrary deployment expressions. Selected behavior canaries do not prove every unrelated feature unchanged; actual Agent must capture effective feature evidence around the isolated fix. No exception can replace required tests. An unavailable/rejected composite recipe still requires a fresh reviewed plan; no new plan revision mechanism. Use a fresh migration session for updated protected tests. Internal folder remains `enterprise-modernization-knowledge-v0.14` deliberately, archive version v0.14.1.

## Sources checked

- Spring Boot Jackson auto-configuration tests: https://github.com/spring-projects/spring-boot/blob/main/module/spring-boot-jackson/src/test/java/org/springframework/boot/jackson/autoconfigure/JacksonAutoConfigurationTests.java
- Jackson 3 migration guide: https://github.com/FasterXML/jackson/blob/main/jackson3/MIGRATING_TO_JACKSON_3.md
- ObjectReader 3.0.0 API: https://javadoc.io/static/tools.jackson.core/jackson-databind/3.0.0/tools.jackson.databind/tools/jackson/databind/ObjectReader.html
