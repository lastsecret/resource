---
name: migration-precheck
description: 盤點 VB.NET Forms 並分級，供首次全量預檢。
---
從 vbSource 掃描專案與繼承關係，合併 Designer 和 Partial Class，排除 bin、obj 與非表單。按團隊既有規則建立穩定唯一編號；無規則時先產生候選清單請人確認，避免與中控既有編號重複。ID 須符合 ^[A-Z][A-Z0-9_-]{0,49}$。
簡單唯讀為 L1，多事件與例外處理為 L2，交易、權限或 ActiveX 等高風險為 L3。將來源對照、分級理由與分析深度寫到 migration/precheck.json 並交接。不在此階段抽取或登記 API。
complete 的 data 加入 forms 陣列，每筆提供 id、name、level、reason。reason 記下相對來源路徑與分級理由，不超過 500 字。全量盤點確認後一次交件。
