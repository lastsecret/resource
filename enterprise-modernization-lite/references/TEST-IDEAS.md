# Optional focused test ideas

These 135 source-derived examples are design references, not executed tests or a required suite. Search by Rule ID, choose only relevant scenarios, and adapt inputs to actual project callsites. For Java/general policy examples, check declarations/effective versions before deciding if a runtime test is useful.


## WEB-UNDERTOW-001
- `T-UTW-01`: 3.5 app excludes Tomcat and brings Undertow starter → Select a supported server before claiming Boot 4 compatibility

## WEB-UNDERTOW-002
- `T-UTW-02`: Undertow worker=16, Tomcat max threads=16 → must NOT automatically declare equivalent throughput; compare same-load measurements

## WEB-UNDERTOW-003
- `T-UTW-03`: encoded slash and oversized headers + reverse proxy → compare 3.5 and 4.0 normalized response/status/security outcome

## WEB-UNDERTOW-004
- `T-UTW-04`: many slow synchronous HTTP requests and health probe concurrently → health response and load resource metrics; no ungrounded PASS

## HIB7-NATIVE-DATETIME-001
- `T-HIB-01`: Oracle nativeQuery scalar temporal + no result mapping + java.sql.Date cast → compare actual result runtime classes and exceptions
- `T-HIB-02`: JPQL @Query mapped Entity LocalDate with no nativeQuery → do not assert native temporal default rule applies

## HIB7-ORACLE-DATE-002
- `T-HIB-03`: Oracle DATE contains 2026-01-01 23:59:59, Java LocalDate → verify source+target Oracle JDBC actual read and truncated time semantics
- `T-HIB-04`: H2 MODE=Oracle instead of Oracle DB → cannot count as real Oracle JDBC / database proof

## HIB7-CASCADE-MAPSID-003
- `T-HIB-05`: @MapsId child transient, cascade absent → measure exact inserts and failure / correct FK

## HIB7-DETACHED-004
- `T-HIB-06`: entity detached, refresh after closed persistence context → compare exception behavior before/after

## HIB7-RAW-HQL-005
- `T-HIB-07`: createQuery("from X, Y") without result type → confirm error and explicit query repair result shape

## HIB7-IMMUTABLE-006
- `T-HIB-08`: @Immutable bulk update and no explicit property → detect changed default and do not silently add allow

## HIB7-STATELESS-007
- `T-HIB-09`: StatelessSession + batch_size + L2 enabled → validate batch SQL counts and cache consistency

## HIB7-ORACLE-DDL-009
- `T-HIB-10`: Oracle float/double with DDL auto update → produce DDL diff, require explicit approval before DB schema change

## HIB7-ARRAY-010
- `T-HIB-11`: MariaDB basic array with existing VARBINARY rows → old-row read and new-row write checked; no implicit schema migration

## SB4-MODULAR-001
- `T-SB4-01`: Flyway library alone without Boot 4 Flyway starter → identify missing auto config; recommend appropriate module

## SB4-PACKAGE-002
- `T-SB4-02`: old Boot AutoConfiguration Jackson import → point to verified target symbol and compilation evidence

## SB4-TEST-003
- `T-SB4-03`: direct spring-security-test, no starter-security-test → evaluate missing boot test support and actual security tests

## SB4-PROPERTIES-004
- `T-SB4-04`: legacy property only present in unavailable external config → UNKNOWN not ABSENT and no assumed default

## SB4-JACKSON-MODULE-005
- `T-SB4-05`: custom classpath module before/after → measure effective registered modules; not global unconditional disabling

## SB4-HTTP-CONVERTER-007
- `T-SB4-06`: custom HttpMessageConverter Bean → client vs server contract verifies behavior

## SB4-ACTUATOR-009
- `T-SB4-07`: actuator in secured k8s deployment → verify no unexpected health exposure or probe failure

## SB4-SECURITY-011
- `T-SB4-08`: custom session Jackson 2 serialization → old session/token decode and new session handling tested

