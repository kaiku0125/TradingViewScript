# 路線判斷

決定一件工作要怎麼做。主軸是：**想清楚走 matt，做出來走 poteto，資料更新走既有的同步指令**。

## 判斷表

由上往下比對，採用第一列符合的。

| 情境 | 路線 |
|---|---|
| 更新持倉、損益、交易紀錄，或跑每週同步 | `AGENTS.md` 的對應 workflow：`/更新持倉`、`/更新損益`、`/更新交易紀錄`、`/sync`。這是資料更新，不是開發，在主目錄做 |
| 網格參數 | `grid/README.md` |
| 改 Pine 腳本的畫面或公式（`PNLRebalance`、`trade_history/TradeHistoryLabels.pine`、`sdk/` 和其他 Pine 檔） | 使用者留在迴圈裡：在當前 session 直接做，需求不清楚就先 `/mattpocock-skills:grilling`。不交給 poteto。完成條件見下面「Pine 的完成條件」。原因見 `docs/adr/0001-pine-changes-stay-in-the-loop.md` |
| 需求還模糊，或有幾個互相牽動的決策要定 | `/mattpocock-skills:grilling`。定案後，理由值得留下的決策寫成 `docs/adr/` 的 ADR，需要統一的用語寫進 `GLOSSARY.md`（還沒有這個檔案時由那次 session 建立） |
| 剛 grill 完、一個 session 就做得完的設定或文件工作 | 在當前 session 直接做 |
| 已經想清楚，但要跨多個 session 才做得完 | 照 `docs/plan/README.md` 拆任務，每個任務開新 session 交給 `/pstack:poteto-mode` |
| Python 或網頁的工作，目標明確、完成條件能用指令判定：有 repro 的 bug、refactor、補測試、照任務檔實作 | `/pstack:poteto-mode` |
| 難以重現的 bug，而且使用者想跟著查 | `/mattpocock-skills:diagnosing-bugs` |
| 想看懂現有程式碼的 how、why | `/pstack:how`、`/pstack:why` |
| review 一個 branch 或還沒 commit 的改動 | `/mattpocock-skills:code-review`；還沒 commit 時，在 prompt 指定改用 `git diff HEAD` 並列出未追蹤的新檔 |

## 決勝規則

一件工作同時符合兩列，或哪一列都對不上時：使用者想**留在迴圈裡**，就走 matt；想**交出去、等結果**，就走 poteto。

poteto-mode 會派子代理和審查小組，token 用量明顯較高。目標小、而且使用者本來就在場時，優先走 matt 或直接做。

## Pine 的完成條件

Pine 腳本在本機不能編譯，所以完成條件分兩段，兩段都過才算完成：

1. `python3 check_pnl_rebalance.py` 通過。它只確認同步腳本還讀得懂 `PNLRebalance`，判斷不了 Pine 語法和畫面。編輯 `PNLRebalance` 之後 hook 會自動跑。
2. 使用者把檔案貼回 TradingView，確認編譯通過、畫面正確。agent 回報時給出要貼的檔案的完整路徑；在 worktree 裡改的，路徑是 worktree 裡的那一份。

功能分支上的持倉和損益紀錄可能比 `update/routine` 舊，這只是數據沒更新，不影響驗證畫面和公式。要貼最新數字時，在 worktree 裡把功能分支 rebase 到 `update/routine` 上。

## 把關、分支、worktree

哪些動作要先問使用者、在哪裡改檔，見 `AGENTS.md` 的 Gates 和 Branches and Worktrees。開發用的 session 從功能的 worktree 啟動，不從主目錄啟動；主目錄停在 `update/routine`，跑同步、跑網頁儀表板，以及把做完的功能分支快轉進來。功能分支從 `update/routine` 切出，`develop` 已停用。
