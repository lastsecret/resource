# hibernate-6-to-7

適用版本：Hibernate ORM 6.x → 7.x（以實際 hibernate-core 版本為準）。依實際 source/target 版本、功能及 effective config 判斷；不適用須有證據。

來源 ID 見 `../SOURCES.md`。文字命中僅為候選；有行為疑慮時做 focused A/B。

## HIB7-NATIVE-DATETIME-001 — Native SQL 無顯式映射時時間型別由 java.sql 改為 java.time
- **差異／風險**（行為差異）：Hibernate 7 無 @SqlResultSetMapping 的 native query 預設時間結果型別改為 LocalDate/LocalTime/LocalDateTime；舊版預設為 java.sql.Date/Time/Timestamp。
- **判斷命中**：適用：nativeQuery=true or createNativeQuery()；scalar temporal SQL columns or Object[] / Tuple casts。確認：actual Hibernate ORM versions；native query projection and @SqlResultSetMapping / addScalar / DTO mapping；JDBC driver metadata and SQL casts；consumer cast / conversion path；hibernate.query.native.prefer_jdbc_datetime_types actual value。
- **驗證方向**：native query scalar types；object array cast；dto projection；null and time component；original sql database
- **注意／修正**：規則只針對沒有明確 result mapping 的 native query 預設；不可把所有 @Query 或 JPQL 都當成受影響。 僅無顯式 result mapping 的 native query；不要把所有 JPQL/@Query 當成命中。核對 `hibernate.query.native.prefer_jdbc_datetime_types`；只在實測證明需要時評估相容設定。
- 來源：HIB7_MIGRATION。

## HIB7-ORACLE-DATE-002 — Oracle DATE + LocalDate / LocalDateTime 需基於真實 DB 與映射觀察
- **差異／風險**（驗證風險，非已確認通用 breaking change）：Oracle DATE 同時保存日期與時分秒；映射到 Java LocalDate、LocalDateTime 或 scalar query 的行為受到 SQL、JDBC、Hibernate 映射及顯式設定影響，不能一概認定 Hibernate 7 必定例外。
- **判斷命中**：適用：database vendor Oracle and DATE columns；Entity LocalDate/LocalDateTime or @Query DTO projections。確認：column DDL and actual stored value；JPQL vs native query vs entity attribute；@Column/@JdbcTypeCode/@Temporal/converter and SQL cast；actual Oracle JDBC driver version；source actual result type / precision；query method declared return type。
- **驗證方向**：oracle date date only；oracle date nonzero time；entity attribute vs native scalar；jpql projection；null handling；timestamp precision
- **注意／修正**：不能用 H2 的 Oracle Mode 證明 Oracle JDBC / Hibernate 實際映射相容。 參閱 `../project-notes/` 的 Oracle DATE 實測，特別是 native scalar 與 Interface Projection；Oracle DATE 只有秒精度，TIMESTAMP 精度另測。H2 Oracle Mode 不能證明相容；只在確認 native 預設映射差異後評估 `hibernate.query.native.prefer_jdbc_datetime_types=true` 或依投影消費者局部修正。
- 來源：HIB7_MIGRATION；HIB7_ORACLE。

## HIB7-CASCADE-MAPSID-003 — @Id / @MapsId 隱含 cascade PERSIST 不再存在
- **差異／風險**（行為差異）：Hibernate 7 不再對 @Id、@MapsId 關聯自動隱含 cascade=PERSIST；依賴此行為者要評估明確 CascadeType.PERSIST。
- **判斷命中**：適用：@MapsId or association with @Id；persist aggregate with referenced transient entities。確認：actual association cascade annotations；entity lifecycle and save order；generated id strategy and foreign key constraints；tenant transaction boundaries。
- **驗證方向**：parent child create；fk integrity；rollback on error；duplicate insert guard
- **注意／修正**：確認 aggregate 的生命週期後，明確加 CascadeType.PERSIST 或分開 persist；不要全域加 CascadeType.ALL。
- 來源：HIB7_MIGRATION。

## HIB7-DETACHED-004 — Detached entity refresh/lock 行為更嚴格
- **差異／風險**（行為差異）：Hibernate 7 對 Detached entity 的 refresh/lock 對齊 Jakarta Persistence 規範；舊行為允許的設定 hibernate.allow_refresh_detached_entity 已移除。
- **判斷命中**：適用：EntityManager.refresh/lock or Session.refresh/lock；objects may cross transaction/session boundaries。確認：entity managed/detached state at invocation；custom persistence context lifecycle；legacy hibernate.allow_refresh_detached_entity；transaction propagation。
- **驗證方向**：managed refresh；detached refresh expected exception；detached lock；transaction boundary
- **注意／修正**：必要時取得 managed entity 或重整 transaction 邊界；不要默認 merge/refresh 等價。
- 來源：HIB7_MIGRATION。

## HIB7-RAW-HQL-005 — 隱含 SELECT 且未指定結果型別的部分 HQL 變得不允許
- **差異／風險**（API/相容性變更）：Hibernate 7 不再接受部分有歧義、沒有 select 且未提供 result type 的 createQuery() 查詢。
- **判斷命中**：適用：Session.createQuery(String) no Class argument；HQL with multiple roots or joins and implicit select。確認：HQL AST and query shape；actual result class expected；explicit SELECT / typed query availability；runtime query test。
- **驗證方向**：compile query；result shape；row count；null join case
- **注意／修正**：以明確 SELECT 或 typed createQuery 修復，保留實際結果形狀。
- 來源：HIB7_MIGRATION。

