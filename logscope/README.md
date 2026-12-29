# Logscope 0.1.1

以本機 Python 和 kubectl 擷取 Kubernetes 容器日誌。使用者介面已編譯到 static/，執行時不需要 Node.js 或 CDN。預設只監聽 http://127.0.0.1:18080 ，時間輸入和顯示採瀏覽器所在時區。

## Windows x64 內網啟動

1. 安裝包含 venv 和 pip 的 CPython 3.12 x64。將 ZIP 完整解壓縮到可寫入的資料夾。
2. 先雙擊 demo.cmd。它會使用 wheels/ 離線建立本機虛擬環境，開啟網站。按「載入示範資料」再點列表的 abc123。此模式完全不呼叫 kubectl。
3. 在命令視窗按 Ctrl+C 停止。正式使用前，確認同一個帳號能執行 kubectl config get-contexts 和 kubectl get pods -n 你的命名空間。雙擊 start.cmd。若 18080 已使用，執行 start.cmd --port 18081。
4. 不需要管理員權限。若有多份 Python，請確認 py -3.12 指向正確版本。不要共用或搬移已建立的 .venv。

## macOS / Linux 或自行建置環境

建議 Python 3.12，已在 Linux Python 3.9 和 3.12 驗證安裝及模擬擷取。使用可存取的套件來源安裝。內附 wheels 僅針對 Windows x64 CPython 3.12。

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py --demo
# Ctrl+C 後切至真實環境
python main.py
```

可加 --no-browser 或 --port 18081。關閉分頁不會終止擷取，請按「停止擷取」或在終端機按 Ctrl+C。History 可重開執行中的任務。請勿用多個程序共用同一個資料目錄。

## 查詢

- 由 Context、Namespace 選擇來源，展開服務可個別勾選 Pod / Container。分組依 app.kubernetes.io/name、app 標籤或 Pod 名稱推估。沒有列出 Namespace 的權限時可手動輸入。需要現有的登入狀態與 pods list/get、pods/log get 權限。沿用 kubeconfig，每次呼叫指明 context，不切換全域設定。
- 最近模式只抓快照。指定區間使用本機時區，時間精度到秒，結束時間為該秒的 .000，含邊界。持續模式先回溯再 follow，持續時間從按下擷取開始算，0 代表手動停止。可點上方來源數檢查個別錯誤與最早、最晚紀錄。
- 擷取以 kubectl --timestamps 所附時間為準，轉成毫秒。結束時間由本機過濾。多來源依時間排序，同毫秒依寫入順序。只查 kubectl 可見內容，不補輪替或已刪除的來源。只追蹤啟動當時選取的容器，Pod 重建或串流斷開需手動重新擷取。
- 關鍵字搜尋原始內容，英文字母忽略大小寫。Trace ID 欄位精確比對，支援常見 traceId、trace_id、trace.id、X-Trace-Id 與部分括號格式。解析規則見 main.py 的 trace、parse 和 continuation。未知格式仍可用關鍵字。多行 Java 例外使用縮排及例外前綴辨識，即時模式停頓 350ms 會送出已讀事件。
- 點列表的 Trace ID 會解除關鍵字與層級條件以顯示同一 Trace 的全部已擷取事件。切回 Log Explorer 可恢復原查詢。圖上每列一個服務，可切為 Pod 或 Container。點服務聚焦，再點還原。滑鼠滾輪縮放、拖曳平移、Shift 拖曳框選、點圓點查看原始內容。密集點會顯示筆數，重複點擊可輪看。時間差只表示記錄間隔。
- 透過 SSE 推送進度，資料變更時網頁重新查詢 SQLite。每頁 500 筆，每次歷史任務最多選 100 來源、同時讀取 6 個。每次持續任務上限 20 個來源。同時最多 3 個任務。圖表顯示前 50,000 筆，列表及匯出不受此上限限制。

## 匯出和隱私

全部 ZIP 及篩選 ZIP 含 raw/ 各來源原始輸出（去除 kubectl 附加的時間前綴）、merged.log、metadata.json、events.jsonl。執行中匯出只包含已寫入的事件。History 可匯入同格式 ZIP（ZIP 和事件檔各限 2 GiB），保留事件時間和來源。只匯入可信的檔案。

本機 SQLite 預設存於家目錄 .kube-log-viewer，可用 KLV_HOME 環境變數調整。未自動清除或遮罩，請留意磁碟用量及敏感資訊。History 可刪除本機紀錄，已匯出的 ZIP 需另外管理。篩選只影響畫面及篩選 ZIP，完整擷取仍存於本機。請勿公開此服務。

## 開發與測試

- python test_capture.py 使用暫存目錄及模擬 CLI，測試時間區間、查詢、例外、匯出匯入、刪除和即時停止。無須叢集。
- 修改前端後在 ui 內以 Node.js 24 執行 npm ci、npm run check、npm run build。原始碼採 React、TypeScript、TanStack Virtual 與 D3 scale，SVG 原生繪製。
- 如需單一 Windows exe，在 Windows Python 環境安裝 requirements.txt 及 PyInstaller 後執行 build-exe.cmd。此包未附 PyInstaller 或預編譯 exe。
