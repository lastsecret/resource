# oracle-jdbc-23-7-to-23-9

適用版本：Oracle JDBC 23.7.x → 23.9.x（或涵蓋此區間的升級）；其他 patch 需核實。依實際 source/target 版本、功能及 effective config 判斷；不適用須有證據。

來源 ID 見 `../SOURCES.md`。文字命中僅為候選；有行為疑慮時做 focused A/B。

## OJDBC239-ARTIFACT-001 — Artifact / JDK / Driver 版本
- **差異／風險**（驗證風險，非已確認通用 breaking change）：Oracle JDBC Artifact 與 JDK 的相容性需依官方 BOM / Driver 文件檢查。
- **判斷命中**：版本：23.7.x -> 23.9.x。搜尋：ojdbc11|ojdbc17。確認實際依賴、有效設定及原行為。
- **驗證方向**：jdbc version
- 來源：ORACLE_JDBC_DOWNLOADS；ORACLE_JDBC_BOM。

## OJDBC239-DB-002 — DB Server 與 Driver 矩陣
- **差異／風險**（驗證風險，非已確認通用 breaking change）：確認資料庫實際版本；不可將 DB RU 與 JDBC Driver RU 混為一談。
- **判斷命中**：版本：23.7.x -> 23.9.x。搜尋：jdbc:oracle:thin。確認實際依賴、有效設定及原行為。
- **驗證方向**：db server compatibility
- 來源：ORACLE_JDBC_DOWNLOADS；ORACLE_JDBC_BOM。

## OJDBC239-DATETIME-003 — DATE / TIMESTAMP / 時區
- **差異／風險**（驗證風險，非已確認通用 breaking change）：未確認驅動 23.7→23.9 普遍改變 DATE/TIMESTAMP Mapping；必須測來源與目標。
- **判斷命中**：版本：23.7.x -> 23.9.x。搜尋：java.time|java.sql.Timestamp。確認實際依賴、有效設定及原行為。
- **驗證方向**：oracle date timestamp tz
- 來源：ORACLE_JDBC_DOWNLOADS；ORACLE_JDBC_BOM。

## OJDBC239-GETOBJECT-004 — getObject / getDate / getTimestamp
- **差異／風險**（驗證風險，非已確認通用 breaking change）：先辨別 JDBC 原始型別與 Hibernate 映射責任，不能混為一談。
- **判斷命中**：版本：23.7.x -> 23.9.x。搜尋：getObject|getTimestamp|getDate。確認實際依賴、有效設定及原行為。
- **驗證方向**：jdbc scalar class
- 來源：ORACLE_JDBC_DOWNLOADS；ORACLE_JDBC_BOM。

## OJDBC239-NULL-005 — NULL / NUMBER / LOB
- **差異／風險**（驗證風險，非已確認通用 breaking change）：未確認通用 Breaking Change；保留實際資料型別、精度及 Null 驗證。
- **判斷命中**：版本：23.7.x -> 23.9.x。搜尋：setNull|getBigDecimal|getClob。確認實際依賴、有效設定及原行為。
- **驗證方向**：null number lob
- 來源：ORACLE_JDBC_DOWNLOADS；ORACLE_JDBC_BOM。

## OJDBC239-BATCH-006 — PreparedStatement / Batch / Fetch
- **差異／風險**（驗證風險，非已確認通用 breaking change）：未確認通用 Breaking Change；測試業務使用的 Batch 與 Fetch 行為。
- **判斷命中**：版本：23.7.x -> 23.9.x。搜尋：addBatch|setFetchSize。確認實際依賴、有效設定及原行為。
- **驗證方向**：batch fetch
- 來源：ORACLE_JDBC_DOWNLOADS；ORACLE_JDBC_BOM。

## OJDBC239-RAC-007 — RAC / Network / Wallet / Failover
- **差異／風險**（驗證風險，非已確認通用 breaking change）：只在使用 RAC/TLS/Wallet/Failover 的專案執行對應驗證。
- **判斷命中**：版本：23.7.x -> 23.9.x。搜尋：oracle.net|wallet|ucp。確認實際依賴、有效設定及原行為。
- **驗證方向**：connectivity failover
- 來源：ORACLE_JDBC_DOWNLOADS；ORACLE_JDBC_BOM。

## OJDBC239-COMPANION-008 — Oracle 相關套件一致性
- **差異／風險**（驗證風險，非已確認通用 breaking change）：若有 companion modules 或版本覆寫需檢查，不能要求所有專案加入 BOM。
- **判斷命中**：版本：23.7.x -> 23.9.x。搜尋：oraclepki|osdt_core|ojdbc-bom。確認實際依賴、有效設定及原行為。
- **驗證方向**：companion bom
- 來源：ORACLE_JDBC_DOWNLOADS；ORACLE_JDBC_BOM。

