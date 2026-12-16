# TestBridge 實作規格｜VB.NET WinForms 與 React 行為比對

文件版本 1.0 · 協定版本 1 · 目標平台 Windows

## 1. 交付目標

讓同一份測試案例驅動舊版 WinForms 與新版 React，在相同資料、權限及 API 回應下，比對每個業務步驟的畫面狀態、驗證結果與對外請求。舊版實測通過審核後，保存為可離線重播的基準。後續 React 回歸測試可單獨執行。

第一版必須交付一條可執行的完整流程。使用合成訂單資料，涵蓋查詢、按 Enter 帶入客戶、變更數量、驗證失敗、確認或取消儲存。至少有一個案例必須透過 FlaUI 執行真實鍵盤操作。正式系統的操作錄製器、全自動產生測資與像素比對不在第一版範圍。

### 1.1 開工前盤點

先讀取目標專案的 vbproj、啟動入口、共用 Form、Designer、事件繫結與 API 封裝，輸出 compatibility.md。記錄實際目標框架、x86/x64、Windows 版本、UI 執行緒數、MDI、第三方控制項、對話框與 API 位址切換方式。缺資料時先以 .NET Framework 4.8、單一 STA UI 執行緒、原生 WinForms 建立示範專案，不升級原系統來遷就工具。多 UI 執行緒須分別建立 dispatcher，無法定位時回報不支援。

### 1.2 元件與責任

| 元件 | 執行位置 | 責任 |
|---|---|---|
| TestBridge.dll | 測試版 WinForms 行程內 | 註冊 Form、操作 Control、取得快照與事件 |
| Runner | 獨立 .NET CLI | 驗證案例、啟動與清理測試行程、選擇驅動、等待、比對與輸出 |
| FlaUI Driver | Runner 的獨立 Windows worker | UIA 探測、特定互動與原生對話框，逾時可獨立終止 |
| Fixture Server | 本機或隔離測試環境 | 依案例提供固定回應、記錄請求、拒絕未匹配流量 |
| React Driver | Playwright | 依同一份案例操作網頁，輸出相同欄位結構 |

FlaUI 與 Playwright 的依賴留在外部。Bridge 可用 VB.NET 或相容的 C# 類別庫。交付版本鎖定檔、內網套件來源設定範本與無外網建置步驟。不可在執行測試時臨時下載套件或瀏覽器。

## 2. 如何選擇 TestBridge 與 FlaUI

每一步先決定要驗證的行為。分析 Designer、Handles、AddHandler、覆寫方法、快捷鍵、AcceptButton、CausesValidation 與資料繫結。將觸發條件記入案例。控制項名稱相同不代表事件路徑相同。

| 情境 | 優先方式 | 必須驗證的證據 |
|---|---|---|
| 設定一般文字、讀取 Enabled、Visible、ReadOnly | Bridge 直接操作 | 寫入後重讀，核對連動欄位 |
| 按鈕邏輯只依賴 Click | Bridge PerformClick | 觀察 Click 與業務完成條件 |
| 原生控制項無 Bridge adapter，已探測到可靠的 UIA Pattern | FlaUI Pattern | 先驗證 PID、視窗、元素唯一性與 Pattern，再重讀結果 |
| KeyDown、KeyPress、Enter 查詢、快捷鍵、輸入遮罩 | FlaUI 鍵盤 | 目標取得焦點，實際送鍵，驗證事件與 API 次數 |
| Tab 離欄、Validating 取消、滑鼠切換焦點 | FlaUI 對應的鍵盤或滑鼠 | 分開測 Tab 與滑鼠路徑，檢查焦點、錯誤與送出是否被阻擋 |
| SelectionChangeCommitted、雙擊列、Grid 編輯提交 | FlaUI 互動或已驗證等價的專用 adapter | 選中業務鍵、提交結果及連動事件 |
| MessageBox、ShowDialog、檔案選擇器 | 事前啟動 FlaUI watcher | 只處理預期的視窗與按鈕，檢查回傳分支 |
| UIA 無穩定識別且無 adapter | 停止該案例 | UNVERIFIED，列出缺少的能力 |

