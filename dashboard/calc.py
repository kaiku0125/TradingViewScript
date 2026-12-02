"""Every number the dashboard shows, computed the way PNLRebalance computes it.

Pure functions only: no file reads, no network. GLOSSARY.md names each number.

Input
-----
``compute(portfolio, prices)``

- ``Portfolio`` holds what PNLRebalance stores:
  - ``trades``: ``{symbol: Trade}`` for the symbols in ``ASSETS``. A missing symbol
    means no trades, so an empty MSTR block is simply left out.
  - ``Trade(bought, buy_cost, sold, sell_income)`` in the asset's own currency:
    TWD for 0050, USD for MSTR and the coins.
  - ``bank_twd`` is BANK1_AVAL + BANK2_AVAL + BANK3_AVAL + BANK4_AVAL, added in that order.
  - ``bito_usd`` (BITO_AVAL), ``exchange_usd`` (EXCHANGE_USD), ``visa_usd`` (VISA_AVAL).
  - ``debt_twd`` (DEBT, negative), ``stocks_cost_twd`` (ALL_STOCKS_COST),
    ``crypto_cost_twd`` (ALL_CRYPTO_COST).
  - ``targets``: ``Targets`` with the PNLRebalance ``*_RATIO`` constants as written
    there, in percent (20, 80, 90, 5, 5, and 100 / 50 / 20 / 10 inside a category).
- ``prices``: ``{symbol: price}`` for every symbol in ``ASSETS`` in its own currency,
  plus ``USD_TWD``.

Output
------
``Dashboard``: amounts in TWD; categories in ``CATEGORIES`` order; assets in ``ASSETS``
order. ``rebalance_twd`` is signed (positive buys, negative sells) and
``rebalance_quantity`` is its unsigned size in shares or coins.

``status`` follows ADR 0006. A category is OVER beyond 10 pp of deviation and WATCH
beyond 5 pp. An asset is OVER when its relative deviation reaches ``judge_ratio`` and
WATCH from half of it. No weight or no relative deviation is WATCH. The rebalance to-do
list is ``todo_categories`` (deviation beyond 1 pp, largest first) followed by
``todo_assets`` (the OVER assets); the rows carry the amounts.

``band_low`` and ``band_high`` are the weights the deviation monitor draws as the
tolerance band: target ± 10 pp for a category (not below 0), and for an asset the
weights where its relative deviation reaches ``judge_ratio``, target ÷ (1 ± judge_ratio).
``categories_by_deviation`` orders the categories by |deviation|, largest first.
``assets_by_severity`` orders the assets OVER, then WATCH, then OK; inside a status by
relative deviation ÷ ``judge_ratio``, largest first, with no relative deviation first.

Every weight, target, deviation and return is a fraction, so 0.36 means 36% and a
deviation of 0.051 means 5.1 percentage points. Inputs in percent are converted once,
in ``category_targets`` and ``asset_targets``. A division by zero gives ``None``.
"""

import math
from dataclasses import dataclass
from enum import Enum
from typing import Dict, Mapping, Optional, Tuple

USD_TWD = "USD/TWD"

CATEGORIES = ("cash", "tw", "us", "crypto")

CATEGORY_CURRENCY = {"tw": "TWD", "us": "USD", "crypto": "USD"}


@dataclass(frozen=True)
class Asset:
    symbol: str
    category: str
    judge_ratio: float

    @property
    def currency(self) -> str:
        return CATEGORY_CURRENCY[self.category]


# The coins follow the generated `symbols` order so the crypto total sums in the same
# order as weekly_holdings_pnl_sync and matches it to the last bit.
ASSETS = (
    Asset("0050", "tw", 0.30),
    Asset("MSTR", "us", 0.30),
    Asset("BTC", "crypto", 0.15),
    Asset("ETH", "crypto", 0.15),
    Asset("ADA", "crypto", 0.15),
    Asset("BNB", "crypto", 0.15),
    Asset("CRO", "crypto", 0.15),
)

CATEGORY_OVER = 0.10
CATEGORY_WATCH = 0.05
TODO_CATEGORY_MIN = 0.01


@dataclass(frozen=True)
class Trade:
    bought: float
    buy_cost: float
    sold: float
    sell_income: float


NO_TRADE = Trade(0.0, 0.0, 0.0, 0.0)


@dataclass(frozen=True)
class Targets:
    cash: float
    speculation: float
    tw: float
    us: float
    crypto: float
    within: Mapping[str, float]


@dataclass(frozen=True)
class Portfolio:
    trades: Mapping[str, Trade]
    bank_twd: float
    bito_usd: float
    exchange_usd: float
    visa_usd: float
    debt_twd: float
    stocks_cost_twd: float
    crypto_cost_twd: float
    targets: Targets


