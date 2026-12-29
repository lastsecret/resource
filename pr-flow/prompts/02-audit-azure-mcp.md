# 唯讀盤點公司 Azure DevOps MCP

請使用目前公司環境實際連線的 MCP 工具做能力盤點。pr-flow 會先在本機完成 Review，使用者確認後才建立 feature → release 的 Azure Repos PR，並將完整 Markdown 報告貼在 PR Overview 一般留言。請勿進行任何寫入測試，包含測試 PR、留言、更新、投票、完成、推送、修改設定或以錯誤參數試呼叫寫入工具。不要顯示 token、完整連線字串、原始 PR 內容、個資或祕密。

1. 列出可見的 Azure DevOps MCP server 別名、可確認的版本、連線狀態及 transport。辨別 Azure 資源管理和 Azure DevOps Repos。透過 tools/list 取完所有頁，或使用客戶端提供的等價工具清單與 schema。若僅能看到延遲載入或部分工具，說明限制，不得宣稱不存在。禁止依公開文件猜測公司已提供的功能。
2. 依工具說明、inputSchema、outputSchema 和 action enum 配對下表。新版可能把多個動作合併，舊版可能拆開。逐項列出真實 server、完整工具名、action、必填欄位、型別、分支格式、回傳路徑、限制與證據。分開標示「已宣告」「唯讀實測通過」「未暴露」「無法判定」「權限不足」。寫入即使 schema 完整也只能列為已宣告、實際權限未驗證。
3. 僅在已明確指定授權測試 repo 或 PR 時才做最小唯讀查詢，否則僅做 schema 盤點。不要掃描所有組織或嘗試提升權限。查詢結果只回報欄位結構。

| 程式操作 | 等級 | 驗收條件 |
|---|---|---|
| find_active_pr | 防重必要 | 同 repo 精確查詢 active、sourceRefName、targetRefName，或可分頁後本機篩選，回傳 PR ID |
| create_pr | 核心必要 | 指定 project、repo、source、target、title、description，回傳 PR ID 及網頁 URL 或可組 URL 的資訊，無自動完成 |
| get_pr | 驗證必要 | 依 ID 核對 repo、狀態、來源及目標分支，確認可取得哪些 commit SHA |
| list_threads | 補貼防重必要 | 列出一般留言和內容，可辨識報告標記與分頁 |
| add_comment | 核心必要 | 直接在 PR 建立一般 Markdown thread，無需既有 thread ID 或檔案行號，回傳 thread ID。只有 reply 不算通過 |
| get_repository / get_branch | 可替代 | 名稱轉 ID、查遠端 ref SHA，可用已知 repo 及本機 Git 替代 |
| update_comment / inline_comment / reviewers | 選配 | 更新原留言、行級定位、指定人工 reviewer |

4. 特別確認 PR 留言的長度限制、thread status、Markdown、分頁、錯誤格式與驗證方式。未知就寫未知。列出遮罩後的 create_pr 與 add_comment 呼叫參數範例，僅顯示 JSON，不得執行。排除 approve、complete、bypass、push 和取 diff 的需求。
5. 輸出繁體中文能力矩陣與一份可複製的 JSON，包含 server、transport、inventoryComplete、operations。每個 operation 包含 tool、action、requiredInputs、fieldMap、resultPaths、evidence、permissionVerified、gaps。寫入項目的 permissionVerified 使用 null。最後區分「工具宣告足夠」「需混合 REST」「證據不足」，列出缺口對應的 Azure DevOps Git REST 路徑與需向管理員確認的授權。不要假設 REST 已開放。這份報告用於後續實作 adapter，不要修改 pr-flow 或執行發佈。
