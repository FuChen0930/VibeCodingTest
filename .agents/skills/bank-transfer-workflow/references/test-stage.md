# 測試階段

對應 `scripts/run_test_stage.py` 的 `case_prompt()`、`ensure_test_file()` 與 `validate_source()`。

## 輸入與測試寫法

1. 讀取 `artifacts.acceptance_spec` 中同一 `case_id` 的驗收段落及 `artifacts.implementation` 中的 C# 服務。依提示內的 Given／When／Then 和 `test_fully_qualified_name`，為 `artifacts.tests` 準備一個完整的 xUnit C# 檔案。腳本的無參數提示也要求參考現有的 xUnit 測試。
2. 依 `test_fully_qualified_name` 使用對應的命名空間、公開類別與 `[Fact]` 公開 `void` 方法。最後一段為方法，倒數第二段為類別，前面的各段為命名空間。依案例檔模式的提示加入 `using BankTransfer.Core;`。
3. 依下列順序寫測試本體。呼叫參數及預期餘額均使用帶 `m` 後綴的 C# decimal 常值。

   1. 用 `var result` 接收 `TransferService.Transfer` 結果，依序傳入 `given.from_balance`、`given.to_balance`、`when.amount`。
   2. 依 `then.success` 使用 `Assert.True(result.Success)` 或 `Assert.False(result.Success)`。
   3. 用 `Assert.Equal` 先比對 `then.from_balance` 與 `result.FromBalance`，再比對 `then.to_balance` 與 `result.ToBalance`。預期值放在第一個參數。

## 回覆格式

回覆單一 JSON 物件，恰好包含以下欄位。

| 回覆欄位 | Python 實際接受的值 |
| --- | --- |
| `case_id` | 字串，須等於當次案例的 `case_id` |
| `source` | 字串，須為完整的 C# 測試檔，並通過 `validate_source()` 的形狀、案例值和斷言順序檢查 |

Python 會先驗證既有的目標測試檔，缺少該檔時才向 Agent 取得原始碼。測試依完整名稱篩選。RED 需要 TRX 證實指定測試恰好執行一次且失敗，`dotnet test` 須回傳結束碼 `1`。目前的 `verify_red()` 只接受 `Assert.False() Failure`、`Expected: False`、`Actual: True` 這組訊息。通過後，Python 才將報告保存至 `workflow/<case_id>-red.trx`。
