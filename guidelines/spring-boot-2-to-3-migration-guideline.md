# G01 — Spring Boot 2.x → 3.x Migration Guideline

## 1. 目的與適用範圍

本指南以 Spring Boot 官方 3.0 Migration Guide 為主要依據，搭配 Spring Framework、Spring Security、Hibernate 官方遷移文件，提供企業 Maven 專案的升級、相容性檢核與驗收方向。

- 來源：Spring Boot 2.x（建議先建立 2.7.x 基準）。
- 目標：Spring Boot 3.x，依專案指定確切版本；若為 3.5.x，需納入 3.0 至 3.5 的累積變更。
- Java：至少 17；若原本已使用 Java 17，建議此次維持不變，將 Java 21 升級獨立驗證。
- 主要原則：保留既有業務行為，優先使用可用的 OpenRewrite，再由 Agent 或工程師修復其餘問題。

本文為官方資料的重點整理及實務檢核建議，非官方指南逐字翻譯；不代表已窮盡所有第三方依賴或每個 Patch Version 的差異。

## 2. 建議執行流程

```text
確認來源、目標版本與 Java 政策
    ↓
盤點依賴、設定與 Deprecated API
    ↓
先建立 Spring Boot 2.7.x 基準（若尚未到達）
    ↓
保存原始程式快照（排除 target、.git、歷史快照）
    ↓
確認可用 OpenRewrite Recipe 並執行
    ↓
完成剩餘版本升級、編譯及既有測試
    ↓
Knowledge Rule Review（即使 Rewrite 全部成功仍需執行）
    ↓
命中或有疑慮時進行聚焦 A/B Test、修復
    ↓
必要的增量驗證及升級報告
```

官方建議先使用最新適用的 2.7.x，清理已廢棄 API，再進行 3.0 遷移。目標為後續 3.x 小版本時，不要求每個中繼版本都獨立部署，但必須涵蓋其遷移差異。

## 3. 主要版本邊界

| 組件 | Boot 2.7 | Boot 3.0 |
|---|---|---|
| 最低 Java 版本 | 8 | 17 |
| Spring Framework | 5.3 | 6.0 |
| Spring Security | 5.7 | 6.0 |
| Spring Data | 2021.2 | 2022.0 |
| Hibernate ORM | 5.6 | 6.1 |
| Jakarta EE | Java EE 8 / Jakarta EE 8 | Jakarta EE 10（主要規格） |
| JPA | 2.2 | 3.1 |
| Tomcat | 9 | 10.1 |
| SLF4J | 1.7 | 2.0 |
| Apache HttpClient（Spring HTTP Client 整合） | 4.x | 5.x |

此表為主要遷移邊界，不是精確 BOM。以來源及目標的實際 Maven Dependency Tree 為準。

## 4. 升級檢核規則

### SB3-01 — Jakarta EE Namespace（Breaking Change）

**差異：** Java EE 相關 API 轉移至 `jakarta.*`。

| 舊 Package | 新 Package |
|---|---|
| `javax.persistence` | `jakarta.persistence` |
| `javax.servlet` | `jakarta.servlet` |
| `javax.validation` | `jakarta.validation` |
| `javax.annotation.PostConstruct` | `jakarta.annotation.PostConstruct` |
| `javax.transaction.Transactional` | `jakarta.transaction.Transactional` |
| `javax.xml.bind` | `jakarta.xml.bind` |

**判斷命中：** 檢查 imports、POM、XML、字串形式的類別名稱、Reflection，以及舊 Java EE 第三方依賴。

**修正／驗證：** 更新相關 API 與套件，驗證編譯、Bean 初始化、Servlet Filter、JPA 和 Validation。不可全域將 `javax.*` 換成 `jakarta.*`；`javax.sql`、`javax.crypto`、`javax.net.ssl`、`javax.naming`、`javax.xml.parsers` 等 Java SE API 仍使用 `javax`。

來源：[Spring Boot 3.0 Migration Guide][boot30]、[Spring Framework 6.x Upgrade Guide][framework6]。

### SB3-02 — Spring Security 5 → 6（Breaking / Behavior Change）

