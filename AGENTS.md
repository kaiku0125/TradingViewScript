# AGENTS.md

## Repo Purpose
This repository maintains TradingView Pine scripts for portfolio tracking and rebalancing.
The primary recurring workflow is syncing holdings data from Google Sheets into `PNLRebalance`.

## Choosing a Route
Before starting development work, pick a route from `docs/routing.md`. In short: think it through with the matt skills, hand well-defined Python or web work to `pstack:poteto-mode`, and run data updates through the sync workflows below. Changes to Pine scripts keep the user in the loop and are not handed to poteto; see `docs/adr/0001-pine-changes-stay-in-the-loop.md`.

## Gates
Stop and ask the user before these three actions only:

1. `git push`, on any branch.
2. Landing on `update/routine`: fast-forwarding it to a feature branch, or committing a development change directly on it. Commits made by the sync workflows are not gated.
3. Running the real sync (`weekly_holdings_pnl_sync.py` or `/sync`) for development or testing. It sends a Telegram message, creates a Notion page and writes today's pnl record. A `/sync` the user typed and the scheduled run are not gated.

Everything else proceeds without asking, including commits on a `feat/` branch, running tests and running `check_pnl_rebalance.py`. `/更新持倉` and `/更新損益` keep asking for the commit preference as their workflows describe.

## Branches and Worktrees
One long-lived branch, `update/routine`. The reasons are in `docs/adr/0007-one-long-lived-branch.md`.

- `update/routine` holds the code, the docs, this workflow and the data commits made by the sync workflows. The main clone stays on it. The weekly sync is a Codex automation (`weekly-holdings-and-pnl-sync`, Mondays 09:00) that runs there. When the clone is on another branch, the sync switches it to `update/routine` if it is clean and aborts if it is dirty. On `update/routine` it does not check: it runs, and its commit `git add`s `PNLRebalance` and `trade_history/TradeHistoryLabels.pine`, so an uncommitted change in either is swept into the sync commit. The web dashboard also runs from the main clone, so it reads the data the sync writes.
- Use the main clone to run sync workflows, to run the dashboard and to land finished work. Do not develop in it, and do not leave uncommitted changes in it.
- `develop` is retired. It stays where the 2026-12-02 release left it and receives no more commits. Do not branch from it or merge into it.

Do feature work in its own worktree, on a `feat/<description>` branch cut from `update/routine`. Start development sessions inside that worktree.

```sh
# from the main clone: start
git worktree add .worktrees/<description> -b feat/<description> update/routine

# inside the worktree: pick up new sync commits, and always before landing
git rebase update/routine

# from the main clone, clean and on update/routine: land after verification; gated
git merge --ff-only feat/<description>
git worktree remove .worktrees/<description> && git branch -d feat/<description>
```

Rules for landing:

- Landing is a fast-forward, so the history stays one line. When `--ff-only` refuses, `update/routine` has moved: rebase the feature branch in its worktree, run the checks again, then land.
- Rebase only a feature branch that has not been pushed. Never rebase `update/routine`; it is pushed and the weekly sync depends on it.
- Do not land while the weekly sync may be running (Mondays 09:00).
- After landing a change to `dashboard/*.py`, restart the dashboard: `python3 dashboard/ctl.py off && python3 dashboard/ctl.py on --no-browser`.
- A change that is finished in one commit and committed right away may be made on `update/routine` in the main clone. It is a landing, so it is gated.

Other rules:

- To look at a feature's dashboard while the main clone's keeps running on 8787, start the worktree's copy on another port: `python3 dashboard/ctl.py on --port 8788`, and stop it with `off --port 8788`.
- Data in a worktree is as old as its last rebase. That does not block development or verification; rebase when newer data is wanted.
- `.worktrees/` is ignored through `.gitignore`.
- A new worktree has no `.env.local` and no `generated/`. Copy them from the main clone when the work needs them.
- When a file must be pasted into TradingView, report its full path. For work done in a worktree that is the copy inside the worktree.

## PNLRebalance Dashboard
`PNLRebalance` is a Pine v6 script whose only display is the dashboard, with `資產總覽` and `精簡監控` modes. The full specification of its layout, colours, columns, tooltips, privacy masking and background chart is in `docs/dashboard-spec.md`. Read it before changing the dashboard, and update it in the same commit as the change.

- Do not reintroduce the removed `cell*` / `renderCryptoAsset` layout or any second table renderer beside the dashboard.
- All holdings, weekly and pnl sync workflows target `PNLRebalance` directly through its auto-generated blocks, `var float` constants and `rdArray` history block. After any edit, `python3 check_pnl_rebalance.py` must pass; a hook runs it automatically in Claude Code.
- The check does not compile Pine. A dashboard change is done only after the user has pasted the file into TradingView and confirmed it.

