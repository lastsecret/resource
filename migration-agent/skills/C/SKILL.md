---
name: migration-compare
description: 使用 TestBridge 與 Playwright 逐步比對 VB 和 React。
---
確認 VB 及瀏覽器可啟動，讀取 analysis.md、scenarios.json 和 implementation.md。使用隔離測試資料，分別重設 VB 和 React 的初始狀態。VB 優先用 TestBridge，真實桌面操作才用 FlaUI 且需獨立桌面。React 使用 Playwright。逐步比較欄位、按鈕、驗證、API 請求和資料寫入。
將所有計畫情境與逐步證據存為 comparison.json。缺工具或環境無法開始時，回報問題，不得捏造通過結果。complete 的 data 加入完整 cases，每筆為 name、result、critical、emptyUnexpected、evidence。result 限 PASS、FAIL、UNTESTED、UNKNOWN。預期有資料但兩端皆空時標 UNKNOWN 並設 emptyUnexpected=true。保留未測及關鍵失敗，不執行合併。
