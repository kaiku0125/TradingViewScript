# T4 明細表、偏離監控、熱圖

目標：頁面補上 E 版的三個窗格，內容照 ADR 0006「版面」一節。

- 持倉明細表：分組順序是現金、台股、美股、加密資產。偏離欄的琥珀色深淺和持有損益欄的紅綠深淺照 `docs/dashboard-spec.md` 的規則。金額為 0 顯示 `—`。
- 偏離監控：類別和個別資產各一組橫條，狀態標籤的判定放在 `dashboard/calc.py`，網頁只負責畫。
- 持倉熱圖：現金和現值大於 0 的資產。

完成條件：

- `python3 -m unittest tests.test_dashboard_calc tests.test_dashboard_server` 通過，並新增：狀態標籤在門檻上下的判定、個別資產的排序、七個資產和四個類別都在明細資料裡且順序正確。
- `python3 -m unittest discover -s tests` 全部通過。
- 使用者看過畫面。

前置：T3。
