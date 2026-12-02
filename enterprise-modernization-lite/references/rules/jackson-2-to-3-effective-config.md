# jackson-2-to-3-effective-config

適用版本：實際使用的 Jackson Databind 2.x → 3.x；可能同時存在兩個 major。依實際 source/target 版本、功能及 effective config 判斷；不適用須有證據。

來源 ID 見 `../SOURCES.md`。文字命中僅為候選；有行為疑慮時做 focused A/B。

## JCK3-NULL-PRIMITIVES-001 — Jackson 2→3：JSON null 反序列化到 Java primitive 的有效行為差異
- **差異／風險**（行為差異）：Jackson 2 FAIL_ON_NULL_FOR_PRIMITIVES 預設 false；Jackson 3 預設 true。null→primitive (int/boolean 等) 在未覆蓋預設下由型別預設值變為錯誤；是否需修改須依原專案每一實際 mapper 的有效值決定。
- **判斷命中**：確認實際 2→3 mapper、消費路徑、active profile、有效 feature 與原行為。檢查 JSON explicit null → Java primitive。
- **驗證方向**：用實際 mapper 反序列化 explicit null 至 int/boolean（比較 0/false 或例外），分開測缺少欄位、boxed Integer、creator/record（若使用）。確認修正未改變其他 feature。
- **注意／修正**：先讀 `../JACKSON-EFFECTIVE-CONFIG.md`。Spring 管理的 mapper 可用 `spring.jackson.deserialization.fail-on-null-for-primitives`；手動 mapper 用局部 builder feature，單一路徑可用 reader feature。恢復來源有效值（不一定是 false）；不得用整組 Jackson 2 defaults 代替。
- 來源：JACKSON3_NULL_FEATURE；JACKSON3_MAPPER_BUILDER；BOOT4_MIGRATION；BOOT4_PROPERTIES。

## JCK3-POJO-ORDER-002 — Jackson 2→3：POJO JSON 屬性字母排序預設差異
- **差異／風險**（行為差異）：Jackson 2 SORT_PROPERTIES_ALPHABETICALLY 預設 false；Jackson 3 預設 true。影響未被 class-specific order 覆蓋的 POJO 序列化順序，但不是 Map entries 排序；是否需改取決於每個實際 mapper 的有效設定與外部 byte-level 合約。
- **判斷命中**：確認實際 2→3 mapper、消費路徑、active profile、有效 feature 與原行為。檢查 POJO 順序合約與 @JsonPropertyOrder，非 Map 排序。
- **驗證方向**：用非字母排序的 POJO、@JsonPropertyOrder 及 Map 分別比較；只有 byte-level 合約才要求字串一致，否則比較 JSON 語意。
- **注意／修正**：先讀 `../JACKSON-EFFECTIVE-CONFIG.md`。僅有 byte-level 順序合約且有效行為不同時才調整 `spring.jackson.mapper.sort-properties-alphabetically` 或實際 mapper feature；false 不保證宣告順序，Map 排序另計。
- 來源：JACKSON3_MAPPER_FEATURE；JACKSON3_MAPPER_BUILDER；BOOT4_MIGRATION；BOOT4_PROPERTIES。

## JCK3-MAPPER-TOPOLOGY-003 — Jackson Mapper 建立來源與呼叫鏈覆蓋率盤點
- **差異／風險**（驗證風險，非已確認通用 breaking change）：Mapper 建立方式盤點是遷移風險驗證前置條件，本身不是已確認的 Jackson 2→3 Breaking Change。必須檢查手動 new、builder、factory、copy、@Bean、HTTP converters 與第三方 serializer。
- **判斷命中**：確認實際 Jackson 版本及每個 mapper 的建構、Bean、設定、呼叫端與 feature 值。
- **驗證方向**：mapper instance inventory；provenance to callsite mapping；active profile property effectiveness；mixed jackson 2 and 3 mapper detection
- **注意／修正**：先讀 `../JACKSON-EFFECTIVE-CONFIG.md`。辨識每個 Bean、new、builder、factory、copy、reader/writer、HTTP converter、Redis/GraphQL/第三方 serializer 的實際消費路徑；不能假設 Spring property 影響手動 mapper。
- 來源：BOOT4_MIGRATION；BOOT4_JSON_REFERENCE；BOOT4_PROPERTIES。

