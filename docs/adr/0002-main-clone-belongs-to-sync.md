# 0002 主目錄留給同步，開發在 worktree

日期：2026-11-30

## 背景

每週同步是 Codex 的排程（`weekly-holdings-and-pnl-sync`，每週一 09:00），在主目錄執行 `weekly_holdings_pnl_sync.py`。這支腳本固定在 `update/routine` 上工作：執行時不在這個分支，工作目錄乾淨就自動切過去，有未 commit 的改動就中止，跑完不會切回原本的分支。

所以在主目錄切到功能分支開發，會和週一的同步互撞：改到一半時那一週的同步失敗，工作目錄乾淨時分支被切走。

## 決定

主目錄固定停在 `update/routine`，只用來跑同步、啟動 session、合併驗證過的功能。功能開發在 `.worktrees/<描述>` 的 worktree 裡，用從 `update/routine` 開的 `feat/<描述>` 分支。一個 commit 就做完、當下就 commit 的小改動可以直接在主目錄做。

`update/routine` 因此是「TradingView 上正在跑的版本加最新資料」，`develop` 是遠端的主要分支，由使用者決定何時把 `update/routine` 合併進去。

## 沒選的做法

- 只靠規則（收工前 commit、開工先確認分支）。不用新的機制，但還是可能撞，也不能同時進行兩件開發工作。
- 把同步搬到獨立的 worktree。同樣能隔開，但要改 Codex 的排程設定，還要搬 `.env.local`、`generated/` 和同步狀態檔，搬錯會讓每週同步失敗。開發去 worktree 則完全不用動同步。

## 代價

- 新的 worktree 裡沒有 `.env.local` 和 `generated/`，需要時從主目錄複製。
- 要貼回 TradingView 的檔案在 worktree 裡，容易誤拿主目錄的舊版，所以 agent 回報時要給完整路徑。
- 開發期間 `update/routine` 會因為同步往前走，worktree 裡的持倉和損益紀錄會變舊。這只是數據沒更新，不必為此把 `update/routine` 合併進功能分支；合併回去時同步只改資料區塊，不會衝突。