### 2.1 桌面隔離

- 預設 profile 為 background。只允許已確認不搶焦點的 Bridge 動作及列入白名單的 UIA Pattern。禁止 Focus、SetForeground、Click、Keyboard、Mouse、剪貼簿操作及可能彈窗的路徑。若程式啟動會搶焦點，先在隔離環境啟動或附加已就緒測試行程。背景模式不保證鎖屏、最小化或隱藏視窗可用。
- interactive 必須明確指定，使用獨立 Windows VM 或專屬、已解鎖的互動式工作階段。同一桌面只跑一個互動案例。不可依賴 Session 0。送鍵前核對前景 HWND、PID 與焦點，操作期間若失焦則停止並釋放按鍵。不得把輸入送到其他程式。
- 預檢整個案例的能力需求。若 background 遇到互動需求，在執行前回報 REQUIRES_INTERACTIVE，移交獨立工作階段從乾淨資料重新跑。不可靜默升級或接續已部分執行的交易。
- FlaUI 先用 UIA2 與 UIA3 分別探測代表性 Form，按控制項固定可用後端與選擇器。優先以 AutomationId、ControlType 及父層縮小範圍。不可假設 AutomationId 等於 Control.Name。InvokePattern 與 ValuePattern 需先確認支援。Click(moveMouse: false) 仍會改變游標位置。
- 只允許在「尚未執行動作」且有等價證據時更換驅動。驗證失敗、逾時、連線中斷、已送出但結果未知，均不得改用另一驅動重按儲存。每步輸出 requestedDriver、actualDriver、reason 與 evidence。

## 3. 行程內實作

### 3.1 載入與生命週期

新增 AutomationTest 組態。專案參考、編譯常數 TEST_BRIDGE 及啟動碼只存在於該組態，另需 Runner 提供一次性啟動資料。Release 套件不得含 Bridge DLL、監聽端或可重新打開入口的設定。禁止對正式執行檔注入程式。

在主 Form 的 Handle 建立、訊息迴圈已運轉後啟動一次。以下為 VB.NET 整合示意，已有 OnShown 時合併到現有方法。

```vbnet
Protected Overrides Sub OnShown(e As EventArgs)
    MyBase.OnShown(e)
#If TEST_BRIDGE Then
    If TestBridge.HasLaunchContext() Then
        TestBridge.StartOnce(Me)
    End If
#End If
End Sub
```

1. 在 UI 執行緒建立生命周期穩定的 dispatch control 並建立 Handle。註冊 ApplicationExit 清理。從共用 BaseForm 註冊新視窗，或於 UI 執行緒查詢 Application.OpenForms 並補登動態表單。FormClosed / Disposed 時移除登錄與 handler。
2. 每個 Form 配發本次行程唯一且不重用的 formId，另記 Name、型別、owner、MDI parent、HWND。依條件僅匹配一個時才綁定。重開同名 Form 必須重新解析，舊 ID 回 STALE_FORM。
3. 以父子路徑逐層解析 Control.Name，或用 Controls.Find(name, True) 搜尋唯一目標。零筆回 TARGET_NOT_FOUND，多筆回 AMBIGUOUS_TARGET。ToolStripItem、Grid cell 等由專用 adapter 定位。不可任取第一筆。
4. 結束時取消等待、卸載事件、關閉 Pipe、釋放 worker 和測試資源。只清理 Runner 自行啟動且身分相符的行程。

### 3.2 派送與同步

Pipe 讀寫在背景執行。命令通過驗證後，以 BeginInvoke 將短工作排到對應 UI 執行緒。使用 TaskCompletionSource 非同步傳回結果，例外轉成結構化錯誤。UI 執行緒內只做查找、屬性存取、觸發操作與複製不可變 DTO。序列化、檔案 I/O、輪詢與網路等待都在外部執行。禁止 Thread.Sleep、同步等待 Task、Application.DoEvents 或關閉跨執行緒檢查。

每個行程同一時間只允許一個變更操作。入列時與執行前再次檢查期限、取消狀態、Form 是否存活及目標狀態。已逾時的排隊指令必須跳過。進入 handler 後無法保證取消，記為 OUTCOME_UNKNOWN，隔離該次執行並重設 fixture。不可假設取消等於回滾。