**判斷命中：** 檢查舊版 Security DSL、自訂 Filter、Matcher、Method Security 與 Session 設定。官方建議先透過 Security 5.8 的遷移路徑準備 6.0。

| 舊 API／模式 | 遷移方向 |
|---|---|
| `WebSecurityConfigurerAdapter` | `SecurityFilterChain` Bean |
| `antMatchers()`、`mvcMatchers()` | `requestMatchers()` |
| `authorizeRequests()` | 優先改用 `authorizeHttpRequests()` |
| `@EnableGlobalMethodSecurity` | 優先使用 `@EnableMethodSecurity` |

部分 API 屬於廢棄而非立即移除，應依確切目標版本判斷。

```java
@Bean
SecurityFilterChain securityFilterChain(HttpSecurity http) throws Exception {
    return http.authorizeHttpRequests(auth -> auth
            .requestMatchers("/public/**").permitAll()
            .anyRequest().authenticated())
        .build();
}
```

**驗證：** 登入、401/403、JWT、CSRF、CORS、Matcher 順序、ERROR/FORWARD/ASYNC Dispatcher Type，以及 Method Security 的允許／拒絕結果。

來源：[Spring Security 6.0 Migration Guide][security6]、[Spring Boot 3.0 Migration Guide][boot30]。

### SB3-03 — Hibernate 5 → 6（Breaking / Behavior Change）

| 檢核項目 | 判斷方向 |
|---|---|
| Maven Group ID | `org.hibernate` → `org.hibernate.orm` |
| HQL／JPQL | 查詢語法、型別比較、結果型別 |
| Native SQL | Scalar Result 的 Java 型別 |
| Sequence | 隱含 Sequence 命名及 allocationSize |
| Custom Type | `@Type`、UserType、Converter |
| Criteria | 舊 Hibernate Criteria API |
| Dialect | 舊類別、資料庫版本與自訂設定 |
| DDL | UUID、Duration、Instant 等映射 |

**驗證／修正：** Hibernate 6 的原生 COUNT 查詢可能由 `BigInteger` 改為 `Long`；檢查轉型及介面投影。隱含 Sequence 可能由 `hibernate_sequence` 改為每個 Entity Hierarchy 的 Sequence，確認既有資料庫的序號與 allocationSize。使用真實資料庫驗證 CRUD、查詢、交易回滾、Schema 及 Sequence；H2 不足以證明 Oracle 或 MariaDB 行為一致。

來源：[Hibernate ORM 6.0 Migration Guide][hibernate6]、[Hibernate ORM Migration Guides][hibernateall]。

### SB3-04 — Configuration Properties（Configuration Change）

**判斷命中：** 比對所有 profile、外部設定、環境變數、部署設定中的已移除或更名屬性。

| 舊設定 | 新設定 |
|---|---|
| `server.max-http-header-size` | `server.max-http-request-header-size` |
| `spring.redis.*` | `spring.data.redis.*` |

可以暫時加入官方 Properties Migrator：

```xml
<dependency>
    <groupId>org.springframework.boot</groupId>
    <artifactId>spring-boot-properties-migrator</artifactId>
    <scope>runtime</scope>
</dependency>
```

啟動應用程式、檢查遷移警告並修正原始設定，完成後移除 Migrator。新 HTTP Header Size 屬性只控制 Request Header；若原本 Tomcat 設定同時影響 Response，需另外驗證。

來源：[Spring Boot 3.0 Migration Guide][boot30]。

### SB3-05 — URL Trailing Slash（Behavior Change）

Spring Framework 6 預設不再隱含匹配尾端斜線。若 `@GetMapping("/api/products")` 原本接受 `/api/products/`，升級後可能不再匹配。

**判斷命中：** 檢查 Controller、Gateway、Ingress 及 API Client 是否依賴這個行為。

**修正／驗證：** 視契約明確定義兩個路徑，或在 Gateway 統一正規化；比對 HTTP Status、Routing 及 Security Matcher。不要不經評估就恢復全域舊行為。

