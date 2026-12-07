# G02 — Java 17 → Java 21 Migration Guideline

## 1. 目的與適用範圍

本指南以 Oracle JDK 21 Migration Guide 為主要依據，補充 OpenJDK JEP 與企業 Java/Maven 專案的實務檢核方向。

- 來源：Java 17 LTS。
- 目標：Java 21 LTS。
- 涵蓋 Java 18、19、20、21 的累積行為及 API 差異。
- 優先維持既有業務行為，不將 Virtual Threads、新語法或其他非必要重構綁定在版本遷移中。

若同時需要 Spring Boot 2 → 3，建議先完成 Framework 升級並維持 Java 17，再獨立遷移 Java 21。使用支援 Java 21 的 Spring Boot 版本（例如 3.2 以上），並確認實際 Patch Version 的系統需求。

本指南為官方資料的重點整理及實務檢核建議，非官方文件逐字翻譯；安全性、第三方套件與 JVM 參數仍需依實際 JDK Distribution、Patch Version 和部署環境判斷。

## 2. 建議執行流程

```text
確認 Java 17 基準與目標 JDK Distribution
    ↓
保存原始程式快照及既有測試結果
    ↓
盤點依賴、Compiler Plugin、JVM Options
    ↓
使用 JDK 21 執行原 Java 17 Jar（可行時）
    ↓
升級必要的第三方套件、修正 Runtime 問題
    ↓
視需求調整 Compiler Release 至 21
    ↓
OpenRewrite（可用時）及剩餘修復
    ↓
編譯、測試及 Knowledge Rule Review
    ↓
必要的 A/B Test、部署及效能驗證
```

Oracle 建議先以新 JDK 執行既有程式，再進行重新編譯、更新依賴並分析相容性問題。若原始 Jar 無法取得，記錄限制並使用原始快照建立基準。

來源：[Preparing for Migration][prepare]。

### 三種 Java 版本必須分開確認

| 名稱 | 意義 |
|---|---|
| Build JDK | 執行 Maven、Compiler、Build Plugin 的 JDK |
| Compiler Release | 編譯目標 Java 版本及可使用的標準 API |
| Runtime JDK | 實際執行應用程式的 JDK |

使用 JDK 21 並不代表必須立即將 `--release` 改為 21。若要求繼續支援 Java 17 Runtime，可先保留 `--release 17`，並驗證所有 Runtime 依賴仍相容。

## 3. 升級檢核規則

### JDK21-01 — 預設 Charset 改為 UTF-8（Behavior Change）

**差異：** Java 18（JEP 400）起，Java SE 的預設 Charset 改為 UTF-8。Java 17 在 Windows 可能使用 MS950、Big5 等環境相關編碼。Console I/O 等例外需依 API 確認。

**判斷命中：** 搜尋沒有指定 Charset 的文字／位元組轉換，例如：

```java
new FileReader(path);
new FileWriter(path);
new InputStreamReader(stream);
new OutputStreamWriter(stream);
new String(bytes);
text.getBytes();
```

**修正／驗證：** 明確使用資料契約指定的 Charset，而非一律改為 UTF-8。

```java
new InputStreamReader(stream, StandardCharsets.UTF_8);
```

診斷時可暫時使用 `java -Dfile.encoding=COMPAT -jar app.jar` 恢復依平台決定預設 Charset 的方式。長期應明確定義編碼。A/B Test 使用實際中文、CSV、固定長度檔案、銀行交換檔與第三方匯入匯出資料，必要時比較原始位元組。

