# 0003 同步流程留在 AGENTS.md

日期：2026-11-30

## 背景

`AGENTS.md` 原本約 29 KB，每個 session 都整份載入。其中將近一半是儀表板規格，和大多數工作無關。瘦身時要決定哪些搬到 `docs/`。

這份檔案有兩種讀者：Claude Code，以及 Codex。每週同步的排程由 Codex 無人看管地執行，它的 prompt 寫著照 `AGENTS.md` 記載的 weekly sync workflow 決定要不要 commit。Codex 不會自動展開被引用的檔案，要靠文字指示才會去讀。

## 決定

- 搬走：儀表板規格到 `docs/dashboard-spec.md`，網格參數流程併進 `grid/README.md`。`AGENTS.md` 各留觸發條件和指向。
- 留在 `AGENTS.md`：持倉、損益、每週同步、交易紀錄的流程，以及 `PNLRebalance` 的規則、安全規則、驗證、commit 和回報格式。重複出現的指令整理成各出現一次。

## 沒選的做法

比照 `~/AndroidProjects` 把 `AGENTS.md` 縮到只剩指向，同步流程也搬到 `docs/`。最精簡，但排程每週都得多讀一個檔才知道怎麼做，讀漏一次就是一次失敗或行為不一致的同步，而且沒有人在場發現。

## 什麼情況要重新考慮

每週同步不再由 Codex 排程執行，或排程的 prompt 改成自己帶齊所有規則。
