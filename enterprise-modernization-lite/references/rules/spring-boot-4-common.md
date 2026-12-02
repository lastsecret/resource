# spring-boot-4-common

適用版本：Spring Boot 3.5.x → 4.0.x（包含直升 4.1.x）。依實際 source/target 版本、功能及 effective config 判斷；不適用須有證據。

來源 ID 見 `../SOURCES.md`。文字命中僅為候選；有行為疑慮時做 focused A/B。

## SB4-MODULAR-001 — Spring Boot 4 模組化與 Starter 缺漏
- **差異／風險**（API/相容性變更）：Boot 4 將自動配置拆成技術別模組；僅引用第三方套件或舊 Starter，可能無法取得對應 Boot 自動配置。
- **判斷命中**：適用：pom.xml or build.gradle；technologies such as Flyway/Liquibase/REST client/GraphQL/JPA。確認：effective BOM and dependency tree；actual Boot starter used；auto-configuration conditions；configuration properties bound；third-party library compatible versions。
- **驗證方向**：dependency tree diff；auto configuration report；context start；feature smoke
- **注意／修正**：補上實際缺少的技術 Starter；classic starter 只作暫時相容用途。
- 來源：BOOT4_MIGRATION；BOOT4_MODULES。

## SB4-PACKAGE-002 — Spring Boot 自動配置類別搬移
- **差異／風險**（API/相容性變更）：Boot 4 採模組專屬 package；多種以前位於 org.springframework.boot.autoconfigure 的 API 位置變動。
- **判斷命中**：適用：imports from org.springframework.boot.autoconfigure.*；direct autoconfiguration/condition references。確認：symbol class resolved target location；module dependency presence；custom AutoConfiguration imports；compiler diagnostics。
- **驗證方向**：compile all modules；auto configuration load；bean wiring
- **注意／修正**：根據實際 symbol 與目標模組更新 import/依賴；不能只做字串全域替換。
- 來源：BOOT4_MIGRATION；BOOT4_MODULES。

## SB4-TEST-003 — 技術專屬 Test Starter 依賴變化
- **差異／風險**（API/相容性變更）：Boot 4 引入各技術對應的 test starter；過往直接依賴某些 test library 未必能得到完整測試自動配置。
- **判斷命中**：適用：spring-boot-starter-test or direct spring-security-test etc；tests use MockMvc/Security/JPA/GraphQL。確認：test classpath and starter selection；test annotations and slices；missing beans in test context；test runtime and profiles。
- **驗證方向**：test compile；run test slices；mock security context；data jpa test
- **注意／修正**：補必要技術 test starter；確認原測試仍被發現、執行。
- 來源：BOOT4_MIGRATION。

## SB4-PROPERTIES-004 — 移除或更名的 Spring Boot 設定屬性
- **差異／風險**（API/相容性變更）：Boot 4 某些 properties 被更名或移除；properties migrator 可提供暫時診斷與遷移，但完成後應移除。
- **判斷命中**：適用：application properties/yaml and imported config；boot 3 names in custom config。確認：all active property sources；env vars and commandline args；source property actually effective；target property equivalents per 4.0 patch；properties migrator warnings。
- **驗證方向**：env property snapshot；config binding；boot startup；behavior contract
- **注意／修正**：依語意更新實際有效設定；無等價設定時局部調整，完成後移除 properties migrator。
- 來源：BOOT4_MIGRATION。

## SB4-JACKSON-MODULE-005 — Jackson 模組自動註冊策略改變
- **差異／風險**（行為差異）：Boot 4 auto-configured Jackson Mapper 會找到並註冊 classpath 上所有可見模組，而 Boot 3 只自動註冊部分已知模組。
- **判斷命中**：適用：Jackson custom modules or third-party serializers in classpath。確認：actual mapper bean and module list；spring.jackson.find-and-add-modules；registered serializers/deserializers；JSON request/response scope；enumerate manually constructed new ObjectMapper / new JsonMapper / JsonMapper.builder().build and factory/copy paths；trace actual Spring auto-configured JsonMapper versus custom @Bean and local instances, per callsite；do not infer spring.jackson.* affects non-Spring-managed mappers。
- **驗證方向**：json golden round trip；module list snapshot；polymorphic type cases
- **注意／修正**：只有有效 module set 有差異且影響契約時才調整 discovery 或局部明確註冊。
- 來源：BOOT4_MIGRATION。

## SB4-JACKSON-API-006 — Jackson 3 package / Component / Customizer API 調整
- **差異／風險**（API/相容性變更）：Jackson 3 由 com.fasterxml.jackson 主要改為 tools.jackson；Boot 的 JsonComponent、JsonMixin 與 Customizer 等 API 名稱或 package 調整，例外有 annotations 保留舊 package。
- **判斷命中**：適用：Jackson2ObjectMapperBuilderCustomizer/@JsonComponent/@JsonMixin；com.fasterxml.jackson.databind imports。確認：actual jackson2 vs jackson3 coexistence；Spring-managed mapper vs custom ObjectMapper；annotation target type exceptions；module registration；target compilation errors；enumerate manually constructed new ObjectMapper / new JsonMapper / JsonMapper.builder().build and factory/copy paths；trace actual Spring auto-configured JsonMapper versus custom @Bean and local instances, per callsite；do not infer spring.jackson.* affects non-Spring-managed mappers。
- **驗證方向**：compile；serialize deserialize goldens；custom mapper bean；request response contract
- **注意／修正**：不能把所有 com.fasterxml.jackson.* 當成需改名；jackson-annotations 有例外。 不要全域替換 com.fasterxml.jackson；jackson-annotations 保留舊 package，混用兩個 major 的 consumer 要分別確認。
- 來源：BOOT4_MIGRATION。

