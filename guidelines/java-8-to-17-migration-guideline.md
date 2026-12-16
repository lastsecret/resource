# G04 — Java 8 → Java 17 Migration Guideline

## 1. 目的與適用範圍

本指南依 Oracle JDK 17 Migration Guide、JDK 8 至後續版本的專章及 OpenJDK JEP 整理，適用於企業 Java 專案由 Java 8 升至 Java 17。規則涵蓋 Java 9–17 累積變更，並補充 Maven、Spring Boot、JDBC、容器及 CI 的實務驗證。

- 來源：實際 Java 8 distribution / update，目標：專案指定的 Java 17 distribution / patch。
- Java 8 → 17 可直接遷移；11 可用於定位問題，不是強制中繼部署版本。
- 保留業務行為。Java 升級不等同 Spring Boot 2 → 3 或 javax → jakarta。
- 不強制改寫成新語法，不自動導入 Java 21 Virtual Threads。若同時升級 Framework，分別追蹤其規則與證據。
- 本文是官方文件的重點整理及企業延伸建議，非官方逐字翻譯。風險分類是本指南的判斷。

## 2. 建議執行流程

1. 確認來源/目標 JDK、Framework 版本、執行環境、測試範圍。
2. 在 Java 8 建立 baseline：原始碼快照、依賴樹、既有測試、啟動參數與必要行為樣本。
3. 先用 JDK 17 啟動原 Java 8 編譯 artifact，觀察 runtime incompatibility、JVM flags 與 warnings。
4. 更新必要依賴與建置工具，確認可用 OpenRewrite Recipe，再升級 compiler release。
5. 編譯與既有測試通過後，仍執行全部適用 Migration Rules；命中或疑慮才建立聚焦 A/B Test。
6. 同一份業務測試及資料先跑 baseline，再跑 target，修復確認回歸；必要時重跑完整測試。
7. 紀錄 unresolved items、部署驗證、變更範圍與回滾方式。

## 3. 主要版本邊界

| 版本 | 需注意的變更 |
|---|---|
| 9 | JPMS、JDK layout、G1、CLDR、ResourceBundle、Regex、PKCS12、Unified Logging |
| 10 | Version string 調整、javah 移除 |
| 11 | Java EE/CORBA、Deployment Stack 移除；TLS 1.3 |
| 12–13 | 舊 finalize、trace API、工具與安全更新 |
| 14 | CMS、Pack200、ACL API 移除 |
| 15 | Nashorn、rmic 移除；Biased Locking 預設關閉 |
| 16 | 強封裝預設收緊、舊 tracing flags、弱憑證/曲線移除 |
| 17 | 強封裝不能再透過 --illegal-access 放寬、RMI Activation 移除、Security Manager 廢棄 |

## 4. Migration Rules

各規則均需判定適用性、實際命中、處理與驗證證據。Breaking 指 API/工具移除或相容性阻擋；Behavior 指可能編譯成功但結果不同；Validation 指需查證而非已確認的回歸；Deprecated 不等於必須立即改寫。

### JDK17-01 — Build / Compiler / Runtime 版本（必要檢核）

**版本邊界：** 17。

**判斷命中：** Maven POM、parent、toolchains.xml、JAVA_HOME、Dockerfile、CI、IDE；確認實際 mvn -version 與 javac -version。

**修正方向：** 分開記錄 Build JDK、Compiler Release、Runtime JDK。先在 JDK 17 執行原 Java 8 Jar，再按需求設定 maven.compiler.release=17。若仍需產出 Java 8 相容 Jar，使用 --release 8，不可只設定 target=8。Java 17 class file major version 為 61；不能交由 Java 8 Runtime 執行。

**驗證／A/B Test：** 使用乾淨建置與部署映像驗證每個 module 的 class 版本與實際啟動。

**來源：** [prepare][prepare] [javac][javac]。

### JDK17-02 — 第三方 Library、Framework、Plugin（相容性檢核）

**版本邊界：** 9–17。

**判斷命中：** 解析 dependency:tree 與 effective POM；盤點 Lombok、ASM、Byte Buddy、Mockito、JaCoCo、Groovy、Hibernate、Spring、JDBC Driver、APM Agent、Surefire/Failsafe、Compiler、Shade、Gradle。

