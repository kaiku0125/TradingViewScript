# Grid Parameter System

This folder stores the reusable workflow and notes for grid-trading parameter design.

## Primary Goal
Standardize how grid parameters are discussed, questioned, and recorded for each asset.

## Trigger Phrases
- `/網格參數`
- `/網格參數 BTC`
- `grid setup`
- `grid parameters`

## Default Intake
Required inputs are the asset symbol and the setup context.

If the user only says `/網格參數` without a symbol, ask exactly:

1. `asset symbol=?`
2. `setup context=? (止跌盤整 / 一般盤整 / 其他)`

If the user only gives an asset such as `/網格參數 BTC`, ask exactly:

1. `timeframe=?`
2. `前低=?`
3. `目標價=?`
4. `手續費率=?`

If the user provides `前低` and `目標價` but not `timeframe`, ask for timeframe before calculating. Always clarify the timeframe, because ATR depends on it.

## Discussion Rules
- Treat the user's described market structure as the first-class assumption for parameter discussion.
- When the user has not provided enough information to estimate a range, ask follow-up questions instead of inventing precise upper and lower bounds.
- If `ATR(14)` is not provided by the user, fetch recent OHLC data and calculate the latest ATR(14) before proposing the range.
- Prefer volatility-aware language such as `ATR`, recent swing high/low, consolidation range, and prior resistance/support when explaining the bounds.
- Do not treat a grid-parameter request as a holdings or pnl sync request unless the user explicitly asks for both.

## Fee Evaluation
Include the user-provided fee rate in the evaluation. When evaluating spacing, calculate:

- spacing percent range versus lower bound, reference price, and upper bound
- round-trip fee percent = `2 * fee_rate_percent`
- net spacing percent range = `spacing percent range - round-trip fee percent`

## Parameter Fields
Each grid setup should define these fields:

- `asset_symbol`
- `timeframe`
- `previous_low`
- `target_price`
- `fee_rate_percent`
- `atr_period`
- `atr_value`
- `range_upper`
- `range_lower`
- `range_formula`
- `spacing_percent`
- `round_trip_fee_percent`
- `net_spacing_percent`
- `take_profit_rule`
- `stop_condition`
- `notes`

## Range Logic
For the current default setup, use this sequence:

1. Read the user-provided `previous low`.
2. Read the user-provided `target price`.
3. Fetch recent OHLC data for the chosen symbol and timeframe.
4. Calculate the latest `ATR(14)`.
5. Set `lower bound = previous low - 1 * ATR(14)`.
6. Set `upper bound = target price`.

## Default Mode
The default mode is `aggressive`.

- `spacing method = ATR-based`
- `spacing value = 0.35 * ATR(14)`
- `theoretical grid count = round((upper - lower) / (0.35 * ATR(14)))`
- do not clamp the final result

## Suggested Framing
When proposing a setup, keep the answer in this structure:

1. Trigger context
2. Upper bound
3. Lower bound
4. ATR source and value
5. Theoretical grid count
6. Spacing method
7. Fee impact
8. Stop condition

## Recording
Use `ASSET_TEMPLATE.md` to create or update asset-specific notes when needed. Record reusable parameter systems and notes under `grid/`.

## Summary
When finishing a grid-parameter discussion, summarize:

- asset symbol
- setup context
- whether enough inputs were provided
- which parameter fields are still missing
- where the parameter system is recorded under `grid/`

## Local Command
Use this command to calculate the current default range:

```bash
python3 grid/calc_grid_bounds.py --symbol BTC-USD --timeframe 1d --previous-low 100000 --target-price 112000
```
