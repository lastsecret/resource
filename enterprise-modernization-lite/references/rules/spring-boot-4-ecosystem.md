# spring-boot-4-ecosystem

適用版本：Spring Boot 3.5.x → 4.x；確認各實際周邊組件版本及功能。依實際 source/target 版本、功能及 effective config 判斷；不適用須有證據。

來源 ID 見 `../SOURCES.md`。文字命中僅為候選；有行為疑慮時做 focused A/B。

## ECO4-SPRINGDOC-001 — springdoc-openapi 2→3 支援矩陣
- **差異／風險**（API/相容性變更）：springdoc 官網相容矩陣：Boot 3 使用 springdoc 2.x，Boot 4.0 使用 3.0.x，Boot 4.1 可使用 3.1.x–3.2.x；依精確 Boot 版本選相容線。
- **判斷命中**：搜尋：org.springdoc:springdoc-openapi*。確認：effective springdoc group；version；webmvc/webflux starter；Swagger annotations。
- **驗證方向**：GET /v3/api-docs；Swagger UI；schema diff；error on startup
- 來源：SPRINGDOC_FAQ。

## ECO4-SPRINGDOC-002 — OpenAPI Schema / 自訂 Converter / Security Scheme
- **差異／風險**（驗證風險，非已確認通用 breaking change）：springdoc 的生成文件仰賴實際 Runtime Bean 與 Converter；升級後需比較 OpenAPI 契約，不應只確認 UI 能開。
- **判斷命中**：搜尋：OpenApiCustomizer；GroupedOpenApi；HttpMessageConverter；@SecurityScheme。確認：endpoints selected；Spring MVC converter ordering；group definitions。
- **驗證方向**：canonicalized JSON schema diff；Swagger endpoints auth；typed date/enum
- 來源：SPRINGDOC_FAQ。

## ECO4-CLOUD-003 — Spring Cloud Release Train 對應 Boot 4
- **差異／風險**（API/相容性變更）：Spring Cloud 官方相容表：2025.0.x 對應 Boot 3.5；2025.1.x 對應 Boot 4.0，以及從 2025.1.2 起對應 Boot 4.1。
- **判斷命中**：搜尋：org.springframework.cloud:spring-cloud-dependencies；OpenFeign；Gateway；Config；Discovery。確認：effective BOM；Cloud components；config precedence；optional compatibility checks。
- **驗證方向**：dependency tree；context；remote config；discovery；Feign contract
- 來源：SPRING_CLOUD_COMPAT。

## ECO4-CLOUD-004 — OpenFeign/Gateway/Config Client 的傳遞行為
- **差異／風險**（驗證風險，非已確認通用 breaking change）：Spring Cloud 與 Boot 的共同升級可能影響 HTTP client、timeout、Retry 和 Config 導入；需依實際元件測量，不能宣稱統一變更。
- **判斷命中**：搜尋：@FeignClient；Spring Cloud Gateway；spring.config.import；DiscoveryClient。確認：actual HTTP client；request interceptors；trace headers；retries and timeouts。
- **驗證方向**：upstream timeout；retry count；X-Trace-Id；unavailable config
- 來源：SPRING_CLOUD_COMPAT。

## ECO4-BATCH-005 — Spring Batch Metadata JDBC 的明確選擇
- **差異／風險**（行為差異）：Boot 4 的一般 spring-boot-starter-batch 可不依賴 DB，若原系統依靠 JDBC JobRepository，應選 spring-boot-starter-batch-jdbc 以保留 metadata 持久化。
- **判斷命中**：搜尋：spring-boot-starter-batch；JdbcJobRepository；JobExplorer。確認：existing job metadata database；restartability；transaction manager。
- **驗證方向**：job restart after crash；execution metadata rows；duplicate job params
- **注意／修正**：原本依賴持久化 JobRepository 才選 batch-jdbc Starter。
- 來源：BOOT4_MIGRATION。

## ECO4-BATCH-006 — Batch Step / Reader / Writer / ExecutionContext
- **差異／風險**（驗證風險，非已確認通用 breaking change）：Spring Batch major 升級需檢查自訂 Readers/Writers、JobRepository 和 ExecutionContext 格式；具體差異須依版本與使用點確認。
- **判斷命中**：搜尋：ItemReader；ItemWriter；StepBuilder；ExecutionContext；JobRepository。確認：reader checkpoint；job parameters；existing metadata；serialization。
- **驗證方向**：restart from mid-chunk, retries, skip, exactly-once effect
- 來源：BOOT4_MIGRATION。

