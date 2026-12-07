# G03 — Spring Boot 4.1.3 → 4.2.0 Migration Guideline

## 1. 目的與適用範圍

本指南以 Spring Boot 4.2.0 Release Notes 的 Upgrading from Spring Boot 4.1 及 Spring Framework 7.1 Release Notes 為主要依據，提供企業 Maven 專案及 AI Agent 的升級、相容性檢核與驗收方向。

- 來源：Spring Boot 4.1.3。
- 目標：Spring Boot 4.2.0（GA，2026-11-19 發布）。
- Java：最低 Java 17；預設維持原本的 Java 版本，不同時引入非必要的 JDK 或 Virtual Threads 遷移。
- 資料查核日期：2026-12-07。
- 主要原則：優先使用實際可取得的 OpenRewrite Recipe，保留業務行為，並針對執行行為差異進行必要的 A/B Test。

本文件為官方資料的重點整理與工程實務建議，非官方文件逐字翻譯。規則分類、搜尋方向及測試設計為本指南建議；各第三方套件的完整逐版差異不在本次查核範圍內。

來源：[Boot 4.2 GA][ga]、[Boot 4.2 Release Notes][boot42]、[Framework 7.1 Release Notes][fw71]、[System Requirements][requirements]。

## 2. 建議執行流程

```text
確認目標版本、Java 政策、Maven Profile
    ↓
分析原始 Dependency Tree 與有效設定
    ↓
確認可用 Recipe、規劃 Agent 補足範圍
    ↓
建立原始檔案快照（排除 target、.git、歷史快照）
    ↓
OpenRewrite（若有適用 Recipe）+ Agent 完成 4.2.0 遷移
    ↓
編譯及既有測試
    ↓
Knowledge Rule Review（所有遷移方式皆必須執行）
    ↓
命中或有疑慮：聚焦 A/B Test、修復及記錄
    ↓
必要的增量驗證、最終報告
```

若使用 Enterprise Modernization Lite，快照放置於 `.modernization/lite/<timestamp>/baseline/`，不得被現行專案的 OpenRewrite 或一般程式碼搜尋處理。無需為此建立 Git Worktree。一般掃描與測試應只操作指定 Maven Reactor；A/B Test 時才明確切換至本次 baseline。

## 3. 主要版本邊界

| 組件 | Spring Boot 4.1.3 所屬版本線 | Spring Boot 4.2.0 所屬版本線 |
|---|---|---|
| Java 最低版本 | 17 | 17 |
| Spring Framework | 7.0.x | 7.1.x |
| Spring Security | 7.1.x | 7.2.x |
| Spring Data | 2026.0.x | 2026.1.x |
| Spring Batch | 6.0.x | 6.1.x |
| Spring GraphQL | 2.0.x | 2.1.x |
| Spring AMQP | 4.1.x | 4.2.x |
| Spring Kafka | 4.1.x | 4.2.x |
| Micrometer | 1.17.x | 1.18.x |
| Micrometer Tracing | 1.7.x | 1.8.x |
| Reactor BOM | 2025.0.x | 2026.0.x |
| HikariCP | 7.0.x | 7.1.x |

此表為遷移版本線，不是每個 artifact 的精確 Patch Version 清單。使用 [4.1 BOM][bom41] 與 [4.2 BOM][bom42] 及實際解析結果核對。Framework 7.1 的 Jackson 基準為 3.1 LTS，Hibernate ORM 支援重點為 7.4（仍保留部分較早 7.x Runtime 相容性）；不要將 Framework 的相容性範圍誤當 Boot BOM 管理版本。

```bash
mvn -version
mvn dependency:tree
mvn help:effective-pom
```

依專案使用的 Maven Wrapper、settings.xml、Nexus、Profile 執行；必要時才擷取 effective POM。注意依賴管理覆蓋、私有 BOM、Starter、Plugin 及各 Module 的有效版本。BOM 中存在某套件不表示專案已使用它。

## 4. 核心升級檢核規則

以下 BOOT42-001 至 BOOT42-016 與 Lite v1.0.3 的規則 ID 對應。另補充 Framework 與測試相關的獨立檢核方向。

