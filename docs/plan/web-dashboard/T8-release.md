# T8 對畫面，上線

由使用者在場處理，不交給 poteto。

1. 使用者同時打開 TradingView 和網頁，看總資產、淨資產、績效損益金額與報酬率、可用現金、總負債是否相近。差很多時先查是報價時間差還是算式。（2026-12-03 使用者確認重要數字都相近。）
2. 刪除 `dashboard/prototype.html`（2026-12-02 已刪）。
3. 把 `feat/dashboard` 合併進 `develop`，再把 `develop` 合併進 `update/routine`。兩次合併和 push 都要先問使用者。（2026-12-02 完成並 push。之後的分支流程改照 ADR 0007。）
4. 上線後從主目錄啟動服務，確認讀到的是最新持倉。開機自動啟動是在 worktree 裡開的，指向 worktree 的路徑；在主目錄重新執行 `python3 dashboard/ctl.py autostart on`，再用 `status` 確認它指向主目錄。（2026-12-02 完成，網頁讀到 11/30 的紀錄。）
5. 第一次週一同步後，確認紀錄正常寫入，開著的網頁在一分鐘內換成新資料。
6. 刪除記憶 `dev-sessions-start-in-develop-worktree`（主目錄已經有新規則）。（2026-12-02 已刪。）

完成條件：使用者確認。只剩第 5 步，等 2026-12-07 第一次週一同步。

前置：T4、T5、T7。