## SB4-HTTP-CONVERTER-007 — HttpMessageConverter 註冊方式的相容性
- **差異／風險**（API/相容性變更）：Boot 4 不再以宣告任意 HttpMessageConverter Bean 的方式自動提供舊有支援；應評估 client/server 各自的 customizer。
- **判斷命中**：適用：custom HttpMessageConverter bean；custom HttpMessageConverters bean。確認：converter used by controller or RestClient/RestTemplate；ordering and media types；serialization behavior；client/server call path。
- **驗證方向**：content negotiation；request response media types；custom converter order；client server diff
- **注意／修正**：依 server 或 client 實際使用情境採相應 HttpMessageConverters customizer。
- 來源：BOOT4_MIGRATION。

## SB4-RESTCLIENT-008 — RestTemplate / RestClient 所需 Starter 與 Client 行為
- **差異／風險**（驗證風險，非已確認通用 breaking change）：Boot 4 有獨立 RestClient Starter；既有透過隱含依賴取得 REST Client 自動配置的專案，需重查實際依賴與客製化。
- **判斷命中**：適用：RestTemplateBuilder/RestClient.Builder or RestTemplate usage；spring-boot-starter-restclient absent。確認：effective clients, request factories and timeout settings；interceptors, trace headers and converters；SSL bundle/proxy config；auto config condition report。
- **驗證方向**：outbound http contract；timeout；header trace propagation；ssl proxy；converter
- 來源：BOOT4_MIGRATION。

## SB4-ACTUATOR-009 — Liveness / Readiness Probe 預設啟用
- **差異／風險**（行為差異）：Boot 4 liveness/readiness Health Groups 預設啟用，可能影響暴露端點及部署環境設定。
- **判斷命中**：適用：spring-boot-starter-actuator；management.endpoint.health.probes.* or k8s probes。確認：actual probe routes and management ports；Spring Security access control；ingress and k8s probe path；effective probe enabled property。
- **驗證方向**：health endpoint security；liveness readiness；deployment routes；overload health
- **注意／修正**：維持原 probe/health groups 及安全暴露契約，不只確認 endpoint 存在。
- 來源：BOOT4_MIGRATION。

## SB4-ENTITYSCAN-010 — @EntityScan Import 與例外轉譯屬性搬移
- **差異／風險**（API/相容性變更）：Boot 4 @EntityScan 新位置為 org.springframework.boot.persistence.autoconfigure.EntityScan；spring.dao.exceptiontranslation.enabled 改由 spring.persistence.exceptiontranslation.enabled 提供。
- **判斷命中**：適用：@EntityScan or spring.dao.exceptiontranslation.enabled。確認：target import path；entity scanning base packages；effective persistence exception translation；DB and repository behavior。
- **驗證方向**：entity discovery；jpa startup；repository exception translation
- 來源：BOOT4_MIGRATION。

## SB4-SECURITY-011 — Spring Security 7 與 Jackson 3 的相容性
- **差異／風險**（行為差異）：Spring Security 7 JSON 序列化模組的 Jackson 2 SecurityJackson2Modules 應改為 Jackson 3 SecurityJacksonModules 及對應 JsonMapper.Builder。
- **判斷命中**：適用：SecurityJackson2Modules；custom SecurityContext JSON session/token serialization。確認：actual security version；session persistence and token serializer；login/logout/redirect contract；effective custom ObjectMapper and modules。
- **驗證方向**：authentication；session deserialize；token claims；login logout；authorization
- 來源：SEC7_MIGRATION；BOOT4_MIGRATION。

## SB4-SESSION-012 — Spring Session Redis Properties 更名
- **差異／風險**（API/相容性變更）：Spring Session Data Redis Properties spring.session.redis.* 改為 spring.session.data.redis.*。
- **判斷命中**：適用：spring.session.redis.*；Spring Session Redis implementation。確認：effective session repository；Redis namespace, serializer and cookie config；config source precedence；cluster-specific property files。
- **驗證方向**：session create read；ttl；cookie；multi instance session
- 來源：BOOT4_MIGRATION。

## SB4-SERVLET-013 — Servlet 6.1 / Framework 7 依賴與容器相容性
- **差異／風險**（API/相容性變更）：Boot 4 基於 Jakarta Servlet 6.1、Spring Framework 7；現行內嵌容器可用 Tomcat 11 或 Jetty 12.1。
- **判斷命中**：適用：Servlet MVC or WAR deployment；jakarta.servlet API imports or external container。確認：actual servlet API resolved artifact；Tomcat/Jetty version；Servlet filters and custom container APIs；WAR external deployment target。
- **驗證方向**：startup；filter mapping；asynchronous servlet；websocket if used
- 來源：BOOT4_MIGRATION；BOOT4_REQUIREMENTS；SPRING7_RELEASE。

## SB4-TOMCAT-WAR-014 — 外部 Tomcat WAR 的 Runtime Starter 調整
- **差異／風險**（API/相容性變更）：Boot 4 在部署 WAR 至 Tomcat 時，官方要求將 spring-boot-starter-tomcat 改成 spring-boot-starter-tomcat-runtime。
- **判斷命中**：適用：WAR deployment to external Tomcat。確認：packaging type；provided/runtime scope；actual container version 11+；boot repackage plugin and WAR startup。
- **驗證方向**：war packaging；external container deploy；servlet context start
- 來源：BOOT4_MIGRATION。