### BOOT42-001 — Deprecated API 移除（Breaking Change）

**差異：** Boot 4.2 移除先前在 4.0 廢棄、列入移除範圍的 API 與設定；不是所有 4.1 deprecated API 都在 4.2 消失。官方 4.2 Release Notes 對廢棄來源版本的描述存在跨版重複，具體符號應以目標 API、設定 metadata 及編譯結果核實。

**判斷命中：** 搜尋 deprecated import、method、annotation、auto-configuration exclude、自訂 Starter、反射類別名稱及所有 Profile 的舊 property。檢查 `@Deprecated(forRemoval = true)`、4.2 Javadoc 與編譯警告。

**修正與驗證：** 對已移除或不相容符號採用官方替代 API；只廢棄而仍可使用者列為警示。編譯所有 Module，啟動實際 Profile，避免只驗證主模組。來源：[boot42]。

### BOOT42-002 — Forwarded Header Strategy（Configuration Change）

**差異：** Forwarded Header 設定改用統一的 namespace；舊 property 已廢棄，與新 property 並存會造成啟動失敗。

| Boot 4.1 | Boot 4.2 |
|---|---|
| `server.forward-headers-strategy=native` | `server.request.header.forwarded.strategy=web-server` |
| `server.forward-headers-strategy=framework` | `server.request.header.forwarded.strategy=framework` |
| `server.forward-headers-strategy=none` | `server.request.header.forwarded.strategy=none` |

**判斷命中：** 檢查 `application*.properties`、YAML、Helm values、ConfigMap、環境變數、啟動參數與自訂 Filter。特別注意部署設定可能覆蓋專案內設定。

**修正與驗證：** 保留原策略語意，移除各有效設定來源中的舊 key，不同時配置兩者。使用實際反向代理測試 scheme、host、port、remote address、外部 URL 與 redirect。來源：[boot42]。

### BOOT42-003 — Forwarded Header 命名策略（Behavior Change）

**差異：** Framework 7.1 的 forwarded-header 處理須明確選擇 RFC 7239 `Forwarded` 或 `X-Forwarded-*`；Boot 預設選擇後者。

**判斷命中：** 檢查 Ingress、Nginx、Load Balancer、Gateway 實際傳入的 header，以及自行建立的 `ForwardedHeaderFilter`、`ForwardedHeaderTransformer`。不能只依設定檔推測 proxy 的實際輸入。

若原服務使用 RFC 7239，可依容器支援配置：

```properties
server.request.header.forwarded.strategy=framework
server.request.header.forwarded.naming=rfc-7239
```

**修正與驗證：** 分別傳入實際使用的 header，對照 URL 及 Location；不期待兩種格式同時解析。直接建立 Filter/Transformer 時檢查新建構子選擇，避免沿用廢棄的無參數建構子。邊界代理必須清除不受信任的外部 forwarded headers，不可直接信任任意 client 提供的 Host 或 Scheme。來源：[boot42]、[fw71]。

### BOOT42-004 — X-Forwarded-Prefix（Behavior Change）

**差異：** 預設不再採用 `X-Forwarded-Prefix`。即使原本未寫相關 Spring Boot 設定，也可能受影響。

**判斷命中：** 檢查 Ingress 路徑重寫、外部 context path、OIDC redirect URI、Swagger/OpenAPI links、下載連結及 URL builder。

若確定原系統需要此 header，可設定：

```properties
server.request.header.forwarded.strategy=framework
server.request.header.forwarded.use-prefix=true
```

| 容器的 web-server 策略 | RFC 7239 | Prefix |
|---|---|---|
| Tomcat | 不支援 | 不支援 |
| Jetty | 依原生支援配置 | 不支援 |

不支援的原生組合可能造成啟動失敗；此時使用適用於 MVC/WebFlux 的 `framework` 策略，再確認實際行為。不是所有 Servlet 應用均可直接套用 MVC 的 framework 策略。

**驗證：** 透過與 Baseline 相同的 proxy prefix，測試 OAuth2/OIDC callback、Location、路徑生成與 API 文件。來源：[boot42]、[fw71]。

