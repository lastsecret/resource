# undertow-to-tomcat

適用版本：Spring Boot 3.x embedded Undertow → Boot 4.x；依選定 Jetty/Tomcat 分析，Tomcat 專屬設定不可套到 Jetty。依實際 source/target 版本、功能及 effective config 判斷；不適用須有證據。

來源 ID 見 `../SOURCES.md`。文字命中僅為候選；有行為疑慮時做 focused A/B。

## WEB-UNDERTOW-001 — Spring Boot 4 移除 Embedded Undertow
- **差異／風險**（API/相容性變更）：Spring Boot 4 Servlet baseline 6.1；內嵌 Undertow Starter / 自動配置支援已移除。
- **判斷命中**：適用：resolved runtime uses spring-boot-starter-undertow or io.undertow artifacts；application is Servlet MVC or Servlet-based server。確認：actual embedded/external server；POM exclusions and transitive server artifacts；Undertow-only Java customizers / Handler / ServletExtension / XNIO；deployment mode JAR or WAR；Servlet 6.1 readiness。
- **驗證方向**：boot startup；servlet registration；http contract diff；smoke test；security filter chain
- **注意／修正**：選 Jetty（Lite 預設）或 Tomcat，依 `../SERVER.md`；不是無條件改成 Tomcat。
- 來源：BOOT4_MIGRATION；BOOT4_REQUIREMENTS；SPRING7_RELEASE。

## WEB-UNDERTOW-002 — Undertow Worker / IO 設定不能直接換算成 Tomcat 執行緒
- **差異／風險**（驗證風險，非已確認通用 breaking change）：Undertow 的 IO/Worker 模型與 Tomcat Connector / Executor 模型不同；設定鍵與資源行為不具一對一語意。
- **判斷命中**：適用：server.undertow.threads.worker or server.undertow.threads.io；custom XNIO worker or UndertowBuilderCustomizer；existing throughput/SLA requirement。確認：effective Undertow worker/io counts and blocking handlers；sync HTTP wait, synchronized lock and @Transactional boundaries；Tomcat threads.max/min-spare, max-connections, accept-count and executor；CPU/quota/container memory；virtual threads enabled or not。
- **驗證方向**：baseline load profile；load same traffic mix；active threads and queue；p95 p99；rejection rate；health under overload；memory headroom
- **注意／修正**：不以 thread 數相等推定吞吐、記憶體或健康狀態相等。 按選定容器檢查其 thread pool / executor、佇列、連線與 virtual threads；不以相同 thread 數當等價。
- 來源：BOOT35_PROPERTIES；BOOT4_PROPERTIES。

## WEB-UNDERTOW-003 — HTTP 請求解析與限制在換容器後需逐項檢查
- **差異／風險**（驗證風險，非已確認通用 breaking change）：兩種 Servlet 容器在 URI 編碼、encoded slash、Headers、Cookie、multipart、timeouts 等邊界行為可能不同。
- **判斷命中**：適用：Undertow request handling properties or custom handlers；Servlet REST API endpoints。確認：effective proxy/ingress normalization；server.max-http-request-header-size actual semantics；URL encoded slash and semicolon handling；max parameters/cookies/headers/form body；forwarded headers and authentication filters。
- **驗證方向**：http boundary goldens；encoded path query；oversized header；oversized body；forwarded headers；error status mapping
- 來源：BOOT35_PROPERTIES；BOOT4_PROPERTIES。

## WEB-UNDERTOW-004 — Tomcat 11 Connector / graceful shutdown / health 壓測基準
- **差異／風險**（驗證風險，非已確認通用 breaking change）：更換容器後，健康檢查、連線重用、關閉時排空與過載行為須以同條件重測。
- **判斷命中**：適用：embedded Undertow replaced by Tomcat；application uses health checks or ingress readiness。確認：actual liveness/readiness URLs and management port；graceful shutdown / terminationGracePeriod；keep-alive and connection-timeout；worker saturation and actuator isolation；GC and heap pressure。
- **驗證方向**：health reachable under load；graceful shutdown in flight；keepalive contract；resource budget
- **注意／修正**：這條原為 Tomcat 壓測；Jetty 也需按 `../SERVER.md` 比較同類健康/關閉/過載風險。
- 來源：BOOT4_MIGRATION；BOOT4_PROPERTIES。

## WEB-UNDERTOW-005 — Undertow 專用設定轉移至 Tomcat 需要逐項核對語意
- **差異／風險**（行為差異）：Spring Boot 4 不支援 embedded Undertow，server.undertow.* 不會設定新的 Tomcat 容器；部分名稱相似但語意不等價。
- **判斷命中**：適用：actual embedded Undertow usage；explicit server.undertow.* or Undertow customizations。確認：active Spring profile and effective Undertow configuration；env/command line/Config Server overrides；actual Tomcat target settings and potential conflicts；Tomcat-specific Java customizers；runtime source vs target HTTP behavior。
- **驗證方向**：approved conversion map；target server start；http contract diff；accesslog diff；config effective runtime
- **注意／修正**：Tomcat 參考 `../UNDERTOW-TOMCAT-CONVERSION.md`；Jetty 依實際版本設定與 API，不直接複製名稱/數字。
- 來源：BOOT35_PROPERTIES；BOOT4_PROPERTIES；BOOT4_MIGRATION。

## WEB-UNDERTOW-006 — Undertow 預設值和 Tomcat 預設值僅能做行為差異評估
- **差異／風險**（驗證風險，非已確認通用 breaking change）：比較來源與目標容器的文件預設、實際有效值及行為，不代表已確認回歸。
- **判斷命中**：適用：actual embedded Undertow usage。確認：documented default differs from effective runtime default；server.max-http-request-header-size policy；thread/connections/queue settings；HTTP POST vs form post semantics；access log filename defaults and log rotation。
- **驗證方向**：effective runtime config；http load and size boundaries；accesslog filename diff
- **注意／修正**：舊版表格的文件預設不是實際 effective config；只比較已選容器，不能以缺少靜態設定推論沒有 override。
- 來源：BOOT35_PROPERTIES；BOOT4_PROPERTIES。

