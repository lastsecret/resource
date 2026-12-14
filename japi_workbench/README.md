# JAPI Workbench

這是 repo 根目錄下的本機 React + Next.js 工作台，透過 `backend.py` 共用 Java API Test Engineer skill 的重播與比對引擎。保留此 repo 的目錄結構，即可直接使用引擎。[Java API Test Engineer](../skills/java-api-test-engineer/README.md)

需要 Node.js 20.9+ 和 Python 3.10+。從 repo 根目錄執行以下指令。

```bash
cd japi_workbench
npm ci
npm run dev
```

瀏覽 `http://127.0.0.1:3000`。如需指定埠號，可用 `npm run dev -- --port 3047`。選「載入範例」並「執行比對」，可看到 4 筆一致和 1 筆價格差異。其中一筆案例以獨立規則忽略 `$.updatedAt`。

工作台優先使用 `JAPI_PYTHON` 指定的執行檔，其次查找工作台和 skill 目錄中的 `.venv`，最後使用 PATH 裡的 `python3`。若系統 Python 版本較舊，可在工作台目錄指定另一個版本。

```bash
JAPI_PYTHON=/opt/homebrew/bin/python3.13 npm run dev
```

## 執行流程

1. 上傳 skill 產生的 `cases.jsonl`（UTF-8，最大 4 MiB），或在「從 GitLab 匯入」貼上檔案頁面（`/-/blob/`）或 Raw 的完整網址。網址中的分支、標籤或 Commit 會直接使用。若要跟隨專案的預設分支，可使用 `/-/blob/HEAD/cases.jsonl`。也可貼上 Repository Files API 的 Raw 網址，省略 `ref` 時會讀取預設分支。私人專案可使用具有 `read_repository` 或 `read_api` 權限的 PAT。遠端傳送 PAT 使用 HTTPS。[GitLab Repository Files API](https://docs.gitlab.com/api/repository_files/)
2. 設定 A、B 的 Base URL，可包含 Port 或共同的路徑前綴。只填 FQDN 時使用 HTTPS。新增 Header 時可套用共用、A 或 B，並可用眼睛圖示切換該列是否顯示明文。同名 Header 不分大小寫，單側值優先於共用值，共用值優先於案例內的值。輸入 `env:JAPI_TOKEN` 可在執行時讀取 Next.js 程序的環境變數，例如預先設定完整的 `Bearer …`。
3. 工作台預設使用自訂規則並忽略陣列順序。可勾選其他比對項目，例如「忽略 JSON 欄位」並填入 $.updatedAt。點選案例路徑可覆寫個別項目，其餘繼承整批規則。單筆規則切換為原始內容或 JSON 精確比對時，沿用整批要比對的回應 Headers，也可自行覆寫。
4. 執行後可用帶數量的分頁篩選結果，並開啟單筆案例查看差異及 A/B 回應。完整的 JSON 預覽預設以縮排格式呈現，可切換到原始內容。HTTP 狀態不符案例預期時會單獨標示。連線錯誤、截斷或被阻擋的案例顯示為「無法判定」。可能改變資料的方法需勾選後執行。

## 匯出與重跑

- `japi-workbench-preset.json` 包含原始案例快照、來源資訊、A/B 目標、Request Headers、整批規則和單筆覆寫。匯出對話框預設勾選包含 Header 明文值。取消勾選時，檔案保留 Header 名稱與 env: 參照，匯入後可補上其他值。GitLab PAT 只用於匯入 GitLab 案例。
- `japi-diff.json` 可匯出全部結果，或複選「一致」、「有差異」、「無法判定」。檔案包含所選結果的摘要、案例差異、HTTP 狀態、耗時、最多 8 KiB 的回應內容預覽，以及比對規則。若中途停止，仍可匯出已收到的結果，檔案會記錄執行未完成。

工作台的啟動指令綁定 loopback，適合個人本機使用。A/B 服務需能從啟動工作台的機器連線。匯出檔的原始案例與回應內容可能包含敏感資料。

日常開發與預覽使用 `npm run dev`。若使用正式模式，重新建置前先停止正在執行的 `npm start`，建置完成後再啟動。這能讓首頁和 CSS、JavaScript 使用同一份建置產物。

```bash
npm run build
npm start
```
