# T6 每週同步改用共用模組

目標：`weekly_holdings_pnl_sync.py` 的計算改呼叫 `dashboard/calc.py`，抓價改呼叫 `dashboard/prices.py`。同步的輸出（寫進損益紀錄的值、摘要、Telegram、Notion）格式不變。

注意：

- 同步的持倉來自試算表 payload，不是檔案，轉成 T1 的輸入格式時不要改成讀檔。
- 同步需要全部報價都成功才寫紀錄；沿用舊值是網頁的行為，同步遇到抓價失敗仍然要中止。
- 匯率從每日匯率變成即時匯率，紀錄的數字會有小差異，這是 ADR 0005 接受的。
- 舊的 `calculate_market_snapshot` 和 `fetch_market_prices` 這一步先留著，T1 的相等測試繼續跑。
- 更新 `AGENTS.md` 的 Weekly Sync 一節（報價來源變了）。

完成條件：

- `python3 -m unittest discover -s tests` 全部通過，包含一條新測試：用固定 payload 和固定價格，同步算出的績效損益和報酬率與遷移前相同。
- `python3 check_pnl_rebalance.py` 回傳 0。
- 沒有為了測試執行真實同步。

前置：T1、T2。
