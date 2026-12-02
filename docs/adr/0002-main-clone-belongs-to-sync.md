# 0002 主目錄留給同步，開發在功能的 worktree

日期：2026-11-30

狀態：分支的安排由 `0007-one-long-lived-branch.md` 取代（2026-12-02）。「主目錄留給同步、開發在功能的 worktree」仍然有效；`develop` 和兩次合併的部分不再適用。

## 背景

每週同步是 Codex 的排程（`weekly-holdings-and-pnl-sync`，每週一 09:00），在主目錄執行 `weekly_holdings_pnl_sync.py`。這支腳本固定在 `update/routine` 上工作：執行時不在這個分支，工作目錄乾淨就自動切過去，有未 commit 的改動就中止，跑完不會切回原本的分支。所以在主目錄切到別的分支開發，會和週一的同步互撞。

使用者希望 `update/routine` 只放例行的資料更新，不混進功能和流程的 commit。

## 決定

- `update/routine` 只收同步產生的資料 commit。主目錄固定停在這個分支，只用來跑同步。
- `develop` 是程式、文件和開發流程的家，沒有自己的常駐資料夾。功能在 `.worktrees/<描述>` 用從 `develop` 開的 `feat/<描述>` 分支做，開發用的 session 從功能的 worktree 啟動，做完併回 `develop`。
- 主目錄可以短暫切到 `develop` 做合併、查看或 push，保持乾淨，用完切回 `update/routine`。
- 資料從 `update/routine` 併進 `develop`，只在需要新數據時做。開發期間數據舊沒有關係。
- `develop` 併進 `update/routine` 是一次上線，只在真實的同步需要跑到或更新到新東西時做：同步腳本或同步流程的說明改了，或是每週同步要一起更新的功能做好了。要先問使用者。

第一次上線預計在網頁版儀表板完成時：屆時開發流程、網頁版和同步的修改一起進 `update/routine`，之後每週同步同時更新網頁版和 `PNLRebalance`。

## 沒選的做法

- 功能直接併進 `update/routine`，把它當成「TradingView 上正在跑的完整版本」。好處是只要顧主目錄一個地方，每週同步完那份 `PNLRebalance` 就是最新程式加最新資料，可以直接貼回 TradingView。缺點是分支歷史混著功能和資料，`develop` 變成偶爾跟上的副本。接下來的重心是網頁版，不常改 `PNLRebalance`，這個好處用不太到。
- 把同步搬到獨立的 worktree、主目錄改停在 `develop`。分工最直覺，但要改 Codex 的排程設定，還要搬 `.env.local`、`generated/` 和同步狀態檔，搬錯會讓每週同步失敗。
- 開一個常駐的 `.worktrees/develop` 當開發起點。git 不允許同一個分支在兩個資料夾簽出，這會讓使用者在 Sourcetree 對主目錄切 `develop` 時被擋下。功能的 worktree 已經能當開發起點，不需要它。
- 只靠規則（收工前 commit、開工先確認分支）。還是可能撞，也不能同時進行兩件開發工作。

## 代價

- 主目錄的分支在上線前沒有新的 `AGENTS.md`、hook 和權限規則，從主目錄開的 session 讀到的是舊規則，所以開發一律從功能的 worktree 啟動。
- 改了同步腳本卻沒有上線，真實的同步跑的還是舊版。
- 新的 worktree 裡沒有 `.env.local` 和 `generated/`，需要時從主目錄複製。
- 要貼回 TradingView 的檔案在 worktree 裡，容易誤拿主目錄的版本，所以 agent 回報時要給完整路徑。`develop` 上的 `PNLRebalance` 資料可能較舊，要貼最新數字時先把 `update/routine` 併進 `develop`。