**修正方向：** 僅更新不支援目標 JDK 或安全政策要求的版本；查看各廠商相容矩陣。Spring Boot 版本應明確支援 Java 17；不要把 Boot 3 或 Jakarta 遷移當成 Java 17 的必要條件。注意 plugin dependency 不一定出現在 application dependency tree。

**驗證／A/B Test：** clean test、annotation processing、mock、coverage、fat Jar、真實 Driver 連線與 Agent 啟動。遇到 Unsupported class file major version 61，定位實際 bytecode reader。

**來源：** [prepare][prepare]（工具清單為企業延伸）。

### JDK17-03 — Java EE / CORBA 模組移除（Breaking）

**版本邊界：** 11。

**判斷命中：** 搜尋 javax.xml.bind、javax.xml.ws、javax.jws、javax.activation、javax.annotation、org.omg、java.corba、java.se.ee、--add-modules、wsimport、xjc。

**修正方向：** 按需求補入相容的 API 及 implementation（如 JAXB 2.x API/runtime、JAX-WS 2.x runtime、Activation、JSR-250）；需要工具時改用 Maven plugin 或獨立工具。版本由 Framework/BOM 決定。CORBA 需獨立實作或另案遷移。Java 17 本身不要求 javax → jakarta；尤其 javax.transaction.xa 仍存在，javax.sql、javax.crypto、javax.net.ssl 等不應被全域替換。

**驗證／A/B Test：** 以實際 classpath 執行 JAXB marshal/unmarshal、SOAP client、generated sources、Bean lifecycle、CORBA 互通。驗證非僅編譯成功；避免 API jar 存在但 provider 缺失。

**來源：** [tools][tools] [JEP320][JEP320]。

### JDK17-04 — JDK Internal API 與 Reflection 強封裝（Breaking / Runtime）

**版本邊界：** 9、16、17。

**判斷命中：** 搜尋 sun.*、com.sun.*、jdk.internal.*、setAccessible(true)、MethodHandles、--illegal-access、--add-opens、--add-exports；查閱 InaccessibleObjectException / IllegalAccessError。

**修正方向：** 優先升級呼叫方或改用公開 API。JDK 17 的 --illegal-access 已無法解除封裝；必要時依實際 package 使用最小範圍 --add-opens（深度反射）或 --add-exports（非匯出 package 存取），明確記錄理由與移除計畫。sun.misc.Unsafe 部分仍保留，不代表應繼續依賴。

**驗證／A/B Test：** 用 JDK 17 執行序列化、ORM、Proxy、CGLIB、測試 mock、反射框架。確認未靠全域開放封裝掩蓋問題。jdeps 不足以找出所有動態反射。

**來源：** [jdk8][jdk8] [changes][changes] [JEP403][JEP403]。

### JDK17-05 — 已移除的內部 API / Base64（Breaking）

**版本邊界：** 9 起。

**判斷命中：** sun.misc.BASE64Encoder/Decoder、sun.reflect.Reflection.getCallerClass、com.sun.image.codec.jpeg、java.awt.peer。

**修正方向：** Base64 改 java.util.Base64；按原本換行、padding、URL-safe、非法輸入規則選 basic/MIME/URL encoder。呼叫堆疊可評估 StackWalker；JPEG 使用 ImageIO。不要僅因 com.sun 前綴就認定所有 API 已移除。

**驗證／A/B Test：** 比較 Base64 byte-for-byte 輸出、簽章與 token、圖檔結果、呼叫者判斷。

**來源：** [apis][apis]。

### JDK17-06 — 已移除的 Java SE API（Breaking）

**版本邊界：** 9–17。

**判斷命中：** Thread.stop(Throwable)、Thread.destroy、System/Runtime.runFinalizersOnExit、Runtime.traceInstructions/traceMethodCalls、java.security.acl、Pack200、java.rmi.activation、SSLSession.getPeerCertificateChain、舊 finalize override。

**修正方向：** 依移除清單逐項選擇受支援替代；執行緒採 cooperative interruption；資源釋放使用 try-with-resources/close；SSLSession 改 getPeerCertificates 並確認型別。Object.finalize 在 17 尚未移除；不得一律刪除所有 finalizer 而漏掉清理責任。

**驗證／A/B Test：** 編譯及執行對應功能，尤其例外、資源清理、TLS peer certificate。舊 binary 也可能出現 NoSuchMethodError。

