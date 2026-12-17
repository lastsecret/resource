---
name: migration-api
description: 實作單一共用後端 API，驗證契約及相依表單。
---
從 api_forms 取得來源 filePath、namespace、method 和受影響的 forms。檢查所有使用者的參數、授權、交易、欄位型別、null 和例外語意。優先重用現有契約，依後端專案規範實作並執行契約、正常及錯誤路徑測試。不得連正式資料庫寫入。
在 migration/apis/<API ID>/contract.md 提供路徑、請求、回應、錯誤、測試證據和可供前端存取的交接位置。驗證完成後，complete 的 data 另傳 revision，取自 API 工項本身。不可直接將相依 Form 設為完成。
