# Migration Hub 0.1.1

VB.NET → React 工作中控。單一資料庫對應一個移轉專案。Web、REST、MCP 共用交易及處理紀錄。中控不執行 VB、React、測試腳本或 Git 操作，實際執行及 worktree 由本機 Agent 管理。

## 本機執行

已驗證 Python 3.12。從解壓目錄執行以下指令。Windows 若只有 py，可用 py -3.12 取代 python。

```sh
python -m venv .venv
# Windows PowerShell
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe run.py --demo
# macOS / Linux
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py --demo
```

開啟 http://127.0.0.1:8000/ ，API 文件在 /docs，OpenAPI 在 /openapi.json。示範模式建立獨立 demo.db，預置 24 個 Form 和 24 個 API，重新啟動保留修改。不加 --demo 時，預設使用全新 hub.db。--port 可改連接埠。前端及 Swagger UI 皆從本機供應。首次安裝 Python 套件需要套件來源，可在相同 OS、架構和 Python 版本的連網主機執行以下指令，攜帶 wheels 至內網。

```sh
python -m pip download --only-binary=:all: -r requirements.txt -d wheels
python -m pip install --no-index --find-links wheels -r requirements.txt
```

## MariaDB 與多人連線

先在 MariaDB 建立空資料庫 migration，使用 utf8mb4 與 InnoDB，授予專案帳號建表、索引、讀寫權限。從解壓目錄執行下列 PowerShell 範例，將變數換成實際主機及密鑰。密碼特殊字元須先 URL 編碼。切換連線後建立新表，既有 SQLite 資料不會自動搬移。