### BOOT42-005 — Tomcat Servlet Property 搬移（Configuration Change）

| 舊 Property | 新 Property |
|---|---|
| `server.tomcat.additional-tld-skip-patterns` | `server.tomcat.servlet.additional-tld-skip-patterns` |
| `server.tomcat.redirect-context-root` | `server.tomcat.servlet.redirect-context-root` |
| `server.tomcat.use-relative-redirects` | `server.tomcat.servlet.use-relative-redirects` |

**判斷命中：** 只針對實際使用 Tomcat 的 Module，檢查 Profile、部署參數及 WebServerFactoryCustomizer。

**修正與驗證：** 將現行使用的 property 改為新名稱；避免把 Tomcat 設定套到 Jetty。驗證 context-root redirect、JSP/TLD 掃描等實際使用的功能。來源：[boot42]。

### BOOT42-006 — Tomcat Relative Redirect（Behavior Change）

**差異：** `use-relative-redirects` 的 Boot 預設由 false 變為 true。

**判斷命中：** 即使無明確設定也要檢查；搜尋 `sendRedirect`、登入/登出、context-root redirect，以及依賴絕對 `Location` 的 client、代理或測試。

若需保持舊容器行為：

```properties
server.tomcat.servlet.use-relative-redirects=false
```

**驗證：** 使用真實 Embedded Tomcat 取得 HTTP 3xx 與 `Location`，比較相對 URI、絕對 URI、scheme、host、path。並非所有 Spring MVC 主動設定 Location 的路徑都受容器此參數控制。來源：[boot42]。

### BOOT42-007 — RabbitMQ AMQP Starter（Breaking Change）

**差異：** 原 `spring-boot-starter-amqp` 的角色改為通用 AMQP 1.0；傳統 RabbitMQ AMQP 0.9.1 支援移至 RabbitMQ 專屬模組。

若原本使用 RabbitTemplate / RabbitListener，通常應維持原協定，將 Starter 改為：

```xml
<dependency>
    <groupId>org.springframework.boot</groupId>
    <artifactId>spring-boot-starter-rabbitmq</artifactId>
</dependency>
```

| 用途 | Boot 4.2 Starter |
|---|---|
| RabbitMQ AMQP 0.9.1 | `spring-boot-starter-rabbitmq` |
| RabbitMQ AMQP 1.0 | `spring-boot-starter-amqp-rabbitmq` |
| 通用 AMQP 1.0 | `spring-boot-starter-amqp` |

**判斷命中：** 檢查直接/間接 starter、AMQP test starter、`org.springframework.boot.amqp` imports、自訂 auto-configuration excludes 與 broker 使用方式。

**修正與驗證：** 原 RabbitMQ Boot package 遷至 `org.springframework.boot.rabbitmq`；檢查對應測試 starter，保留適用的 `spring.rabbitmq.*`，不要順便變更 broker protocol。使用真實或測試 broker 驗證 publish/consume、routing、ack/nack、retry、DLQ、序列化與 transaction。來源：[boot42]。

### BOOT42-008 — RestTemplate 廢棄（Deprecation Warning）

**差異：** Framework 7.1 正式將 RestTemplate 標記為未來移除，Boot 的 builder、customizer、auto-configuration 與測試支援也同步廢棄。Framework 8.0 才是預定移除版本，4.2 尚非強制改寫邊界。

| 現行 API | 長期替代方向 |
|---|---|
| `RestTemplate` | `RestClient` |
| `RestTemplateBuilder` | `RestClient.Builder` |
| `RestTemplateCustomizer` | `RestClientCustomizer` |
| `TestRestTemplate` | `RestTestClient` |

**判斷命中：** 搜尋上述 API、`ClientHttpRequestFactory`、`ClientHttpRequestInterceptor`、`ResponseErrorHandler`、自訂 converter 與 MockRestServiceServer。