### 3.3 控制項 adapter

每種 adapter 提供 Capabilities、ReadState、Execute。讀寫分離，依白名單派送，不接受任意 CLR 方法或屬性名稱。每次操作重新確認 Visible、Enabled、ReadOnly、選項存在與資料列唯一性。被禁用時回 ACTION_BLOCKED，禁止先修改狀態再操作。

| 型別 | 寫入方式 | 快照欄位 |
|---|---|---|
| TextBox / Label | 可編輯 TextBox 設 Text，Label 只讀 | text、readOnly、錯誤訊息 |
| Button | PerformClick，監聽 Click | enabled、visible、text |
| ComboBox | 以資料鍵選擇，確認 SelectedValue | selectedKey、displayText、可用選項鍵 |
| CheckBox | 檢查目標值後設定 CheckState | checked 或 indeterminate |
| DataGridView | 以唯一 rowKey 與 columnKey 選取，必要時進入互動模式 | 顯示值、原始值、選取鍵、排序、分頁及完整性 |

虛擬化 Grid 只取到可見列時設 complete=false，完整資料斷言回 UNVERIFIED。不得用資料來源直接替代畫面顯示值。自訂控制項擴充同一介面。不得反射呼叫私有事件處理器來冒充使用者互動。

## 4. Named Pipe 協定 v1

### 4.1 連線與封包

- 每個測試行程一個本機雙向 Named Pipe，名稱含 PID 與隨機 runId。限制為指定測試登入身分，拒絕遠端連線。Runner 啟動子行程時透過私有繼承通道傳入一次性隨機憑證，禁止放在命令列、案例或日誌。雙端核對行程身分。第一包須為 hello，驗證憑證、runId、版本，失敗立即中止。單一 Runner 獨占連線。
- UTF-8 無 BOM，以 LF 分隔 JSON 物件。每包上限 1 MiB，讀取時即限制長度。處理半包與連續多包。超大快照改以分頁讀取並固定 snapshotId，版本失效需重新取樣。拒絕未知動作、錯誤型別、重複鍵及未宣告欄位。
- 請求必填 v、runId、id、action、timeoutMs、args。表單操作加 formId，元件操作加 target。timeoutMs 預設由 Runner 填 5000，可設 1 至 60000。使用單調時鐘計算剩餘時間。每次執行保留 id 與內容摘要，重送相同 id 只回既有狀態，內容不同回 ID_CONFLICT。斷線後不重送變更操作。
- 回覆必帶 v、runId、id、status。status 為 ok、accepted 或 error。ok 附 result，accepted 附 operationId，error 附 error.code、error.message 與 effect（none、started、unknown）。錯誤訊息先遮罩。每個連線由一個 writer 依序送出完整封包。

| action | 參數與結果 |
|---|---|
| hello | args.token，回傳 pid、bridgeVersion、capabilities |
| listForms | 回傳已註冊的 formId 與識別資料 |
| describe | 回傳控制項路徑、型別、可用動作與讀取限制 |
| getState / snapshot | 單一目標狀態或 args.targets 指定目標的同次快照，分頁時用 args.snapshotId、args.cursor |
| setValue / select / setCheck / selectRow | args.value、args.key、args.state 或 args.rowKey，回 accepted |
| click | 空 args，回 accepted |
| getOperation | args.operationId，回 queued、running、returned、failed、expired 或 unknown，附已觀察事件及錯誤 |
| getEvents | args.afterSeq，回有序、已遮罩的事件與 nextSeq，緩衝區缺漏標記 gap=true |
| cancel | args.operationId，僅保證尚未開始的工作可取消 |

下列封包示範已完成握手與表單綁定的查詢。每行為一包，依序為請求與回覆。

