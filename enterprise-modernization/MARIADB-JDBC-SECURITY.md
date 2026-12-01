# MariaDB JDBC enterprise security policy

Policy ID: `SYSTEM-MARIADB-JDBC-SECURITY`. Applies independently of Spring Boot upgrade route and component version transitions.

- Artifact: `org.mariadb.jdbc:mariadb-java-client`.
- Enterprise minimum: 3.5.10 inclusive. **Separate known-unsafe exclusion: 3.5.10** (CONJ-1345). Prefer 3.5.11, the fixed 3.5.x release, or an approved compatible newer stable release. The floor is an enterprise policy, not the affected range of a single CVE. Meeting this policy does not guarantee absence of other vulnerabilities.
- Check actual Maven resolved dependency trees in each captured module/profile, including direct, transitive, BOM-managed and test dependencies. No new driver is added if not used. Missing graph means NOT_EVALUATED, never a verified absence. Unknown version qualifiers require resolution; do not infer that snapshots, RCs or vendor suffixes are safe.
- Baseline finding is a remediation work item, not a reason to prevent migration from starting. Minimize exposure when executing legacy tests: use dummy credentials and a trusted test database; avoid logging JDBC URLs and credentials. Keep evidence local.
- During characterization, assess the affected scope and existing database regression tests; do not modify baseline production POM. During target remediation, correct effective dependency versions, including explicit old declarations or Spring-managed versions. Do not modify unrelated dependencies. Do not downgrade an already compliant version. A dependency absent from the target resolved scope is not added solely for this policy; review removal as part of ordinary migration behavior.
- For a Spring Boot parent-managed dependency, use the parent BOM property where effective (verify its name and precedence):

```xml
<properties>
    <mariadb.version>3.5.11</mariadb.version>
</properties>
```

- For imported BOMs without the parent, a local property override alone generally does not change imported BOM entries. Override the managed dependency in the appropriate parent/module `dependencyManagement`:

```xml
<dependencyManagement>
    <dependencies>
        <dependency>
            <groupId>org.mariadb.jdbc</groupId>
            <artifactId>mariadb-java-client</artifactId>
            <version>3.5.11</version>
        </dependency>
        <!-- retain existing imported BOMs and other managed dependencies -->
    </dependencies>
</dependencyManagement>
```

If a direct dependency explicitly declares an older version, update/remove that override as appropriate. Do not add a second dependency declaration. For multi-module projects check all modules; use the narrowest shared management scope that actually reaches affected modules. These examples are alternatives, not unconditional edits.

- Use normal Maven resolution through existing `settings.xml` / Nexus. If the required version cannot be resolved, report the artifact and repository diagnostic; do not silently use an unsafe version. No offline preload requirement. Do not alter approved repositories. No automatic POM patching; Agent makes the change in target and submits evidence.
- Re-capture the actual target dependency graph after edits. Use `dependency:tree` and effective POM as appropriate; retain existing connection/query/transaction tests and verify credential redaction with dummy credentials where relevant. A declared property or Agent assertion is insufficient. C11 independently evaluates every resolved target MariaDB version, and blocks verified delivery for any violation, including in Flexible mode. Existing graph attestation and snapshot gates remain in force. Scope is captured Maven modules/requested profiles, not every possible profile, shaded JAR or external deployment.

Sources (checked 2026-12-01):
- [CONJ-1345](https://jira.mariadb.org/browse/CONJ-1345) — password in JDBC URL regression introduced in 3.5.10.
- [Connector/J 3.5.11 release](https://github.com/mariadb-corporation/mariadb-connector-j/releases/tag/3.5.11) — fix for CONJ-1345.
- [CVE-2026-55856](https://github.com/advisories/GHSA-g9jj-cgmh-9f38) — separate cleartext password disclosure; branch-specific patched versions include 3.5.9. The enterprise floor remains stricter.