**修正與驗證：** 若原 API 可正常使用且此次僅升 Boot，記錄警示即可，不強制改寫。若確實需要遷移，針對 HTTP method/body、error handling、timeout、connection pool、SSL、proxy、interceptor、X-Trace-Id 與 tracing context 進行 A/B Test。替代 API 非逐行等價。來源：[boot42]、[fw71]。

### BOOT42-009 — JAXB MessageConverter（Behavior Change）

**差異：** Framework 7.1 不再於 Server 預設自動偵測 JAXB converter；RestTemplate、RestClient 的 client 偵測仍保留。

**判斷命中：** 搜尋 `@XmlRootElement`、`jakarta.xml.bind`、`Jaxb2RootElementHttpMessageConverter`、XML API 的 `consumes` / `produces` 與有效 converter 清單。依賴存在不表示使用 JAXB。

**修正與驗證：** 若 MVC endpoint 確實依賴 JAXB，透過 `WebMvcConfigurer.configureMessageConverters(HttpMessageConverters.ServerBuilder)` 的 `withXmlConverter(...)` 明確註冊需要的 converter；保留原順序及 XML 安全設定。以相同 XML Request / Accept / Content-Type 驗證 body、狀態碼、charset 與 XML namespace。來源：[fw71]。

### BOOT42-010 — Form 與 Multipart Converter（Behavior Change）

**差異：** `FormHttpMessageConverter` 專注 URL encoded form；`MultipartHttpMessageConverter` 處理 multipart。`AllEncompassingFormHttpMessageConverter` 已廢棄且不再預設配置。

**判斷命中：** 搜尋自建 RestTemplate/RestClient、手動 converter 清單、`setPartConverters` / `addPartConverter`、`MultiValueMap`、檔案上傳及第三方 multipart API。Servlet MultipartResolver 不必然受到 client converter 變更影響。

**修正與驗證：** 依 content type 選擇 converter，確認其 7.1 API 並保留自訂 part 序列化。比較 form encoding、multipart boundary、part header、檔名、中文、binary bytes 及 response parsing。來源：[fw71]。

### BOOT42-011 — HandlerMappingIntrospector 移除（Breaking Change）

**差異：** Framework 7.1 移除 `org.springframework.web.servlet.handler.HandlerMappingIntrospector`；原本間接提供的 `CorsConfigurationSource` Bean 亦可能不再存在。

**判斷命中：** 搜尋 import、Bean 注入、以字串指定類別、自訂 CORS／Security matching、MVC handler mapping。

**修正與驗證：** 依原本用途採用適用的 Security/MVC/CORS API；不假設存在一對一替代。若為 CORS，檢查明確設定的 `CorsConfigurationSource` 或框架支援方式；若為預檢請求，評估 `PreFlightRequestHandler` 是否符合用途。測試實際授權規則、OPTIONS、ERROR dispatch、CORS origins/headers/methods 及 401/403。來源：[fw71]。

### BOOT42-012 — OpenTelemetry Baggage（Behavior Change）

**差異：** Boot 4.2 可將指定的 inbound baggage 加入 Span attributes，無需程式先透過 Tracer API 讀取。

**判斷命中：** 檢查 OpenTelemetry、Micrometer Tracing、`management.tracing.baggage.tag-fields` 與跨服務的 baggage header。另檢查是否啟用 OpenTelemetry conventions；這可能影響既有 meter naming properties 的效果。

**修正與驗證：** 使用不含真實敏感資訊的測試 baggage，驗證 span attributes、傳遞、cardinality 與 telemetry 成本。確認不記錄密碼、token、個資；不自動擴大 tag allowlist。自訂 X-Trace-Id 並不因此成為 W3C Trace Context。來源：[boot42]。

### BOOT42-013 — Buildpacks 映像（Deployment Change）

**差異：** Boot 4.2 的預設 Paketo builder/run image 改為 Ubuntu 26.04 系列；run image 不再由 builder 固定至特定版本。

**判斷命中：** 搜尋 `spring-boot:build-image`、Gradle `bootBuildImage`、builder/runImage 設定、CI 與 OS/native library 依賴。自訂 Dockerfile 不必然受影響。

