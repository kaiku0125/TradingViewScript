# 0007 只留一個長期分支，功能分支快轉進 `update/routine`

日期：2026-12-02

## 背景

ADR 0002 把 `update/routine` 定為只收同步的資料 commit，程式和文件放 `develop`，上線時才把 `develop` 併進 `update/routine`。

2026-12-02 網頁版儀表板第一次上線。儀表板在主目錄執行，每週同步也改用它的計算模組，所以 `update/routine` 從這天起本來就帶著全部的程式。兩個分支的內容變成一樣，`develop` 只剩中繼的作用，代價卻還在：

- 每個改動要合併兩次才上線，儀表板的小調整也一樣。
- 功能分支從 `develop` 切出，持倉和損益紀錄是舊的，要另外把 `update/routine` 併進 `develop` 才拿得到新數據。
- 只有一個人開發，沒有需要在 `develop` 上先彙整再一起上線的情況。

## 決定

- 長期分支只有 `update/routine`。它同時放程式、文件、開發流程和同步的資料 commit，主目錄固定停在這裡。
- 功能在 `.worktrees/<描述>` 用從 `update/routine` 切出的 `feat/<描述>` 分支做。主目錄不開發的規則不變。
- 要新數據，或準備上線時，在 worktree 裡把功能分支 rebase 到 `update/routine` 上。
- 上線是把 `update/routine` 快轉到功能分支（`git merge --ff-only`），不產生合併 commit。快轉不了就先 rebase 再來。上線和 push 都要先問使用者。
- 只 rebase 還沒 push 的功能分支。`update/routine` 不 rebase。
- `develop` 停用：留在 2026-12-02 上線時的位置，不再收 commit，也不從它切分支。沒有刪除，刪遠端分支由使用者決定。

## 沒選的做法

- 維持 ADR 0002 的兩個分支。原因見背景：上線之後它只多出一次合併，沒有換到東西。
- 保留 `develop`，每次上線後跟著快轉到同一個 commit。它永遠和 `update/routine` 相同，多一個要記得更新的分支，漏掉一次就變成過期的副本。
- 用合併 commit 上線，不 rebase。歷史會在每次上線多一個分岔，功能分支上的數據也還是舊的。

## 代價

- `update/routine` 的歷史會混著功能 commit 和每週的資料 commit。commit 標題的前綴（`[update]` 是資料，`[feat]`、`[fix]`、`[refactor]` 是開發）是分辨的依據。
- 沒有緩衝：功能分支一快轉，下一次每週同步跑的就是新程式。所以上線前要在 worktree 裡 rebase 到最新的 `update/routine` 並跑完測試。
- rebase 會改寫功能分支的 commit。功能分支如果為了備份先 push 過，rebase 後要強制 push，這需要使用者同意；不 push 功能分支就沒有這個問題。
- 上線要避開週一 09:00 的同步，主目錄也必須是乾淨的。（2026-12-04 更正：原本寫「否則同步會中止」，不對。同步只有在主目錄不在 `update/routine`、需要切換分支時，才會因為有未 commit 的改動而中止；已經在 `update/routine` 上時照樣執行，commit 時 `git add` 會把 `PNLRebalance` 和 `trade_history/TradeHistoryLabels.pine` 留下的改動一起包進同步的 commit。見 `AGENTS.md` 的 Branches and Worktrees。）
- 2026-12-02 之前留下的其他分支（例如從 `develop` 切出的舊功能分支）要繼續做時，先 rebase 到 `update/routine`。