**來源：** [apis][apis] [JEP407][JEP407]。

### JDK17-07 — Java 語法及名稱衝突（Breaking / Source）

**版本邊界：** 9、16。

**判斷命中：** 單一底線識別字 _、自訂 Record 類別搭配 wildcard import、舊 compiler source/target 設定。

**修正方向：** 將 _ 改為有效識別字；若與 java.lang.Record 發生歧義，明確 import 或完整類名。不要強制將 POJO 改成 record、全面套用 var、switch expression、text block；新語法導入不屬必要升級。

**驗證／A/B Test：** 以 release 17 重新編譯所有主程式、測試及 generated sources。

**來源：** [prepare][prepare] [changes][changes]。

### JDK17-08 — JPMS / JDK 安裝結構（Breaking / Deployment）

**版本邊界：** 9、11。

**判斷命中：** $JAVA_HOME/jre、rt.jar、tools.jar、lib/ext、lib/endorsed、java.ext.dirs、java.endorsed.dirs、-Xbootclasspath/p、systemPath。

**修正方向：** 移除對舊 JDK 目錄及 JAR 的硬編碼；將 extension/endorsed 依賴正式納入 classpath 或符合設計的 module path。Java 17 不要求既有 classpath 專案新增 module-info.java。JDK 11 起不再有傳統內嵌 jre 目錄，使用實際發行商 runtime image。

**驗證／A/B Test：** 在 CI、容器及正式啟動腳本實測，確認無隱藏於 JDK 安裝目錄的依賴。若用 jlink，驗證 java.sql、java.naming、jdk.crypto.ec 等實際需要的 module。

**來源：** [jdk8][jdk8]。

### JDK17-09 — ClassLoader 與 Resource URL（Behavior / Runtime）

**版本邊界：** 9。

**判斷命中：** (URLClassLoader) ClassLoader.getSystemClassLoader()、getURLs()、getSystemResource、jar:file:、rt.jar 掃描、動態 addURL。

**修正方向：** 應用 class loader 不再保證是 URLClassLoader；用公開 classloader/resource API 或自行建立明確的 plugin loader。JDK 資源可能使用 jrt: URI，不可假定都在 JAR 或可轉成 File。

**驗證／A/B Test：** 驗證 plugin、SPI、classpath scanning、JAR 資源與字型載入，包含打包後的執行形式。

**來源：** [jdk8][jdk8]。

### JDK17-10 — Java Version String（Behavior）

**版本邊界：** 9、10。

**判斷命中：** java.version、java.specification.version、java -version、substring(2)、1.8 比較、CI 正規表示式、Registry。

**修正方向：** 用 Runtime.version().feature()（新 Runtime）或健全解析支援 1.8 與 17 的格式；更新腳本、版本門檻及 Windows 安裝偵測。

**驗證／A/B Test：** 同一份支援多 JDK 的腳本，分別以 1.8.0_xxx、17.0.x、17-ea 等合適測例驗證。

**來源：** [jdk8][jdk8]。

### JDK17-11 — Locale / 日期與數字格式（Behavior）

**版本邊界：** 9。

**判斷命中：** DateFormat、SimpleDateFormat 的 locale-sensitive pattern、NumberFormat、Currency、DateTimeFormatter localized style、Locale.getDefault、java.locale.providers。

**修正方向：** JDK 9 起 CLDR 預設取代舊 locale 資料優先順序；不要假定日期、月份名稱、貨幣符號、空格或小數分隔符不變。業務固定格式應指定 pattern、Locale、ZoneId。若確實要暫保 JDK 8 locale provider，評估 -Djava.locale.providers=COMPAT,CLDR，並註明只是相容措施。

**驗證／A/B Test：** 以 zh-TW、en-US 及實際業務 locale 比較日期、金額、時間區與解析往返；記錄空格及 Unicode code points。

**來源：** [intl][intl] [JEP252][JEP252]。

### JDK17-12 — Charset 與 ResourceBundle（Behavior）

**版本邊界：** 9；UTF-8 全域預設不在此範圍。

**判斷命中：** PropertyResourceBundle、ResourceBundle.getBundle、含中文 properties、未指定 Charset 的 I/O、CSV、固定長度交換檔。

