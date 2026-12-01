# T2 讀檔模組和抓價模組

目標：

- `dashboard/source.py`：把 `PNLRebalance` 的內容轉成 T1 的輸入，以及損益紀錄清單。沿用 `holdings/update_holdings_pine.py` 和 `update_pnl_history.py` 的讀取函式，以及 `parse_numeric_constant`。目標比例從 `var float` 常數讀。讀不出來時丟出帶訊息的例外，訊息沿用 `check_pnl_rebalance.py` 的文字。
- `dashboard/prices.py`：抓八個報價。來源同 `weekly_holdings_pnl_sync.py`，匯率先用 Yahoo `TWD=X`，失敗退回 `open.er-api.com`。每個報價各自成敗，回傳值、時間和是否沿用舊值。送出的標頭只有 `User-Agent: Mozilla/5.0`。

這個任務不改 `weekly_holdings_pnl_sync.py`。

完成條件：

- `python3 -m unittest tests.test_dashboard_source tests.test_dashboard_prices` 通過。
- 讀檔測試用目前的 `PNLRebalance`，並涵蓋少一個標記、少一個比例常數。
- 抓價測試不連網路（替換掉取資料的函式），涵蓋：全部成功、單一來源失敗沿用舊值、Yahoo 匯率失敗退回每日匯率、啟動後第一次就失敗。
- `python3 -m unittest discover -s tests` 全部通過。

前置：T0。可和 T1 平行。