class Status(str, Enum):
    OVER = "over"
    WATCH = "watch"
    OK = "ok"


@dataclass(frozen=True)
class AssetRow:
    symbol: str
    category: str
    currency: str
    price: float
    position: float
    held_cost_twd: float
    value_twd: float
    weight: Optional[float]
    target: float
    deviation: Optional[float]
    relative_deviation: Optional[float]
    judge_ratio: float
    status: Status
    band_low: float
    band_high: float
    rebalance_twd: float
    rebalance_quantity: Optional[float]
    pnl_twd: float
    pnl_ratio: Optional[float]
    realized_twd: float


@dataclass(frozen=True)
class CategoryRow:
    key: str
    value_twd: float
    weight: Optional[float]
    target: float
    deviation: Optional[float]
    relative_deviation: Optional[float]
    status: Status
    band_low: float
    band_high: float
    rebalance_twd: float
    held_cost_twd: Optional[float]
    pnl_twd: Optional[float]
    pnl_ratio: Optional[float]
    realized_twd: Optional[float]


@dataclass(frozen=True)
class Dashboard:
    usd_twd: float
    cash_bank_twd: float
    cash_usd_twd: float
    cash: float
    investments: float
    total_assets: float
    debt: float
    net_worth: float
    debt_ratio: Optional[float]
    cost: float
    pnl: float
    pnl_ratio: Optional[float]
    holding_pnl_total: float
    realized_total: float
    pnl_unrecorded: float
    categories: Dict[str, CategoryRow]
    assets: Dict[str, AssetRow]
    categories_by_deviation: Tuple[str, ...]
    assets_by_severity: Tuple[str, ...]
    todo_categories: Tuple[str, ...]
    todo_assets: Tuple[str, ...]


def ratio(numerator: float, denominator: Optional[float]) -> Optional[float]:
    if denominator is None or denominator == 0:
        return None
    return numerator / denominator


def held_cost(trade: Trade) -> float:
    if trade.bought == 0:
        return 0
    return math.ceil(trade.buy_cost * (1 - (trade.sold / trade.bought)))


def category_targets(targets: Targets) -> Dict[str, float]:
    speculation = targets.speculation / 100
    return {
        "cash": targets.cash / 100,
        "tw": targets.tw / 100 * speculation,
        "us": targets.us / 100 * speculation,
        "crypto": targets.crypto / 100 * speculation,
    }


def asset_targets(targets: Targets) -> Dict[str, float]:
    by_category = category_targets(targets)
    return {asset.symbol: by_category[asset.category] * targets.within[asset.symbol] / 100 for asset in ASSETS}


@dataclass(frozen=True)
class Allocation:
    weight: Optional[float]
    deviation: Optional[float]
    relative_deviation: Optional[float]


def allocation(value: float, target: float, total_assets: float) -> Allocation:
    weight = ratio(value, total_assets)
    if weight is None:
        return Allocation(None, None, None)
    deviation = weight - target
    relative = ratio(deviation, weight)
    return Allocation(weight, deviation, None if relative is None else abs(relative))


def category_status(deviation: Optional[float]) -> Status:
    if deviation is None:
        return Status.WATCH
    if abs(deviation) > CATEGORY_OVER:
        return Status.OVER
    if abs(deviation) > CATEGORY_WATCH:
        return Status.WATCH
    return Status.OK


def asset_status(relative_deviation: Optional[float], judge_ratio: float) -> Status:
    if relative_deviation is None:
        return Status.WATCH
    if relative_deviation >= judge_ratio:
        return Status.OVER
    if relative_deviation >= judge_ratio / 2:
        return Status.WATCH
    return Status.OK


STATUS_RANK = {Status.OVER: 0, Status.WATCH: 1, Status.OK: 2}


def severity(row: AssetRow) -> Tuple[int, float]:
    relative = math.inf if row.relative_deviation is None else row.relative_deviation / row.judge_ratio
    return STATUS_RANK[row.status], -relative