**修正方向：** JDK 9 起 PropertyResourceBundle 預設先按 UTF-8 讀取，不合法 UTF-8 時回退 ISO-8859-1；與 Properties.load(InputStream) 的規則不同。若必要，以 java.util.PropertyResourceBundle.encoding=ISO-8859-1 保留舊行為，優先正確轉碼。JDK 17 仍依環境決定一般預設 Charset，JEP 400 的 UTF-8 預設屬 JDK 18。

**驗證／A/B Test：** 驗證中文訊息、Unicode escape、Big5/UTF-8 byte-level 交換、編碼長度及錯誤輸入；記錄 Charset.defaultCharset()。

**來源：** [intl][intl] [JEP226][JEP226] [JEP400][JEP400]。

### JDK17-13 — Regex 巢狀字元類別（Behavior）

**版本邊界：** 9。

**判斷命中：** Pattern.compile、String.matches/replaceAll、Validation annotation；找同時有 ^、巢狀 [] 或 && 的 character class。

**修正方向：** 新版否定範圍與交集優先順序不同；依既有業務的允許/拒絕集合重寫，而非機械搬移。例：[^a-d&&c-f] 在 Java 8 對 a/b 不匹配，17 則匹配；c/d 皆不匹配。

**驗證／A/B Test：** 對每個命中 pattern 建立字元集合、邊界、Unicode 的同輸入 A/B，尤其帳號與欄位驗證。

**來源：** [jdk8][jdk8]。

### JDK17-14 — TLS / Cipher / Truststore（Security / Behavior）

**版本邊界：** 9–17。

**判斷命中：** SSLContext、TLSv1/TLSv1.1、TLSv1.2、CipherSuite、憑證、cacerts、javax.net.ssl.trustStore、Oracle Wallet、LDAPS、mTLS、OIDC。

**修正方向：** JDK 11 引入 TLS 1.3；不同 JDK 8/17 patch 的 disabledAlgorithms、root CA、弱 key/曲線政策可能不同。確認雙方支援的 protocol/cipher、certificate chain 與 hostname validation。不可關閉驗證或全域重新啟用弱協定以求測試通過。

**驗證／A/B Test：** 以真實測試端點驗證 handshake、雙向 TLS、憑證鏈與失敗情境；比較 JDK vendor/patch 與安全設定，避免用 trust-all mock 作證。

**來源：** [security][security] [tools][tools] [JEP332][JEP332]。

### JDK17-15 — KeyStore / JCE / Crypto Provider（Behavior / Security）

**版本邊界：** 9 起。

**判斷命中：** KeyStore.getDefaultType()、keytool、JKS、PKCS12、JCE policy jar、java.security、provider 名稱、舊 ECC 曲線。

**修正方向：** 新建 KeyStore 預設型別從 JKS 改 PKCS12（9）；應明確指定既有檔案格式及密碼約定，禁止直接覆寫 production keystore。新 JDK 通常內建 unlimited crypto policy，移除複製舊 policy jar 的腳本；確認 provider 和演算法支援。

**驗證／A/B Test：** 對測試用 JKS、PKCS12、私鑰、信任鏈與簽章進行 read/write、加解密及跨服務相容測試。

**來源：** [security][security] [tools][tools] [JEP229][JEP229]。

### JDK17-16 — GC 預設與 CMS 移除（Behavior / Startup）

**版本邊界：** 9、14。

**判斷命中：** -XX:+UseConcMarkSweepGC、CMS*、UseParNewGC、PermSize/MaxPermSize、GC tuning、heap 參數。

**修正方向：** HotSpot server-class 環境預設由 Parallel GC 轉向 G1（實際依 ergonomics 與參數）；CMS 在 14 移除。按目標 collector 清理不適用 flags，使用 -XX:+UseG1GC 或經驗證的其他 collector。不要未壓測即把所有 CMS 參數機械轉換。PermGen 已在 8 移除。

**驗證／A/B Test：** 相同 CPU、RAM、workload 下比較 GC pause、吞吐量、RSS、heap、P95/P99，並確認 JVM 成功啟動。

**來源：** [jdk8][jdk8] [tools][tools] [JEP248][JEP248] [JEP363][JEP363]。

### JDK17-17 — Unified JVM Logging（Configuration / Observability）

**版本邊界：** 9、16。

