---
name: migration-analyze
description: 分析一個 VB Form，登記共用 API，定義比對情境。
---
依 form_detail 的 id、name、reason 定位來源。若匹配多個檔案，請人確認。追蹤 Load、事件、資料繫結、驗證、權限、例外、資料寫入與共用方法。產生 analysis.md 和 scenarios.json，情境需有唯一名稱、輸入、前置條件、操作、預期、關鍵標記及資料需求。
僅將必要後端工作依宣告位置登記。透過 MCP register_api 呼叫一次一個來源，例如：
{"id":"F001","data":{"actor":"Jerry","analysisRevision":1,"filePath":"Services/Customer.vb","namespace":"ERP.Sales","method":"Customer.Get(System.Int32)"}}
用實際版本和簽章取代範例。事件內直接 SQL 以事件為來源，不用共用 ExecuteQuery 代替業務方法。記錄每個回傳的 apiTaskId。重查 form_detail，確認清單一致。必要操作全部釐清後，complete 的 data 加入 apiIds 與 unresolved=0。確實無相依才提交 []。