**修正與驗證：** 有可重現性要求時，指定明確且相容的 builder 和 runImage 版本或 digest，檢查 image OS、JDK、CA、native lib、entrypoint 及 shell availability。用新映像執行 startup、TLS、health check、資源限制測試。來源：[boot42]。

### BOOT42-014 — Spring Cloud Bindings（Known Compatibility Issue）

**差異：** 4.2.0 GA Release Notes 記載當時 Paketo 所帶入的 Spring Cloud Bindings 可能造成 `org.springframework.boot.env.EnvironmentPostProcessor` 找不到而無法啟動。

**判斷命中：** 檢查 build-image、實際 buildpack 版本、service bindings mount 與 startup log。更新版本可能已修正，須依環境核實。

官方暫時處理方式為於映像建置階段設定：

```text
BP_SPRING_CLOUD_BINDINGS_DISABLED=true
```

**修正與驗證：** 僅在缺陷確實適用時採用；若依賴 binding 提供資料庫或其他設定，須先安排替代方式並驗證，不可直接關閉後即視為完成。來源：[boot42]。

### BOOT42-015 — Apache Pulsar（Deprecation Warning）

**差異：** Spring Boot 4.2 廢棄既有 Spring for Apache Pulsar 相關支援；官方建議未來遷移至 Apache Pulsar 專案提供的 Spring 整合。

**判斷命中：** 檢查 Pulsar Starter、listener、template、schema 及測試環境。

**修正與驗證：** 仍可用且未要求遷移者，記錄廢棄與後續計畫。若需要切換整合，依其官方 migration guide 檢查依賴、配置及 broker 行為；測試 publish/consume、ack、retry、schema 與 subscription。來源：[boot42]。

### BOOT42-016 — Maven Plugin Test Classpath（Configuration Change）

**差異：** Maven plugin 的 `run` / `start` 提供 `testClasspath`，取代 deprecated `useTestClasspath`。

**判斷命中：** 搜尋 `spring-boot.run.useTestClasspath`、`<useTestClasspath>`、CI script、IDE launch configuration。

**修正與驗證：** 改用 `testClasspath` 或 `spring-boot.run.testClasspath` 前，以目標 plugin help 確認參數型別與允許值，不盲目把舊 boolean 套入新參數。

```bash
mvn spring-boot:help -Ddetail=true -Dgoal=run
mvn spring-boot:help -Ddetail=true -Dgoal=start
```

比較原本 test classes、test resources、test-scoped dependencies 與實際啟動 Profile。來源：[boot42]。

## 5. 額外檢核方向（Framework、測試及依賴）

以下為本指南補充，不代表已加入 Lite v1.0.3 Catalog。

### FW71-01 — DataBinder 安全設定（Deprecation Warning）

Framework 7.1 廢棄 `DataBinder.disallowedFields`。檢查 `@InitBinder`、`setDisallowedFields`、表單 DTO 或巢狀欄位綁定。建議以專用輸入 DTO、constructor binding 或明確 `allowedFields` 收斂可寫入的欄位。不得因廢棄就直接移除原防護；若改寫，測試正常欄位與越權欄位均符合預期。來源：[fw71]。

### FW71-02 — TestContext 預設設定偵測（Behavior Change）

Framework 7.1 更完整地探索測試類別父類別與 enclosing class 的預設設定。檢查 static nested `@Configuration`、`@ContextConfiguration`、繼承的 Integration Test、預設 XML configuration。若出現額外 Bean 或重複註冊，明確限制測試設定範圍，或移出不應自動發現的配置。測試 ApplicationContext 啟動、Bean 數量與測試隔離。來源：[fw71]。

### BOOT42-017 — Micrometer Global Registry in Tests（Behavior Change）

`spring-boot-micrometer-metrics-test` 預設不再把測試 MeterRegistry Bean 加入 global registry。搜尋 `Metrics.globalRegistry`、`Metrics.counter` 與靜態 meter 註冊；確認測試及正式程式使用的 registry 是否相同。優先讓測試使用實際注入的 MeterRegistry，必要時按官方設定明確配置，避免測試間資料污染。來源：[boot42]。

