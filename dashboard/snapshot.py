"""Turn the file data and the quotes into the JSON that /api/snapshot serves.

Pure functions only: no file reads, no network, no threads.

``evaluate`` computes a ``Result`` when every quote has a value. The server keeps the
last ``Result`` and passes it to ``snapshot_json`` with ``current`` saying whether it
came from this round.

Snapshot JSON
-------------
- ``state``: ``fresh`` (computed this round), ``stale`` (a quote has no value, so the
  numbers are the last result's) or ``not_ready`` (nothing computed yet;
  ``dashboard`` is null).
- ``updated_at``: this round, ISO 8601 in Asia/Taipei. ``computed_at``: when the numbers
  were computed, null when not ready.
- ``errors``: messages to show, in Traditional Chinese; empty when all is well.
- ``quotes``: ``{key: {value, status, fetched_at, error, change}}`` keyed like
  ``prices.QUOTE_READERS``; ``status`` is ``fresh`` / ``stale`` / ``missing``.
- ``dashboard``: every ``calc.Dashboard`` field. Fractions stay fractions (0.36 is 36%),
  enums are their values, ``categories`` and ``assets`` are objects keyed like
  ``calc.CATEGORIES`` and ``calc.ASSETS``.
- ``history``: the pnl records, ``[{date, pnl_twd}]`` in file order, ``date`` as
  YYYY-MM-DD. ``last_record`` is the last of them or null. ``history_high`` and
  ``history_low`` are the records with the highest and lowest pnl, the earliest one on a
  tie, null without history.
- ``pnl_change``: ``dashboard.pnl`` minus ``last_record.pnl_twd``, null when either is missing.
- ``today``: how much today's moves changed things, null when a quote that matters has no
  reference (see ``today_moves``). The reference is the previous close for 0050, MSTR and
  USD/TWD and the price 24 hours ago for the coins. ``pnl_twd`` is the pnl's change and
  ``ratio`` that change over total assets at the reference prices. ``assets`` is
  ``{symbol: {twd, ratio}}``, each asset's value change in TWD and its relative move,
  exchange rate included. ``cash`` is the same for the cash total. ``fx_twd`` is the part
  of ``pnl_twd`` the assets do not explain: USD cash and the VISA balance moving with the
  rate. The assets and ``fx_twd`` add up to ``pnl_twd``.
- ``daily``: the dashboard's own daily records (``daily.py``), ``[{date, pnl_twd,
  total_assets_twd, net_worth_twd, debt_twd, weights}]`` in date order, ``weights``
  keyed like ``calc.CATEGORIES``. Empty when this server does not record.
"""

from dataclasses import dataclass, fields, is_dataclass
from datetime import date, datetime
from enum import Enum
from typing import Any, Dict, List, Mapping, Optional, Sequence

from dashboard import calc
from dashboard.daily import DailyRecord
from dashboard.prices import Quote
from dashboard.source import BANK_CONSTANTS, PnlRecord, SourceData
from holdings import update_holdings_pine as holdings_sync


@dataclass(frozen=True)
class Move:
    twd: float
    ratio: Optional[float]


@dataclass(frozen=True)
class Today:
    pnl_twd: float
    ratio: Optional[float]
    assets: Dict[str, Move]
    cash: Move
    fx_twd: float


@dataclass(frozen=True)
class Result:
    dashboard: calc.Dashboard
    history: Sequence[PnlRecord]
    computed_at: datetime
    today: Optional[Today] = None


def portfolio_from_source(source: SourceData) -> calc.Portfolio:
    # Banks and exchanges are summed in this fixed order, the one the weekly sync used before it
    # came here, so new pnl records match the earlier ones to the last bit.
    ratios = source.category_ratios
    return calc.Portfolio(
        trades={
            symbol: calc.Trade(totals.buy_qty, totals.buy_cost, totals.sell_qty, totals.sell_income)
            for symbol, totals in source.assets.items()
        },
        bank_twd=sum(source.bank_twd[name] for name in BANK_CONSTANTS),
        bito_usd=source.bito_usd,
        exchange_usd=sum(source.exchange_usd[exchange] for exchange in holdings_sync.USD_EXCHANGE_MAP),
        visa_usd=source.visa_usd,
        debt_twd=source.debt_twd,
        stocks_cost_twd=source.all_stocks_cost_twd,
        crypto_cost_twd=source.all_crypto_cost_twd,
        targets=calc.Targets(
            cash=ratios["cash"],
            speculation=ratios["speculation"],
            tw=ratios["tw"],
            us=ratios["us"],
            crypto=ratios["crypto"],
            within=dict(source.asset_ratios),
        ),
    )


