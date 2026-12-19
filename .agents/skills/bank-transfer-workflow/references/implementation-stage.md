# 實作階段

對應 `scripts/run_implementation_stage.py` 的 `case_prompt()`、`candidate_source()` 與 `verify_candidate()`。

## 輸入與候選實作

1. 從提示中的 `case` 取得完整案例。讀取 `case.artifacts.acceptance_spec` 中的驗收規格、`case.artifacts.tests` 的既有 xUnit 測試、`case.artifacts.implementation` 的現有實作，以及 `red_evidence` 指向的本輪已驗證 TRX。無參數模式會在提示內直接指定這些輸入及當輪業務規則。
2. 以 `given`、`when`、`then` 和驗收規格確認應有的行為。對照測試斷言與 RED 訊息找出目前實作的差異，提出能滿足規格的變更。保留原有公開 API 和既有驗收案例涵蓋的行為。
3. 在 `source` 中回傳 `case.artifacts.implementation` 的完整候選 C# 檔案內容。

## 回覆格式

依提示，回覆單一 JSON 物件，提供下列兩個欄位。

| 回覆欄位 | Python 實際接受的值 |
| --- | --- |
| `case_id` | 字串，須等於當次案例的 `case_id` |
| `source` | 字串，去除首尾空白後至少有一個字元。提示要求完整的候選 C# 檔案 |

`candidate_source()` 也接受額外的頂層欄位。候選的編譯與行為由後續品質關卡驗證。Python 套用候選實作後會先跑當次案例測試，再跑完整測試套件。驗證失敗時，腳本會嘗試還原原始實作。