## ECO4-REDIS-007 — Spring Session Redis 儲存格式與 TTL
- **差異／風險**（驗證風險，非已確認通用 breaking change）：Spring Boot 4 Session Data Redis 模組化後，要檢查 Redis Session serializer、namespace、cookie、TTL 與安全上下文的讀寫能力。
- **判斷命中**：搜尋：spring-session-data-redis；RedisIndexedSessionRepository；RedisSerializer。確認：actual serializer；namespace；expiration mode；session lifecycle。
- **驗證方向**：read pre-upgrade session；ttl；logout；login；replica failover
- 來源：BOOT4_MIGRATION；SEC7_MIGRATION。

## ECO4-REDIS-008 — Spring Data Redis Serializer / Cache / Lock
- **差異／風險**（驗證風險，非已確認通用 breaking change）：Spring Boot 4 對 Spring Data Redis 的版本管理變化，需要逐項檢查自訂序列化、Lock key、過期與事務；不預設所有 Redis 行為改變。
- **判斷命中**：搜尋：RedisTemplate；StringRedisTemplate；RedisCacheManager；RedisLockRegistry；Redisson。確認：effective serializers；key prefix；TTL；Sentinel vs Cluster；transaction & scripts。
- **驗證方向**：legacy key read；expiry；lock contention；failover；no EVAL assumption
- 來源：BOOT4_MIGRATION。

## ECO4-GRAPHQL-009 — GraphQL Schema 與 Java Enum/String 轉換
- **差異／風險**（驗證風險，非已確認通用 breaking change）：Schema String/Enum、Java Enum 自訂 fromValue 與 DataFetcher/Converter 是不同層的輸入轉換；先確認實際 Runtime Wiring 與既有行為。
- **判斷命中**：搜尋：schema.graphqls；enum；@Argument；fromValue；RuntimeWiringConfigurer。確認：schema types；custom scalar/coercing；Spring conversion service；path variables。
- **驗證方向**：TW01->TW；invalid enum；null；lists；GraphQL errors
- **注意／修正**：檢查 Schema `status: String` 與 Java enum 及 static `fromValue(String)`（例如外部碼 TW01 → TW）；不要假設方法自動被呼叫。以實際 Argument Binder / ConversionService / Runtime Wiring 測原行為，必要時局部註冊轉換器。
- 來源：BOOT4_MIGRATION。

## ECO4-VALIDATION-010 — Jakarta Validation / Method Validation 與錯誤契約
- **差異／風險**（驗證風險，非已確認通用 breaking change）：Boot 4 Modularization 可使 validation starter 缺漏；同時需要比對校驗觸發時機、錯誤碼和 MessageInterpolator。
- **判斷命中**：搜尋：spring-boot-starter-validation；@Valid；@Validated；ConstraintValidator。確認：provider；group sequences；controller methods；locale messages。
- **驗證方向**：invalid fields, nested validation, parameter validation, HTTP error body
- 來源：BOOT4_MIGRATION。

## ECO4-OBSERV-011 — Micrometer / Tracing / MDC / Trace Header
- **差異／風險**（驗證風險，非已確認通用 breaking change）：Boot 4 將 Metrics/Tracing 模組化；需要確認既有 X-Trace-Id 與標準 traceparent 的接收、傳遞及非同步執行緒 MDC。
- **判斷命中**：搜尋：micrometer-tracing；ObservationRegistry；RestTemplate；X-Trace-Id。確認：observations；interceptors；servlet filters；thread/task executors。
- **驗證方向**：inbound/outbound header trace；log correlation across threads
- 來源：BOOT4_MIGRATION。

## ECO4-TEST-012 — MockMvc 測試設定調整
- **差異／風險**（API/相容性變更）：Boot 4 的 @SpringBootTest 不再隱含提供 MockMvc 支援，需要加入 @AutoConfigureMockMvc；測試模組應依技術選擇。
- **判斷命中**：搜尋：@SpringBootTest；@AutoConfigureMockMvc；MockMvc。確認：test classpath；old bootstrap；htmlUnit settings。
- **驗證方向**：compile and run actual MockMvc tests；require expected assertions run
- **注意／修正**：需要 MockMvc 時補 @AutoConfigureMockMvc；確認測試執行。
- 來源：BOOT4_MIGRATION。