來源：[Significant Changes in the JDK][changes]、[JEP 400](https://openjdk.org/jeps/400)。

### JDK21-02 — 已移除或不再可用的 API（Breaking Change）

| API | Java 21 狀態 |
|---|---|
| `java.lang.Compiler` | 已移除 |
| `javax.management.remote.rmi.RMIIIOPServerImpl` | 已移除 |
| `ThreadGroup.allowThreadSuspension()` | 已移除 |
| `Thread.stop()` | 呼叫時拋出 `UnsupportedOperationException` |
| `Thread.suspend()` / `Thread.resume()` | 呼叫時拋出 `UnsupportedOperationException` |
| `Object.finalize()` | Deprecated for Removal，尚未移除 |
| `URL` Constructors | Deprecated，尚未移除 |

**判斷命中：** 搜尋直接呼叫、Reflection、第三方工具、舊版 Thread 管理及資源釋放邏輯。

**修正／驗證：** 已移除或失效 API 必須修正；Deprecated API 依風險與業務需求規劃，不一律強制重構。以可控停止、interrupt、明確資源生命週期等方式替代危險的舊 Thread／Finalizer 用法。

來源：[Removed APIs][removed]、[JDK 21 Release Notes][release]。

### JDK21-03 — Internal API、Reflection 與封裝（Validation）

**判斷命中：** 檢查 `sun.*`、`com.sun.*`、`jdk.internal.*`、`setAccessible(true)`、`--add-opens`、`--add-exports`。這些搜尋結果是候選風險，不代表全部違規；部分 `com.sun` API 是受支援的公開 API。強封裝已在 Java 17 存在，不能描述成 Java 21 才新增的限制。

使用 JDK 21 內建工具：

```bash
jdeps --jdk-internals target/classes
jdeprscan --release 21 target/classes
jdeprscan --release 21 --for-removal target/classes
```

必要時提供完整 Classpath 並分析第三方 JAR。這些工具無法完整涵蓋動態 Reflection；仍需執行相關測試。避免無條件擴大 `--add-opens` 權限。

來源：[Preparing for Migration][prepare]、[Oracle JDK 21 Migration Guide][migration]。

### JDK21-04 — Build Plugin 與 Bytecode 相容性（Validation）

Java 21 Class File Major Version 為 65。舊版 Bytecode Parser／Instrumentation 工具可能出現 `Unsupported class file major version 65`。

| 元件 | 判斷方向 |
|---|---|
| Maven Compiler Plugin | JDK 21 編譯與 release 設定 |
| Surefire / Failsafe | Test JVM、JUnit Provider、Fork |
| JaCoCo | Class File 65 支援 |
| Lombok | Javac 內部 API 相容性 |
| ASM | Bytecode Parser 支援 |
| Byte Buddy / Mockito | Instrumentation、Mock Maker |
| OpenTelemetry Java Agent / APM | JDK 21 相容性 |
| OpenRewrite | Java 21 Parser 與 Plugin JDK 需求 |

**驗證／修正：** 比對實際 Plugin 與 Library 版本的官方支援範圍；只升級必要套件，檢查直接依賴、BOM 覆蓋與 Maven Plugin 自身的依賴。確認編譯、單元測試、Coverage、Instrumentation 均能正常執行。

來源：[Preparing for Migration][prepare]；表內工具為企業專案延伸檢核，需另查各工具官方文件。

### JDK21-05 — Java Agent 動態載入（Warning）

**差異：** Java 21（JEP 451）開始在執行期間動態載入 Agent 時輸出警告，尚未預設全面禁止。

**判斷命中：** Mockito Inline Mock Maker、Byte Buddy Agent、APM Dynamic Attach、自訂 Instrumentation。檢查測試與正式環境啟動 Log。

**驗證／修正：** 優先遵循工具官方指引，必要時改為 JVM 啟動時載入：

```bash
java -javaagent:agent.jar -jar app.jar
```

啟動時的 `-javaagent` 不屬於該動態載入警告情境。不能將警告一律當成升級失敗，也不要只為消除警告就放寬政策。

來源：[JEP 451](https://openjdk.org/jeps/451)、[JDK 21 Release Notes][release]。

### JDK21-06 — TLS 與 Security Provider（Validation）

**判斷命中：** HTTPS、Oracle Wallet、LDAPS、OIDC/JWT、JKS/PKCS12、XML Signature、Security Manager、自訂 TrustStore／KeyStore。

**驗證：** 使用實際憑證、TLS Server 與安全設定測試 Handshake、簽章、Token 驗證、憑證鏈與金鑰載入；檢查 `java.security` 的演算法限制及 JDK 發行商／Patch 差異。不得為使舊系統可連線而直接放寬整個 JVM 的安全限制。

來源：[Security Updates][security]、[JDK 21 Release Notes][release]。

### JDK21-07 — JVM 參數與部署環境（Configuration / Validation）

| 位置 | 檢核內容 |
|---|---|
| Dockerfile | Build / Runtime Base Image |
| Jenkins / CI | JDK Toolchain、Maven JDK |
| Kubernetes | JVM Options、CPU/Memory Limit |
| Maven | JAVA_HOME、Compiler Release、Toolchains |
| 啟動 Script | GC、Heap、JVM Options |
| APM | Agent 版本與載入方式 |

確認實際執行環境：

```bash
java -version
javac -version
mvn -version
```

若採用 Spring Boot Parent 且確定 Compiler Release 需升至 21：

```xml
<properties>
    <java.version>21</java.version>
</properties>
```

一般 Maven 專案可明確設定：

```xml
<properties>
    <maven.compiler.release>21</maven.compiler.release>
</properties>
```

以 Effective POM、實際編譯與 Runtime 記錄確認設定生效；檢查已移除／廢棄的 JVM Options，不盲目修改 GC 策略。

來源：[Removed Tools and Components][tools]、[Preparing for Migration][prepare]。

### JDK21-08 — Virtual Threads（選用，不是升級必要條件）

Java 21 正式推出 Virtual Threads（JEP 444）。升級至 Java 21 不代表必須啟用。Spring Boot 3.2 以上可依實際版本支援情況評估：

```properties
spring.threads.virtual.enabled=true
```

若另行啟用，需檢核：

| 項目 | 風險 |
|---|---|
| `synchronized` + Blocking I/O | Java 21 Carrier Thread Pinning |
| ThreadLocal / MDC | Context 傳遞及記憶體 |
| JDBC / HTTP Connection Pool | 下游資源容量仍有限 |
| Executor | 排隊、限流、拒絕與並行語意 |
| Health Check | 慢速 API 壓力下的可用性 |

先完成版本升級，再獨立評估 Virtual Threads。若未啟用，記錄不適用，不新增不必要測試。

來源：[JEP 444](https://openjdk.org/jeps/444)、[Virtual Threads][virtual]。

### JDK21-09 — 效能及資源（Validation）

使用相同測試資料、CPU、Memory Limit、JVM 參數與負載比較 Java 17 / 21：

| 指標 | 比較內容 |
|---|---|
| CPU | 平均及尖峰使用率 |
| Memory | Heap、RSS、Native Memory |
| GC | 次數、Pause Time |
| Startup | 啟動時間 |
| Throughput | QPS |
| Latency | P50、P95、P99 |
| Stability | 長時間運作、資源耗盡 |

此為企業驗收建議，並非 Oracle 要求每個專案均執行完整壓測。依服務 SLA、資源限制與風險決定驗證範圍，不將未執行的效能測試標記為通過。

### JDK21-10 — JDK 發行商與授權（Policy）

明確記錄 JDK Distribution、完整版本、來源、支援期限及適用授權（例如 Oracle JDK、Eclipse Temurin、Amazon Corretto、Azul Zulu）。Oracle JDK 21 的更新版本在 2026 年 10 月之後涉及授權條款變更；企業正式環境應依實際下載的版本及 Oracle 當期授權說明確認，不可將 Oracle JDK 的條款直接套用到其他 OpenJDK Distribution。

來源：[Oracle Java Licensing FAQ](https://www.oracle.com/java/technologies/javase/jdk-faqs.html)。

## 4. OpenRewrite 與 Agent 操作

- 候選 Recipe：`org.openrewrite.java.migrate.UpgradeToJava21`
- Recipe Library：`org.openrewrite.recipe:rewrite-migrate-java`

以實際 Maven Repository 可取得的 Plugin/Recipe 版本執行 `rewrite:discover`，確認 Recipe 可用性、Composite Recipe 前置行為及可能涉及的非必要重構。依實際需求採用 Recipe；若只要求 Runtime 升級、保留 Compiler Release 17，不可執行會擅自提升編譯目標或引入 Java 21 API 的 Recipe。

保存原始快照、排除 `.modernization/` 等歷史升級資料；優先執行可用且符合目標的自動化，其餘由 Agent 處理。無論 Rewrite 是否完整成功，仍須進行 Knowledge Rule Review。

## 5. 驗收清單

- [ ] Java 17 原始程式快照及可取得的原始測試結果已保存。
- [ ] 目標 JDK Distribution、Patch Version、授權、Build／Compiler／Runtime 政策已確認。
- [ ] Spring Boot、直接與間接依賴、Build Plugin 支援目標 JDK。
- [ ] 已評估使用 JDK 21 執行既有 Jar 的結果或記錄不能執行的原因。
- [ ] 可用且符合需求的 OpenRewrite 已執行，剩餘升級已修復。
- [ ] 已檢查 Charset、移除 API、Reflection、JVM Options、Agent、TLS 等適用規則。
- [ ] 規則命中或有疑慮時已建立相同行為 A/B Test；Baseline PASS、Target FAIL 的回歸已分析並修正。
- [ ] 編譯及原有測試通過，必要的新增測試通過。
- [ ] CI、Docker、Kubernetes／正式部署的 JDK 設定一致。
- [ ] Virtual Threads 未被無故啟用；若有啟用已獨立驗證。
- [ ] 必要的效能、安全及部署驗證已完成，未驗證風險有明確紀錄。
- [ ] 每項規則均記錄 PASS / FIXED / NOT_APPLICABLE / FAIL / UNKNOWN、證據及修復內容。

## 6. 官方參考資料

- [Oracle JDK 21 Migration Guide][migration]
- [Preparing for Migration][prepare]
- [Significant Changes in the JDK][changes]
- [Removed APIs][removed]
- [Removed Tools and Components][tools]
- [Security Updates][security]
- [JDK 21 Release Notes][release]
- [Virtual Threads][virtual]
- [JEP 400 — UTF-8 by Default](https://openjdk.org/jeps/400)
- [JEP 444 — Virtual Threads](https://openjdk.org/jeps/444)
- [JEP 451 — Prepare to Disallow the Dynamic Loading of Agents](https://openjdk.org/jeps/451)
- [OpenRewrite — Migrate to Java 21](https://docs.openrewrite.org/recipes/java/migrate/upgradetojava21)
- [Oracle Java Licensing FAQ](https://www.oracle.com/java/technologies/javase/jdk-faqs.html)

[migration]: https://docs.oracle.com/en/java/javase/21/migrate/
[prepare]: https://docs.oracle.com/en/java/javase/21/migrate/preparing-migration.html
[changes]: https://docs.oracle.com/en/java/javase/21/migrate/significant-changes-jdk-release.html
[removed]: https://docs.oracle.com/en/java/javase/21/migrate/removed-apis.html
[tools]: https://docs.oracle.com/en/java/javase/21/migrate/removed-tools-and-components.html
[security]: https://docs.oracle.com/en/java/javase/21/migrate/security-updates.html
[release]: https://www.oracle.com/java/technologies/javase/21-relnote-issues.html
[virtual]: https://docs.oracle.com/en/java/javase/21/core/virtual-threads.html