```jsonl
{"v":1,"runId":"r1","id":"q1","action":"click","formId":"f1","target":"pnlSearch/btnSearch","timeoutMs":5000,"args":{}}
{"v":1,"runId":"r1","id":"q1","status":"accepted","operationId":"op1"}
{"v":1,"runId":"r1","id":"q2","action":"getOperation","timeoutMs":5000,"args":{"operationId":"op1"}}
{"v":1,"runId":"r1","id":"q2","status":"ok","result":{"state":"returned","events":["Click"]}}
{"v":1,"runId":"r1","id":"q3","action":"getState","formId":"f1","target":"pnlSearch/txtCustomerName","timeoutMs":5000,"args":{}}
{"v":1,"runId":"r1","id":"q3","status":"ok","result":{"text":"測試客戶甲","readOnly":true,"enabled":true,"visible":true}}
```

### 4.2 完成條件與對話框

accepted 只代表已接受工作。returned 只表示控制項呼叫返回，Async Sub 可能仍在等待 API。Runner 在動作前記下事件與請求游標，訂閱預期訊號後才派送。由外部輪詢 getOperation 和畫面條件，預設間隔 100 ms，整步共用同一個期限。不能只等待固定秒數或只檢查既有非空文字。

- 查詢成功需看見本步的新請求、預期回應、對應資料鍵及畫面完成訊號。相同資料重查亦須有新證據。若依設計使用快取，案例需明列快取前置條件和完成訊號。
- 預期零次寫入時，先等驗證錯誤或取消分支完成，再等待已知防抖與非同步工作結束。持續監測到案例結束，晚到的寫入仍判 FAIL。無法確認完成邊界時回 UNVERIFIED。
- 對話框出現前啟動獨立 FlaUI watcher，等待 ready 後才觸發操作。以 PID、owner、視窗識別、預期文字與按鈕共同匹配。只允許案例明列的答案。匹配失敗或出現新視窗時留存遮罩證據並中止，禁止按預設 Yes。對話框關閉後確認操作返回與業務結果。watcher 不依賴被阻塞的 UI dispatcher 或 Pipe。
- UI 事件至少包含 seq、相對時間、formId、target、事件名稱。API 請求另存 requestId、開始與結束。時間接近不能單獨證明因果。無法區分並行作用時標記 REVIEW。

## 5. 共用案例與完整示例

Runner 載入 JSON 案例，先用 JSON Schema 驗證。表單與欄位使用穩定的業務鍵。每個 WinForms 目標保留控制項路徑及可選的 UIA 選擇器，React 使用 data-testid 或可存取名稱。WinForms 事件只用於診斷與確認舊版有走到分支，不要求 React 產生同名事件。

以下查詢案例刻意讓搜尋綁定在 Enter。示範 Form 必須同時提供 btnSearch 供背景案例使用。兩條路徑都呼叫同一查詢 API。

```json
{
  "version": 1,
  "caseId": "ORDER-ENTER-001",
  "profile": "interactive",
  "form": {"name":"FrmOrder","reactPath":"/orders"},
  "controls": {
    "customerId": {
      "bridge":"pnlSearch/txtCustomerId",
      "uia":{"automationId":"txtCustomerId","controlType":"Edit"},
      "testId":"customer-id"
    },
    "customerName": {
      "bridge":"pnlSearch/txtCustomerName",
      "testId":"customer-name"
    },
    "save":{"bridge":"btnSave","testId":"save"}
  },
  "fixtures": [
    {"id":"customer","method":"GET","path":"/api/customers/C001",
     "status":200,"json":{"id":"C001","name":"測試客戶甲"}}
  ],
  "steps": [
    {"id":"s1","action":"setValue","target":"customerId","value":"C001","driver":"bridge"},
    {"id":"s2","action":"press","target":"customerId","key":"Enter",
     "driver":"flaui-input","reason":"KeyDown triggers lookup",
     "wait":{"fixture":"customer","count":1,"target":"customerName",
             "property":"text","equals":"測試客戶甲","timeoutMs":5000}},
    {"id":"s3","action":"checkpoint","name":"customer-loaded",
     "targets":["customerId","customerName","save"]}
  ]
}
```

driver 僅指定舊版執行方式。Runner 將 setValue 映射為 Playwright fill，press 映射為對指定 locator 送出按鍵，checkpoint 讀取可見 DOM 與表單屬性。舊版按 Enter 前先核對目標已聚焦且值為 C001。若逐字輸入也影響邏輯，另建 type 案例，兩端皆逐鍵輸入。

