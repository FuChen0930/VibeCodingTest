---
name: bank-transfer-workflow
description: 依 BankTransferLab01 的當次案例 JSON 處理轉帳驗收規格、xUnit 測試與 RED 驗證，或依已驗證的 RED 證據提出候選 C# 實作。用於執行三階段腳本所交付的 Agent 任務。
---

# Bank Transfer Workflow

## SOP

先從目前的任務或腳本提示辨識階段，只讀取該階段的參考檔。

| 目前階段 | 參考檔 |
| --- | --- |
| 規格，整理案例的 Given／When／Then | [規格階段](references/spec-stage.md) |
| 測試，依驗收規格產出 xUnit 來源 | [測試階段](references/test-stage.md) |
| 實作，依本輪 RED 提出候選 C# | [實作階段](references/implementation-stage.md) |

## 共同交付規則

- 以當次案例資料為準。從 `case_id`、`given`、`when`、`then` 取得案例 ID、起始餘額、轉帳金額與預期結果。需要測試名稱時，使用 `test_fully_qualified_name`。
- 從 `artifacts.acceptance_spec`、`artifacts.tests` 和 `artifacts.implementation` 取得交付路徑。相對路徑以解決方案根目錄解析。實作階段使用腳本傳入的 `red_evidence` 讀取本輪 TRX。
- Agent 以唯讀方式取得輸入。最終只回覆一個純 JSON 物件，欄位名稱各出現一次，省略 Markdown 圍欄與說明。回覆含 C# 時，將完整檔案放進 `source` 字串，依 JSON 規則跳脫換行與引號。
- Python 腳本負責驗證回覆、寫入交付檔及執行階段檢查。