**判斷命中：** -Xloggc、PrintGCDetails、PrintGCDateStamps、PrintGC、TraceClassLoading/Unloading、TraceExceptions、GC log parser。

**修正方向：** GC logging 改用 -Xlog，例如 -Xlog:gc*:file=gc.log:time,uptime,level,tags:filecount=5,filesize=20M；class load 改 -Xlog:class+load=info；依需求調整 tags，不假設新舊格式完全一致。

**驗證／A/B Test：** 確認 log 檔、rotation、parser、告警規則與時間戳，避免因無效 JVM flags 啟動失敗。

**來源：** [jdk8][jdk8] [tools][tools] [JEP271][JEP271]。

### JDK17-18 — Container / JVM Ergonomics / 效能（Validation）

**版本邊界：** 8 update–17。

**判斷命中：** Docker/Kubernetes、Xmx、MaxRAMPercentage、ActiveProcessorCount、UseContainerSupport、CPU limit、Memory limit、ForkJoinPool、Thread Pool。

**修正方向：** JDK 8 的 container 支援取決於 update/vendor，17 也須按平台驗證；不能假設預設 heap 與可見 CPU 一致。不要單憑 Java 版本改 thread pool。Biased locking 自 15 預設關閉；浮點語意自 17 統一 strict。

**驗證／A/B Test：** 記錄 Runtime.availableProcessors()、maxMemory、GC、RSS、thread 數、OOM/CPU throttling；數值敏感業務比較精度及邊界，長時間負載檢查。

**來源：** [changes][changes] [tools][tools] [JEP306][JEP306] [JEP374][JEP374]（容器為企業延伸）。

### JDK17-19 — Nashorn JavaScript Engine（Breaking）

**版本邊界：** 15。

**判斷命中：** ScriptEngineManager.getEngineByName("nashorn"/"javascript")、jdk.nashorn.*、jjs、Java.type、JavaScript 規則引擎。

**修正方向：** javax.script 仍存在，但內建 Nashorn engine 移除。選擇獨立 Nashorn 或其他 engine 並評估相容性與安全隔離；不要假設不同 JavaScript engine 的 Java interop 相同。

**驗證／A/B Test：** 實測腳本引擎取得、資料型別、異常、腳本執行結果；禁止執行未信任腳本或無意擴大 host access。

**來源：** [tools][tools] [JEP372][JEP372]。

### JDK17-20 — Security Manager / Policy / Serialization（Deprecated / Security Validation）

**版本邊界：** 9–17。

**判斷命中：** System.setSecurityManager、AccessController、java.security.manager、.policy、ObjectInputStream、jdk.serialFilter、RMI/JMX、Serialized Session。

**修正方向：** Security Manager 在 17 是 deprecated for removal，非已移除；不要自動刪掉既有安全邊界。評估隔離方案。確認反序列化 filter 設定及 class whitelist；不為相容而移除保護。

**驗證／A/B Test：** 使用可信測試資料檢查 session、cache、RMI/JMX serialization 與應拒絕的型別；確認原權限限制不變。

**來源：** [changes][changes] [jdk8][jdk8] [JEP411][JEP411] [JEP415][JEP415]。

### JDK17-21 — 已移除工具與 Desktop / Legacy Deployment（Breaking / Deployment）

**版本邊界：** 9–17。

**判斷命中：** javaws、JNLP、Applet、JavaFX、javah、rmic、pack200、unpack200、jhat、hprof、JMC、JavaDB、SNMP、字型/PDF/報表。

**修正方向：** Web Start/Applet stack 已移除（Applet API 在 17 尚存但廢棄）；JavaFX、JMC、Derby 改獨立依賴或工具；javah → javac -h；rmic static stub 改支援的機制；Pack200 改標準 Jar/ZIP 發布；heap dump 使用 jcmd。確認 OS 字型、headless 環境及 JNI binary。

**驗證／A/B Test：** 若專案有上述功能，驗證 packaging、GUI、報表中文 glyph、JNI 呼叫、工具流程。純服務端且無相關依賴可 N/A。

**來源：** [tools][tools] [JEP367][JEP367]。

### JDK17-22 — HTTP / JDBC / Native Integration（Validation）

**版本邊界：** 8–17。

**判斷命中：** HttpURLConnection、HTTP Client、JDBC Driver、Connection Pool、Oracle/MariaDB、JNI/JNA、外部 library、DNS、Proxy、XML parser。

