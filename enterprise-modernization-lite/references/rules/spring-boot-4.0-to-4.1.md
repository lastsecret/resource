# spring-boot-4.0-to-4.1

適用版本：Spring Boot 4.0.x → 4.1.x（包含由 3.5 直升 4.1）。依實際 source/target 版本、功能及 effective config 判斷；不適用須有證據。

來源 ID 見 `../SOURCES.md`。文字命中僅為候選；有行為疑慮時做 focused A/B。

## SB41-DEPRECATED-001 — Spring Boot 4.0 已 deprecated 的 API 在 4.1 移除
- **差異／風險**（API/相容性變更）：Spring Boot 4.0 已 deprecated 的 API 在 4.1 移除
- **判斷命中**：使用 4.0 deprecated Spring Boot API；需型別分析與編譯結果確認
- **驗證方向**：Compile target 4.1; scan deprecation usage; migrate only exact affected symbols
- 來源：SPRING_BOOT_41_NOTES。

## SB41-LAYERTOOLS-002 — 移除 layertools jar mode
- **差異／風險**（API/相容性變更）：移除 layertools jar mode
- **判斷命中**：啟動或 CI/Docker 腳本使用 jarmode=layertools
- **驗證方向**：替換為 tools jar mode 並驗證容器分層與啟動腳本
- 來源：SPRING_BOOT_41_NOTES。

## SB41-TESTAOT-003 — -DskipTests 不再讓 Spring Boot Maven test AOT 跳過
- **差異／風險**（行為差異）：-DskipTests 不再讓 Spring Boot Maven test AOT 跳過
- **判斷命中**：CI Maven 有 -DskipTests 且使用 AOT test 目標
- **驗證方向**：核對 CI pipeline 目標；必要時審查 maven.test.skip 選項及其副作用
- 來源：SPRING_BOOT_41_NOTES。

## SB41-JPA-DEFERRED-004 — JPA deferred bootstrap 需要合適 AsyncTaskExecutor
- **差異／風險**（行為差異）：JPA deferred bootstrap 需要合適 AsyncTaskExecutor
- **判斷命中**：spring.data.jpa.repositories.bootstrap-mode=deferred 且找不到可用 AsyncTaskExecutor
- **驗證方向**：檢查有效 Profile 與 Bean；Context startup test
- 來源：SPRING_BOOT_41_NOTES。

## SB41-JPA-LAZY-005 — JPA lazy bootstrap executor auto-config 行為調整
- **差異／風險**（行為差異）：JPA lazy bootstrap executor auto-config 行為調整
- **判斷命中**：spring.data.jpa.repositories.bootstrap-mode=lazy
- **驗證方向**：比較 EntityManagerFactory bootstrap 行為，非必然需改設定
- 來源：SPRING_BOOT_41_NOTES。

## SB41-TOMCAT-TMP-006 — Tomcat 臨時 base dir 在 Context 關閉時清理
- **差異／風險**（行為差異）：Tomcat 臨時 base dir 在 Context 關閉時清理
- **判斷命中**：專案將資料持久化於 Tomcat 暫存 base directory
- **驗證方向**：檢查自訂 basedir 與外部流程；需要保留時評估顯式 basedir
- 來源：SPRING_BOOT_41_NOTES。

## SB41-REACTOR-PROXY-007 — Reactor client builder 預設啟用 proxyWithSystemProperties
- **差異／風險**（行為差異）：Reactor client builder 預設啟用 proxyWithSystemProperties
- **判斷命中**：使用 Reactor client builder 且環境有系統 Proxy 屬性
- **驗證方向**：比較實際 HTTP Route，必要時 with/withoutHttpClientDefaults
- 來源：SPRING_BOOT_41_NOTES。

## SB41-JOOQ-JDK-008 — Spring Boot 4.1 的 jOOQ OSS 3.20+ 需要 Java 21
- **差異／風險**（API/相容性變更）：Spring Boot 4.1 的 jOOQ OSS 3.20+ 需要 Java 21
- **判斷命中**：專案實際解析 OSS org.jooq:jooq 3.20+ 且應用目標 Java 17
- **驗證方向**：核實 edition/coordinates/overrides；若不相容則記錄 FAIL，不得擅自升 Java
- 來源：SPRING_BOOT_41_NOTES。

## SB41-JACKSON-HANDLER-009 — 自動配置的 Jackson Mapper 現可透過 Spring Bean HandlerInstantiator 建立 Handler
- **差異／風險**（驗證風險，非已確認通用 breaking change）：自動配置的 Jackson Mapper 現可透過 Spring Bean HandlerInstantiator 建立 Handler
- **判斷命中**：自訂 Serializer/Deserializer 或多組手動建立 Mapper
- **驗證方向**：解析 Mapper origin & handler 從 Bean 建立的行為，不推定所有 Mapper 受影響
- 來源：SPRING_BOOT_41_NOTES。

## SB41-GRADLE-BUILDINFO-010 — Gradle bootBuildInfo 預設輸出位置/檔名調整
- **差異／風險**（行為差異）：Gradle bootBuildInfo 預設輸出位置/檔名調整
- **判斷命中**：Gradle 專案依賴舊 build-info.properties 路徑
- **驗證方向**：檢查消費端，必要時顯式 filename 並驗證產物
- 來源：SPRING_BOOT_41_NOTES。

## SB41-DEPENDENCY-BOM-011 — 4.1.3 BOM 第三方版本與 4.0 不同
- **差異／風險**（驗證風險，非已確認通用 breaking change）：4.1.3 BOM 第三方版本與 4.0 不同
- **判斷命中**：專案依賴 Hibernate/Security/jOOQ/MyBatis 等或有版本覆寫
- **驗證方向**：對照最終依賴樹與 JDK；不能假設 4.1.0 發布時的依賴等於 4.1.3
- 來源：SPRING_BOOT_41_NOTES。