```powershell
$env:DATABASE_URL = 'mysql+pymysql://hub:URL_ENCODED_PASSWORD@db.internal:3306/migration?charset=utf8mb4'
$env:HUB_HOSTS = '127.0.0.1,localhost,hub.internal'
$env:HUB_TOKENS = '{"Jerry":"REPLACE_WITH_RANDOM_KEY_1","Amy":"REPLACE_WITH_RANDOM_KEY_2"}'
$env:HUB_ADMINS = 'Jerry'
python -m uvicorn hub:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

多人使用時在同機設置 HTTPS 反向代理，保留 Host、Authorization 及原始路徑，允許 /mcp 的 POST 等請求。HUB_HOSTS 使用逗號分隔，不帶埠號。請使用不同的隨機 ASCII 金鑰，透過密鑰管理工具部署。預設無金鑰只供本機信任環境使用，請勿將未驗證服務經代理公開。啟用後網頁右上設定輸入金鑰，REST 和 MCP 使用 Authorization: Bearer TOKEN。actor 必須等於金鑰所對應的姓名。管理者可匯入、轉派、改版和重開 API。工作站在本機設定可領工類型，CLI Agent 另於 claim 主動申報環境能力。中控不會遠端探測 VB 執行環境。管理者手動轉派需自行確認目標能力。

## MCP

Streamable HTTP 端點為 /mcp，使用支援 HTTP 的客戶端。以下為範例，本機無驗證時去除 headers。

```json
{"mcpServers":{"migration-hub":{"type":"http","url":"http://127.0.0.1:8000/mcp","headers":{"Authorization":"Bearer YOUR_TOKEN"}}}}
```

| MCP 工具 | REST | 用途 |
|---|---|---|
| board | GET /board?offset=0&limit=10 | Form、API 各自分頁，省略 limit 回傳全部 |
| form_detail | GET /forms/{id} | 當前版本、工作進度、歷史與證據 |
| api_forms | GET /api-tasks/{id}/forms | 相依 Form 及 API 歷史 |
| add_forms | POST /forms | 已分級表單批次匯入 |
| claim | POST /tasks/claim | 按 kinds 優先順序原子領工，無工回 HTTP 204 |
| progress | POST /tasks/{id}/progress | 留言、問題、實際進度 |
| reassign | POST /tasks/{id}/reassign | to 省略或 null 退回，指定姓名轉派 |
| register_api | POST /forms/{id}/api-tasks | A 階段登記共用方法 |
| complete | POST /tasks/{id}/complete | 交件並開放符合條件的下游 |
| revise | POST /forms/{id}/revise | 建立新版分析，保留歷史 |
| reopen_api | POST /api-tasks/{id}/reopen | 重開 API，相關 B/C 舊交件失效 |

REST 直接送 JSON body，MCP 將 body 放進 data，路徑參數 id 放在外層。以下示範 MCP 呼叫參數。工項 ID、版本和 API ID 以實際回傳為準。

```json
{"data":{"actor":"Jerry","kinds":["A","B","API"],"vbRuntime":false,"browser":true}}
```

```json
{"id":"F001","data":{"actor":"Jerry","analysisRevision":1,"filePath":"Services/Customer.vb","namespace":"ERP","method":"Customer.Get(Int32)"}}
```

```json
{"id":"F001-1-A","data":{"actor":"Jerry","apiIds":["A0001"],"unresolved":0,"evidence":"form/F001 @ commit SHA, analysis.md, scenarios.json"}}
```

1. 首次可領取 PRECHECK，交件時提交 evidence 和 forms，例如 [{"id":"F001","name":"客戶查詢","level":"L1","reason":"唯讀"}]。已有分級清單則直接使用 add_forms 或網頁新增。預檢與直接匯入不要重複提交相同 ID。
2. A 讀取原始碼，以來源相對路徑、Namespace 及完整方法簽章去重。路徑按 Windows 規則忽略大小寫。分析交件必須列出所有 apiIds，零相依傳 []。API 工項可在分析結案前領取。API 交件傳 actor、revision 和 evidence，記錄契約、實作版本與測試結果或其路徑。
3. B 在所有必要 API 完成後開放，交件傳 actor 及 evidence。C 領取需 kinds 包含 C 且 browser、vbRuntime 都為 true。C 交件傳 actor、evidence 和全部計畫案例 cases。每項填 name、result，可填 critical、emptyUnexpected、evidence。結果支援 PASS、FAIL、UNTESTED、UNKNOWN。信心度是有效 PASS 數除以提交的案例總數。預期有資料卻皆為空時標記 emptyUnexpected。未交件、空清單或證據失效顯示破折號。案例完整性由測試 Agent 負責，證據路徑不會自動上傳實體檔案。
4. 進度回報傳 actor、message。無心跳、逾期回收或自動合併。網頁每 30 秒重讀，開啟明細時暫停。遇到 409 請重讀工項。改版或重開時傳 actor、message。當前版本用於放行，舊版交件紀錄供追溯。

## 驗證與限制

- python verify.py 建立臨時 SQLite，驗證 10 人搶單、轉派、API 去重與多載、相依順序、空清單、MCP 領取與 REST 交件、99% 關鍵差異、改版、503 張表單讀取。
- HUB_TEST_URL 可指定**專用空白測試資料庫**再執行 verify.py。測試會建表並留下測資。已測試 MariaDB 11.8.9。python verify_auth.py 測試 REST 和 MCP 金鑰綁定。
- 這版採單專案寫入鎖，以交易確保互斥。領工會讀取當前工作清單。503 張表單驗證為功能測試，尚未做正式長時間壓測。正式環境另需自行配置備份、TLS、權限管理及未來 schema 升級。
- assets 內附 swagger-ui-dist 5.36.0，授權和聲明見同目錄。

## Form 分支

Form 首次成功領工時，中控在同一筆交易內分配唯一的 `form/<Form ID>`，例如 `form/F003`。開工前看板顯示「—」，API 的 branch 為 null。可搜尋分支名稱或點擊 Branch 排序。退回、轉派、新版分析及後續階段沿用相同分支。共用 API 工項不佔用表單分支。

REST 與 MCP 的 claim 回傳 context.branch，board 及 form_detail 回傳表單的 branch。本機調度 Agent 依此名稱建立或取回實際 Git 分支，並使用獨立 worktree。中控不檢查遠端分支是否存在。

從 v0.1.0 更新時，先備份並沿用原資料庫，再啟動新版。中控會建立 form_branches 表，根據歷次領工紀錄回填既有分支名稱。