**修正方向：** 依實際 driver 支援矩陣與有效配置驗證；Java 17 不要求改用 java.net.http.HttpClient，也不要求重寫 JDBC/ORM。XML/外部資源存取及安全屬性按實際 JDK patch 比較。

**驗證／A/B Test：** 在實際 DB engine 與測試環境驗證連線、DATE/TIMESTAMP、NULL、NUMBER、交易、batch、TLS、timeout；HTTP 比較 status、headers、body、redirect、proxy。H2 不能證明 Oracle/MariaDB driver 行為。

**來源：** [prepare][prepare] [security][security]（企業延伸）。

### JDK17-23 — 部署、授權、回滾（Validation）

**版本邊界：** 17。

**判斷命中：** Docker base image、Jenkins JDK、Kubernetes、service wrapper、Linux/Windows registry/path、JDK distribution 與 patch。

**修正方向：** 明確指定受支援的 Java 17 發行商、patch、OS/architecture 與授權；查閱發行商當前條款。保留 Java 8 artifact/部署設定及必要資料相容策略，避免在同一次改動導入非必要 Framework 大版本或 schema 遷移。

**驗證／A/B Test：** 部署 smoke test、啟動/關閉、health、metrics、log、rollback rehearsal；不宣稱未實測之 production compatibility。

**來源：** [prepare][prepare] [jdk8][jdk8]（企業延伸）。

## 5. Maven 與靜態分析

先記錄 Java 8 baseline，再切換至 JDK 17；不把 JAVA_HOME、java.version、compiler release 視為同一概念。

```bash
java -version
javac -version
mvn -version
mvn dependency:tree
mvn help:effective-pom
```

Spring Boot parent 專案通常使用 <java.version>17</java.version>；一般 Maven 專案可使用：

```xml
<properties>
    <maven.compiler.release>17</maven.compiler.release>
</properties>
```

確認 compiler plugin 支援 release，及子模組未覆蓋。若需保留 Java 8 artifact 相容性，release 應明確為 8；不得在 Java 8 Runtime 部署 release 17 的 artifact。

使用 JDK 17 的工具（假設 Maven 輸出已存在）：

```bash
mvn dependency:copy-dependencies -DoutputDirectory=target/dependency
jdeps --multi-release 17 --jdk-internals --class-path "target/dependency/*" target/classes
jdeprscan --release 17 --class-path "target/dependency/*" target/classes
jdeprscan --release 17 --for-removal --class-path "target/dependency/*" target/classes
jdeprscan --release 17 -l --for-removal
```

多模組需逐模組提供對應 classpath；Windows 可依 shell 與 classpath 規則調整。依賴 Jar、fat Jar 內部 Jar、plugin/agent 也需依實際打包形式分析。jdeprscan 只檢查 Java SE deprecated API 等可分析的引用，不代表可以找出所有 removed API、反射、配置或行為變更；結果缺依賴時不能宣稱無命中。

## 6. OpenRewrite 策略

- Recipe ID: `org.openrewrite.java.migrate.UpgradeToJava17`
- Recipe artifact: `org.openrewrite.recipe:rewrite-migrate-java`
- 參考 [OpenRewrite Migrate to Java 17][rewrite]；使用企業已核准且 Nexus 可取得的 pinned plugin/artifact 版本，以 rewrite:discover 查證可執行 recipe 與授權條款。
- Composite Recipe 可涵蓋中間版本、dependency/plugin 與部分 API 修正；各版本定義可能不同。若已包含 Java 11 migration，不需無條件重跑。
- 檢查 recipe 是否會同時引入 text blocks、pattern matching 或其他非必要改寫。若要求最小變更，可選較精準的 recipe 或由 Agent 手動修復；不可默認允許非 Java 升級範圍的變動。
- 在 live reactor 執行，排除 baseline、歷史快照及生成目錄；不改寫 baseline production sources。
- Recipe 成功不代表所有規則驗證完成。實際 runtime、TLS、Locale、Regex、資料庫與 GC 等仍需必要測試。

## 7. 驗收與報告

每個 Rule ID 記錄一筆，必要時彙整多處命中：

| Rule ID | Status | Evidence | Test | Resolution |
|---|---|---|---|---|
| JDK17-03 | NOT_APPLICABLE / PASS / FIXED / FAIL / UNKNOWN | 依賴與檔案位置 | 命令及結果 | 變更或未驗證原因 |

