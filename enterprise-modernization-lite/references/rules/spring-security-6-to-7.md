# spring-security-6-to-7

適用版本：Spring Security 6.x → 7.x。依實際 source/target 版本、功能及 effective config 判斷；不適用須有證據。

來源 ID 見 `../SOURCES.md`。文字命中僅為候選；有行為疑慮時做 focused A/B。

## SEC7-DSL-001 — HttpSecurity Lambda DSL
- **差異／風險**（API/相容性變更）：舊無 Lambda 的鏈式 Security DSL 在 Security 7 不再有效，需改為 Lambda DSL；自訂 DSL 的 apply 改 with。
- **判斷命中**：搜尋：HttpSecurity .and()；.authorizeHttpRequests()；.apply(custom DSL)。確認：all filterChains；@Order；custom DSL behavior；exception handlers。
- **驗證方向**：compile；authorization matrix；filter order
- **注意／修正**：改成 Lambda DSL 並維持 chain/order；自訂 DSL 使用 with。
- 來源：SEC7_CONFIG_PREP。

## SEC7-ACCESS-002 — 舊 AccessDecision API 拆出相容模組
- **差異／風險**（API/相容性變更）：AccessDecisionManager / AccessDecisionVoter 等移到 spring-security-access legacy module，長期應規劃 AuthorizationManager。
- **判斷命中**：搜尋：AccessDecisionManager；AccessDecisionVoter；FilterSecurityInterceptor。確認：active voters；access expressions；custom metadata source；alternatives。
- **驗證方向**：compile；same allow/deny matrix；denial response
- **注意／修正**：不得為通過測試而放寬原有授權。
- 來源：SEC7_AUTH_MIGRATION。

## SEC7-MATCHER-003 — RequestMatcher / DispatcherType / FilterChain 順序
- **差異／風險**（驗證風險，非已確認通用 breaking change）：舊 shouldFilterAllDispatcherTypes API 的準備指南建議改 dispatcherTypeMatchers；任何路徑匹配重構必須驗證實際授權效果。
- **判斷命中**：搜尋：requestMatchers；securityMatcher；shouldFilterAllDispatcherTypes；dispatcherTypeMatchers。確認：servletPath/contextPath；proxy；chains ordering；ERROR/FORWARD/ASYNC dispatch。
- **驗證方向**：anonymous,user,admin matrix；encoded path；dispatcher behavior
- 來源：SEC7_CONFIG_PREP；SEC7_AUTH_REQUEST。

