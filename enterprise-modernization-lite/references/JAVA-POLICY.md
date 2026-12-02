# Java version policy — RUNTIME-JAVA-PARAMETERIZED

Default: preserve the original application Java release. Ask before changing it. The JDK running Maven/OpenRewrite may differ from the product compiler release or deployment JDK.

- Inspect the source and final effective `java.version`, `maven.compiler.release`, `maven.compiler.source/target`, toolchains, CI JDK and Docker/runtime JDK as relevant. Revert or correct unapproved recipe-induced changes without overwriting unrelated user edits.
- Compare actual resolved components and target Java with `compatibility/java-minimums.json` (reference only). Boot 4 needs Java 17 minimum; jOOQ OSS 3.20+ needs Java 21 (check edition and coordinates). Unknown private-library minima or bytecode are not proof of compatibility.
- Verify the selected build/test Java; if tool JDK is higher, compile to the selected release and run on the actual product JDK where needed. Check suspicious classfile versions (major = Java feature + 44) when relevant, not an exhaustive mandatory bytecode scan.
- Known incompatibility: discuss an approved compatible dependency/target or Java change; no silent JDK upgrade. Missing runtime evidence: record UNKNOWN and continue independent work. Report FAIL for a confirmed violation. No claim of verified migration with unresolved Java policy.
