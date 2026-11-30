# 0001 Pine 的改動由使用者在場處理，不交給 poteto

日期：2026-11-30

## 背景

`pstack:poteto-mode` 適合交出去等結果的工作，前提是完成條件能用指令判定。Pine 腳本在本機不能編譯，也沒有測試，畫面只能貼回 TradingView 用眼睛看。

## 決定

改 Pine 腳本的畫面或公式時，使用者留在迴圈裡，在當前 session 直接做或先 grill。完成條件是 `check_pnl_rebalance.py` 通過，加上使用者貼回 TradingView 看過。poteto 只接 Python 和網頁的工作。

`check_pnl_rebalance.py` 只保護同步流程：它用同步腳本自己的解析函式讀 `PNLRebalance`，確認自動產生區塊的標記、每週同步要讀的 `var float` 常數和 `rdArray` 區塊都還讀得懂。

## 沒選的做法

用瀏覽器自動化把腳本貼進 TradingView 的 Pine 編輯器、讀編譯錯誤和截圖。它能讓 Pine 也交給 poteto，但會動到 TradingView 帳號裡已儲存的腳本，網站一改版就失效。儀表板之後會有網頁版和 Pine 版並存，開發重心會移到網頁版，不值得為 Pine 維護這套自動化。

## 什麼情況要重新考慮

TradingView 提供可以在本機或用 API 編譯 Pine 的官方方式。