實作時提供 case、protocol、snapshot 與 diff 的 schema 檔及正反例。案例層至少支援 setValue、type、press、click、select、setCheck、selectRow、checkpoint。步驟可附預期 dialog、wait、禁止或要求的 API 次數。press 與 type 由外部驅動執行，不轉送為 Pipe 方法。

## 6. 建立基準與差異比對

1. 每次執行使用獨立目錄及全新 fixture 狀態。固定測試帳號角色、語系、時區、業務日期與初始資料。WinForms 和 React 各自從相同初始狀態開始。若有 BFF，在共同下游攔截。禁止未匹配請求轉送真實後端，記錄非 API 的檔案或列印副作用並隔離。
2. 舊版先執行，保存每個 checkpoint 的實測值與請求序列。若事件缺漏、控制項無法讀取、fixture 未匹配或案例預期與舊版矛盾，禁止自動核准基準。經審核才將候選結果升版。記錄應用程式版本、案例、映射、fixture、規則與基準雜湊。保留舊版本。
3. React 使用相同 fixture 與案例。比對前檢查基準相容性。不同版本的案例或資料不得直接宣告通過。每次重跑只新增結果，不覆蓋核准基準。
4. 正規化後比較。明確區分缺欄位、null、空字串、零、空陣列及無權讀取。金額使用十進位字串與明確精度。日期按欄位定義比較。Grid 預設保留順序，只有明列無序且鍵唯一才依鍵比對。保留顯示文字與實際值。API 比對 method、path、query、必要 header、body、次數與有依賴的順序。忽略動態值須逐欄列出理由與核准資訊。
5. 預設只保存允許欄位。密碼、憑證、Cookie、個資、連線字串及原始截圖不得寫入報告。測試資料使用合成值。敏感欄位涵蓋事件、錯誤、API 與快照四個出口。遮罩後相同不算已驗證。

### 6.1 結果範例

假設新版送出兩次相同查詢，儘管顯示相同也須報告差異。

```json
{
  "caseId":"ORDER-ENTER-001","stepId":"s2","status":"FAIL",
  "path":"api.customer.count","expected":1,"actual":2,
  "evidence":["baseline/api.jsonl","react/api.jsonl"]
}
```

| 狀態 | 判準 |
|---|---|
| PASS | 所有必查條件都有有效證據且一致 |
| FAIL | 具體可重現的業務結果、請求或驗證差異 |
| UNVERIFIED | 缺少能力、環境、完整資料、完成證據或基準 |
| REVIEW | 舊版疑似缺陷、業務變更待確認或因果不明 |

保留所有差異。整體 CLI 結束碼按優先序取第一項，工具或協定故障 3、存在 FAIL 1、存在 UNVERIFIED 或 REVIEW 2、全數 PASS 0。零案例或缺少必要 checkpoint 不得回 0。

### 6.2 CLI 與交付物

以下為待實作的命令契約。Runner 應從設定檔取得測試版路徑與本機測試 URL。核准命令要求明確指定候選目錄與未使用的基準名稱。

```powershell
TestBridge.Runner inspect --config demo.json
TestBridge.Runner capture --config demo.json --case order-enter.json --profile interactive --out runs/vb-001
TestBridge.Runner approve --candidate runs/vb-001 --baseline baselines/order-v1
TestBridge.Runner compare --config demo.json --baseline baselines/order-v1 --out runs/web-001
```

capture 輸出 manifest.json、case.json、fixtures.json、baseline 下的 snapshots.jsonl、events.jsonl、api.jsonl 及驅動選擇紀錄。approve 驗證檔案完整性並保存審核者、時間與摘要。compare 可在未安裝 WinForms 的環境執行，輸出基準證據副本、react 對應結果、diff.json、summary.md。報告需能由 caseId、stepId 與欄位定位回原始證據。目錄已存在且非空時拒絕寫入。

## 7. 實作順序與驗收

依下列順序交付可執行增量。每階段提供一條重跑命令與測試報告，記錄 Windows、.NET、FlaUI、瀏覽器版本及未驗證項目。

