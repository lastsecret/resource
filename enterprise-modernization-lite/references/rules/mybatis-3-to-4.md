# mybatis-3-to-4

適用版本：MyBatis Spring / Boot Starter 3.x → 4.x；MyBatis Core 不等於 Starter major。依實際 source/target 版本、功能及 effective config 判斷；不適用須有證據。

來源 ID 見 `../SOURCES.md`。文字命中僅為候選；有行為疑慮時做 focused A/B。

## MYB4-STARTER-001 — MyBatis Starter 版本相容性
- **差異／風險**（API/相容性變更）：MyBatis-Spring-Boot-Starter 3.0 系列對應 Boot 3.2–3.5；4.0 系列對應 Boot 4.0；MyBatis-Spring 4.0 對應 Spring Framework 7；MyBatis Core 仍為 3.5 系列。
- **判斷命中**：搜尋：org.mybatis.spring.boot:mybatis-spring-boot-starter；org.mybatis:mybatis-spring；org.mybatis:mybatis。確認：exact Boot Framework；starter；MyBatis-Spring；MyBatis Core and BOM versions; Nexus availability。
- **驗證方向**：dependency convergence；context startup；mapper select
- **注意／修正**：對齊已確認的相容版本矩陣；MyBatis Core 3.5 若受支援則不強制升 major。
- 來源：MYBATIS_STARTER_REQ；MYBATIS_SPRING_REQ。

## MYB4-MAPPER-002 — Mapper 掃描與 XML 資源載入
- **差異／風險**（驗證風險，非已確認通用 breaking change）：Starter 會掃描 Mapper 並建立 SqlSessionTemplate；自訂 MapperFactoryBean 可能改變自動掃描是否啟動。
- **判斷命中**：搜尋：@MapperScan；@Mapper；MapperFactoryBean；mapper-locations。確認：base packages；XML glob；active profiles；resource inclusion in jar and external resources。
- **驗證方向**：mapper bean count；mapped statement list；SQL smoke with parameters
- 來源：MYBATIS_STARTER_DOC。

## MYB4-HANDLER-003 — 自訂 TypeHandler / Enum / NULL / 時間型別
- **差異／風險**（驗證風險，非已確認通用 breaking change）：自訂 TypeHandler 與預設 JDBC TypeHandler 需依實際欄位與 Mapper 確認；不能因 major 升級推論一定改變。
- **判斷命中**：搜尋：TypeHandler；@MappedTypes；@MappedJdbcTypes；javaType；jdbcType。確認：TypeHandler precedence；per-mapper binding；database driver；actual SQL types。
- **驗證方向**：null, non-null, enum unknown, DATE/TIMESTAMP read-write golden records
- 來源：MYBATIS_STARTER_DOC。

## MYB4-CONFIG-004 — MyBatis 有效設定與預設值
- **差異／風險**（驗證風險，非已確認通用 breaking change）：MyBatis configuration.*、XML config-location 和 Java ConfigurationCustomizer 會影響結果；configuration.* 與 config-location 不可同時使用。
- **判斷命中**：搜尋：mybatis.configuration.*；config-location；ConfigurationCustomizer。確認：active profile；XML config；programmatic overrides；mybatis bean instance。
- **驗證方向**：config effective dump；same input field mapping, timeout and cache behavior
- 來源：MYBATIS_STARTER_DOC。

## MYB4-MULTIDS-005 — 多 DataSource 的 SqlSessionFactory 與交易邊界
- **差異／風險**（驗證風險，非已確認通用 breaking change）：手動設定 SqlSessionFactory 時，部分 Starter 自動配置行為不會自動套用，需檢查 VFS、Factory、Template 和 TransactionManager 關聯。
- **判斷命中**：搜尋：SqlSessionFactoryBean；SqlSessionTemplate；@MapperScan sqlSessionFactoryRef；@Transactional。確認：all datasources；mapper to factory binding；transaction manager qualifiers；SpringBootVFS。
- **驗證方向**：write to correct datasource；nested rollback；read-only tx；jar packaging
- 來源：MYBATIS_STARTER_DOC；MYBATIS_SPRING_REQ。

## MYB4-BATCH-006 — ExecutorType.BATCH / Flush / Rollback
- **差異／風險**（驗證風險，非已確認通用 breaking change）：BATCH 與 SIMPLE/REUSE 執行模型不同；升級要測 SQL 副作用，不能只確認 Mapper 可啟動。
- **判斷命中**：搜尋：ExecutorType.BATCH；SqlSession.flushStatements；batch executor。確認：source executor type；transaction boundary；batch size and driver。
- **驗證方向**：batch row counts；generated keys；commit/rollback；duplicate-key partial failure
- 來源：MYBATIS_STARTER_DOC；MYBATIS_SPRING_REQ。

## MYB4-SQL-007 — Dynamic SQL、Provider 與攔截器
- **差異／風險**（驗證風險，非已確認通用 breaking change）：檢查動態 SQL 與 Interceptor 對生成語句的影響，尤其有資料庫方言與租戶條件時。
- **判斷命中**：搜尋：<if>；<where>；<foreach>；@SelectProvider；Interceptor；StatementHandler。確認：active XML；provider variants；dialect；pagination plugin order。
- **驗證方向**：SQL with parameter set；explain on real dialect；rows, order, pagination
- 來源：MYBATIS_STARTER_DOC。

## MYB4-RESULT-008 — ResultMap / 自動映射 / 欄位別名
- **差異／風險**（驗證風險，非已確認通用 breaking change）：對 DTO/POJO 的映射必須對照來源有效設定，例如 mapUnderscoreToCamelCase；不能預先強制啟用。
- **判斷命中**：搜尋：resultMap；resultType；map-underscore-to-camel-case；autoMappingBehavior。確認：column alias；ctor mapping；type aliases；effective Configuration。
- **驗證方向**：result object JSON；null column；joined duplicate names；constructor mapping
- 來源：MYBATIS_STARTER_DOC。

## MYB4-PLUS-009 — MyBatis-Plus Boot 4 Starter 與衝突
- **差異／風險**（驗證風險，非已確認通用 breaking change）：MyBatis-Plus 官方為 Boot 4 提供 mybatis-plus-spring-boot4-starter；同時引入其他 MyBatis starter 可能出現版本/Bean 衝突。
- **判斷命中**：搜尋：com.baomidou:mybatis-plus*；org.mybatis.spring.boot:*。確認：effective version；mybatis-plus plugin order；custom injectors；multi starter duplicates。
- **驗證方向**：startup；crud；pagination count；optimistic locking；logical-delete
- 來源：MYBATIS_PLUS_INSTALL。

