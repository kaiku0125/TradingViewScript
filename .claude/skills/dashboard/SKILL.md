---
name: dashboard
description: 啟動或關閉本機的網頁資產儀表板，或設定開機自動啟動。使用者輸入 /dashboard on、/dashboard off、/dashboard autostart on，或說「開儀表板」「關儀表板」「儀表板開著嗎」「開機自動開儀表板」時使用。
argument-hint: on | off | status | autostart on | autostart off
allowed-tools: Bash(python3 dashboard/ctl.py:*)
---

在專案根目錄執行，參數照使用者給的：

```bash
python3 dashboard/ctl.py $ARGUMENTS
```

- `on`：服務沒開就在背景啟動，然後打開瀏覽器到 `http://127.0.0.1:8787/`。已經開著就只打開瀏覽器。
- `off`：關掉服務。
- `status`：回報有沒有在執行，以及開機自動啟動有沒有開。
- `autostart on`：之後每次登入 macOS 都在背景啟動服務（不開瀏覽器），並且現在就啟動。它會在 `~/Library/LaunchAgents/` 寫一個檔案，這是會留在電腦上的設定，使用者明確要求才執行。
- `autostart off`：取消開機自動啟動，正在執行的服務不受影響。
- 沒給參數時當成 `status`，回報後問使用者要開還是關。

這支指令自己會在背景啟動服務並立刻返回，不要用 `run_in_background`，也不要直接執行 `dashboard/server.py`（它會佔住前景）。

回報時把指令印出的內容轉述給使用者：有沒有啟動或關閉、網址，以及它讀的是哪一份 `PNLRebalance`。在 `.worktrees/` 底下執行時，讀到的是那個 worktree 的資料，可能比主目錄舊，要提醒這一點。開機自動啟動記的是執行當下那個目錄的路徑；`status` 回報它壞了（路徑不存在）時，在現在的目錄重新執行 `autostart on`。

指令回報 8787 埠被別的程式佔用時，不要去關那個程式；把訊息轉給使用者，並建議用 `--port` 換一個埠，例如 `python3 dashboard/ctl.py on --port 8788`。
