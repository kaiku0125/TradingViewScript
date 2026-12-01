# T1 純計算模組

目標：`dashboard/calc.py` 提供一個函式，輸入持倉資料和價格，輸出儀表板需要的全部數字。不讀檔、不連網路。

輸出涵蓋 `GLOSSARY.md` 的每一個詞，以及 ADR 0006「版面」一節需要的再平衡待辦清單：可用現金、投資部位、總資產、總負債、淨資產、負債比、成本、績效損益、報酬率；四個類別和七個資產各自的現值、目前占比、目標占比、偏離、相對偏離、再平衡金額與數量、持有成本、持有損益、持有報酬率、已實現損益；加密資產合計報酬率。除以零的情況回傳 `None`，不丟例外。

完成條件：

- `python3 -m unittest tests.test_dashboard_calc` 通過。
- 測試用固定輸入，預期值照 `PNLRebalance` 的公式手算後寫死，至少包含：一般情況、0050 持倉為 0、MSTR 區塊為空、總資產為 0。
- 測試包含一條：同一組輸入下，新模組的現金、各類資產、總資產、成本、績效損益、報酬率、各資產持有損益，和 `weekly_holdings_pnl_sync.calculate_market_snapshot` 完全相等。
- `python3 -m unittest discover -s tests` 全部通過。

前置：T0。