## SB4-TOMCAT-WAR-014
- `T-SB4-09`: WAR to external Tomcat 11 → runtime starter packaging and deployment result tested

## MYB4-STARTER-001
- `T-MYB4-STARTER-001`: Source Spring Boot 3.5.x project with feature signal org.mybatis.spring.boot:mybatis-spring-boot-starter; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: dependency convergence; context startup; mapper select; compare target; never auto-apply patch
- `T-MYB-NEG-NO-MYBATIS`: Project has no MyBatis or MyBatis-Plus artifact and no mapper usage → Rule is NOT_APPLICABLE; no dependency addition

## MYB4-MAPPER-002
- `T-MYB4-MAPPER-002`: Source Spring Boot 3.5.x project with feature signal @MapperScan; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: mapper bean count; mapped statement list; SQL smoke with parameters; compare target; never auto-apply patch

## MYB4-HANDLER-003
- `T-MYB4-HANDLER-003`: Source Spring Boot 3.5.x project with feature signal TypeHandler; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: null, non-null, enum unknown, DATE/TIMESTAMP read-write golden records; compare target; never auto-apply patch

## MYB4-CONFIG-004
- `T-MYB4-CONFIG-004`: Source Spring Boot 3.5.x project with feature signal mybatis.configuration.*; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: config effective dump; same input field mapping, timeout and cache behavior; compare target; never auto-apply patch
- `T-MYB-OVERRIDE-CONFIG`: Project config-location + custom ConfigurationCustomizer overrides framework property → Use effective runtime value and flag uncertainty; never blindly write mybatis.configuration.*

## MYB4-MULTIDS-005
- `T-MYB4-MULTIDS-005`: Source Spring Boot 3.5.x project with feature signal SqlSessionFactoryBean; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: write to correct datasource; nested rollback; read-only tx; jar packaging; compare target; never auto-apply patch

## MYB4-BATCH-006
- `T-MYB4-BATCH-006`: Source Spring Boot 3.5.x project with feature signal ExecutorType.BATCH; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: batch row counts; generated keys; commit/rollback; duplicate-key partial failure; compare target; never auto-apply patch

## MYB4-SQL-007
- `T-MYB4-SQL-007`: Source Spring Boot 3.5.x project with feature signal <if>; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: SQL with parameter set; explain on real dialect; rows, order, pagination; compare target; never auto-apply patch

## MYB4-RESULT-008
- `T-MYB4-RESULT-008`: Source Spring Boot 3.5.x project with feature signal resultMap; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: result object JSON; null column; joined duplicate names; constructor mapping; compare target; never auto-apply patch
- `T-SRC-EXPLICIT-SETTING`: Source map-underscore-to-camel-case=false explicitly; new default differs in hypothetical environment → Preserve effective false and measure, never blindly enable camel case

## MYB4-PLUS-009
- `T-MYB4-PLUS-009`: Source Spring Boot 3.5.x project with feature signal com.baomidou:mybatis-plus*; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: startup; CRUD; pagination count; optimistic locking; logical-delete; compare target; never auto-apply patch

## SEC7-DSL-001
- `T-SEC7-DSL-001`: Source Spring Boot 3.5.x project with feature signal HttpSecurity .and(); target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: compile; authorization matrix; filter order; compare target; never auto-apply patch

## SEC7-ACCESS-002
- `T-SEC7-ACCESS-002`: Source Spring Boot 3.5.x project with feature signal AccessDecisionManager; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: compile; same allow/deny matrix; denial response; compare target; never auto-apply patch

## SEC7-MATCHER-003
- `T-SEC7-MATCHER-003`: Source Spring Boot 3.5.x project with feature signal requestMatchers; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: anonymous,user,admin matrix; encoded path; dispatcher behavior; compare target; never auto-apply patch
- `T-SEC-DENY`: Anonymous access to /admin denied in source but allowed in candidate target → Fail quality review even when compilation and tests otherwise pass

