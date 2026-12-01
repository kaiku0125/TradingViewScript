# T7 刪除同步裡的舊計算和舊抓價

目標：移除 `weekly_holdings_pnl_sync.py` 裡不再被呼叫的 `calculate_market_snapshot`、`fetch_market_prices` 和只有它們用到的輔助程式與常數。T1 的相等測試改成對照寫死的預期值。

完成條件：

- `grep -n "def calculate_market_snapshot\|def fetch_market_prices" weekly_holdings_pnl_sync.py` 沒有結果。
- `python3 -m unittest discover -s tests` 全部通過。
- `python3 weekly_holdings_pnl_sync.py --help` 回傳 0。

前置：T6。
