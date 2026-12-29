# pr-flow 0.1.0

從業務專案啟動，以已提交的 HEAD 對 origin 的目標分支做本機 Review。完整報告先顯示在終端機，確認後才建立 Azure Repos PR 並貼上一般留言。保留人工審核。工具不會自動 push、approve 或 merge。

## 公司內首次設定

1. 將工具解壓至獨立、受信任、可寫的目錄。使用 Python 3.10+、Git 2.30+ 與已登入的 OpenCode 或 Claude Code。Python 只用標準庫。Windows 建議使用 UTF-8 終端及原生 CLI 執行檔。
2. 從工具根目錄啟動公司 AI，提供既有 Agent 路徑及 prompts/01-adapt-review-agent.md。它會沿用公司規則並建立 .opencode/agents/pr-review.md 及 .claude/agents/pr-review.md。本包沒有公司規則，缺少所選入口會停止。請檢查變更、設定最小唯讀權限，確認 CLI 可以讀工具底下的 output 和 snapshot 工作目錄。worktree 只隔離版本，沒有作業系統沙箱功能。只審查可信任的本機 Git repo。
3. 在已連公司 MCP 的 AI 環境使用 prompts/02-audit-azure-mcp.md。可提供授權的測試專案及 PR ID。這是唯讀盤點，並未內建 MCP adapter。只做本機 Review 無須 Azure API 權杖。
4. 在 config.json 把 gateway/xxxx 換成實際模型。--engine opencode 或 claude 切換執行器，--model 原樣傳給 CLI，並覆蓋設定，--agent 可改用其他同名檔案。Claude Code 需指定該環境接受的模型，例如 sonnet。兩種 CLI 不一定共用模型 ID。公司 CLI 或 Agent 若有模型固定設定，請在內部驗證實際生效模型。報告記錄的是要求值。
5. 可將工具目錄加入 PATH。Linux 若解壓後缺執行權限，先 chmod +x pr-flow。也可以直接從業務 repo 執行 python /工具路徑/pr_flow.py 或 python D:\tools\pr-flow\pr_flow.py。

## 指令

```sh
pr-flow doctor
pr-flow doctor --engine claude
pr-flow --target release/20261231
pr-flow review --target release/20261231 --engine opencode --model gateway/xxxx
pr-flow review --engine claude --model sonnet
pr-flow review --offline --target release/20261231
pr-flow history
pr-flow create --run RUN_ID
pr-flow publish --run RUN_ID --pr 12345
```

未指定 target 時列出 release 候選並輸入分支短名。預設 fetch --prune origin。--offline 使用快取 refs 並停在報告，模型仍可能需網路。doctor 僅檢查路徑與設定。review 永不發佈。預設流程顯示完整報告後按 Enter 結束，r 重跑，c 進入 PR 流程。complete=false 只留報告。嚴重度不強制阻擋。僅接受單一 JSON 回覆，若 CLI 額外輸出文字，請檢查 response.txt 和公司版本。

## Azure REST 發佈

在 config.json 設定 azureRepoUrl 為與 origin 相同的完整 HTTPS 網頁網址，例如 https://dev.azure.com/ORG/PROJECT/_git/REPO，空白請寫成 %20。單次設定對應一個 repo，僅支援同 repo HTTPS origin。Azure DevOps Server 視實例調整 apiVersion。僅使用公司核准的秘密管理方式在執行環境提供 PR_FLOW_TOKEN（Bearer）或 PR_FLOW_PAT，需具備查詢、建立 PR 及留言權限。不要寫進 repo 或 prompt。

發佈前需自行 push 已審查的來源分支。工具核對 repo、當前 HEAD 和遠端兩端 SHA，任一不同請重新審查。已存在 active PR 時另行確認是否補貼。若建立成功但留言失敗，從該次 result.json 找到 PR ID，再用 publish 補貼。以 Run ID 檢查同一份留言，沒有跨程序鎖。API 查詢和寫入非原子操作，報告標記審查 SHA，人工合併前仍須核對。超長留言不會自動切段。

## 檔案及測試

output/每次執行ID/ 保存 context、變更、commit、模型回覆、review.json、review.md 及發佈狀態。臨時 worktree 於審查後移除。報告可能含內部原始碼，請控管目錄權限與保留期限，發佈前檢查敏感資訊。工具依 review.json 重建發佈文字，不會採用自行編輯的 review.md。

在工具目錄執行 python -m unittest -v。測試使用臨時 Git repo 及模擬 AI 和 Azure，無外部寫入。正式導入前先以公司測試 repo 驗證兩種 CLI、模型、工具權限與 Azure API。