來源：[Spring Framework 6.x Upgrade Guide][framework6]、[Spring Boot 3.0 Migration Guide][boot30]。

### SB3-06 — RestTemplate 與 Apache HttpClient（Breaking / Behavior Change）

Spring Framework 6 的 Apache HttpClient 整合改用 HttpClient 5。

```text
org.apache.httpcomponents:httpclient
    → org.apache.httpcomponents.client5:httpclient5
org.apache.http.* → org.apache.hc.*（依 API 遷移）
```

**判斷命中：** 檢查 `HttpComponentsClientHttpRequestFactory`、自訂 HTTP Client、Connection Pool、SSL、Proxy、Timeout、Retry 與 Interceptor。

**驗證：** 確認實際使用的 Request Factory、HTTP 回傳與例外、各階段 Timeout、TLS 與 Trace Context 傳遞；不能只依賴編譯成功。

來源：[Spring Framework 6.x Upgrade Guide][framework6]、[Spring Boot 3.0 Migration Guide][boot30]。

### SB3-07 — AutoConfiguration 與 ConstructorBinding（Breaking Change）

**判斷命中：** 搜尋自訂 Starter 中 `META-INF/spring.factories` 的 `EnableAutoConfiguration` 註冊，以及類別層級 `@ConstructorBinding`。

**修正：** AutoConfiguration 改用 `META-INF/spring/org.springframework.boot.autoconfigure.AutoConfiguration.imports`。其他仍有效的 `spring.factories` 註冊不應一併刪除。依新版建構子綁定規則調整 `@ConfigurationProperties`。

**驗證：** 自訂 Starter 的 Bean 載入、條件判斷及設定綁定。

來源：[Spring Boot 3.0 Migration Guide][boot30]。

### SB3-08 — Logging、Actuator 與 Observability（Behavior Change）

| 項目 | 判斷方向 |
|---|---|
| Log 日期 | 預設 ISO 8601 日期格式 |
| SLF4J / Logback | Provider、Appender、Encoder、Filter 相容性 |
| Actuator JMX | 預設暴露範圍 |
| HTTP Trace | `httptrace` → `httpexchanges` |
| Env / Configprops | 敏感設定值遮罩 |
| Distributed Tracing | Sleuth 遷移至 Micrometer Tracing |

如需維持舊版日期格式，可評估 `logging.pattern.dateformat=yyyy-MM-dd HH:mm:ss.SSS`。

**驗證：** Log Collector、告警規則、Health Endpoint、指標、Trace ID、MDC 及跨服務傳遞；不得為了維持相容性而無條件暴露敏感設定。

來源：[Spring Boot 3.0 Migration Guide][boot30]。

### SB3-09 — 第三方套件及部署相容性（Validation）

以下為依官方遷移原則延伸的專案檢核方向，不代表每個套件都有已確認的 Breaking Change。

| 元件 | 檢查方向 |
|---|---|
| Spring Cloud | Release Train 與 Boot 版本相容性 |
| Springdoc | Boot 3 相容版本 |
| MyBatis / MyBatis-Plus | Boot 3 Starter、Jakarta、Mapper |
| Oracle JDBC / MariaDB JDBC | JDK、資料庫版本及企業安全政策 |
| Lombok | JDK Compiler 相容性 |
| Tomcat / Jetty / Undertow | Servlet/Jakarta 支援、容器行為 |
| 外部 Application Server | 目標 Servlet/Jakarta 規格支援 |

檢查直接與間接依賴、手動版本覆蓋、私有 Starter 及部署環境。依實際版本變化查閱各組件官方 Migration Guide，並使用專案既有 Maven/Nexus 設定。

## 5. 後續 3.x 小版本

若目標為 3.5.x，需另讀各版本 Release Notes，以下為優先檢核方向，而非完整的逐版規則。

| 路徑 | 注意方向 |
|---|---|
| 3.0 → 3.1 | HttpClient 4 依賴管理移除、Servlet／Filter 註冊等 |
| 3.1 → 3.2 | Java 21 支援、Framework 6.1、Parameter Name Reflection |
| 3.2 → 3.3 | 依賴升級、Observability、廢棄 API |
| 3.3 → 3.4 | HTTP Client 行為、廢棄 API 移除 |
| 3.4 → 3.5 | Configuration Binding、依賴、測試及建置行為 |

