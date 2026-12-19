# 規格階段

對應 `scripts/run_spec_stage.py` 的 `case_prompt()` 與 `validate_spec()`。

## 輸入與處理

- 以 `--case-file` 執行時，讀取提示內嵌的案例 `case_id`、`given`、`when`、`then`。照原值轉錄 Given 的起始餘額、When 的轉帳金額，以及 Then 的成功與否、兩方最終餘額。這一階段只整理規格，無須執行案例或自行推算預期結果。
- Python 先檢查 `artifacts.acceptance_spec` 內的同 ID 段落。內容相符時直接沿用，內容衝突時回報失敗。需要新增時，Python 驗證 Agent 回覆後，使用案例的 `title` 與 Given／When／Then 產生 Markdown 段落並寫入該路徑。
- 腳本的無參數模式另有提示，要求先以 UTF-8 讀取該模式指定的驗收文件，再把提示中的案例需求轉成相同格式。

## 回覆格式

回覆單一 JSON 物件，恰好包含下列七個頂層欄位。Python 逐欄比對型別與值，兩者都須與預期完全相同。數字欄位使用整數 JSON 字面值，例如 `1`，小數寫法 `1.0` 會被拒絕。

| 回覆欄位 | JSON 型別 | 案例來源 |
| --- | --- | --- |
| `case_id` | 字串 | `case_id` |
| `from_balance` | 整數 | `given.from_balance` |
| `to_balance` | 整數 | `given.to_balance` |
| `amount` | 整數 | `when.amount` |
| `expected_success` | 布林值 | `then.success` |
| `expected_from_balance` | 整數 | `then.from_balance` |
| `expected_to_balance` | 整數 | `then.to_balance` |
