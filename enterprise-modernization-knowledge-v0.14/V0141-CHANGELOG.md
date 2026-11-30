# v0.14.1 — Jackson precision fix

Scope: one existing rule (`JCK3-NULL-PRIMITIVES-001`), Agent guidance, broad-compatibility guard, regression fixture. C01–C13 unchanged; no new scanner rule or deeper static analysis. Session schema, internal pack directory and historical scanner IDs remain v0.14 for compatibility. Use a fresh migration session for the expanded frozen tests.

## Rule changes

- Explicit Spring Boot property `spring.jackson.deserialization.fail-on-null-for-primitives=false`, Jackson 3 Builder `disable(DeserializationFeature.FAIL_ON_NULL_FOR_PRIMITIVES)` and ObjectReader `without(...)` for proven lenient source/strict target only. Preserve a strict source, use the corresponding true/enable/with, and do not modify an already equivalent path.
- Broad `spring.jackson.use-jackson2-defaults=true` / `configureForJackson2()` are exceptions, not normal fixes. No automatic patch. Keep all unrelated features unless another independently justified change is approved.
- Agent reads concrete rule-local remediation plus normative Jackson and evidence guidance. Test explicit null, missing, primitive, wrapper, actual creator/record paths and non-target features. Retain tests.

## Guard

`tools/jackson_guard.py`: conservative candidate policy reused by `workflow14.py` during dry-run and apply, and by `modernize.py report` via quality gate. Normal approval cannot bypass a candidate. Exceptions require distinct explicit approval for the exact patch SHA-256 or current final target snapshot and a reason. The final report records exception and candidate details. Byte-identical inherited candidates are reported but do not trigger the new-change gate. A changed file with a broad setting may require review even if its broad setting is unchanged; this is intentional conservatism. `modernize jackson-policy` gives a read-only preview. See V014-WORKFLOW.md for CLI.

No runtime effective-value resolution, exhaustive deployment scanner, or semantic security boundary is claimed. Missing external/profile settings still require actual evidence. Do not use an exception to avoid a failing characterization test.

## Lab

Expanded original 4 JUnit cases to 11: explicit null boolean/boxed Integer, explicit null and missing creator/record cases, and unrelated unknown-property policy. Original exact JSON order and strict/lenient behavior tests retained. Mapping includes both unrelated canaries for the null rule. Fixture baseline is deliberately configured to ignore unknown fields, independently of null behavior; this is a test fixture change, not an assumption about customer projects. All Java assertions are unexecuted until Maven runs on the exact source/target versions. No target repair is pre-written.

## Upstream evidence

- https://github.com/spring-projects/spring-boot/blob/main/module/spring-boot-jackson/src/test/java/org/springframework/boot/jackson/autoconfigure/JacksonAutoConfigurationTests.java
- https://github.com/FasterXML/jackson/blob/main/jackson3/MIGRATING_TO_JACKSON_3.md
- https://javadoc.io/static/tools.jackson.core/jackson-databind/3.0.0/tools.jackson.databind/tools/jackson/databind/ObjectReader.html

Official documents support the feature/API; they do not establish the effective behavior of any migrated project. Exact dependency and runtime tests remain required.