Spring Framework 6.1 不再以舊的 Local Variable Table 探索方式取得參數名稱。確認需要反射參數名稱的程式已使用 `-parameters` 編譯（Maven Compiler Plugin 可設定 `<parameters>true</parameters>`），尤其是 DI、Controller Binding、SpEL、Method Security。

## 6. OpenRewrite 與 Agent 操作

候選 Recipe（依實際可用版本確認）：

- `org.openrewrite.java.spring.boot3.UpgradeSpringBoot_3_0`
- `org.openrewrite.java.spring.boot3.UpgradeSpringBoot_3_5`
- Artifact：`org.openrewrite.recipe:rewrite-spring`

先擷取 `mvn dependency:tree`，必要時使用 `mvn help:effective-pom`。使用明確指定且公司 Maven Repository 可取得的 Plugin 與 Recipe Library 執行 `rewrite:discover`，確認 Composite Recipe 的前置步驟。優先使用可用 Recipe 處理最大範圍，剩餘版本由 Agent 處理；不得因尾端 Recipe 不存在而放棄可用的前段 Recipe。

執行 Rewrite 時排除 `.modernization/`（包括快照）及編譯產物，保留既有 Maven Reactor 範圍；不將快照當成待升級專案。

## 7. 驗收清單

- [ ] 原始程式快照已保存。
- [ ] 來源與目標 Dependency Tree 已確認，無不相容的 Java EE/Jakarta 混用。
- [ ] 目標 Boot 版本與 Java 政策符合需求。
- [ ] 可用 OpenRewrite 已執行，剩餘遷移已處理。
- [ ] 所有適用 Knowledge Rules 已檢核，即使 Rewrite 全部成功也不略過。
- [ ] 規則命中或有合理疑慮時，已在快照與升級後程式建立相同行為測試；若 Baseline PASS、Target FAIL，已分析及修復回歸。
- [ ] `mvn test` 或專案原有 `mvn verify` 流程通過。
- [ ] 安全、資料庫、HTTP、部署及必要效能驗證已完成。
- [ ] 暫時性 Properties Migrator 已移除。
- [ ] 逐項記錄 PASS / FIXED / NOT_APPLICABLE / FAIL / UNKNOWN 及證據；未驗證事項不得宣稱通過。
- [ ] 最終僅針對變更範圍補驗證，不重複完整規則掃描。

## 8. 官方參考資料

- [Spring Boot 3.0 Migration Guide][boot30]
- [Spring Boot 3.0 Release Notes](https://github.com/spring-projects/spring-boot/wiki/Spring-Boot-3.0-Release-Notes)
- [Spring Framework 6.x Upgrade Guide][framework6]
- [Spring Security 6.0 Migration Guide][security6]
- [Hibernate ORM 6.0 Migration Guide][hibernate6]
- [Hibernate ORM Migration Guides][hibernateall]
- [Spring Boot Older Release Notes](https://github.com/spring-projects/spring-boot/wiki/Spring-Boot-Older-Release-Notes)
- [OpenRewrite — Migrate to Spring Boot 3.0](https://docs.openrewrite.org/recipes/java/spring/boot3/upgradespringboot_3_0)
- [OpenRewrite — Migrate to Spring Boot 3.5](https://docs.openrewrite.org/recipes/java/spring/boot3/upgradespringboot_3_5)

[boot30]: https://github.com/spring-projects/spring-boot/wiki/Spring-Boot-3.0-Migration-Guide
[framework6]: https://github.com/spring-projects/spring-framework/wiki/Upgrading-to-Spring-Framework-6.x
[security6]: https://github.com/spring-projects/spring-security/wiki/Spring-Security-6.0-Migration-Guide
[hibernate6]: https://docs.hibernate.org/orm/6.0/migration-guide/migration-guide.html
[hibernateall]: https://hibernate.org/orm/documentation/migrate/