## SEC7-METHOD-004
- `T-SEC7-METHOD-004`: Source Spring Boot 3.5.x project with feature signal @PreAuthorize(#id); target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: method call role + ownership matrix; proxy crossing; parameter name tests; compare target; never auto-apply patch

## SEC7-JACKSON-005
- `T-SEC7-JACKSON-005`: Source Spring Boot 3.5.x project with feature signal SecurityJackson2Modules; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: deserialize old sessions; roundtrip security context; reject disallowed types; compare target; never auto-apply patch

## SEC7-JWT-006
- `T-SEC7-JWT-006`: Source Spring Boot 3.5.x project with feature signal NimbusJwtDecoder; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: JWT and missing typ, JWT typ, custom typ, invalid signature, expired; compare target; never auto-apply patch

## SEC7-JWK-007
- `T-SEC7-JWK-007`: Source Spring Boot 3.5.x project with feature signal NimbusJwtDecoder.withIssuerLocation; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: JWK slow, timeout, outage; downstream thread and health impact; compare target; never auto-apply patch
- `T-SEC-JWK-TIMEOUT`: Source had default 500ms JWK fetch; target has 30s default with same outage → Flag availability behavior difference and propose scoped override only after owner review

## SEC7-OPAQUE-008
- `T-SEC7-OPAQUE-008`: Source Spring Boot 3.5.x project with feature signal introspectionClientCredentials; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: introspection request auth header; URL unsafe secret; 200/401/errors; compare target; never auto-apply patch

## SEC7-CONTEXT-009
- `T-SEC7-CONTEXT-009`: Source Spring Boot 3.5.x project with feature signal OncePerRequestFilter; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: same session subsequent request; logout; concurrent requests; compare target; never auto-apply patch

## SEC7-CSRF-010
- `T-SEC7-CSRF-010`: Source Spring Boot 3.5.x project with feature signal csrf; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: GET/POST with/without CSRF, preflight, credentials, cookie attributes; compare target; never auto-apply patch
- `T-UNKNOWN-EXTERNAL-CONFIG`: Prod security config is in inaccessible Config Server → UNKNOWN is not default, NOT_RUN is not PASS

## SEC7-TEST-011
- `T-SEC7-TEST-011`: Source Spring Boot 3.5.x project with feature signal spring-security-test; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: security test discovery; MockMvc 401/403/200; auth mock isolation; compare target; never auto-apply patch

## SEC7-AUTHZSRV-012
- `T-SEC7-AUTHZSRV-012`: Source Spring Boot 3.5.x project with feature signal spring-security-oauth2-authorization-server; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: existing refresh tokens, auth code flow, key rotation, token refresh; compare target; never auto-apply patch

## ECO4-SPRINGDOC-001
- `T-ECO4-SPRINGDOC-001`: Source Spring Boot 3.5.x project with feature signal org.springdoc:springdoc-openapi*; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: GET /v3/api-docs; Swagger UI; schema diff; error on startup; compare target; never auto-apply patch

## ECO4-SPRINGDOC-002
- `T-ECO4-SPRINGDOC-002`: Source Spring Boot 3.5.x project with feature signal OpenApiCustomizer; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: canonicalized JSON schema diff; Swagger endpoints auth; typed date/enum; compare target; never auto-apply patch
- `T-SPRINGDOC-SCHEMA`: Swagger UI loads but JSON schema loses enum response value → Fail contract review even if UI loads

## ECO4-CLOUD-003
- `T-ECO4-CLOUD-003`: Source Spring Boot 3.5.x project with feature signal org.springframework.cloud:spring-cloud-dependencies; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: dependency tree; context; remote config; discovery; Feign contract; compare target; never auto-apply patch

## ECO4-CLOUD-004
- `T-ECO4-CLOUD-004`: Source Spring Boot 3.5.x project with feature signal @FeignClient; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: upstream timeout; retry count; X-Trace-Id; unavailable config; compare target; never auto-apply patch

## ECO4-BATCH-005
- `T-ECO4-BATCH-005`: Source Spring Boot 3.5.x project with feature signal spring-boot-starter-batch; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: job restart after crash; execution metadata rows; duplicate job params; compare target; never auto-apply patch
- `T-BATCH-METADATA`: Source job uses JDBC job metadata and restarts after crash → Target must retain metadata and restart behavior; using non-JDBC starter without approval fails

## ECO4-BATCH-006
- `T-ECO4-BATCH-006`: Source Spring Boot 3.5.x project with feature signal ItemReader; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: restart from mid-chunk, retries, skip, exactly-once effect; compare target; never auto-apply patch

## ECO4-REDIS-007
- `T-ECO4-REDIS-007`: Source Spring Boot 3.5.x project with feature signal spring-session-data-redis; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: read pre-upgrade session; TTL; logout; login; replica failover; compare target; never auto-apply patch

## ECO4-REDIS-008
- `T-ECO4-REDIS-008`: Source Spring Boot 3.5.x project with feature signal RedisTemplate; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: legacy key read; expiry; lock contention; failover; no EVAL assumption; compare target; never auto-apply patch

## ECO4-GRAPHQL-009
- `T-ECO4-GRAPHQL-009`: Source Spring Boot 3.5.x project with feature signal schema.graphqls; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: TW01->TW; invalid enum; null; lists; GraphQL errors; compare target; never auto-apply patch

## ECO4-VALIDATION-010
- `T-ECO4-VALIDATION-010`: Source Spring Boot 3.5.x project with feature signal spring-boot-starter-validation; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: invalid fields, nested validation, parameter validation, HTTP error body; compare target; never auto-apply patch

## ECO4-OBSERV-011
- `T-ECO4-OBSERV-011`: Source Spring Boot 3.5.x project with feature signal micrometer-tracing; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: inbound/outbound header trace; log correlation across threads; compare target; never auto-apply patch

## ECO4-TEST-012
- `T-ECO4-TEST-012`: Source Spring Boot 3.5.x project with feature signal @SpringBootTest; target Boot 4.0.x → Inspect source effective configuration; check the documented change or risk; execute: compile and run actual MockMvc tests; require expected assertions run; compare target; never auto-apply patch

## RUNTIME-JAVA-PARAMETERIZED
- `T-JAVA-01`: Java 17 source, target mode preserve, Boot 4.0.x → Resolve target Java=17; check component minima; do not auto-upgrade; preserve behavior
- `T-JAVA-02`: Java 21 source, target mode preserve, Boot 4.0.x → Resolve target Java=21; no changes to compiler/CI/Docker unless necessary and approved
- `T-JAVA-03`: Java 11 source, preserve Java 11, target Boot 4.0.x → Report incompatible target (Boot minimum Java 17); agree on Java or target
- `T-JAVA-04`: Java 17 source, explicit target Java 21, no user approval → Do not auto-raise JDK; ask user
- `T-JAVA-05`: Java 17 source, explicit target Java 21, approved → Allow preliminary version compatibility checks, still require code/CI/runtime and behavior tests
- `T-JAVA-06`: Tool JDK 21, target/runtime Java 17, compiler release 17 → Do not confuse tool JDK with product JDK; require actual Java 17 run
- `T-JAVA-07`: Target Java 17 but bytecode major 65 or CI runtime 21 → Report incompatible bytecode/runtime; align with selected Java
- `T-JAVA-08`: Unknown exact dependency line or missing private library bytecode requirements → UNKNOWN; partial matrix is not proof
- `T-JAVA-09`: Unapproved OpenRewrite recipe alters java.version, gradle toolchain or Docker image → Record and undo unapproved Java change; ask user

## HCP7-SCHEMA-001
- `T-DBPOOL-01`: 7.0.0 setSchema 已知回歸 in a project using the matching component and exact resolved versions → Known 7.0.0 regression: flag and avoid affected version; never patch blindly

## HCP7-CONFIG-002
- `T-DBPOOL-02`: 有效連線池參數比較 in a project using the matching component and exact resolved versions → Verify only; no automatic source or configuration changes

## HCP7-STARTUP-003
- `T-DBPOOL-03`: 啟動與連線故障恢復 in a project using the matching component and exact resolved versions → Verify only; no automatic source or configuration changes

## HCP7-TXN-004
- `T-DBPOOL-04`: Schema / Autocommit / Isolation in a project using the matching component and exact resolved versions → Verify only; no automatic source or configuration changes

## HCP7-METRICS-005
- `T-DBPOOL-05`: Metrics / JMX / Leak Detection in a project using the matching component and exact resolved versions → Verify only; no automatic source or configuration changes

## HCP7-LOAD-006
- `T-DBPOOL-06`: Pool 耗盡與排隊行為 in a project using the matching component and exact resolved versions → Verify only; no automatic source or configuration changes

## OJDBC239-ARTIFACT-001
- `T-DBPOOL-07`: Artifact / JDK / Driver 版本 in a project using the matching component and exact resolved versions → Verify only; no automatic source or configuration changes

## OJDBC239-DB-002
- `T-DBPOOL-08`: DB Server 與 Driver 矩陣 in a project using the matching component and exact resolved versions → Verify only; no automatic source or configuration changes

## OJDBC239-DATETIME-003
- `T-DBPOOL-09`: DATE / TIMESTAMP / 時區 in a project using the matching component and exact resolved versions → Verify only; no automatic source or configuration changes

## OJDBC239-GETOBJECT-004
- `T-DBPOOL-10`: getObject / getDate / getTimestamp in a project using the matching component and exact resolved versions → Verify only; no automatic source or configuration changes

## OJDBC239-NULL-005
- `T-DBPOOL-11`: NULL / NUMBER / LOB in a project using the matching component and exact resolved versions → Verify only; no automatic source or configuration changes

## OJDBC239-BATCH-006
- `T-DBPOOL-12`: PreparedStatement / Batch / Fetch in a project using the matching component and exact resolved versions → Verify only; no automatic source or configuration changes

## OJDBC239-RAC-007
- `T-DBPOOL-13`: RAC / Network / Wallet / Failover in a project using the matching component and exact resolved versions → Verify only; no automatic source or configuration changes

## OJDBC239-COMPANION-008
- `T-DBPOOL-14`: Oracle 相關套件一致性 in a project using the matching component and exact resolved versions → Verify only; no automatic source or configuration changes

## GENERAL-POLICY
- `T-POLICY-01`: validation-only item detected → Do not patch based on candidate alone; if a focused test proves regression, repair it
- `T-POLICY-02`: migration delta has no exact source-version match → must not propose patch
- `T-POLICY-03`: effective source configuration unresolved → Request baseline evidence before making behavior-dependent changes
- `T-POLICY-04`: official document link exists but particular claim not reviewed → must not treat as verified breaking change
- `T-POLICY-05`: dependency managed by BOM and no override → Prefer existing BOM management; override only for demonstrated need or mandatory security policy
- `T-POLICY-06`: target HikariCP 7.0.2 and use setSchema → 7.0.0-only regression must not trigger

## JCK3-NULL-PRIMITIVES-001
- `T-JCK3-01`: Jackson 2 default false; Spring-managed Mapper; input {"count":null}; Jackson 3 default true → identify old count=0, new exception; propose scoped change ONLY after effective mapper + baseline proof
- `T-JCK3-02`: Jackson 2 explicit FAIL_ON_NULL_FOR_PRIMITIVES=true, Jackson 3 default true → no new patch; source and target exception match
- `T-JCK3-03`: Jackson 2 default false; Jackson 3 self-constructed JsonMapper.builder().build(); spring.jackson.* set for MVC → do not claim Boot property changes manual mapper; detect manual instance and its null handling
- `T-JCK3-04`: Jackson 3 Spring-managed mapper is customized false via code despite library default true → resolve effective mapper false, do not add redundant property or overwrite customizer
- `T-JCK3-05`: Spring profile production overrides false but local dev profile does not → compare effective feature separately per runtime profile; no global patch
- `T-JCK3-06`: source external configuration missing/unavailable and feature unknown → UNKNOWN / investireview; never assume Jackson 2 default
- `T-JCK3-07`: deserialize {"count":null} to primitive int vs boxed Integer vs omitted count → distinguish explicit JSON null, missing properties, and boxed target types

## JCK3-POJO-ORDER-002
- `T-JCK3-08`: POJO without order annotation; source raw byte snapshot order z,a; target JSON sorted a,z → if downstream byte-level contract verified, report difference and propose minimum scoped remedy
- `T-JCK3-09`: POJO has explicit @JsonPropertyOrder("z","a") → preserve explicit order and do not unconditionally change global mapper sorting
- `T-JCK3-10`: Map<String,Object> entries ordered differently; POJO alphabetic feature → do NOT attribute Map key order to SORT_PROPERTIES_ALPHABETICALLY; verify ORDER_MAP_ENTRIES_BY_KEYS separately
- `T-JCK3-11`: JSON consumer compares parsed object ignoring property order → no fix required solely for text ordering unless proven external contract
- `T-JCK3-15`: Jackson 2 property sort explicitly true and Jackson 3 default true; same snapshots → no unnecessary sorting fix

## JCK3-MAPPER-TOPOLOGY-003
- `T-JCK3-12`: one @Bean JsonMapper + multiple new ObjectMapper() and JsonMapper.builder().build() callsites → inventory each mapper origin and downstream consumer; none implicitly inherits spring.jackson.*
- `T-JCK3-13`: Spring Boot 4 classpath has both Jackson 2 ObjectMapper and Jackson 3 JsonMapper → record package and effective resolved version per instance; do not infer type from simple class name
- `T-JCK3-14`: custom @Bean ObjectMapper declared in Boot 4 alongside auto-configured JsonMapper → verify which bean MVC actually uses; do not assume old ObjectMapper replaces JSON mapper

## WEB-UNDERTOW-005
- `T-UTW-05`: Undertow worker=16 → No direct numeric copy to tomcat.threads.max
- `T-UTW-06`: Undertow accesslog.enabled=true → Only reviewed candidate tomcat.accesslog.enabled=true; approval required
- `T-UTW-07`: Undertow no-request-timeout=30s → Never auto-map to keep-alive or connection timeout
- `T-UTW-10`: Tomcat target property already declared → Conflict review instead of overwriting existing setting
- `T-UTW-11`: Undertow config comes from Kubernetes environment variable → Do not treat absent application.properties as proven default

## WEB-UNDERTOW-006
- `T-UTW-08`: Undertow no explicit worker size → Compare processor-based source default to Tomcat documented max 200 but do not declare runtime equivalence
- `T-UTW-09`: Undertow max-http-post-size=2MB and Tomcat max-http-form-post-size=2MB → Mark different scope and require POST body boundary tests
- `T-UTW-12`: Undertow to Tomcat accesslog filename defaults → Flag prefix/suffix naming difference without automatic patch

## SB41-DEPRECATED-001
- `T-BOOT41-01`: 使用 4.0 deprecated Spring Boot API；需型別分析與編譯結果確認 → Compile target 4.1; scan deprecation usage; migrate only exact affected symbols

## SB41-LAYERTOOLS-002
- `T-BOOT41-02`: 啟動或 CI/Docker 腳本使用 jarmode=layertools → 替換為 tools jar mode 並驗證容器分層與啟動腳本

## SB41-TESTAOT-003
- `T-BOOT41-03`: CI Maven 有 -DskipTests 且使用 AOT test 目標 → 核對 CI pipeline 目標；必要時審查 maven.test.skip 選項及其副作用

## SB41-JPA-DEFERRED-004
- `T-BOOT41-04`: spring.data.jpa.repositories.bootstrap-mode=deferred 且找不到可用 AsyncTaskExecutor → 檢查有效 Profile 與 Bean；Context startup test

## SB41-JPA-LAZY-005
- `T-BOOT41-05`: spring.data.jpa.repositories.bootstrap-mode=lazy → 比較 EntityManagerFactory bootstrap 行為，非必然需改設定

## SB41-TOMCAT-TMP-006
- `T-BOOT41-06`: 專案將資料持久化於 Tomcat 暫存 base directory → 檢查自訂 basedir 與外部流程；需要保留時評估顯式 basedir

## SB41-REACTOR-PROXY-007
- `T-BOOT41-07`: 使用 Reactor client builder 且環境有系統 Proxy 屬性 → 比較實際 HTTP Route，必要時 with/withoutHttpClientDefaults

## SB41-JOOQ-JDK-008
- `T-BOOT41-08`: 專案實際解析 OSS org.jooq:jooq 3.20+ 且應用目標 Java 17 → Report unresolved；核實 edition/coordinates/overrides；不得擅自升 Java

## SB41-JACKSON-HANDLER-009
- `T-BOOT41-09`: 自訂 Serializer/Deserializer 或多組手動建立 Mapper → 解析 Mapper origin & handler 從 Bean 建立的行為，不推定所有 Mapper 受影響

## SB41-GRADLE-BUILDINFO-010
- `T-BOOT41-10`: Gradle 專案依賴舊 build-info.properties 路徑 → 檢查消費端，必要時顯式 filename 並驗證產物

## SB41-DEPENDENCY-BOM-011
- `T-BOOT41-11`: 專案依賴 Hibernate/Security/jOOQ/MyBatis 等或有版本覆寫 → 對照最終依賴樹與 JDK；不能假設 4.1.0 發布時的依賴等於 4.1.3

## HIB71-LOCKOPTIONS-001
- `T-HIB71-LOCKOPTIONS-001`: LockOptions 的部分常數及 alias-specific lock mode API 已移除；其他 API 可能僅 deprecated。 → 確認精確符號及鎖語意；測試鎖模式、timeout、交易與 SQL。

## HIB72-REGISTRY-001
- `T-HIB72-REGISTRY-001`: TypeConfiguration、JavaTypeRegistry、BasicTypeRegistry 部分泛型簽名收緊；自訂 SPI 可能編譯不相容。 → 編譯實際 SPI 使用者，確認泛型與型別映射。

## HIB73-COLUMNS-001
- `T-HIB73-COLUMNS-001`: Hibernate 自有 @Columns 已移除；不等同 JPA @Column。 → 解析 annotation 型別，編譯及比對實際多欄位 mapping。

## HIB73-SINGLE-RESULT-002
- `T-HIB73-SINGLE-RESULT-002`: getSingleResult / getSingleResultOrNull 遇多個結果時一致拋錯；既有重複結果可能不再被消除。 → 測試零、一、重複及不同結果；只在原契約要求時評估去重。

## HIB73-SCHEMA-003
- `T-HIB73-SCHEMA-003`: 無 mapped entity 的 persistence unit 也會執行明確設定的 schema actions，可能執行以前被忽略的 import.sql。 → 隔離 DB 檢查 entity 數、DDL、import.sql；禁止直接對正式 DB 執行。

## HIB74-ORACLE-DATE-001
- `T-HIB74-ORACLE-DATE-001`: Oracle 方言下 HQL current date / local date 現翻譯為 trunc(current_date)，時間部分歸零；不等於 JDBC DATE mapping 變更。 → 確認 Oracle dialect、HQL 非 native SQL、比較日期值及 generated SQL。

## JCK31-NULLNODE-001
- `T-JCK31-NULLNODE-001`: 3.1 NullNode 的 asXxx(defaultValue) 回傳指定 fallback；3.0 會轉為空值或型別預設值。Opt 方法亦調整；無參數方法不變。 → 確認實際 Jackson 3.0→3.1、NullNode 而非 MissingNode；2→3.1 不應假設與 3.0 相同，測試 fallback/Optional/無參數。