### DEP42-01 — 第三方依賴與版本相容性（Validation Only）

依實際 Dependency Tree 選擇下列方向，非已確認所有組件皆有 Breaking Change。

| 組件 | 檢核方向 |
|---|---|
| Spring Security 7.2 | FilterChain、Matcher、CORS、JWT、OIDC、Method Security |
| Spring Data 2026.1 / Hibernate | Repository、JPQL、Native Query、Projection、transaction |
| HikariCP 7.1 | 有效 pool 設定、連線恢復、Schema、timeout |
| Jackson 3.x | 有效 mapper、null primitive、屬性排序、Module、序列化契約 |
| Spring Batch 6.1 | Job/Step、metadata schema、restart/retry、transaction |
| Spring GraphQL 2.1 | Schema、binding、enum converter、errors、HTTP method |
| Reactor / Netty | Proxy、HTTP client、timeout、retry、context propagation |
| Tomcat / Jetty | HTTP header/body 限制、redirect、URI compliance、thread pool |
| Micrometer / Tracing | metrics 命名、tags、baggage、log trace correlation |
| MyBatis / Springdoc / Spring Cloud | Starter 與 Release Train 相容性 |
| MariaDB / Oracle JDBC | 實際 Driver 版本、安全政策、資料庫行為 |
| JUnit / Mockito / Byte Buddy | 測試 discovery、mock、Java/bytecode 相容性 |

企業政策（非 Spring Boot 官方規定）：若使用 MariaDB JDBC，依現行企業規則禁止 3.5.10 及更低版本，優先選擇 3.5.11 或經確認符合政策的更新版本；若 BOM 解析結果不合規，需透過適用的 POM 版本管理覆蓋，並重新解析所有使用此依賴的 Module。另保留原 Java 版本，除非已獲明確授權變更。

## 6. OpenRewrite 與 Agent 操作

- 使用實際可取得的 `org.openrewrite.recipe:rewrite-spring` 及明確指定版本的 Maven Plugin 執行 `rewrite:discover`。
- 4.2 的 Recipe 可能屬於不同發行物或商業授權；不可假定 OSS 版本一定有完整 `UpgradeSpringBoot_4_2`。查閱 [OpenRewrite Boot 4 Recipe Catalog][rewrite]，並以企業 Maven/Nexus 實際 discovery 結果為準。
- 來源已為 4.1.3，若只取得升至 4.0 的 Recipe，不應回頭套用較舊版本的完整 Recipe；選擇確實適用的個別 Recipe，其餘由 Agent 遷移。對於從更早版本開始的升級，則保留可用的前段 Recipe。
- 更新 Boot Parent 或匯入 BOM、相關 Boot Maven Plugin 的有效版本至 4.2.0，檢查顯式版本覆蓋與既有 profile；不要改動不相關依賴或未授權的 Java release。
- 如使用專案內快照，明確排除 `.modernization/**`、`**/.modernization/**` 及編譯產物。核對實際 Rewrite plugin 支援的 `rewrite.exclusions`。若不能保證隔離，不執行可能修改 baseline 的操作。
- 即使 OpenRewrite 完成所有升級且測試綠燈，仍必須進行 Knowledge Rule Review。可按 Web、Security/HTTP Client、Data/DB、Messaging、Observability/Build 分配唯讀 Subagent；由主 Agent 合併結果及修改程式。

## 7. 聚焦 A/B Test 與驗收

| 優先情境 | 觀察項目 |
|---|---|
| Ingress + Forwarded Header | 外部 scheme/host/port/path、OIDC callback、非信任 header |
| Tomcat Redirect | 實際 HTTP Location（相對/絕對） |
| RabbitMQ | 原協定、發送/消費、ack、retry、DLQ |
| XML / Multipart | Content-Type、body、charset、part bytes |
| RestTemplate（若改動） | Timeout、ErrorHandler、Interceptor、Trace ID |
| CORS / Security | OPTIONS、401/403、允許的 origin |
| Observability | span baggage、metrics、敏感資料遮罩 |
| Buildpacks（若使用） | Image startup、service binding、health |
| JDBC / JPA（若使用） | 實際 DB 型別、查詢、transaction、連線池 |