def missing_quotes(quotes: Mapping[str, Quote]) -> List[str]:
    return [key for key, quote in quotes.items() if quote.value is None]


def move(now: float, before: float) -> Move:
    return Move(now - before, calc.ratio(now - before, before))


def today_moves(portfolio: calc.Portfolio, now: calc.Dashboard, quotes: Mapping[str, Quote]) -> Optional[Today]:
    """The same dashboard at each quote's reference price, subtracted from the current one.

    A quote without a reference counts only when it can move the pnl: the exchange rate, or
    an asset still held. Without such a reference there is no today figure at all.
    """
    reference: Dict[str, float] = {}
    for key, quote in quotes.items():
        if quote.change is not None:
            reference[key] = quote.value / (1 + quote.change)
        elif key == calc.USD_TWD or now.assets[key].position != 0:
            return None
        else:
            reference[key] = quote.value
    before = calc.compute(portfolio, reference)
    assets = {symbol: move(row.value_twd, before.assets[symbol].value_twd) for symbol, row in now.assets.items()}
    pnl = now.pnl - before.pnl
    return Today(
        pnl_twd=pnl,
        ratio=calc.ratio(pnl, before.total_assets),
        assets=assets,
        cash=move(now.cash, before.cash),
        # USD cash and the VISA balance change with the rate alone; this is what the assets leave over.
        fx_twd=pnl - sum(item.twd for item in assets.values()),
    )


def evaluate(source: Optional[SourceData], quotes: Mapping[str, Quote], now: datetime) -> Optional[Result]:
    if source is None or not quotes or missing_quotes(quotes):
        return None
    prices = {key: quote.value for key, quote in quotes.items()}
    portfolio = portfolio_from_source(source)
    dashboard = calc.compute(portfolio, prices)
    return Result(dashboard, source.history, now, today_moves(portfolio, dashboard, quotes))


def jsonable(value: Any) -> Any:
    if is_dataclass(value):
        return {field.name: jsonable(getattr(value, field.name)) for field in fields(value)}
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Mapping):
        return {key: jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, datetime):
        return value.isoformat(timespec="seconds")
    if isinstance(value, date):
        return value.isoformat()
    return value


def record_json(record: PnlRecord) -> Dict[str, Any]:
    return {"date": record.day.isoformat(), "pnl_twd": record.pnl_twd}


def daily_json(record: DailyRecord) -> Dict[str, Any]:
    return {
        "date": record.day.isoformat(),
        "pnl_twd": record.pnl_twd,
        "total_assets_twd": record.total_assets_twd,
        "net_worth_twd": record.net_worth_twd,
        "debt_twd": record.debt_twd,
        "weights": dict(record.weights),
    }


def snapshot_json(
    result: Optional[Result],
    current: bool,
    quotes: Mapping[str, Quote],
    source_error: Optional[str],
    updated_at: datetime,
    daily: Sequence[DailyRecord] = (),
    daily_error: Optional[str] = None,
) -> Dict[str, Any]:
    errors: List[str] = []
    if source_error:
        errors.append(f"PNLRebalance 讀取失敗：{source_error}")
    if daily_error:
        errors.append(daily_error)
    missing = "、".join(missing_quotes(quotes))
    if result is None:
        state = "not_ready"
        if missing:
            errors.append(f"報價尚未就緒：{missing}")
        elif not quotes:
            errors.append("報價尚未就緒")
    elif current:
        state = "fresh"
    else:
        state = "stale"
        errors.append(f"{missing} 沒有報價，顯示 {result.computed_at:%H:%M} 的結果")

    history = list(result.history) if result else []
    last_record = history[-1] if history else None
    high = max(history, key=lambda record: record.pnl_twd, default=None)
    low = min(history, key=lambda record: record.pnl_twd, default=None)
    return {
        "state": state,
        "updated_at": jsonable(updated_at),
        "computed_at": jsonable(result.computed_at) if result else None,
        "errors": errors,
        "quotes": jsonable(quotes),
        "dashboard": jsonable(result.dashboard) if result else None,
        "history": [record_json(record) for record in history],
        "last_record": record_json(last_record) if last_record else None,
        "history_high": record_json(high) if high else None,
        "history_low": record_json(low) if low else None,
        "pnl_change": result.dashboard.pnl - last_record.pnl_twd if result and last_record else None,
        "today": jsonable(result.today) if result and result.today else None,
        "daily": [daily_json(record) for record in daily],
    }
