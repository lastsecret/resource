# Spring Boot 多環境設定拆分工具

[split_properties.py](./split_properties.py) 將多份完整的 Java Properties 拆成一份共用設定與每個環境各一份覆寫檔。只用你選的兩個環境決定哪些鍵共用，其餘環境仍會逐一產出及驗證。

需要 Python 3.9 以上，僅使用標準函式庫，可離線執行。以下指令在腳本所在目錄執行。macOS 或 Linux 可把 `python` 換成 `python3`，Windows 可用 `py -3`。

## 快速開始

準備至少兩個環境，每份來源檔應包含該環境的完整設定。範例目錄如下。

```text
configs/
  uat1/application.properties
  uat2/application.properties
  prod-fz1/application.properties
  prod-fz2/application.properties
```

先預覽拆分結果。終端機預設只列鍵名，避免顯示密碼。

```sh
python split_properties.py ./configs --pair uat1 prod-fz1 --dry-run
```

確認差異後，產生預設的 Properties 檔案。輸入 `y` 確認寫入。

```sh
python split_properties.py ./configs --pair uat1 prod-fz1 -o ./generated
```

```text
generated/
  application.properties
  application-uat1.properties
  application-uat2.properties
  application-prod-fz1.properties
  application-prod-fz2.properties
```

輸出目錄必須尚未存在。建議放在來源目錄以外，避免下次遞迴掃描時把產物當成新的來源。省略 `-o` 時會在工作目錄以時間戳建立新目錄。

## 如何指定環境

- **互動操作**　直接執行 `python split_properties.py`，每行輸入一個路徑，空行結束。看到清單後，輸入兩個編號或名稱，例如 `1 3` 或 `uat1 prod-fz1`。
- **自動探索**　傳入目錄時會遞迴搜尋。對於 `uat1/application.properties`，取父目錄名 `uat1`。對於 `application-prod-fz1.properties`，取檔名中的 `prod-fz1`。
- **自訂名稱**　若多個檔案位於同名目錄，使用 `環境名=路徑`。路徑可指向檔案或直接包含 `application.properties` 的目錄。路徑含空格時，將整個參數用雙引號包起來。

```sh
python split_properties.py "uat1=./site A/config.properties" prod-fz1=./siteB/app.properties uat2=./siteC --pair uat1 prod-fz1
```

每個環境只能有一份來源，環境名不可只靠大小寫區分。如果手上已有共用檔和僅含部分設定的 profile 檔，請先整理為各環境的完整設定。工具不會自動合併來源檔。

## 共用、覆寫與預設值

以 `--pair uat1 prod-fz1` 為例。兩個基準都有且值相同的鍵進共用檔。其他環境若值不同，在自己的檔案覆寫。兩個基準值不同或任一方缺少的鍵，保留在每個有設定的環境檔中。

| 鍵 | uat1 | prod-fz1 | uat2 | 拆分結果 |
|---|---|---|---|---|
| `logging.level.root` | INFO | INFO | DEBUG | 共用 INFO，uat2 覆寫 DEBUG |
| `server.port` | 8080 | 9090 | 8081 | 三份環境檔各保留自己的值 |
| `debug.enabled` | true | 缺少 | 缺少 | 只有 uat1 保留 |
| `db.password` | `${DB_PASSWORD}` | `${DB_PASSWORD}` | `${DB_PASSWORD}` | 共用原始 placeholder |

預設不複製變動值。加上 `--default-from uat1` 後，共用檔會額外得到 `server.port=8080` 和 `debug.enabled=true`，uat1 環境檔仍保留這兩筆。可指定任一已載入的環境。來源沒有的鍵不補值，已由基準決定的共用值也不改寫。

**注意繼承帶來的行為改變。** 在上例中，prod-fz1 和 uat2 原本沒有 `debug.enabled`，現在都會繼承 `true`。即使不指定預設值，其他環境也可能繼承兩個基準共有的鍵。先看預覽中的新增鍵，若不允許差異，使用 `--strict`。明文密碼也會被複製，請勿將真實設定或產出檔提交至公開儲存庫。