使用同樣輸入、依賴環境、profile 與行為斷言。僅在命中或合理疑慮時建立必要的測試；明確的依賴或 API 不相容可以直接修正並驗證。

| Baseline | Target | 處理 |
|---|---|---|
| PASS | PASS | 記錄已驗證的行為一致 |
| PASS | FAIL | 分析升級回歸，修正 Target 並重測 |
| FAIL | PASS | 確認原始失敗及行為改變是否符合需求 |
| FAIL | FAIL | 分析測試有效性及原始缺陷 |
| 無法執行 | 任意 | 記錄 UNKNOWN 或未驗證範圍，不宣告通過 |

不得以弱化斷言或修改 Baseline production code 來取得綠燈。涉及版本不同的測試 API 時，可使用各版本相容的測試 harness，但必須維持相同的行為斷言。

## 8. 最終驗收清單

- [ ] 來源版本為 4.1.3，目標實際解析版本為 4.2.0，Java 政策不變。
- [ ] 已保存原始檔案快照，Rewrite 未修改快照。
- [ ] 已確認可用 Recipe，並完成剩餘版本遷移。
- [ ] 所有 Module 可編譯，原有測試通過（`mvn test` 或原有 `mvn verify`）。
- [ ] 所有 Knowledge Rules 已進行適用性判斷，不因 Rewrite 成功而略過。
- [ ] Forwarded Header、容器預設、RabbitMQ、XML/Multipart 等適用風險已處理。
- [ ] RestTemplate 等仍可用的 deprecated API 已記錄，不強制無關重構。
- [ ] A/B Test 必要情境已驗證，已確認回歸修復。
- [ ] JDBC 安全版本及部署環境符合企業政策。
- [ ] 每條規則均有狀態及證據：PASS / FIXED / NOT_APPLICABLE / NEEDS_TEST / FAIL / UNKNOWN。
- [ ] 最終僅針對後續修改範圍補驗證；不重複全面掃描。
- [ ] 未驗證風險、環境阻礙及後續技術債已列入報告。

建議紀錄欄位：`Rule ID, Module/Scope, Status, Evidence, Baseline Test, Target Test, Change, Notes`。無使用的功能可共享依賴證據標記 N/A；缺乏證據不能標記 PASS。

## 9. 官方參考資料

- [Spring Boot 4.2.0 GA Announcement][ga]
- [Spring Boot 4.2 Release Notes — Upgrading from Spring Boot 4.1][boot42]
- [Spring Framework 7.1 Release Notes — Upgrading from Spring Framework 7.0][fw71]
- [Spring Boot System Requirements][requirements]
- [Spring Boot 4.1.3 Managed Dependency Coordinates][bom41]
- [Spring Boot 4.2.0 Managed Dependency Coordinates][bom42]
- [Spring Boot 4.2.0 Release / Change Log][changes]
- [OpenRewrite Spring Boot 4 Recipe Catalog][rewrite]

[ga]: https://spring.io/blog/2026/11/19/spring-boot-4-2-0-available-now/
[boot42]: https://github.com/spring-projects/spring-boot/wiki/Spring-Boot-4.2-Release-Notes
[fw71]: https://github.com/spring-projects/spring-framework/wiki/Spring-Framework-7.1-Release-Notes
[requirements]: https://docs.spring.io/spring-boot/system-requirements.html
[bom41]: https://docs.spring.io/spring-boot/4.1/appendix/dependency-versions/coordinates.html
[bom42]: https://docs.spring.io/spring-boot/appendix/dependency-versions/coordinates.html
[changes]: https://github.com/spring-projects/spring-boot/releases/tag/v4.2.0
[rewrite]: https://docs.openrewrite.org/recipes/java/spring/boot4/

註：文件查核採 4.2 GA 資料，而非 M1/RC 的暫定 property 名稱。官方頁面可能隨版本更新，執行時應確認實際目標版本。本文尚未執行真實 Maven、OpenRewrite 或應用程式 A/B Test，亦未修改既有 Lite Skill。
