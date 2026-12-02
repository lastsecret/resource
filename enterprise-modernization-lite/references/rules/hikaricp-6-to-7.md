# hikaricp-6-to-7

適用版本：HikariCP 6.x → 7.x；部分規則僅適用特定 patch。依實際 source/target 版本、功能及 effective config 判斷；不適用須有證據。

來源 ID 見 `../SOURCES.md`。文字命中僅為候選；有行為疑慮時做 focused A/B。

## HCP7-SCHEMA-001 — 7.0.0 setSchema 已知回歸
- **差異／風險**（已知版本回歸）：官方變更紀錄記載 7.0.1 修正 setSchema 回歸；只有目標實際解析為 7.0.0 且程式使用相關功能時命中。
- **判斷命中**：版本：only HikariCP 7.0.0; fixed in 7.0.1。搜尋：HikariDataSource；setSchema(；connectionInitSql。確認實際依賴、有效設定及原行為。
- **驗證方向**：target hikari version 7 0 0；schema set get restore
- **注意／修正**：只有目標實際為 7.0.0 且使用 setSchema 才命中已知回歸；7.0.1 修正，7.0.2 不應以本回歸判定 FAIL。
- 來源：HIKARI_CHANGES。

## HCP7-CONFIG-002 — 有效連線池參數比較
- **差異／風險**（驗證風險，非已確認通用 breaking change）：尚無證據支持 6→7 普遍更動 connectionTimeout/idleTimeout/maxLifetime 的必要性。
- **判斷命中**：版本：6.x -> 7.x。搜尋：spring.datasource.hikari.*；HikariConfig。確認實際依賴、有效設定及原行為。
- **驗證方向**：effective pool settings
- 來源：HIKARI_CHANGES。

## HCP7-STARTUP-003 — 啟動與連線故障恢復
- **差異／風險**（驗證風險，非已確認通用 breaking change）：有針對 pool filling interruption 的修正，但不能直接推論一般專案必改設定。
- **判斷命中**：版本：6.x -> 7.x。搜尋：initializationFailTimeout；HikariDataSource。確認實際依賴、有效設定及原行為。
- **驗證方向**：startup with database unavailable；reconnect
- 來源：HIKARI_CHANGES。

## HCP7-TXN-004 — Schema / Autocommit / Isolation
- **差異／風險**（驗證風險，非已確認通用 breaking change）：除已知 7.0.0 setSchema 缺陷外，其餘設定保留行為驗證。
- **判斷命中**：版本：6.x -> 7.x。搜尋：connectionInitSql；setAutoCommit；setTransactionIsolation。確認實際依賴、有效設定及原行為。
- **驗證方向**：tx commit rollback；connection state reset
- 來源：HIKARI_CHANGES。

## HCP7-METRICS-005 — Metrics / JMX / Leak Detection
- **差異／風險**（驗證風險，非已確認通用 breaking change）：7.0.0 修復特定 metrics reflection；無普遍必改設定依據。
- **判斷命中**：版本：6.x -> 7.x。搜尋：metricRegistry；leakDetectionThreshold；registerMbeans。確認實際依賴、有效設定及原行為。
- **驗證方向**：metrics registration；jmx startup
- 來源：HIKARI_CHANGES。

## HCP7-LOAD-006 — Pool 耗盡與排隊行為
- **差異／風險**（驗證風險，非已確認通用 breaking change）：負載與延遲對照是性能驗證，非官方確認的 Breaking Change。
- **判斷命中**：版本：6.x -> 7.x。搜尋：maximumPoolSize；minimumIdle。確認實際依賴、有效設定及原行為。
- **驗證方向**：pool exhaustion；wait timeout；recovery
- 來源：HIKARI_CHANGES。