## Web Dashboard
`python3 dashboard/server.py` serves a local dashboard at `http://127.0.0.1:8787/` and opens a browser; `--no-browser` skips the browser and `--port` changes the port. It reads the `PNLRebalance` in its own clone (the parent of `dashboard/`), rereads it when the file's modification time changes, and fetches quotes every 60 seconds. It never writes `PNLRebalance`; the one file it writes is `generated/daily_records.json`, one record per Asia/Taipei day (pnl, pnl ratio, total assets, net worth, debt, cost, the USD/TWD rate and the category weights), replaced after every round that computed fresh numbers, so the day keeps its last fresh values. Only the main clone writes it: a worktree, where `.git` is a file, never does. The records stay out of `PNLRebalance` because daily rows there would be swept into the weekly sync's commit and would stop Monday's sync from writing its own 09:00 record (ADR 0008). The file is not committed and has no backup: deleting `generated/` loses it, and days the dashboard did not run are gaps. The chart draws the daily pnl as a faint line under the weekly records. Each round it also fetches a reference price per quote for the tape's daily move (previous close for 0050, MSTR and USD/TWD; the price 24 hours ago for the coins, from Coinbase Exchange stats and Binance's 24hr ticker, with BTC, ETH and CRO falling back to Kraken's hourly candles and then CoinGecko's 24-hour change); the weekly sync does not fetch these. `python3 dashboard/ctl.py on` starts that server in the background if it is not already listening and opens the browser, `off` stops it, and `status` reports it; it finds the server by its port, writes no files, and leaves any other program on the port alone. `python3 dashboard/ctl.py autostart on` makes the server start at every login on macOS (and starts it now): it writes one launchd agent, `~/Library/LaunchAgents/local.tradingviewscript.dashboard.plist`, that runs `ctl.py on --no-browser` from this clone and logs to `~/Library/Logs/tradingview-dashboard.log`. `autostart off` removes the agent and leaves a running server alone; `status` also reports autostart. The agent names the clone it was turned on from, so after the clone moves or a worktree is removed, run `autostart on` again from the new place. The `/dashboard` shortcut runs it; in Claude Code the same shortcut is the project skill `.claude/skills/dashboard/SKILL.md`. Report the URL and which `PNLRebalance` it reads. The plan and its task list are in `docs/plan/web-dashboard/README.md`; the decisions are ADRs 0004 to 0006, 0008 and 0009. The page has three views reached from a bottom navigation, `#overview`, `#rebalance` and `#heatmap` (ADR 0009), and three colour themes chosen in its settings: 黑金, 石墨 and 深海. Every dashboard page, prototypes included, carries `<meta name="darkreader-lock">` so the Dark Reader extension does not recolour it.

## Documentation Rule
A change and its documentation go in the same commit:

- A workflow, automation, sync path, trigger, payload shape, generated block or scheduled behavior that is added or changed: update the matching workflow section of this file.
- Dashboard layout or behavior: update `docs/dashboard-spec.md`, not this file.
- Grid parameter workflow: update `grid/README.md`.
- Routes, gates, branches or worktrees: update `docs/routing.md` and the three sections above, and add an ADR under `docs/adr/` when the reason is worth keeping.

The scheduled weekly sync and manual `/sync` must use the same workflow entrypoint and produce the same side effects.

## Main Workflow: Update Holdings(更新持倉)
When the user asks to update holdings, refresh positions, sync the Pine block, or regenerate the auto-generated section, follow this process:

Required inputs:
- token
- commit preference

If either value is missing, ask the user before running the sync.

1. Treat Google Sheets as the source of truth for holdings, exchange usd balances, and `cash_liability`.
2. Do not run `holdings/update_holdings_pine.py` until the user has provided a token.
3. If the user only says `Update Holdings`, ask exactly:
   - `1. token=?`
   - `2. create commit after sync: yes/no?`
4. Use `holdings/update_holdings_pine.py` to fetch holdings and usd balances from the Google Apps Script endpoint.
5. By default, update both:
   - `generated/holdings.pine`
   - `PNLRebalance`
6. Partition holdings by symbol. `US_STOCK_SYMBOLS` in `holdings/update_holdings_pine.py` (currently only `MSTR`) lists the US stocks; every other row is crypto. The Google Sheet has no market column, so adding a US stock means adding it to that tuple and to `PNLRebalance`. Replace the crypto holdings block, built from crypto rows only, between:
   - `// === AUTO-GENERATED START ===`
   - `// === AUTO-GENERATED END ===`

   Replace the US stock block (`usSymbols`, `usBuyQtys`, `usBuyCosts`, `usSellQtys`, `usSellIncomes`; empty `array.new_string()` / `array.new_float()` arrays when there are no US rows) between:
   - `// === AUTO-GENERATED US STOCK START ===`
   - `// === AUTO-GENERATED US STOCK END ===`
7. Replace the exchange usd block between:
   - `// === AUTO-GENERATED USD START ===`
   - `// === AUTO-GENERATED USD END ===`
8. Replace the cash / liability block between:
   - `// === AUTO-GENERATED CASH LIABILITY START ===`
   - `// === AUTO-GENERATED CASH LIABILITY END ===`
9. Aggregate any `DEBT*` rows from `cash_liability` into a single generated `DEBT` value in `PNLRebalance`.
10. Do not manually rewrite holdings arrays, exchange usd values, or cash / liability values if they can be produced by the script.
11. Missing exchanges in the `usd` sheet should default to `0`.
12. Create a commit after sync only if the user explicitly says yes.
13. If the user wants a commit but does not specify a commit message, use:
    - `[update] Update assets`

## Main Workflow: Update Pnl(更新損益)
When the user asks to update pnl, refresh daily pnl, or append the current pnl history, follow this process:

Required inputs:
- current pnl
- commit preference

If either value is missing, ask the user before running the update.

1. Use the current Asia/Taipei date by default.
2. If the user only says `更新損益`, ask exactly:
   - `1. current pnl=?`
   - `2. create commit after sync: yes/no?`
3. Use `update_pnl_history.py` to update the `rdArray` history block in `PNLRebalance`.
4. If the current date already exists in the history block, overwrite that day's pnl value.
5. If the current date does not exist, append a new `array.push(rdArray, newData(...))` line.
6. Do not change `PNLRebalance` structure outside the historical `rdArray` initialization block unless the user explicitly asks.
7. Create a commit after sync only if the user explicitly says yes.
8. If the user wants a commit but does not specify a commit message, use:
   - `[update] Update pnl`

## Grid Parameters(網格參數)
When the user asks for grid parameters, grid setup, `/網格參數`, or asset-specific grid planning such as `/網格參數 BTC`, read `grid/README.md` and follow it. It holds the intake questions, the default range and spacing formulas, the fee evaluation and the summary format; `grid/ASSET_TEMPLATE.md` is the per-asset recording template.

Do not treat a grid-parameter request as a holdings or pnl sync request unless the user explicitly asks for both.

## Commands
Each command is listed once here; the shortcuts and workflows refer to these names.

- Holdings sync:

```bash
python3 holdings/update_holdings_pine.py --token "$HOLDINGS_WEB_APP_TOKEN"
```

- Holdings sync that generates only `generated/holdings.pine` without modifying `PNLRebalance`:

```bash
python3 holdings/update_holdings_pine.py --token "$HOLDINGS_WEB_APP_TOKEN" --skip-pnl-update
```

- Pnl sync:

```bash
python3 update_pnl_history.py --pnl-value "<CURRENT_PNL>"
```

- Full weekly sync:

```bash
python3 weekly_holdings_pnl_sync.py --token "0125" --commit
```

- Trade history sync, which is the live trade rows refresh followed by the conversion. Either line can be run alone, but the conversion only after a refresh in the same turn:

```bash
python3 refresh_trade_rows.py --token "$HOLDINGS_WEB_APP_TOKEN"
python3 trade_history/update_trade_history.py
```

- Checks for development work:

```bash
python3 check_pnl_rebalance.py
python3 -m unittest discover -s tests -t .
python3 -m unittest discover -s .claude/hooks -p "test_*.py"
```

## Shortcuts
| Shortcut | Meaning | Missing inputs to ask for | Command |
|---|---|---|---|
| `/更新持倉` | Update Holdings workflow | `token`, `create commit after sync: yes/no?` | Holdings sync |
| `/更新損益` | Update Pnl workflow | `current pnl`, `create commit after sync: yes/no?` | Pnl sync |
| `/更新交易紀錄` | Trade History Workflow, run immediately | none | Trade history sync |
| `/sync` | Weekly Sync, run immediately | none | Full weekly sync |
| `/dashboard on`, `/dashboard off`, `/dashboard status` | Start, stop or check the web dashboard, run immediately | none | `python3 dashboard/ctl.py on` (or `off`, `status`) |
| `/dashboard autostart on`, `/dashboard autostart off` | Start the web dashboard at every login, or stop doing so | none | `python3 dashboard/ctl.py autostart on` (or `off`) |

## Weekly Sync (`/sync`)
`/sync` and the scheduled weekly sync must run the same command, the full weekly sync, and the same workflow behavior. The schedule is the Codex automation `weekly-holdings-and-pnl-sync`.

This should:
  - fetch holdings from Google Sheets
  - fetch `cash_liability` from Google Sheets
  - update `generated/holdings.pine`
  - update `PNLRebalance`
  - fetch all eight quotes through `dashboard/prices.py`, the same module the web dashboard uses: BTC, ETH and CRO from Coinbase, falling back to Kraken and then CoinGecko when it fails (on 2026-12-04 this Mac's DNS sent Coinbase to a blocking address with a self-signed certificate), ADA and BNB from Binance, MSTR from Yahoo's chart endpoint (sent with a browser User-Agent because the default Python one gets HTTP 429), 0050 from TWSE, and USD/TWD from Yahoo `TWD=X`, falling back to the daily `open.er-api.com` rate. Every quote must succeed in that round; if any fails, the sync stops with an error before it writes the pnl history, the state file or a commit (the holdings blocks, written earlier, stay written)
  - calculate current `speculationPNL` with `dashboard/calc.py`, with the US market value included in total and speculation assets. Holdings and exchange USD come from the sheet payload; banks, BITO, VISA, DEBT, the 0050 totals, the cost constants and the target ratios come from `PNLRebalance` after its blocks are written. Sheet crypto symbols that `dashboard/calc.py` does not know are listed as unsupported and left out of the totals
  - update pnl history
  - refresh live trade rows from Apps Script
  - update trade history artifacts from the fresh snapshot
  - create Notion weekly review on a best-effort basis
  - send Telegram summary on a best-effort basis
  - create a commit when holdings changed, usd balances changed, cash / liability values changed, today's pnl history has not been recorded yet, or `trade_history/TradeHistoryLabels.pine` changed
  - skip creating a duplicate Notion weekly review if that week's page already exists
  - report a trade history refresh failure in summary without blocking holdings / pnl sync

## Trade History Workflow
When the user asks to update trade history, sync trade history, regenerate trade rows, or types `/更新交易紀錄`, follow this process:

1. Treat the Google Sheet as the source of truth.
2. Prefer the Apps Script endpoint for live refresh before running the local converter.
3. Refresh `generated/trade_rows.json` from the live response before running the local converter.
4. The local converter does not fetch Google Sheets by itself. The snapshot must be refreshed first in the same turn.
5. Include snapshot metadata at top level:
   - `fetched_at`
   - `spreadsheet_url`
   - `tabs`
6. `generated/trade_rows.json` must pass snapshot schema validation before conversion starts.
7. Hard fail the trade history sync when:
   - `fetched_at` is missing
   - `tabs` is missing
   - `tabs` is not an object
   - any tab rows are not a 2D row list
8. Keep `tabs` as the raw row snapshot keyed by tab name.
9. `spreadsheet_url` is optional metadata for snapshot validation and should not block conversion when omitted.
10. Only after the snapshot is refreshed, run the conversion (`python3 trade_history/update_trade_history.py`).
11. Do not rely on an old local snapshot when the Apps Script endpoint or Codex connector can be refreshed in the current turn.

The conversion generates `generated/trades.json` and `generated/trades.csv` and preserves raw values without calculations.

If the Apps Script endpoint is unavailable in the current context, read the latest live rows from Google Sheets through the Codex connector, overwrite `generated/trade_rows.json` with the fresh snapshot, then run the conversion. Do not ask the user to manually refresh the snapshot first when the connector is available.

Summarize:
   - whether live rows were fetched successfully
   - which tabs were refreshed
   - whether `generated/trades.json` was updated
   - whether `generated/trades.csv` was updated

## PNLRebalance Rules
- `PNLRebalance` reads holdings from the auto-generated arrays.
- Exchange USDT balances (`EXCHANGE_USD`) are cash, not crypto exposure. Since 2026-09-23 they are added to `totalCash` (alongside `BITO_AVAL`), excluded from `totalCryptoAssets`, and subtracted from `allCost` the same way `BITO_AVAL` is. `dashboard/calc.py`, which computes `speculationPNL` for both the weekly sync and the web dashboard, mirrors this; keep it and Pine in sync.
- For crypto assets, use the generated arrays as the canonical source.
- The generated `symbols` array must be exactly `BTC, ETH, ADA, BNB, CRO` in that order, because per-coin values are read through the fixed `IDX_*` indexes. The script raises `runtime.error` on any other order or length, so a reordered or extended Google Sheet shows up as an error on the chart instead of silently misassigned quantities.
- US stock holdings come from the `usSymbols` block. MSTR is looked up by name with `array.indexof`, so an empty block means a zero MSTR position and zero cost. Any `usSymbols` entry other than a single `MSTR` raises `runtime.error`. Pine prices MSTR with `NASDAQ:MSTR`.
- Target ratios nest: CASH 20 / SPECULATION 80, and inside speculation CRYPTO 90 / TW stocks 5 / US stocks 5, with MSTR 100% of US stocks. Step 1 validates that crypto + TW + US equals 100.
- `ALL_STOCKS_COST` is the net amount put into Taiwan stocks, `_0050_COST - _0050_INCOME`, so sale proceeds leave `allCost` the same way exchange USD does. Proceeds are treated as back in the bank; when they are moved into crypto or US stocks instead, add the amount to `ALL_CRYPTO_COST`. It is negative once 0050 is sold out at a gain. The weekly sync and the web dashboard read this constant from the file.
- US stock principal is not added to `allCost`, because that USD came from the crypto side and is already inside `ALL_CRYPTO_COST`. The US market value is added to `totalSpeculationAssets`, and so to total assets and `speculationPNL`. `dashboard/calc.py`, used by the weekly sync and the web dashboard, uses the same formula; keep it and Pine in sync.
- Keep Pine ternaries out of `var float` lines; `pine_constants.py` parses those lines as Python expressions to read constants for the weekly sync, `check_pnl_rebalance.py` and the web dashboard.
- Do not reintroduce `input.float(defval=runtime_value)` for generated holdings values, because Pine requires `const` defaults.
- If manual overrides are needed, implement them as a separate switchable path instead of using runtime values as input defaults.

## Safety Rules
- Never overwrite content outside the auto-generated block when updating holdings.
- If the auto-generated block markers are missing, stop and report the issue.
- If the fetched payload is empty or malformed, stop and report the issue.
- If there are unexpected local changes in `PNLRebalance`, read the file carefully before editing and avoid reverting unrelated user changes.

## Verification
After updating holdings, verify:

1. `generated/holdings.pine` was regenerated.
2. `PNLRebalance` crypto holdings auto-generated block was updated.
3. `PNLRebalance` US stock auto-generated block was updated, with empty arrays when the sheet has no `US` rows.
4. `PNLRebalance` exchange usd auto-generated block was updated.
5. The generated arrays match the expected symbols and values from the payload, split into crypto and US stock blocks by `US_STOCK_SYMBOLS`.
6. The generated exchange usd values match the `usd` sheet, and missing exchanges default to `0`.
7. No `input.float(defval=runtime_value)` pattern was introduced for generated positions or costs.

After updating pnl, verify:

1. `PNLRebalance` history block was updated.
2. Same-day updates overwrite the existing entry instead of adding a duplicate.
3. New-day updates append one new `array.push(rdArray, newData(...))` line.
4. No code outside the `rdArray` history block was changed.

## Commit Workflow
After a successful holdings sync, the agent should create a commit only if the user explicitly asked for one.

- Do not include `generated/` artifacts in commits.
- Commit only the files that belong to the holdings sync workflow, such as:
  - `PNLRebalance`
  - `holdings/update_holdings_pine.py`
  - `AGENTS.md`
  - `.gitignore`
- Before committing, check for unrelated local changes and avoid bundling them into the same commit.
- Use a message that describes the workflow or automation change, not the agent itself.
- Commit titles start with `[feat]`, `[update]`, `[fix]` or `[refactor]`.
- Prefer messages such as:
  - `[feat] Add automated holdings sync for PNLRebalance`
  - `[update] Refresh holdings in PNLRebalance`
- For pnl history updates, prefer:
  - `[update] Update pnl`
- If the change is only a holdings data refresh, use an `update` style message.
- If the change adds or modifies tooling, automation, or workflow behavior, use a `feat` style message.

## Response Style
When completing this workflow, summarize:
- whether holdings were fetched successfully
- whether `generated/holdings.pine` was updated
- whether `PNLRebalance` was updated
- whether a commit was created
- any blockers such as missing token, malformed payload, or missing markers

After any holdings sync, weekly sync, or trade history sync, explicitly tell the user which Pine scripts need to be copied back into TradingView for this run.

- At minimum, evaluate whether these Pine scripts changed:
  - `PNLRebalance`
  - `trade_history/TradeHistoryLabels.pine`
- If a file changed and should be updated in TradingView, list it under:
  - `This run, copy back to TradingView:`
- If a file did not change, list it under:
  - `This run, no TradingView update needed:`