def compute(portfolio: Portfolio, prices: Mapping[str, float]) -> Dashboard:
    usd_twd = prices[USD_TWD]
    rates = {"TWD": 1.0, "USD": usd_twd}
    trades = {asset.symbol: portfolio.trades.get(asset.symbol, NO_TRADE) for asset in ASSETS}
    held = {symbol: held_cost(trade) for symbol, trade in trades.items()}
    native_value = {symbol: prices[symbol] * (trade.bought - trade.sold) for symbol, trade in trades.items()}

    # Each category is summed in its own currency and then converted, as Pine and the weekly sync do.
    category_values = {
        key: sum(native_value[a.symbol] for a in ASSETS if a.category == key) * rates[currency]
        for key, currency in CATEGORY_CURRENCY.items()
    }
    cash_usd_twd = (portfolio.bito_usd + portfolio.exchange_usd) * usd_twd
    cash = portfolio.bank_twd + cash_usd_twd
    investments = category_values["tw"] + category_values["us"] + category_values["crypto"]
    category_values["cash"] = cash
    total_assets = cash + investments
    cost = portfolio.stocks_cost_twd + portfolio.crypto_cost_twd - cash_usd_twd
    pnl = investments - cost + portfolio.visa_usd * usd_twd

    targets_by_asset = asset_targets(portfolio.targets)
    assets: Dict[str, AssetRow] = {}
    for asset in ASSETS:
        symbol = asset.symbol
        trade = trades[symbol]
        rate = rates[asset.currency]
        price = prices[symbol]
        value = native_value[symbol] * rate
        target = targets_by_asset[symbol]
        alloc = allocation(value, target, total_assets)
        rebalance = total_assets * target - value
        native_pnl = native_value[symbol] - held[symbol]
        assets[symbol] = AssetRow(
            symbol=symbol,
            category=asset.category,
            currency=asset.currency,
            price=price,
            position=trade.bought - trade.sold,
            held_cost_twd=held[symbol] * rate,
            value_twd=value,
            weight=alloc.weight,
            target=target,
            deviation=alloc.deviation,
            relative_deviation=alloc.relative_deviation,
            judge_ratio=asset.judge_ratio,
            status=asset_status(alloc.relative_deviation, asset.judge_ratio),
            band_low=target / (1 + asset.judge_ratio),
            band_high=target / (1 - asset.judge_ratio),
            rebalance_twd=rebalance,
            rebalance_quantity=ratio(abs(rebalance), rate * price) if price > 0 else None,
            pnl_twd=native_pnl * rate,
            pnl_ratio=ratio(native_pnl, held[symbol]),
            realized_twd=(trade.sell_income - (trade.buy_cost - held[symbol])) * rate,
        )

    targets_by_category = category_targets(portfolio.targets)
    categories: Dict[str, CategoryRow] = {}
    for key in CATEGORIES:
        value = category_values[key]
        target = targets_by_category[key]
        alloc = allocation(value, target, total_assets)
        members = [row for row in assets.values() if row.category == key]
        held_twd = sum(row.held_cost_twd for row in members) if members else None
        pnl_twd = sum(row.pnl_twd for row in members) if members else None
        categories[key] = CategoryRow(
            key=key,
            value_twd=value,
            weight=alloc.weight,
            target=target,
            deviation=alloc.deviation,
            relative_deviation=alloc.relative_deviation,
            status=category_status(alloc.deviation),
            band_low=max(target - CATEGORY_OVER, 0),
            band_high=target + CATEGORY_OVER,
            rebalance_twd=total_assets * target - value,
            held_cost_twd=held_twd,
            pnl_twd=pnl_twd,
            pnl_ratio=None if pnl_twd is None else ratio(pnl_twd, held_twd),
            realized_twd=sum(row.realized_twd for row in members) if members else None,
        )

    by_deviation = sorted(categories.values(), key=lambda row: -abs(row.deviation or 0))
    todo_categories = tuple(
        row.key for row in by_deviation if row.deviation is not None and abs(row.deviation) > TODO_CATEGORY_MIN
    )
    todo_assets = tuple(row.symbol for row in assets.values() if row.status is Status.OVER)

    holding_pnl_total = sum(row.pnl_twd for row in assets.values())
    realized_total = sum(row.realized_twd for row in assets.values())

    return Dashboard(
        usd_twd=usd_twd,
        cash_bank_twd=portfolio.bank_twd,
        cash_usd_twd=cash_usd_twd,
        cash=cash,
        investments=investments,
        total_assets=total_assets,
        debt=portfolio.debt_twd,
        net_worth=total_assets + portfolio.debt_twd,
        debt_ratio=ratio(abs(portfolio.debt_twd), total_assets),
        cost=cost,
        pnl=pnl,
        pnl_ratio=ratio(pnl, cost),
        holding_pnl_total=holding_pnl_total,
        realized_total=realized_total,
        # Trades that were never written down: what the per-asset records leave unexplained.
        pnl_unrecorded=pnl - holding_pnl_total - realized_total,
        categories=categories,
        assets=assets,
        categories_by_deviation=tuple(row.key for row in by_deviation),
        assets_by_severity=tuple(row.symbol for row in sorted(assets.values(), key=severity)),
        todo_categories=todo_categories,
        todo_assets=todo_assets,
    )