1. 建立示範 Form、固定 API、條件編譯與 Pipe，完成 inspect、控制項讀寫及背景查詢。
2. 完成操作狀態、事件、FlaUI worker、Enter 查詢、焦點驗證與對話框處理。
3. 完成 capture、approve、React 示範頁、compare 與差異報告。放入可切換的故障案例，證明比較器能找出錯誤。
4. 在實際測試環境挑選查詢、Grid 編輯、帶確認對話框的維護畫面各一個，記錄支援矩陣。未取得實際專案時，將這一階段列為未驗證。

| ID | 測試操作 | 驗收條件 |
|---|---|---|
| A01 | 啟動 Release 並提供測試參數 | 無 Bridge DLL、Pipe 或測試入口 |
| A02 | 傳送錯誤憑證、超大封包、未知命令、重複 id | 無未授權操作，同一有效變更最多執行一次 |
| A03 | 同名控制項、同名 Form、關閉後重開 | 報歧義或 STALE_FORM，未改寫其他實例 |
| A04 | 其他視窗持有焦點，背景查詢連跑 20 次 | 無前景切換、游標位移或外部按鍵，查詢各一次 |
| A05 | background 執行 Enter 案例 | 預檢回 REQUIRES_INTERACTIVE，零業務動作 |
| A06 | 獨立桌面執行 Enter 案例，再故意失焦 | 正常時一次查詢，失焦時停止且不送鍵給其他程式 |
| A07 | 必填為空，分別用 Tab 與滑鼠離欄 | 依舊版記錄焦點、驗證訊息與阻擋行為，禁止寫入 |
| A08 | 驗證折扣門檻 10，分別輸入 9、10、11 | 檢查畫面與儲存 body，故意改錯門檻能定位差異 |
| A09 | 查詢先保留舊值，再延遲回應、回空陣列或 500 | 不提前取樣，載入結束、清空或保留規則及錯誤一致 |
| A10 | 確認、取消及未知對話框 | 各自寫入一次、零次、停止待查，不死鎖或自動確認未知視窗 |
| A11 | 儲存送出後斷線，另測排隊中逾時 | 前者標記結果未知且不重送，後者未執行 |
| A12 | Grid 排序、同鍵重複、虛擬化缺頁 | 能識別目標列，歧義拒絕操作，缺頁不宣告完整通過 |
| A13 | React 重複查詢、null 改空字串、漏掉唯讀 | 三項均能定位至步驟及欄位，CLI 回 1 |
| A14 | 移除舊版程式後重跑 compare，再更動 fixture | 原基準可重播，竄改後拒絕使用，不覆寫原檔 |
| A15 | 在各輸出通道插入合成敏感標記 | 掃描輸出無明文，遮罩值不誤判為相等 |

完成定義為提交原始碼、建置與執行說明、依賴清單、示範雙端、案例與 schema、核准基準範例、正反測試報告及已知限制。不可只交付介面、空 adapter 或全部使用模擬物件的測試。未具 Windows 互動環境時須列明缺少的實測證據。

## 8. 實作參考

- [Windows UI Automation Control Patterns](https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-controlpatternsoverview)
- [FlaUI 與 UIA2、UIA3](https://github.com/FlaUI/FlaUI) · [滑鼠操作原始碼](https://github.com/FlaUI/FlaUI/blob/main/src/FlaUI.Core/AutomationElements/AutomationElement.cs)
- [Control.BeginInvoke](https://learn.microsoft.com/en-us/dotnet/api/system.windows.forms.control.begininvoke?view=netframework-4.8) · [Button.PerformClick](https://learn.microsoft.com/en-us/dotnet/api/system.windows.forms.button.performclick?view=netframework-4.8) · [Control.Validating](https://learn.microsoft.com/en-us/dotnet/api/system.windows.forms.control.validating?view=netframework-4.8)
- [Named Pipe](https://learn.microsoft.com/en-us/dotnet/standard/io/pipe-operations) · [Playwright 網路攔截](https://playwright.dev/docs/network) · [WireMock 請求驗證](https://wiremock.org/docs/verifying/)
