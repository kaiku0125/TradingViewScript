# T3 服務、頂端報價列和左欄

目標：`python3 dashboard/server.py` 啟動後，瀏覽器看到 E 版的整體格線、頂端報價列和左欄（兩張卡片、帳戶數字清單、再平衡待辦），數字每 60 秒更新。其餘窗格先留空位。

- `dashboard/server.py`：只綁 `127.0.0.1:8787`，提供靜態檔和 `GET /api/snapshot`。背景每 60 秒抓價；`PNLRebalance` 的修改時間變了就重讀。讀檔失敗時回傳上一份資料加錯誤訊息。`--no-browser` 不開瀏覽器，`--port` 換埠。
- `dashboard/static/`：`index.html`、`app.js`、`style.css`，版面照 `dashboard/prototype.html` 的 E 版，程式重寫，不要直接搬原型的程式。頂端報價列顯示更新時間，以及哪些報價沿用舊值、是幾點的。視窗窄於約 1300 像素時窗格上下堆疊。
- `AGENTS.md` 加一小段：啟動指令和這份計畫的位置。

T1、T2 留下來要在這裡接上的事：

- 寫一個轉換函式，把 `dashboard/source.py` 的 `SourceData` 轉成 `dashboard/calc.py` 的 `Portfolio`。銀行餘額照 BANK1 到 BANK4 的順序相加，交易所美金照 `holdings_sync.USD_EXCHANGE_MAP` 的順序相加，和每週同步的結果才會到最後一位都相同。加一條測試：用目前的 `PNLRebalance` 走完讀檔、轉換、計算，不丟例外。
- 「較上一筆紀錄的變化」是績效損益減掉最後一筆損益紀錄，在這裡算。
- `source.py` 會 import 專案根目錄的模組。`python3 dashboard/server.py` 啟動時 `sys.path[0]` 是 `dashboard/`，入口要先把專案根目錄加進路徑。啟動指令維持不變。
- `PriceFeed.refresh()` 是依序抓，全部逾時的最壞情況約 80 秒。改成八個報價同時抓，一輪不超過逾時秒數。
- 有報價是「沒有值」時算不出結果：回傳上一份成功的結果並標示；從未成功過就回傳「報價尚未就緒」。

完成條件：

- `python3 -m unittest tests.test_dashboard_server` 通過：用假的抓價函式啟動服務，`/api/snapshot` 回傳的 JSON 有報價列、左欄和待辦所需的欄位；改掉檔案後下一輪回傳新資料；檔案壞掉時回傳錯誤訊息且保留舊資料。
- `python3 dashboard/server.py --no-browser` 啟動後，`curl -s 127.0.0.1:8787/api/snapshot` 回傳 200 和合法 JSON，`curl -s 127.0.0.1:8787/` 回傳 HTML。
- `python3 -m unittest discover -s tests` 全部通過。

前置：T1、T2。
