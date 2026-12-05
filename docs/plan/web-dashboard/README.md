# 網頁儀表板

目標：使用者在電腦上執行一行指令，就能在瀏覽器看到和 `PNLRebalance` 同一套算法的資產儀表板，每分鐘更新報價，每週同步後自動換成新持倉。

## 決策出處

- `GLOSSARY.md`：每個數字的算法
- `docs/adr/0004-pnlrebalance-is-the-single-source.md`：資料只從 `PNLRebalance` 讀
- `docs/adr/0005-one-python-calculation-shared-with-sync.md`：計算和抓價共用、驗證方式
- `docs/adr/0006-dashboard-uses-stdlib-only.md`：技術、啟動方式、畫面行為
- `docs/adr/0008-daily-records-outside-pnlrebalance.md`：每日紀錄存在哪裡、誰寫
- `docs/adr/0009-dashboard-three-pages.md`：2026-12-05 起改成三頁和第三套配色「深海」
- `docs/dashboard-spec.md`：Pine 版的畫面規格，版面和配色以它為參考

## 範圍

做：ADR 0006「版面」一節列的六個窗格，數字正確。版面以 `dashboard/prototype.html` 的 E 版為準。

不做（留給下一份計畫或不做）：隱私遮罩、在畫面上改目標比例和餘額、手機連線、交易標籤、警示、取代 Pine 版。

原本列在不做的細部提示文字、美金顯示，以及只含配色和顯示幣別的設定面板，2026-12-01 使用者要求補上，已完成（見 ADR 0006）。開機自動啟動 2026-12-02 補上（`python3 dashboard/ctl.py autostart on`，說明在 `AGENTS.md`）。2026-12-04 加上每日紀錄：主目錄的服務每天記一筆在 `generated/daily_records.json`，這是儀表板唯一會寫的檔案，見 ADR 0008。

## Prompt 範本

```
/pstack:poteto-mode 做 docs/plan/web-dashboard/T<n>-<名稱>.md。
先讀同目錄的 README.md 和它列的決策出處。完成條件以任務檔為準。
不要 push、不要合併、不要執行真實同步。
在 worktree 裡做（AGENTS.md 的 Branches and Worktrees）。
```

## 任務

| 任務 | 內容 | 前置 | 狀態 |
|---|---|---|---|
| T0 | 靜態原型，使用者看版面 | 無 | 完成，選定 E 版 |
| T1 | 純計算模組 | T0 | 完成（`f2a9e9f`） |
| T2 | 讀檔模組和抓價模組 | T0，可和 T1 平行 | 完成（`b2cadfb`） |
| T3 | 服務、頂端報價列和左欄 | T1、T2 | 完成 |
| T4 | 明細表、偏離監控、熱圖 | T3 | 完成，待使用者看畫面 |
| T5 | 走勢圖 | T3，可和 T4 平行 | 完成，待使用者看畫面 |
| T6 | 每週同步改用共用模組 | T1、T2 | 完成 |
| T7 | 刪除同步裡的舊計算和舊抓價 | T6 | 完成 |
| T8 | 使用者對畫面，上線 | T4、T5、T7 | 2026-12-02 已上線，2026-12-03 使用者對過畫面；待確認第一次週一同步 |

T8 由使用者在場處理，不交給 poteto。

## 共用檔案

- `dashboard/static/app.js`、`dashboard/static/style.css`、`dashboard/static/index.html`：T3、T4、T5 都會改。T4 和 T5 平行時，各自只動自己的區塊。
- `dashboard/calc.py`：T1 建立，T4、T5 若缺欄位會補。
- `weekly_holdings_pnl_sync.py`：T6、T7。
- `AGENTS.md`：T3 加啟動指令，T6 更新同步流程的說明。