## SEC7-METHOD-004 — @PreAuthorize 參數與 Method Security
- **差異／風險**（驗證風險，非已確認通用 breaking change）：SpEL 依賴方法參數名稱時需要編譯保留 -parameters；Security 7 對部分 Advisor 客製化有調整。
- **判斷命中**：搜尋：@PreAuthorize(#id)；@PostAuthorize；AuthorizationAdvisorProxyFactory。確認：compiler -parameters；AOP proxying；custom method interceptors。
- **驗證方向**：method call role + ownership matrix；proxy crossing；parameter name tests
- 來源：SEC7_AUTH_PREP。

## SEC7-JACKSON-005 — Spring Security Jackson 2→3 Session/Token
- **差異／風險**（API/相容性變更）：SecurityJackson2Modules 與 Jackson2 ObjectMapper 應改為 Jackson3 JsonMapper.Builder / SecurityJacksonModules；來源與目標序列化應以真實資料驗證。
- **判斷命中**：搜尋：SecurityJackson2Modules；SecurityJacksonModules；ObjectMapper；Session serializer。確認：actual session serializer；Redis payload；custom polymorphic modules。
- **驗證方向**：deserialize old sessions；roundtrip security context；reject disallowed types
- 來源：SEC7_MIGRATION。

## SEC7-JWT-006 — Nimbus JWT typ Header 驗證
- **差異／風險**（行為差異）：Security 7 將 typ 驗證整合到 JwtTypeValidator，相關預設驗證與客製驗證配置需重新比對。
- **判斷命中**：搜尋：NimbusJwtDecoder；JwtValidators；JwtTypeValidator；validateTypes；jwtProcessorCustomizer。確認：issuer；allowed typ list；custom JwtDecoder beans；jwk keys and errors。
- **驗證方向**：JWT and missing typ, JWT typ, custom typ, invalid signature, expired
- **注意／修正**：保留原 typ 驗證安全契約，避免漏驗或重複驗證。
- 來源：SEC7_OAUTH_PREP；SEC7_OAUTH_MIGRATION。

## SEC7-JWK-007 — Nimbus JWT JWK 連線逾時
- **差異／風險**（行為差異）：Security 7 的 NimbusJwtDecoder 預設 JWK 抓取連線與讀取 timeout 從 500ms 調整為 30s（未自訂 RestOperations 時）。
- **判斷命中**：搜尋：NimbusJwtDecoder.withIssuerLocation；JWK Set。確認：custom RestOperations；http client；retries and gateway timeout；availability SLA。
- **驗證方向**：JWK slow, timeout, outage；downstream thread and health impact
- **注意／修正**：如實測顯示影響 SLA，可局部恢復原 timeout；不全域改 HTTP client。
- 來源：SEC7_OAUTH_MIGRATION。

## SEC7-OPAQUE-008 — Opaque Token Introspection Credentials Encoding
- **差異／風險**（行為差異）：Opaque token support 會編碼 Client ID/Secret；若舊專案自行編碼，需避免雙重編碼。
- **判斷命中**：搜尋：introspectionClientCredentials；OpaqueTokenIntrospector；SpringOpaqueTokenIntrospector。確認：identity server required encoding；special chars in credentials；custom client。
- **驗證方向**：introspection request auth header；URL unsafe secret；200/401/errors
- **注意／修正**：確認雙重編碼才移除多餘編碼；必要時保留自訂實作。
- 來源：SEC7_OAUTH_PREP。

## SEC7-CONTEXT-009 — 自訂 Filter 與 SecurityContext 儲存
- **差異／風險**（驗證風險，非已確認通用 breaking change）：自訂 Filter 手動設定 SecurityContext 時需確認是否透過 SecurityContextRepository 持久化；不能假定 Security 7 引入此變更。
- **判斷命中**：搜尋：OncePerRequestFilter；SecurityContextHolder.setContext；SecurityContextRepository。確認：filter chain；session policy stateless/stateful；explicit save and repository。
- **驗證方向**：same session subsequent request；logout；concurrent requests
- 來源：SEC7_SESSION_REF。

## SEC7-CSRF-010 — CSRF / CORS / Cookie / Session 政策
- **差異／風險**（驗證風險，非已確認通用 breaking change）：Security Policy 的有效結果受 Filter 與 Servlet Container 改動影響；此規則是驗證風險盤點，不主張 Security 7 必然修改各預設值。
- **判斷命中**：搜尋：csrf；cors；cookie；sessionManagement；SameSite；CookieCsrfTokenRepository。確認：effective chain；reverse proxy；servlet container；session storage。
- **驗證方向**：GET/POST with/without CSRF, preflight, credentials, cookie attributes
- 來源：SEC7_AUTH_REQUEST；BOOT4_MIGRATION。

## SEC7-TEST-011 — Security Test Starter 與 Mock User 測試
- **差異／風險**（API/相容性變更）：Boot 4 有技術專屬 Test Starter；測試 classpath 和 MockMvc wiring 必須核對，避免授權測試假性缺席。
- **判斷命中**：搜尋：spring-security-test；spring-boot-starter-security-test；@WithMockUser；MockMvc。確認：test module；auto configuration；profiles；method security setup。
- **驗證方向**：security test discovery；MockMvc 401/403/200；auth mock isolation
- 來源：BOOT4_MIGRATION。

## SEC7-AUTHZSRV-012 — OAuth2 Authorization Server 與 Token 格式
- **差異／風險**（驗證風險，非已確認通用 breaking change）：Security 7 的 Authorization Server 預設使用 Jackson 3；如果原系統有 JWT/consent/authorization 持久化需驗證跨版本讀寫。
- **判斷命中**：搜尋：spring-security-oauth2-authorization-server；OAuth2AuthorizationService；Redis/JDBC token serialization。確認：registered client schema；signing keys；persistence serializer；session/cookie。
- **驗證方向**：existing refresh tokens, auth code flow, key rotation, token refresh
- 來源：SEC7_MIGRATION。

