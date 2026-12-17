# Migration Agent 0.1.0

本機調度程式，搭配 Migration Hub v0.1.1。每台工作站解壓一份。Python 3.10+、Git 2.31+、已登入且可使用的 Claude Code 或 OpenCode。調度程式僅用 Python 標準函式庫，不必 pip install。模型、TestBridge、Playwright 和公司內部 Skills 由工作站提供。先備妥至少有一個 commit 的移轉專案。建議本資料夾與業務 repo 平行放置。

## 啟動

從本資料夾執行下列命令。首次直接執行 start 也會先詢問設定，再領一張工作。只想初始化時執行 init。使用中控驗證時，先透過工作站密鑰管理機制注入 MIGRATION_HUB_TOKEN，之後每次啟動都需要。不要把金鑰填入 JSON、命令參數或 Git。

Windows PowerShell

```powershell
.\start.ps1 init
.\start.ps1 doctor
.\start.ps1 start --cli claude
# 也可直接用 Python
py -3 -X utf8 dispatch.py start --cli opencode
```

macOS / Linux

```sh
sh start.sh init
sh start.sh doctor
sh start.sh start --cli opencode
```

| 用法 | 行為 |
|---|---|
| init | 初始化或修改設定，保留未更動的值 |
| init --config my.json | 匯入一份自己的設定，可複製 workstation.example.json 後修改 |
| doctor | 檢查 Git、設定、CLI、Skill、MCP 工具與中控身分，不領工 |
| start | 互動執行一項，依 kinds 順序領工 |
| start F003-1-B | 只嘗試領取這張可執行工項 |
| resume F003-1-B | 續作本人持有的工項，不重複領取 |
| batch | 一輪最多同時處理 jobs 項，結束後退出。輸出見 .local/工項ID.log |

啟動入口為 start.ps1、start.sh 或 dispatch.py。在資料夾內直接輸入 claude 或 opencode 只會載入 CLI 原生設定，不執行 Python 初始化。Claude Code 首次可能會要求確認專案與 MCP。請先用互動模式確認模型存取、檔案及 MCP 權限。批次不會自動核准工具權限，遇待確認問題可改用 resume。

## 設定

每次啟動會讀取 .local/workstation.json，補齊預設值並更新專案根目錄的 .mcp.json 和 opencode.json。請使用標準 JSON，其他服務的設定會保留。初始化不寫入使用者全域 CLI 設定。受版本控制的調度程式若未包含這兩份本機檔，init 會重建。不要在執行中更換同一份工作站的專案或身分。

- hub 為完整 MCP URL，例如 http://127.0.0.1:8000/mcp。跨機請使用受信任的 HTTPS 端點。actor 對應中控執行人，有驗證時須符合金鑰身分。
- repo 是 React 移轉專案 Git 根目錄。vbSource 為讀取 VB 原始碼的位置。apiRepo 可另指定後端 repo。相對路徑以本資料夾為基準。Windows 的 JSON 路徑可用 D:/work/react。
- base 和 apiBase 是新分支的起點，預設 HEAD。跨機建議填 origin/master 等既有追蹤分支。remote 留空則完全不 fetch，跨機請設定 origin 等既有 remote。兩個 repo 須有同名 remote。
- kinds 依序選取 PRECHECK、A、API、B、C 的子集。預設只接 A 和 B。C 需要 vbRuntime、browser 同為 true。這兩項由操作人依實際能力宣告，並非自動探測。第一次預檢只需一台加入 PRECHECK。中控沒有符合工項時，本機直接結束。
- jobs 預設 1，僅 batch 使用。根據模型配額和硬體調整。worktree 只隔離檔案和分支，測試資料庫、連接埠和桌面仍須隔離。需要 FlaUI 操作時，同一桌面一次執行一項。
- profiles 可按階段切換 CLI、既有 Agent 和模型。未指定時沿用工作站 CLI 或其預設值。以下是局部設定範例，須替換為公司安裝的實際名稱。start --cli 可臨時統一指定 CLI，若與該階段設定不同，該次不帶原 CLI 專用的模型與 Agent。

```json
{
  "jobs": 2,
  "kinds": ["A", "B", "API"],
  "profiles": {
    "A": {"cli": "claude", "model": "sonnet", "agent": "vb-analyst"},
    "B": {"cli": "opencode", "model": "provider/model", "agent": "build"},
    "API": {"cli": "claude"}
  }
}
```

## 執行與交接

1. 啟動器透過中控的 Streamable HTTP JSON MCP 介面初始化、檢查工具、讀取身分及原子領工。無權限、無效來源目錄或缺少 CLI 時先停止。啟動器不直接存取資料庫。
2. A/B/C 沿用 context.branch，例如 form/F003。B/C 找不到既有分支時停止以免遺失前一階段成果。API 使用 api/A0001 形式的本機分支，預檢使用 precheck/inventory。預設 worktree 在 .local/worktrees。已存在的同名分支若被其他目錄占用，Git 會拒絕建立第二份。
3. 指定 remote 後會 fetch，遠端進度僅接受乾淨目錄的快轉同步。啟動器不自動 commit、push、重設、刪除 worktree 或合併主線。跨機交接前需依團隊流程推送該分支及提供 commit，確保下一台能取得成果。
4. 啟動器從 worktree 執行對應 CLI。Claude Code 透過 --mcp-config 讀取 .mcp.json。OpenCode 透過 OPENCODE_CONFIG 載入 opencode.json。每次提示明確指定 AGENTS.md、skills/<階段>/SKILL.md 及 .local/工項ID.json。可由不同人維護五份階段規格，或在 profiles 指向公司已安裝的 Agent。這些階段規格是調度器直接提供給 CLI 的指引，不依賴全域安裝。
5. 工作者透過 MCP 登記方法、回報進度與交件。啟動器重查中控，CLI 結束不代表交件成功。退出碼 0 代表完成或沒有可領工作，2 代表 CLI 結束但中控未確認交件，1 為執行錯誤。已領工後發生錯誤不自動退回，先查中控，使用 resume 或人工轉派。網路中斷時先查是否已取得工項，避免重複領工。
6. .local 含本機設定、工項資料、日誌與工作目錄，不要提交或刪除。若程序異常中斷，先依 .lock 中的 PID 確認程序和子 CLI 都已停止，再移除該鎖檔。多人請各用獨立 actor 及工作站目錄。

## 整合測試

在已安裝中控依賴的 Python 環境執行以下命令，路徑指向含 hub.py 的目錄。

```sh
python verify.py ../migration-hub
```

測試啟動臨時中控及獨立 SQLite，使用真實 Git 與 MCP，模擬 CLI 交件，不呼叫付費模型。涵蓋空佇列、金鑰、並行領取、續作、A/B 分支交接及 C 能力限制。
