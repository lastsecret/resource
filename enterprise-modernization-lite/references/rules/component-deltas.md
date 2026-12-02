# component-deltas

適用版本：實際組件跨越各規則標示的版本界線；不能只看 Boot 版本。依實際 source/target 版本、功能及 effective config 判斷；不適用須有證據。

來源 ID 見 `../SOURCES.md`。文字命中僅為候選；有行為疑慮時做 focused A/B。

## HIB71-LOCKOPTIONS-001 — LockOptions
- **差異／風險**（API/相容性變更）：LockOptions 的部分常數及 alias-specific lock mode API 已移除；其他 API 可能僅 deprecated。
- **判斷命中**：實際組件跨越 7.1，且使用上述 API/功能。
- **驗證方向**：確認精確符號及鎖語意；測試鎖模式、timeout、交易與 SQL。
- 來源：V09_HIB71_LOCKOPTIONS_001。

## HIB72-REGISTRY-001 — Registry Generic Signatures
- **差異／風險**（API/相容性變更）：TypeConfiguration、JavaTypeRegistry、BasicTypeRegistry 部分泛型簽名收緊；自訂 SPI 可能編譯不相容。
- **判斷命中**：實際組件跨越 7.2，且使用上述 API/功能。
- **驗證方向**：編譯實際 SPI 使用者，確認泛型與型別映射。
- 來源：V09_HIB72_REGISTRY_001。

## HIB73-COLUMNS-001 — Removed @Columns
- **差異／風險**（API/相容性變更）：Hibernate 自有 @Columns 已移除；不等同 JPA @Column。
- **判斷命中**：實際組件跨越 7.3，且使用上述 API/功能。
- **驗證方向**：解析 annotation 型別，編譯及比對實際多欄位 mapping。
- 來源：V09_HIB73_COLUMNS_001。

## HIB73-SINGLE-RESULT-002 — Result deduplication
- **差異／風險**（行為差異）：getSingleResult / getSingleResultOrNull 遇多個結果時一致拋錯；既有重複結果可能不再被消除。
- **判斷命中**：實際組件跨越 7.3，且使用上述 API/功能。
- **驗證方向**：測試零、一、重複及不同結果；只在原契約要求時評估去重。
- 來源：V09_HIB73_SINGLE_RESULT_002。

## HIB73-SCHEMA-003 — Schema actions now executed even without mapped entities
- **差異／風險**（行為差異）：無 mapped entity 的 persistence unit 也會執行明確設定的 schema actions，可能執行以前被忽略的 import.sql。
- **判斷命中**：實際組件跨越 7.3，且使用上述 API/功能。
- **驗證方向**：隔離 DB 檢查 entity 數、DDL、import.sql；禁止直接對正式 DB 執行。
- 來源：V09_HIB73_SCHEMA_003。

## HIB74-ORACLE-DATE-001 — HQL current date and local date on Oracle
- **差異／風險**（行為差異）：Oracle 方言下 HQL current date / local date 現翻譯為 trunc(current_date)，時間部分歸零；不等於 JDBC DATE mapping 變更。
- **判斷命中**：實際組件跨越 7.4，且使用上述 API/功能。
- **驗證方向**：確認 Oracle dialect、HQL 非 native SQL、比較日期值及 generated SQL。
- 來源：V09_HIB74_ORACLE_DATE_001。

## JCK31-NULLNODE-001 — NullNode coercion / 3.1
- **差異／風險**（行為差異）：3.1 NullNode 的 asXxx(defaultValue) 回傳指定 fallback；3.0 會轉為空值或型別預設值。Opt 方法亦調整；無參數方法不變。
- **判斷命中**：實際組件跨越 3.1，且使用上述 API/功能。
- **驗證方向**：確認實際 Jackson 3.0→3.1、NullNode 而非 MissingNode；2→3.1 不應假設與 3.0 相同，測試 fallback/Optional/無參數。
- 來源：V09_JCK31_NULLNODE_001。