- NOT_APPLICABLE：有依賴、版本或使用情境不適用的證據。
- PASS：實際證據支持相容；不能因未搜尋到關鍵字而直接通過。
- FIXED：問題已修復且相應驗證通過。
- FAIL：已確認問題尚未解決。
- UNKNOWN：環境或證據不足，不能算通過。
- A/B Test：baseline Java 8 通過、target Java 17 失敗且確認測試等價，才判定遷移回歸；兩端都失敗先分析測例或環境。
- 每條規則不必建立獨立測試，可共用等價測試證據。缺少真實 Oracle/TLS/容器等環境的部分，明確列為未驗證。

### 最終 Checklist

- [ ] 來源、目標 JDK vendor/patch、Build/Compiler/Runtime 版本已確認。
- [ ] Baseline snapshot、依賴與原有行為已保存。
- [ ] 23 條 Migration Rules 均有適用性與證據。
- [ ] 已確認必要第三方依賴及建置 plugin 相容性。
- [ ] 所有模組編譯、既有測試及必要 A/B Test 通過，或已記錄阻礙。
- [ ] JVM options、GC、log、TLS、部署環境及回滾已驗證。
- [ ] 未經授權沒有額外的 Framework 升級、javax/jakarta 重寫或安全弱化。
- [ ] 所有未驗證項目及剩餘風險已明列。

## 8. 官方參考文件

主要來源為 Oracle JDK 17 Migration Guide，並附相關 OpenJDK JEP 原始連結以供追溯。OpenRewrite 為其官方工具文件。規則中的測試方向及企業元件清單屬實務延伸，不代表各版本的所有組件差異均已驗證。

[guide]: https://docs.oracle.com/en/java/javase/17/migrate/
[prepare]: https://docs.oracle.com/en/java/javase/17/migrate/preparing-migration.html
[jdk8]: https://docs.oracle.com/en/java/javase/17/migrate/migrating-jdk-8-later-jdk-releases.html
[changes]: https://docs.oracle.com/en/java/javase/17/migrate/significant-changes-jdk-release.html
[apis]: https://docs.oracle.com/en/java/javase/17/migrate/removed-apis.html
[tools]: https://docs.oracle.com/en/java/javase/17/migrate/removed-tools-and-components.html
[security]: https://docs.oracle.com/en/java/javase/17/migrate/security-updates.html
[intl]: https://docs.oracle.com/en/java/javase/17/intl/internationalization-enhancements1.html
[javac]: https://docs.oracle.com/en/java/javase/17/docs/specs/man/javac.html
[rewrite]: https://docs.openrewrite.org/recipes/java/migrate/upgradetojava17
[JEP320]: https://openjdk.org/jeps/320
[JEP403]: https://openjdk.org/jeps/403
[JEP407]: https://openjdk.org/jeps/407
[JEP252]: https://openjdk.org/jeps/252
[JEP226]: https://openjdk.org/jeps/226
[JEP400]: https://openjdk.org/jeps/400
[JEP332]: https://openjdk.org/jeps/332
[JEP229]: https://openjdk.org/jeps/229
[JEP248]: https://openjdk.org/jeps/248
[JEP363]: https://openjdk.org/jeps/363
[JEP271]: https://openjdk.org/jeps/271
[JEP306]: https://openjdk.org/jeps/306
[JEP374]: https://openjdk.org/jeps/374
[JEP372]: https://openjdk.org/jeps/372
[JEP411]: https://openjdk.org/jeps/411
[JEP415]: https://openjdk.org/jeps/415
[JEP367]: https://openjdk.org/jeps/367

- [Oracle JDK 17 Migration Guide][guide]
- [Migrating From JDK 8 to Later JDK Releases][jdk8]
- [Java 17 Release Notes](https://www.oracle.com/java/technologies/javase/17-relnote-issues.html)

限制：尚未對指定企業專案執行實際 Java 8/17 編譯、OpenRewrite、Runtime A/B Test 或效能測試。部分 JEP 頁面於本次查核無法直接開啟，其對應內容依可讀取的 Oracle 官方指南整理；連結保留供查證。個別 JDK update/vendor 及第三方套件仍須依實際環境檢查。