## 階層式 YAML

```sh
python split_properties.py ./configs --pair uat1 prod-fz1 --default-from uat1 -f yaml --map-prefix app.headers -o ./generated-yaml
```

輸出檔名為 `application.yaml` 與 `application-{環境}.yaml`。以下示範同一份輸出檔中的鍵如何轉換。

```properties
app.headers.com.example.id=00123
app.servers[0].host=api-a
app.servers[1].host=api-b
logging.level.com.example=DEBUG
server.port=${PORT:8080}
```

```yaml
app:
  headers:
    com.example.id: "00123"
  servers:
    -
      host: "api-a"
    -
      host: "api-b"
logging:
  level:
    com.example: "DEBUG"
server:
  port: "${PORT:8080}"
```

- 值全部使用雙引號字串，保留前導零、空字串和 placeholder，不猜測 Java 型別。
- 內建 Map 前綴包含 `logging.level`、`logging.group`、`spring.jpa.properties`、`spring.kafka.properties` 和 `spring.datasource.hikari.data-source-properties`。其他前綴可重複指定 `--map-prefix`。
- 從 0 開始的連續索引可轉成 YAML 清單。基準清單任一項不同時，整組保留在各環境檔。第三個環境若改動共用清單，也會寫出該環境完整清單。
- 不連續索引、特殊括號鍵或同時存在 `app.cache` 與 `app.cache.size` 等衝突時，相關鍵會局部保留扁平寫法。

## 驗證與自動化

腳本先在暫存目錄寫檔並回讀，將 YAML 展平後，以環境檔覆蓋共用檔，再逐環境比對來源。只有符合驗證規則才會建立最終輸出目錄。

| 結果 | 預設 | 加上 `--strict` |
|---|---|---|
| 所有鍵值一致 | 輸出 | 輸出 |
| 因共用或預設值而新增鍵 | 列出差異並輸出 | 停止 |
| 遺失原有鍵、值不同或檔案回讀不一致 | 停止 | 停止 |

自動化流程可固定兩個基準，略過確認並要求完全一致。

```sh
python split_properties.py ./configs --pair uat1 prod-fz1 --strict --yes -o ./verified
```

成功執行或互動取消會回傳 0，錯誤或驗證失敗回傳非零。自動化時請提供來源、`--pair` 與 `--yes`。`--dry-run` 僅預覽與檢查預計新增的鍵，不寫檔或回讀驗證。

## 參數速查

| 參數 | 用途 |
|---|---|
| `--pair ENV1 ENV2` | 指定兩個不同的基準環境，省略時互動選擇 |
| `--default-from ENV` | 複製指定環境的變動值到共用檔 |
| `-f`、`--format` | `properties`（預設）或 `yaml` |
| `-o`、`--output` | 指定新的輸出目錄 |
| `--map-prefix PREFIX` | YAML 中保留前綴後的完整鍵名，可重複使用 |
| `--encoding NAME` | 來源編碼，預設 UTF-8（可含 BOM），也可指定 `cp950` 或 `latin-1` |
| `--show-values` | 顯示比較值，可能洩漏機密，避免用於 CI 日誌 |
| `--strict` | 禁止新增原本不存在的鍵 |
| `--dry-run` | 僅預覽，與 `--yes` 互斥 |
| `--yes` | 略過寫入確認 |
| `-h`、`--help` | 顯示指令說明 |

## 驗證範圍

比較的是 Properties 解碼後的靜態鍵值。空字串與缺少鍵分開處理。重複鍵以最後一筆為準並顯示警告。輸出不保留原始註解或排列，Properties 中的非 ASCII 字元會轉為 Unicode 跳脫序列。

工具不解析環境變數、不載入外部 import，也不執行 Spring Boot。遇到多文件分隔符請先拆檔。若使用 profile 啟用條件、外部設定、長度不同的清單或自訂型別綁定，請在部署前以目標 profile 啟動應用程式，另行驗證實際綁定結果。