## HIB7-IMMUTABLE-006 — Immutable Entity bulk update/delete 預設改成報錯
- **差異／風險**（行為差異）：Hibernate 7 對 immutable entity 的 bulk update/delete，預設由 warning/允許改為 exception。
- **判斷命中**：適用：@Immutable entity；HQL bulk update/delete of same entity。確認：hibernate.query.immutable_entity_update_query_handling_mode effective setting；actual affected entity；intent of data mutation；source logs vs target behavior。
- **驗證方向**：bulk update immutable；expected exception；row count；transaction rollback
- **注意／修正**：重構不合理的 bulk mutation；只有明確接受原有 allow 行為時才考慮相容設定。
- 來源：HIB7_MIGRATION。

## HIB7-STATELESS-007 — StatelessSession cache 與 JDBC batching 語義改變
- **差異／風險**（行為差異）：Hibernate 7 StatelessSession 預設可利用二級快取，hibernate.jdbc.batch_size 不再直接控制 StatelessSession 的 JDBC batching。
- **判斷命中**：適用：StatelessSession；second-level cache configured or batch_size used。確認：StatelessSession lifecycle and cache mode；cache providers；batch_size and setJdbcBatchSize；actual SQL round trips；memory/throughput/consistency。
- **驗證方向**：cache hit miss；stale data；jdbc batch counts；throughput and memory
- **注意／修正**：按實際需求設定 cache mode 或新的 batch API；驗證快取與 SQL round trips。
- 來源：HIB7_MIGRATION。

## HIB7-API-REMOVAL-008 — Hibernate Session 舊生命週期 API 移除
- **差異／風險**（API/相容性變更）：Session#load、save、update、saveOrUpdate、delete 等方法在 Hibernate 7 受到移除；應依 transient/detached/managed 語義分別轉換。
- **判斷命中**：適用：calls to Hibernate Session#load/save/update/saveOrUpdate/delete；custom Hibernate access layer。確認：receiver static type and overload；entity state at each call；save returned identifier dependency；persist vs merge state transitions；cascade semantics。
- **驗證方向**：compile；id generation；detached merge；cascade；return value expectations
- **注意／修正**：依狀態選 getReference/load 的替代、persist、merge、remove；保留原 save 回傳 ID 契約及 cascade，不機械替換。
- 來源：HIB7_MIGRATION。

## HIB7-ORACLE-DDL-009 — Oracle TIMESTAMP 與浮點欄位預設 DDL 可能變更
- **差異／風險**（行為差異）：Hibernate 7 修改 Oracle TIMESTAMP 預設 DDL 精度為 9，Java float/double 的 Oracle 預設 DDL 型別改為 binary_float/binary_double。
- **判斷命中**：適用：Oracle + schema-generation or migration diff；LocalDateTime/Timestamp and float/double mapped fields。確認：actual DDL generation strategy；existing production schema；Liquibase/Flyway migration policy；precision expectations；hibernate.dialect.oracle.use_binary_floats。
- **驗證方向**：schema diff no auto apply；timestamp precision；float round trip；db migration rehearsal
- **注意／修正**：官方指出 precision 變化只影響 DDL 產生；不能據此宣稱所有既有資料讀取行為已改變。 保留既有 schema 或顯式管理 DDL；只有需要且授權才進行 schema migration。
- 來源：HIB7_MIGRATION。

## HIB7-ARRAY-010 — MySQL / MariaDB 陣列映射 DDL 由 VARBINARY 改為 JSON_ARRAY
- **差異／風險**（行為差異）：Hibernate 7 MySQL/MariaDB basic array 預設對應 JSON_ARRAY，而非舊版 VARBINARY；牽涉歷史資料格式相容。
- **判斷命中**：適用：basic array mappings with MySQL or MariaDB。確認：hibernate.type.preferred_array_jdbc_type effective value；existing storage format；schema generation and old-row decode；application query JSON usage。
- **驗證方向**：read old rows；write new rows；rollback and backup；ddl diff
- **注意／修正**：若舊資料為 VARBINARY，可評估相容的 preferred_array_jdbc_type 或規劃帶備份的資料遷移，不直接變更既有資料格式。
- 來源：HIB7_MIGRATION。

## HIB7-CRITERIA-011 — Criteria 子類型屬性需明確 treat
- **差異／風險**（API/相容性變更）：Hibernate 7 Criteria API 不再自動將父類 Path / Join 隱式轉為子類以讀取屬性。
- **判斷命中**：適用：CriteriaBuilder Path.get / From.join with subtype-only attributes。確認：entity inheritance mapping；declared Path type；target attribute owning subtype；existing Criteria result set。
- **驗證方向**：compile criteria；multi subtype result；filter and sort
- **注意／修正**：使用明確 CriteriaBuilder.treat 或重構查詢，確認結果集。
- 來源：HIB7_MIGRATION。

## HIB7-VALIDATION-012 — ValidationMode AUTO 建立 ValidatorFactory 失敗時例外上拋
- **差異／風險**（行為差異）：Hibernate 7 若 AUTO 模式存在 Bean Validation Provider 但建立 ValidatorFactory 出錯，會拋出該錯誤。
- **判斷命中**：適用：Bean Validation provider；AUTO validation mode and custom validator factory。確認：validation mode and provider setup；startup error handling；custom ValidatorFactory；effective configuration per environment。
- **驗證方向**：startup validator ok；startup misconfig error；profile matrix
- **注意／修正**：修復 provider 初始化或明確設定原本預期的 validation mode，不直接關閉驗證。
- 來源：HIB7_MIGRATION。

